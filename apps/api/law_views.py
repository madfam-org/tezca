import json
import logging
import os

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.views.decorators.cache import cache_page
from drf_spectacular.utils import extend_schema
from elasticsearch.exceptions import ApiError
from elasticsearch.exceptions import ConnectionError as ESConnectionError
from elasticsearch.exceptions import ConnectionTimeout, NotFoundError
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .article_order import article_sort_key, natural_sort_key
from .config import ES_HOST, INDEX_NAME, es_client
from .constants import DOMAIN_MAP
from .models import Law, LawVersion
from .schema import (
    ErrorSchema,
    LawArticlesSchema,
    LawDetailSchema,
    LawListItemSchema,
    LawStatsSchema,
    LawStructureSchema,
    StatesListSchema,
)
from .transitorios import article_kind

logger = logging.getLogger(__name__)

# Elasticsearch returns at most this many documents for one search.
MAX_ARTICLES_PER_LAW = 10000


class LawDetailView(APIView):
    @extend_schema(
        tags=["Laws"],
        summary="Get law detail",
        description="Retrieve full metadata for a single law including versions.",
        responses={200: LawDetailSchema, 404: ErrorSchema},
    )
    def get(self, request, law_id):
        # 1. Get Law
        law = get_object_or_404(Law, official_id=law_id)

        # 2. Get Versions
        versions = law.versions.all().order_by("-publication_date")

        # 3. Extract state from official_id (for state laws)
        state = None
        if law.tier == "state" and "_" in law_id:
            state = law_id.split("_")[0].replace("_", " ").title()

        # 4. Get article count from Elasticsearch
        article_count = 0
        es_degraded = False
        try:
            es = es_client
            if es.ping():
                count_res = es.count(
                    index=INDEX_NAME,
                    query={"match_phrase": {"law_id": law.official_id}},
                )
                article_count = count_res.get("count", 0)
            else:
                es_degraded = True
        except (ESConnectionError, ConnectionTimeout, NotFoundError):
            logger.warning("ES unavailable for law detail %s", law_id, exc_info=True)
            es_degraded = True

        # 5. Format Response
        # Check if cross-references exist for this law
        from .models import CrossReference

        has_cross_refs = CrossReference.objects.filter(
            source_law_slug=law.official_id
        ).exists()

        data = {
            "id": law.official_id,
            "name": law.name,
            "short_name": law.short_name,
            "category": law.category,
            "domains": law.domains or [],
            "tier": law.tier,
            "law_type": law.law_type,
            "state": state,
            "status": law.status,
            "last_verified": law.last_verified,
            "source_url": law.source_url,
            "versions": [
                {
                    "publication_date": v.publication_date,
                    "valid_from": v.valid_from,
                    "valid_to": v.valid_to,
                    "dof_url": v.dof_url,
                    "change_summary": v.change_summary,
                    "xml_file": (
                        v.xml_file_path.split("/")[-1] if v.xml_file_path else None
                    ),
                }
                for v in versions
            ],
            "articles": article_count,
            "grade": (versions[0].quality_grade if versions else None),
            "score": (versions[0].quality_score if versions else None),
            "has_cross_refs": has_cross_refs,
        }

        if es_degraded:
            data["degraded"] = True

        response = Response(data)
        response["Cache-Control"] = "public, max-age=3600"
        return response


class LawListPagination(PageNumberPagination):
    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 200


class LawListView(APIView):
    pagination_class = LawListPagination

    @extend_schema(
        tags=["Laws"],
        summary="List all laws",
        description="Returns paginated list of laws with basic metadata. Supports filtering by tier, state, category, status, and name search.",
        responses={200: LawListItemSchema(many=True)},
    )
    def get(self, request):
        qs = Law.objects.annotate(version_count=Count("versions"))

        # Sort param
        sort = request.query_params.get("sort", "name_asc")
        sort_map = {
            "name_asc": "official_id",
            "name_desc": "-official_id",
            "date_desc": "-versions__publication_date",
            "date_asc": "versions__publication_date",
            "article_count": "-version_count",
        }
        ordering = sort_map.get(sort, "official_id")
        qs = qs.order_by(ordering)

        # Filtering
        tier = request.query_params.get("tier")
        if tier:
            qs = qs.filter(tier=tier)

        state = request.query_params.get("state")
        if state:
            qs = qs.filter(state__iexact=state)

        # Domain filter (checks Law.domains JSONField + category fallback)
        domain = request.query_params.get("domain")
        if domain:
            target_domains = DOMAIN_MAP.get(domain, [domain])
            from django.db import connection

            domain_q = Q(category__in=target_domains)
            if connection.vendor == "postgresql":
                for sub in target_domains:
                    domain_q |= Q(domains__contains=[sub])
            qs = qs.filter(domain_q)

        category = request.query_params.get("category")
        if category:
            # Support comma-separated categories: ?category=fiscal,mercantil
            cats = [c.strip() for c in category.split(",") if c.strip()]
            if len(cats) > 1:
                qs = qs.filter(category__in=cats)
            else:
                qs = qs.filter(category__iexact=cats[0])

        law_status = request.query_params.get("status")
        if law_status:
            qs = qs.filter(status=law_status)

        law_type = request.query_params.get("law_type")
        if law_type and law_type != "all":
            qs = qs.filter(law_type=law_type)

        q = request.query_params.get("q") or request.query_params.get("search")
        if q:
            qs = qs.filter(name__icontains=q)

        paginator = self.pagination_class()
        page = paginator.paginate_queryset(qs, request)

        data = [
            {
                "id": law.official_id,
                "name": law.short_name or law.name,
                "tier": law.tier,
                "law_type": law.law_type,
                "category": law.category,
                "domains": law.domains or [],
                "status": law.status,
                "versions": law.version_count,
            }
            for law in page
        ]
        return paginator.get_paginated_response(data)


class RelatedLawsView(APIView):
    @extend_schema(
        tags=["Laws"],
        summary="Get related laws",
        description="Find thematically related laws using Elasticsearch more_like_this.",
        responses={200: dict, 404: ErrorSchema},
    )
    def get(self, request, law_id):
        law = get_object_or_404(Law, official_id=law_id)

        related = []
        try:
            es = es_client
            if es.ping():
                # Get first 3 article texts for similarity context
                articles_res = es.search(
                    index=INDEX_NAME,
                    query={"match_phrase": {"law_id": law.official_id}},
                    sort=[{"article": "asc"}],
                    source=["text"],
                    size=3,
                )
                article_texts = [
                    hit["_source"]["text"][:500]
                    for hit in articles_res["hits"]["hits"]
                    if hit["_source"].get("text")
                ]

                like_text = f"{law.name} {' '.join(article_texts)}"

                mlt_res = es.search(
                    index=INDEX_NAME,
                    query={
                        "bool": {
                            "must": [
                                {
                                    "more_like_this": {
                                        "fields": ["law_name", "text"],
                                        "like": like_text,
                                        "min_term_freq": 1,
                                        "min_doc_freq": 1,
                                        "max_query_terms": 25,
                                    }
                                }
                            ],
                            "must_not": [{"match_phrase": {"law_id": law.official_id}}],
                        }
                    },
                    aggs={
                        "by_law": {
                            "terms": {"field": "law_id", "size": 8},
                            "aggs": {
                                "top_hit": {
                                    "top_hits": {
                                        "_source": [
                                            "law_name",
                                            "tier",
                                            "category",
                                            "state",
                                        ],
                                        "size": 1,
                                    }
                                }
                            },
                        }
                    },
                    size=0,
                )
                buckets = (
                    mlt_res.get("aggregations", {}).get("by_law", {}).get("buckets", [])
                )

                for bucket in buckets:
                    top = bucket["top_hit"]["hits"]["hits"]
                    if not top:
                        continue
                    src = top[0]["_source"]
                    related.append(
                        {
                            "law_id": bucket["key"],
                            "name": src.get("law_name", bucket["key"]),
                            "tier": src.get("tier", ""),
                            "category": src.get("category", ""),
                            "state": src.get("state"),
                            "score": round(bucket["doc_count"], 1),
                        }
                    )
        except (ESConnectionError, ConnectionTimeout, NotFoundError):
            logger.warning("ES unavailable for related laws %s", law_id, exc_info=True)

        # Fallback: if ES returned nothing, use DB same-category same-tier laws
        if not related:
            fallback_qs = (
                Law.objects.filter(category=law.category, tier=law.tier)
                .exclude(official_id=law.official_id)
                .order_by("name")[:8]
            )
            related = [
                {
                    "law_id": r.official_id,
                    "name": r.short_name or r.name,
                    "tier": r.tier,
                    "category": r.category,
                    "state": None,
                    "score": 0,
                }
                for r in fallback_qs
            ]

        response = Response({"law_id": law_id, "related": related})
        response["Cache-Control"] = "public, max-age=3600"
        return response


@cache_page(3600)  # Cache 1 hour
@api_view(["GET"])
def categories_list(request):
    """Get all categories with law counts."""
    CATEGORY_LABELS = {
        "civil": "Derecho Civil",
        "penal": "Derecho Penal",
        "mercantil": "Derecho Mercantil",
        "fiscal": "Derecho Fiscal",
        "laboral": "Derecho Laboral",
        "administrativo": "Derecho Administrativo",
        "constitucional": "Derecho Constitucional",
    }

    rows = (
        Law.objects.exclude(category__isnull=True)
        .exclude(category="")
        .values("category")
        .annotate(count=Count("id"))
        .order_by("-count")
    )

    data = [
        {
            "category": row["category"],
            "count": row["count"],
            "label": CATEGORY_LABELS.get(row["category"], row["category"].title()),
        }
        for row in rows
    ]

    response = Response(data)
    response["Cache-Control"] = "public, max-age=3600"
    return response


@extend_schema(
    tags=["Laws"],
    summary="Search within a law",
    description="Full-text search within a specific law's articles, with highlighting.",
    responses={200: dict, 404: ErrorSchema, 500: ErrorSchema},
)
@api_view(["GET"])
def law_search(request, law_id):
    """Search within a specific law's articles."""
    q = request.query_params.get("q", "").strip()
    if not q:
        return Response(
            {"error": "Query parameter 'q' is required"},
            status=status.HTTP_400_BAD_REQUEST,
        )

    law = get_object_or_404(Law, official_id=law_id)

    try:
        es = es_client
        res = es.search(
            index=INDEX_NAME,
            query={
                "bool": {
                    "must": [
                        {"match_phrase": {"law_id": law.official_id}},
                        {"match": {"text": {"query": q, "fuzziness": "AUTO"}}},
                    ]
                }
            },
            highlight={"fields": {"text": {"fragment_size": 200}}},
            size=50,
        )

        results = []
        for hit in res["hits"]["hits"]:
            source = hit["_source"]
            highlights = hit.get("highlight", {}).get("text", [])
            results.append(
                {
                    "article_id": source.get("article"),
                    "kind": article_kind(source),
                    "snippet": (
                        highlights[0] if highlights else source.get("text", "")[:200]
                    ),
                    "score": hit["_score"],
                }
            )

        return Response(
            {
                "law_id": law_id,
                "query": q,
                "total": res["hits"]["total"]["value"],
                "results": results,
            }
        )
    except (ESConnectionError, ConnectionTimeout, NotFoundError):
        logger.exception("law_search failed for %s", law_id)
        return Response(
            {"error": "An internal error occurred while searching."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@extend_schema(
    tags=["Laws"],
    summary="Get law articles",
    description="Retrieve all articles for a law from the search index.",
    responses={200: LawArticlesSchema, 500: ErrorSchema},
)
@api_view(["GET"])
def law_articles(request, law_id):
    """Get all articles for a law from Elasticsearch."""
    # Verify law exists (raises 404 before ES is involved)
    law = get_object_or_404(Law, official_id=law_id)

    # Pagination params
    page = max(1, int(request.query_params.get("page", 1)))
    page_size = min(max(1, int(request.query_params.get("page_size", 500))), 1000)
    offset = (page - 1) * page_size

    try:
        # Query Elasticsearch
        es = es_client

        # Get accurate total via count query (unaffected by dedup)
        count_res = es.count(
            index=INDEX_NAME,
            query={
                "bool": {
                    "must": [{"match_phrase": {"law_id": law.official_id}}],
                    "must_not": [{"term": {"article": "full_text"}}],
                }
            },
        )
        total_count = count_res.get("count", 0)

        query = {"match_phrase": {"law_id": law.official_id}}
        if offset or total_count >= page_size:
            # The law does not fit in one page. The index sorts ids as text
            # (1, 10, 100, 11…), so a page cut there would hold the wrong
            # articles: put all the ids in order, then ask for this page's.
            ids_res = es.search(
                index=INDEX_NAME,
                query=query,
                source=["article"],
                size=MAX_ARTICLES_PER_LAW,
            )
            ids = {hit["_source"].get("article") for hit in ids_res["hits"]["hits"]}
            page_ids = sorted(ids, key=article_sort_key)[offset : offset + page_size]
            query = {
                "bool": {"must": [query], "filter": [{"terms": {"article": page_ids}}]}
            }

        res = es.search(index=INDEX_NAME, query=query, size=MAX_ARTICLES_PER_LAW)

        articles = []
        seen = set()
        for hit in res["hits"]["hits"]:
            source = hit["_source"]
            aid = source.get("article")
            if aid in seen:
                continue
            seen.add(aid)
            articles.append(
                {
                    "article_id": aid,
                    "kind": article_kind(source),
                    "text": source.get("text"),
                }
            )

        articles.sort(key=lambda a: article_sort_key(a["article_id"]))

        response = Response(
            {
                "law_id": law_id,
                "law_name": law.name,
                "total": total_count,
                "page": page,
                "page_size": page_size,
                "articles": articles,
            }
        )
        response["Cache-Control"] = "public, max-age=3600"
        return response

    except (ESConnectionError, ConnectionTimeout, NotFoundError):
        logger.warning("ES unavailable for law_articles %s", law_id)
        return Response(
            {
                "law_id": law_id,
                "law_name": law.name,
                "total": 0,
                "page": page,
                "page_size": page_size,
                "articles": [],
                "degraded": True,
            }
        )


@extend_schema(
    tags=["Laws"],
    summary="Get law structure",
    description="Get the hierarchical structure (Book > Title > Chapter) of a law as a tree.",
    responses={200: LawStructureSchema, 500: ErrorSchema},
)
@api_view(["GET"])
def law_structure(request, law_id):
    """
    Get the hierarchical structure (Book > Title > Chapter) of a law.
    Returns a tree: [{ "label": "Title I", "children": [...] }]
    """
    try:
        law = get_object_or_404(Law, official_id=law_id)
        es = es_client

        # Fetch all articles with hierarchy data
        # Sort by metadata order if available, otherwise we rely on ES default which is not reliable for order.
        # Ideally we re-index with an 'index_order' field.
        # For now, we fetch large size and trust the parser order if we could.
        # Actually, standard ES search might return random order if scoring is identical.
        # We will use 'article' sort as a fallback, but it is alphanumeric (1, 10, 2).
        # Fix: We will rely on simple aggregation? No, aggregation buckets keys are sorted alphanumeric.

        # Fetch all hierarchy data — only need hierarchy field, not full text
        res = es.search(
            index=INDEX_NAME,
            query={"match_phrase": {"law_id": law.official_id}},
            sort=[{"article": "asc"}],
            source=["hierarchy", "article"],
            size=5000,
        )

        # Build Tree
        root = []

        for hit in res["hits"]["hits"]:
            source = hit["_source"]
            breadcrumbs = source.get("hierarchy", [])

            # Navigate/Create tree nodes
            current_level = root
            for crumb in breadcrumbs:
                # Find existing node for this crumb
                found = next(
                    (node for node in current_level if node["label"] == crumb), None
                )
                if not found:
                    found = {"label": crumb, "children": []}
                    current_level.append(found)
                current_level = found["children"]

        def _sort_tree(nodes):
            nodes.sort(key=lambda n: natural_sort_key(n["label"]))
            for node in nodes:
                _sort_tree(node["children"])

        _sort_tree(root)

        response = Response({"law_id": law_id, "structure": root})
        response["Cache-Control"] = "public, max-age=3600"
        return response

    except (ESConnectionError, ConnectionTimeout, NotFoundError):
        logger.exception("law_structure failed for %s", law_id)
        return Response(
            {"error": "An internal error occurred while retrieving structure."},
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


@extend_schema(
    tags=["Laws"],
    summary="List states",
    description="Get sorted list of all Mexican states that have indexed laws.",
    responses={200: StatesListSchema},
)
@api_view(["GET"])
def states_list(request):
    """Get list of all states with law counts."""
    states = (
        Law.objects.filter(tier="state")
        .exclude(state__isnull=True)
        .exclude(state="")
        .values_list("state", flat=True)
        .distinct()
        .order_by("state")
    )

    return Response({"states": list(states)})


@api_view(["GET"])
def municipalities_list(request):
    """Distinct municipalities with law counts, optionally filtered by state."""
    state = request.query_params.get("state")
    qs = Law.objects.exclude(municipality__isnull=True).exclude(municipality="")
    if state:
        qs = qs.filter(state=state)
    municipalities = (
        qs.values("municipality", "state")
        .annotate(count=Count("id"))
        .order_by("state", "municipality")
    )
    return Response(list(municipalities))


@api_view(["GET"])
def laws_exist(request):
    """Return which of the given law IDs exist in the database."""
    raw = request.query_params.get("ids", "")
    ids = [i.strip() for i in raw.split(",") if i.strip()][:20]
    if not ids:
        return Response({"existing": []})
    existing = list(
        Law.objects.filter(official_id__in=ids).values_list("official_id", flat=True)
    )
    response = Response({"existing": existing})
    response["Cache-Control"] = "public, max-age=3600"
    return response


@api_view(["GET"])
def suggest(request):
    """Lightweight law-name autocomplete using ES completion suggester with DB fallback."""
    q = request.query_params.get("q", "").strip()
    if len(q) < 2:
        return Response({"suggestions": []})

    # Try ES completion suggester first
    try:
        es = es_client
        if es.ping():
            res = es.search(
                index="laws",
                suggest={
                    "law-suggest": {
                        "prefix": q,
                        "completion": {
                            "field": "suggest",
                            "size": 8,
                            "skip_duplicates": True,
                        },
                    }
                },
                size=0,
            )
            options = (
                res.get("suggest", {}).get("law-suggest", [{}])[0].get("options", [])
            )
            if options:
                suggestions = [
                    {
                        "id": opt["_source"]["id"],
                        "name": opt["_source"]["name"],
                        "tier": opt["_source"].get("tier", ""),
                    }
                    for opt in options
                ]
                response = Response({"suggestions": suggestions})
                response["Cache-Control"] = "public, max-age=300"
                return response
    except (ApiError, ESConnectionError, ConnectionTimeout, KeyError):
        # ApiError covers a 400 from an index without the completion field
        # ("no mapping found for field [suggest]") as well as a missing index;
        # KeyError covers a hit without the expected _source keys. In every
        # case the DB answers instead of a 500.
        logger.warning("ES suggest failed, falling back to DB", exc_info=True)

    # Fallback to DB
    laws = (
        Law.objects.filter(name__icontains=q)
        .values("official_id", "name", "tier")
        .order_by("name")[:8]
    )
    response = Response(
        {
            "suggestions": [
                {"id": law["official_id"], "name": law["name"], "tier": law["tier"]}
                for law in laws
            ]
        }
    )
    response["Cache-Control"] = "public, max-age=300"
    return response


def _safe_pct(count, universe):
    """Calculate coverage percentage, returning None if universe is None or 0."""
    if not universe:
        return None
    return round(min(count / universe * 100, 100), 1)


# Universe registry cache (file-mtime based)
_registry_cache = {"data": None, "mtime": 0}

REGISTRY_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
    "data",
    "universe_registry.json",
)


def _load_universe_registry():
    """Load universe_registry.json with TTL caching (local or R2)."""
    import time

    now = time.time()
    # Return cached data if still fresh (5 min TTL)
    if _registry_cache["data"] is not None and (now - _registry_cache["mtime"]) < 300:
        return _registry_cache["data"]

    # Try local filesystem first
    try:
        with open(REGISTRY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        _registry_cache["data"] = data
        _registry_cache["mtime"] = now
        return data
    except (OSError, json.JSONDecodeError):
        pass

    # Fall back to R2 storage
    try:
        from apps.api.utils.paths import read_data_content

        content = read_data_content("data/universe_registry.json")
        if content:
            data = json.loads(content)
            _registry_cache["data"] = data
            _registry_cache["mtime"] = now
            return data
    except (ImportError, json.JSONDecodeError, Exception):
        pass

    return None


@extend_schema(
    tags=["Laws"],
    summary="Dashboard statistics",
    description="Get global statistics for the homepage dashboard including recent laws.",
    responses={200: LawStatsSchema},
)
@cache_page(300)  # Cache 5 minutes
@api_view(["GET"])
def law_stats(request):
    """Get global statistics for the dashboard."""
    _counts = Law.objects.aggregate(
        total=Count("id"),
        federal=Count("id", filter=Q(tier="federal")),
        state=Count("id", filter=Q(tier="state")),
        municipal=Count("id", filter=Q(tier="municipal")),
        legislative=Count("id", filter=Q(law_type="legislative")),
        non_legislative=Count("id", filter=Q(law_type="non_legislative")),
    )
    total_laws = _counts["total"]
    federal_count = _counts["federal"]
    state_count = _counts["state"]
    municipal_count = _counts["municipal"]
    legislative_count = _counts["legislative"]
    non_legislative_count = _counts["non_legislative"]

    # Article count from Elasticsearch
    total_articles = 0
    es_degraded = False
    try:
        es = es_client
        if es.ping():
            count_res = es.count(index=INDEX_NAME)
            total_articles = count_res.get("count", 0)
        else:
            es_degraded = True
    except (ESConnectionError, ConnectionTimeout):
        logger.warning("ES unavailable for law_stats", exc_info=True)
        es_degraded = True

    # Load universe registry for honest coverage numbers
    registry = _load_universe_registry()

    if registry:
        src = registry.get("sources", {})
        fed_src = src.get("federal_leyes_vigentes", {})
        state_src = src.get("state_legislativo", {})
        state_all_src = src.get("state_non_legislativo", {})
        muni_src = src.get("municipal", {})

        fed_universe = fed_src.get("known_count")
        state_universe = state_src.get("known_count")
        state_all_universe = (state_universe or 0) + (
            state_all_src.get("known_count") or 0
        )

        leyes_vigentes_universe = (fed_universe or 0) + (state_universe or 0)
        leyes_vigentes_count = federal_count + state_count

        coverage = {
            "leyes_vigentes": {
                "label": "Leyes Legislativas Vigentes",
                "count": leyes_vigentes_count,
                "universe": leyes_vigentes_universe,
                "percentage": _safe_pct(leyes_vigentes_count, leyes_vigentes_universe),
                "description": "Leyes federales + estatales del Poder Legislativo",
            },
            "federal": {
                "count": federal_count,
                "universe": fed_universe,
                "percentage": _safe_pct(federal_count, fed_universe),
                "source": fed_src.get("source_name"),
                "last_verified": fed_src.get("last_verified"),
            },
            "state": {
                "count": state_count,
                "universe": state_universe,
                "percentage": _safe_pct(state_count, state_universe),
                "source": state_src.get("source_name"),
                "permanent_gaps": state_src.get("permanent_gaps"),
            },
            "state_all_powers": {
                "count": state_count + non_legislative_count,
                "universe": state_all_universe,
                "percentage": _safe_pct(
                    state_count + non_legislative_count, state_all_universe
                ),
                "non_legislative_count": non_legislative_count,
                "description": f"Incluye {non_legislative_count:,} leyes de otros poderes ya indexadas",
            },
            "municipal": {
                "count": municipal_count,
                "universe": muni_src.get("known_count"),
                "percentage": None,
                "cities_covered": muni_src.get("cities_covered"),
                "total_municipalities": muni_src.get("total_municipalities"),
                "description": f"{municipal_count} leyes de {muni_src.get('cities_covered', 0)} municipios",
            },
        }

        # Backward-compatible coverage fields
        federal_coverage = _safe_pct(federal_count, fed_universe) or 0
        state_coverage = _safe_pct(state_count, state_universe) or 0
        municipal_coverage = 0  # No known universe
        total_coverage = _safe_pct(leyes_vigentes_count, leyes_vigentes_universe) or 0
    else:
        # Fallback if registry is missing
        coverage = None
        federal_coverage = 0
        state_coverage = 0
        municipal_coverage = 0
        total_coverage = 0

    # Get recent laws (most recent version publication date)
    recent_versions = LawVersion.objects.select_related("law").order_by(
        "-publication_date"
    )[:5]
    recent_laws = []
    for v in recent_versions:
        recent_laws.append(
            {
                "id": v.law.official_id,
                "name": v.law.short_name or v.law.name,
                "date": v.publication_date,
                "tier": v.law.tier,
                "category": v.law.category,
            }
        )

    last_update = recent_versions[0].publication_date if recent_versions else None

    response_data = {
        "total_laws": total_laws,
        "federal_count": federal_count,
        "state_count": state_count,
        "municipal_count": municipal_count,
        "legislative_count": legislative_count,
        "non_legislative_count": non_legislative_count,
        "total_articles": total_articles,
        "federal_coverage": federal_coverage,
        "state_coverage": state_coverage,
        "municipal_coverage": municipal_coverage,
        "total_coverage": total_coverage,
        "last_update": last_update,
        "recent_laws": recent_laws,
    }

    response_data["coverage"] = coverage
    response_data["degraded"] = es_degraded

    return Response(response_data)
