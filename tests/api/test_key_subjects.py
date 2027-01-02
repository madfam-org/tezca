"""A key with subjects reads the laws of those subjects, on every route."""

from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.urls import URLPattern, reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.api.apikeys import generate_api_key
from apps.api.chat.retriever import retrieve
from apps.api.key_subjects import KeySubjects, key_may_read
from apps.api.models import APIKey, Law, LawVersion, WebhookSubscription
from apps.api.urls import urlpatterns
from apps.api.webhooks import dispatch_webhook_event, may_receive

LABOR_ONLY = {
    "bool": {
        "should": [
            {"terms": {"category": ["labor"]}},
            {"terms": {"domains": ["labor"]}},
        ],
        "minimum_should_match": 1,
    }
}


def _key(**fields):
    full, prefix, hashed = generate_api_key()
    defaults = {
        "name": "Example",
        "owner_email": "ops@example.com",
        "tier": "community",
        "scopes": ["read", "search", "bulk"],
    }
    key = APIKey.objects.create(
        prefix=prefix, hashed_key=hashed, **{**defaults, **fields}
    )
    return key, full


def _law(law_id, category, domains=None):
    law = Law.objects.create(
        official_id=law_id,
        name=law_id.upper(),
        tier="federal",
        category=category,
        domains=domains or [],
    )
    LawVersion.objects.create(law=law, publication_date="2026-01-02")
    return law


def _client(full_key):
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=full_key)
    return client


def _engine():
    engine = MagicMock()
    engine.ping.return_value = True
    engine.count.return_value = {"count": 1}
    engine.search.return_value = {
        "hits": {"total": {"value": 0}, "hits": []},
        "aggregations": {},
    }
    return engine


@pytest.fixture(autouse=True)
def _no_deliveries():
    with patch("apps.api.tasks.deliver_webhook.delay") as delay:
        yield delay


# ── One law ──────────────────────────────────────────────────────────


def _routes_of_a_law():
    return [
        pattern
        for pattern in urlpatterns
        if isinstance(pattern, URLPattern) and "law_id" in pattern.pattern.converters
    ]


@pytest.mark.parametrize("route", _routes_of_a_law(), ids=lambda route: route.name)
def test_every_route_of_a_law_checks_the_key(route):
    view = getattr(route.callback, "view_class", route.callback.cls)
    assert KeySubjects in view.permission_classes


@pytest.mark.django_db
def test_a_law_outside_the_subjects_is_refused():
    _law("lft", "labor")
    _law("cff", "fiscal")
    _, full = _key(allowed_domains=["labor"])
    client = _client(full)

    with patch("apps.api.law_views.es_client", _engine()):
        assert client.get(reverse("law-detail", args=["lft"])).status_code == 200
        refused = client.get(reverse("law-detail", args=["cff"]))
        unknown = client.get(reverse("law-detail", args=["nope"]))
    assert refused.status_code == 403
    assert "allowed domains" in refused.json()["detail"]
    assert unknown.status_code == 404


@pytest.mark.django_db
def test_downloads_follow_the_subjects():
    _law("cff", "fiscal")
    _, full = _key(allowed_domains=["labor"])
    response = _client(full).get(reverse("law-export-txt", args=["cff"]))
    assert response.status_code == 403


@pytest.mark.django_db
def test_a_key_without_subjects_reads_every_law():
    _law("cff", "fiscal")
    _, full = _key()
    with patch("apps.api.law_views.es_client", _engine()):
        response = _client(full).get(reverse("law-detail", args=["cff"]))
    assert response.status_code == 200


@pytest.mark.parametrize(
    "subjects, category, domains, expected",
    [
        ([], "fiscal", [], True),
        (["labor"], "labor", [], True),
        (["labor"], "ley", ["labor"], True),
        (["labor"], "ley", None, False),
        (["training"], "administrative", [], True),
        (["training"], "fiscal", ["commercial"], False),
    ],
)
def test_key_may_read(subjects, category, domains, expected):
    assert key_may_read(subjects, category, domains) is expected


# ── Many laws ────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_the_list_of_laws_follows_the_subjects():
    _law("lft", "labor")
    _law("cff", "fiscal")
    _, full = _key(allowed_domains=["labor"])
    listed = _client(full).get(reverse("law-list")).json()
    assert [law["id"] for law in listed["results"]] == ["lft"]


@pytest.mark.django_db
def test_the_list_of_changes_follows_the_subjects():
    _law("lft", "labor")
    _law("cff", "fiscal")
    _, full = _key(allowed_domains=["labor"])
    since = (timezone.now() - timedelta(days=2)).date().isoformat()
    body = _client(full).get(reverse("changelog"), {"since": since}).json()
    assert [change["law_id"] for change in body["changes"]] == ["lft"]


def _filters(query):
    """Every filter of a search, wherever the query keeps it."""
    if isinstance(query, dict):
        for name, value in query.items():
            if name == "filter":
                yield from value if isinstance(value, list) else [value]
            yield from _filters(value)
    elif isinstance(query, list):
        for value in query:
            yield from _filters(value)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "route, module",
    [
        ("search", "apps.api.search_views"),
        ("resolve", "apps.api.resolve_views"),
        ("bulk-articles", "apps.api.bulk_views"),
    ],
)
def test_searches_follow_the_subjects(route, module):
    engine = _engine()
    _, limited = _key(allowed_domains=["labor"])
    _, unlimited = _key()
    with patch(f"{module}.es_client", engine):
        _client(limited).get(reverse(route), {"q": "salario"})
        assert LABOR_ONLY in list(_filters(engine.search.call_args.kwargs["query"]))
        _client(unlimited).get(reverse(route), {"q": "salario"})
        assert not list(_filters(engine.search.call_args.kwargs["query"]))


def test_what_the_assistant_reads_follows_the_subjects():
    engine = _engine()
    with patch("apps.api.chat.retriever.es_client", engine):
        retrieve("salario", key_filter=LABOR_ONLY)
        assert LABOR_ONLY in list(_filters(engine.search.call_args.kwargs["body"]))


# ── Webhooks ─────────────────────────────────────────────────────────


def _subscribe(key, **fields):
    return WebhookSubscription.objects.create(
        api_key=key,
        url="https://example.com/hook",
        events=["law.updated"],
        secret="s" * 64,
        **fields,
    )


@pytest.mark.django_db
def test_messages_follow_the_subjects(_no_deliveries):
    key, _ = _key(tier="institutional", allowed_domains=["labor"])
    _subscribe(key)
    dispatch_webhook_event("law.updated", {"law_id": "cff", "category": "fiscal"})
    assert not _no_deliveries.called
    dispatch_webhook_event("law.updated", {"law_id": "lft", "category": "labor"})
    assert _no_deliveries.called


@pytest.mark.django_db
def test_a_subscription_lasts_as_long_as_its_key_and_plan():
    now = timezone.now()
    used = {"last_used_at": now}
    plan = {"tier": "institutional"}
    assert may_receive(_key(**plan, **used)[0])
    assert not may_receive(_key(**plan, **used, is_active=False)[0])
    assert not may_receive(
        _key(**plan, **used, expires_at=now - timedelta(minutes=1))[0]
    )
    assert may_receive(_key(**plan, **used, expires_at=now + timedelta(days=1))[0])
    assert not may_receive(_key(tier="essentials", **used)[0])
    assert may_receive(
        _key(
            tier="free_member",
            trial_tier="institutional",
            trial_ends_at=now + timedelta(days=1),
        )[0]
    )


@pytest.mark.django_db
def test_the_subscriptions_of_our_own_services_are_served():
    """`subscribe_webhook` hangs them from a key that nobody can use."""
    assert may_receive(_key(tier="free_member", scopes=[], is_active=False)[0])


@pytest.mark.django_db
def test_revoking_a_key_ends_its_messages(_no_deliveries):
    key, full = _key(tier="institutional", janua_user_id="person-1")
    _subscribe(key)
    client = _client(full)
    assert client.get(reverse("webhook-list")).status_code == 200  # It is used.

    key.refresh_from_db()
    key.is_active = False
    key.save(update_fields=["is_active"])
    dispatch_webhook_event("law.updated", {"law_id": "lft", "category": "labor"})
    assert not _no_deliveries.called

    from apps.api.tasks import deliver_webhook

    with patch("apps.api.tasks.post_public") as post:
        deliver_webhook(key.webhooks.get().pk, "law.updated", {"law_id": "lft"})
    assert not post.called
