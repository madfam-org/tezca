import logging
import math
import time

from drf_spectacular.utils import extend_schema
from elasticsearch.exceptions import ConnectionError as ESConnectionError
from elasticsearch.exceptions import ConnectionTimeout
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import posthog_analytics
from .config import INDEX_NAME, es_client
from .constants import (
    DOMAIN_MAP,
    law_category_filter,
    law_state_filter,
    law_status_filter,
)
from .key_subjects import article_filter
from .law_dates import ONLY_DATED, known_publication_date, sort_by_publication_date
from .models import Law
from .schema import SEARCH_PARAMETERS, ErrorSchema, SearchResponseSchema

logger = logging.getLogger(__name__)

# Characters of a law served whole («full_text») that a search result carries.
SEARCH_WHOLE_TEXT_MAX = 50_000

# Elasticsearch does not read past this many results (`index.max_result_window`,
# at its default): it answers an error.
SEARCH_RESULT_WINDOW = 10_000

# What is left of the score of a law that is no longer in force. Measured in
# production on 2027-01-01 with 13 searches: at 0.3 the law that took its place
# comes first, and the repealed one still shows near the top when its own name is
# searched; at 0.5 it still fills the first page; at 0.1 it cannot be found.
REPEALED_SCORE_FACTOR = 0.3


def _lower_repealed(query):
    """The same query, with the laws no longer in force further down."""
    return {
        "boosting": {
            "positive": query,
            "negative": {
                "terms": {
                    "status": [Law.Status.ABROGADA.value, Law.Status.DEROGADA.value]
                }
            },
            "negative_boost": REPEALED_SCORE_FACTOR,
        }
    }


def _log_search_query(query, filters, result_count, response_time_ms):
    """Fire-and-forget search query logging. Records the search, not who made it."""
    try:
        from .models import SearchQuery

        SearchQuery.objects.create(
            query=query[:500],
            filters=filters,
            result_count=result_count,
            response_time_ms=response_time_ms,
        )
    except (
        Exception
    ):  # noqa: broad-except — fire-and-forget analytics logging must not break search
        logger.debug("Failed to log search query", exc_info=True)


class SearchView(APIView):

    @extend_schema(
        tags=["Search"],
        summary="Search articles",
        description="Full-text search across all indexed law articles with filtering and pagination.",
        parameters=SEARCH_PARAMETERS,
        responses={200: SearchResponseSchema, 400: ErrorSchema, 500: ErrorSchema},
    )
    def get(self, request):
        query = request.query_params.get("q", "") or request.query_params.get(
            "search", ""
        )
        if not query:
            return Response({"results": [], "total": 0})

        _t0 = time.monotonic()
        try:
            es = es_client
            if not es.ping():
                # Fallback for dev/demo if ES is down
                return Response(
                    {"results": [], "warning": "Search Engine offline"},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

            # Get filter parameters
            jurisdiction = request.query_params.get("jurisdiction", "all")
            category = request.query_params.get("category", None)
            search_status = request.query_params.get("status", "all")
            sort_by = request.query_params.get("sort", "relevance")
            from .tier_permissions import SEARCH_PAGE_SIZE_LIMITS

            tier = getattr(getattr(request, "user", None), "tier", "anon")
            max_page_size = SEARCH_PAGE_SIZE_LIMITS.get(tier, 25)
            page = max(1, int(request.query_params.get("page", 1)))
            page_size = min(
                max(1, int(request.query_params.get("page_size", 10))),
                max_page_size,
            )

            # Build Elasticsearch query
            must_clauses = [
                {
                    "multi_match": {
                        "query": query,
                        "fields": [
                            "law_name^3",
                            "law_name.keyword^5",
                            "text^1",
                            "tags^0.5",
                        ],
                        "fuzziness": "AUTO",
                    }
                }
            ]

            # Boost active (vigente) laws in relevance ranking
            should_clauses = [
                {"term": {"status": {"value": "vigente", "boost": 1.5}}},
                {"match_phrase": {"text": {"query": query, "boost": 3.0, "slop": 1}}},
                {
                    "match_phrase": {
                        "law_name": {"query": query, "boost": 5.0, "slop": 0}
                    }
                },
            ]

            # Add filter clauses
            key_filter = article_filter(request)
            filter_clauses = [key_filter] if key_filter else []

            # Domain filter (uses domains field in ES)
            domain = request.query_params.get("domain")
            if domain:
                if domain in DOMAIN_MAP:
                    filter_clauses.append({"terms": {"domains": DOMAIN_MAP[domain]}})
                else:
                    filter_clauses.append({"term": {"domains": domain}})

            # Category filter (supports comma-separated)
            if category and category != "all":
                cats = [
                    law_category_filter(c.strip())
                    for c in category.split(",")
                    if c.strip()
                ]
                if len(cats) > 1:
                    filter_clauses.append({"terms": {"category": cats}})
                else:
                    filter_clauses.append({"term": {"category": cats[0]}})

            # Municipality filter
            municipality = request.query_params.get("municipality", None)
            if municipality and municipality != "all":
                filter_clauses.append({"term": {"municipality": municipality}})

            # Jurisdiction filter (Enhanced for municipal)
            if jurisdiction and jurisdiction != "all":
                jurisdictions = jurisdiction.split(",")

                # Build should clauses for selected jurisdictions
                tier_should = []
                if "federal" in jurisdictions:
                    tier_should.append({"term": {"tier": "federal"}})
                if "state" in jurisdictions:
                    tier_should.append({"term": {"tier": "state"}})
                if "municipal" in jurisdictions:
                    tier_should.append({"term": {"tier": "municipal"}})

                # If we have specific tiers selected, enforce at least one matches
                if tier_should:
                    filter_clauses.append(
                        {"bool": {"should": tier_should, "minimum_should_match": 1}}
                    )

            # Structural/Hierarchy Filters (New in V2)
            # Example: ?title=Titulo Primero&chapter=Capitulo I
            structural_title = request.query_params.get("title", None)
            structural_chapter = request.query_params.get("chapter", None)

            if structural_title:
                filter_clauses.append({"match": {"title": structural_title}})
            if structural_chapter:
                filter_clauses.append({"match": {"chapter": structural_chapter}})

            # State filter. Municipal laws are stored without their state.
            state_filter = request.query_params.get("state", None)
            if state_filter and state_filter != "all":
                filter_clauses.append(
                    {"term": {"state": law_state_filter(state_filter)}}
                )

            # Date Range Filter
            date_range = request.query_params.get("date_range", None)
            if date_range and date_range != "all":
                from datetime import timedelta

                from django.utils import timezone

                now = timezone.now()
                filter_clauses.append(ONLY_DATED)

                if date_range == "this_year":
                    current_year = now.year
                    start_date = f"{current_year}-01-01"
                    end_date = f"{current_year}-12-31"
                    filter_clauses.append(
                        {
                            "range": {
                                "publication_date": {"gte": start_date, "lte": end_date}
                            }
                        }
                    )

                elif date_range == "last_year":
                    last_year = now.year - 1
                    start_date = f"{last_year}-01-01"
                    end_date = f"{last_year}-12-31"
                    filter_clauses.append(
                        {
                            "range": {
                                "publication_date": {"gte": start_date, "lte": end_date}
                            }
                        }
                    )

                elif date_range == "last_5_years":
                    start_year = now.year - 5
                    start_date = f"{start_year}-01-01"
                    filter_clauses.append(
                        {"range": {"publication_date": {"gte": start_date}}}
                    )

                elif date_range == "older":
                    # Older than 5 years
                    end_year = now.year - 5
                    end_date = f"{end_year}-01-01"
                    filter_clauses.append(
                        {"range": {"publication_date": {"lt": end_date}}}
                    )

            # Law status (vigente/abrogada)
            if search_status and search_status != "all":
                filter_clauses.append(
                    {"term": {"status": law_status_filter(search_status)}}
                )

            # Law type filter (legislative / non_legislative)
            law_type = request.query_params.get("law_type", "all")
            if law_type and law_type != "all":
                filter_clauses.append({"term": {"law_type": law_type}})

            # Build the full query
            es_query = {"bool": {"must": must_clauses, "should": should_clauses}}

            if filter_clauses:
                es_query["bool"]["filter"] = filter_clauses

            # Determine sort order
            sort_option = []
            if sort_by == "date_desc":
                sort_option = sort_by_publication_date("desc")
            elif sort_by == "date_asc":
                sort_option = sort_by_publication_date("asc")
            elif sort_by == "name":
                sort_option = [{"law_id": {"order": "asc"}}]
            # Default to relevance (no explicit sort, uses _score)

            # Calculate pagination
            offset = (page - 1) * page_size
            if offset >= SEARCH_RESULT_WINDOW:
                return Response(
                    {
                        "error": (
                            f"Only the first {SEARCH_RESULT_WINDOW:,} results of a "
                            "search can be read. Use filters to narrow it."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            # Laws no longer in force go lower, and recent ones higher
            # (relevance sort only)
            if sort_by == "relevance":
                es_query = {
                    "function_score": {
                        "query": _lower_repealed(es_query),
                        "functions": [
                            {
                                "gauss": {
                                    "publication_date": {
                                        "origin": "now",
                                        "scale": "1825d",
                                        "offset": "365d",
                                        "decay": 0.5,
                                    }
                                },
                                "weight": 1.5,
                            }
                        ],
                        "score_mode": "sum",
                        "boost_mode": "multiply",
                    }
                }

            # Build search kwargs (ES 8 keyword args)
            search_kwargs = {
                "index": INDEX_NAME,
                "query": es_query,
                "highlight": {
                    "fields": {
                        "text": {"number_of_fragments": 2, "fragment_size": 200},
                        "law_name": {"number_of_fragments": 1},
                    }
                },
                "from_": offset,
                "size": min(page_size, SEARCH_RESULT_WINDOW - offset),
                "aggs": {
                    "by_tier": {"terms": {"field": "tier"}},
                    # More than there are: a category left out would read as «0».
                    "by_category": {"terms": {"field": "category", "size": 100}},
                    "by_status": {"terms": {"field": "status"}},
                    "by_law_type": {"terms": {"field": "law_type"}},
                    "by_state": {"terms": {"field": "state", "size": 35}},
                },
            }

            if sort_option:
                search_kwargs["sort"] = sort_option

            # Execute search
            res = es.search(**search_kwargs)
            hits = res["hits"]["hits"]
            total = res["hits"]["total"]["value"]

            # Zero-result rescue: retry with relaxed query on relevance sort
            rescued = False
            if total == 0 and sort_by == "relevance":
                rescue_must = [
                    {
                        "multi_match": {
                            "query": query,
                            "fields": [
                                "law_name^3",
                                "law_name.keyword^5",
                                "text^1",
                                "tags^0.5",
                            ],
                            "fuzziness": "2",
                            "prefix_length": 2,
                            "operator": "or",
                            "minimum_should_match": "50%",
                        }
                    }
                ]
                rescue_query = {
                    "bool": {
                        "must": rescue_must,
                        "should": should_clauses,
                    }
                }
                if filter_clauses:
                    rescue_query["bool"]["filter"] = filter_clauses
                search_kwargs["query"] = _lower_repealed(rescue_query)
                res = es.search(**search_kwargs)
                hits = res["hits"]["hits"]
                total = res["hits"]["total"]["value"]
                rescued = True

            # Parse aggregation facets
            facets = {
                key: [
                    {"key": b["key"], "count": b["doc_count"]} for b in agg["buckets"]
                ]
                for key, agg in res.get("aggregations", {}).items()
            }

            # Format results
            results = []
            for hit in hits:
                source = hit["_source"]
                hit_highlight = hit.get("highlight", {})
                highlight = hit_highlight.get("text", [source["text"][:200]])[0]
                # Cap article text for internal tier to prevent LLM context blowout
                raw_text = source.get("text", "")
                if tier == "internal":
                    raw_text = raw_text[:500]
                elif source.get("article") == "full_text":
                    # A law served whole can hold 990,000 characters. Its own
                    # page has them all; a page of results must not.
                    raw_text = raw_text[:SEARCH_WHOLE_TEXT_MAX]
                results.append(
                    {
                        "id": hit["_id"],
                        "law_id": source.get("law_id"),
                        "law_name": source.get("law_name", source.get("law_id")),
                        "article": f"Art. {source.get('article', source.get('article_id'))}",
                        "snippet": highlight,
                        "text": raw_text,
                        "date": known_publication_date(source.get("publication_date")),
                        "score": hit["_score"],
                        "tier": source.get("tier"),
                        "law_type": source.get("law_type"),
                        "status": source.get("status"),
                        "state": source.get("state"),
                        "municipality": source.get("municipality"),
                        # V2 Hierarchy fields
                        "hierarchy": source.get("hierarchy", []),
                        "book": source.get("book"),
                        "title": source.get("title"),
                        "chapter": source.get("chapter"),
                    }
                )

            # Calculate pagination metadata
            total_pages = math.ceil(total / page_size) if total > 0 else 0

            response_data = {
                "results": results,
                "total": total,
                "page": page,
                "page_size": page_size,
                "max_page_size": max_page_size,
                "total_pages": total_pages,
                "facets": facets,
            }
            if rescued:
                response_data["rescued"] = True
            response = Response(response_data)
            response["Cache-Control"] = "public, max-age=300"

            # Log search query for analytics (fire-and-forget)
            _elapsed_ms = int((time.monotonic() - _t0) * 1000)
            _filters = {}
            if jurisdiction and jurisdiction != "all":
                _filters["jurisdiction"] = jurisdiction
            if category:
                _filters["category"] = category
            if state_filter:
                _filters["state"] = state_filter
            if law_type and law_type != "all":
                _filters["law_type"] = law_type
            _log_search_query(query, _filters, total, _elapsed_ms)
            posthog_analytics.track(
                posthog_analytics.get_distinct_id(request),
                "search.query",
                {
                    "query": query[:200],
                    "result_count": total,
                    "response_time_ms": _elapsed_ms,
                    "tier": tier,
                },
            )

            return response

        except ValueError:
            return Response(
                {
                    "error": "Invalid parameter value. Check page and page_size are valid numbers."
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        except (ESConnectionError, ConnectionTimeout):
            logger.exception("SearchView failed")
            return Response(
                {"error": "An internal error occurred while searching."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
