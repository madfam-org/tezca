"""Usage and search rows: what a new row holds, and how long rows are kept."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.conf import settings
from django.http import HttpResponse
from django.test import RequestFactory, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.api import tasks
from apps.api.chat.views import _record_usage, _used_today
from apps.api.middleware import usage_logger
from apps.api.models import APIUsageLog, SearchQuery

CALLER = {
    "REMOTE_ADDR": "198.51.100.7",
    "HTTP_X_FORWARDED_FOR": "203.0.113.9, 10.0.0.1",
}


def _all_values(model):
    return " ".join(str(row) for row in model.objects.values())


@pytest.mark.django_db
class TestRowsDoNotNameTheCaller:
    @pytest.fixture(autouse=True)
    def _empty_buffer(self):
        usage_logger._buffer.clear()
        yield
        usage_logger._buffer.clear()

    def test_usage_row_keeps_the_call_and_not_the_address(self):
        request = RequestFactory().get("/api/v1/laws/", **CALLER)
        usage_logger.UsageLoggingMiddleware(lambda r: HttpResponse(status=204))(request)
        usage_logger._flush_buffer()

        row = APIUsageLog.objects.get()
        assert (row.endpoint, row.method, row.status_code) == (
            "/api/v1/laws/",
            "GET",
            204,
        )
        assert row.ip_address == APIUsageLog.ADDRESS_NOT_STORED
        assert "203.0.113.9" not in _all_values(APIUsageLog)
        assert "198.51.100.7" not in _all_values(APIUsageLog)

    def test_usage_row_still_names_the_key(self):
        """The customer's export and the chat budget read rows by key prefix."""
        request = RequestFactory().get("/api/v1/laws/", **CALLER)
        request.user = type(
            "KeyUser", (), {"is_authenticated": True, "api_key_prefix": "abcd1234"}
        )()
        usage_logger.UsageLoggingMiddleware(lambda r: HttpResponse())(request)
        usage_logger._flush_buffer()

        assert APIUsageLog.objects.get().api_key_prefix == "abcd1234"

    def test_chat_row_counts_for_the_budget_without_an_address(self):
        _record_usage("abcd1234", 10, 20)

        assert _used_today("abcd1234") == 1
        assert APIUsageLog.objects.get().ip_address == APIUsageLog.ADDRESS_NOT_STORED

    @patch("apps.api.search_views.es_client")
    def test_search_row_keeps_the_words_and_no_code_of_the_caller(self, mock_es):
        mock_es.ping.return_value = True
        mock_es.search.return_value = {"hits": {"total": {"value": 0}, "hits": []}}

        response = APIClient().get("/api/v1/search/", {"q": "amparo"}, **CALLER)

        assert response.status_code == 200
        row = SearchQuery.objects.get()
        assert row.query == "amparo"
        assert row.session_id == ""


@pytest.mark.django_db
class TestPurgeRequestLogs:
    @pytest.fixture(autouse=True)
    def _rows(self):
        now = timezone.now()
        for days in (0, 89, 91, 400):
            usage = APIUsageLog.objects.create(
                ip_address=APIUsageLog.ADDRESS_NOT_STORED, endpoint=f"/{days}/"
            )
            search = SearchQuery.objects.create(query=f"q{days}")
            for row in (usage, search):
                type(row).objects.filter(pk=row.pk).update(
                    created_at=now - timedelta(days=days)
                )

    def _left(self):
        return (
            set(APIUsageLog.objects.values_list("endpoint", flat=True)),
            set(SearchQuery.objects.values_list("query", flat=True)),
        )

    def _assert_nothing_deleted(self):
        assert self._left() == (
            {"/0/", "/89/", "/91/", "/400/"},
            {"q0", "q89", "q91", "q400"},
        )

    def test_is_off_by_default_and_only_counts(self):
        assert settings.REQUEST_LOG_PURGE_ENABLED is False

        result = tasks.purge_request_logs()

        assert result["dry_run"] is True
        assert (result["APIUsageLog"], result["SearchQuery"]) == (2, 2)
        self._assert_nothing_deleted()

    @override_settings(REQUEST_LOG_PURGE_ENABLED=True)
    def test_dry_run_only_counts_when_switched_on(self):
        result = tasks.purge_request_logs(dry_run=True)

        assert result["dry_run"] is True
        assert (result["APIUsageLog"], result["SearchQuery"]) == (2, 2)
        self._assert_nothing_deleted()

    @override_settings(REQUEST_LOG_PURGE_ENABLED=True)
    def test_deletes_rows_past_ninety_days_when_switched_on(self):
        with patch.object(tasks, "PURGE_BATCH_SIZE", 1):
            result = tasks.purge_request_logs()

        assert result["dry_run"] is False
        assert (result["APIUsageLog"], result["SearchQuery"]) == (2, 2)
        assert self._left() == ({"/0/", "/89/"}, {"q0", "q89"})

    def test_is_not_scheduled(self):
        scheduled = {e["task"] for e in settings.CELERY_BEAT_SCHEDULE.values()}
        assert tasks.purge_request_logs.name not in scheduled
