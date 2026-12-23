"""Tests for the Dhanam billing webhook receiver."""

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from django.test import override_settings
from rest_framework.test import APIRequestFactory

from apps.api.billing_views import BODY_RETIRED, _verify_signature, billing_webhook

TEST_SECRET = "test-webhook-secret-for-tests"


def _sign(payload: bytes, secret: str = TEST_SECRET) -> str:
    """Generate HMAC-SHA256 signature for test payloads."""
    digest = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class TestVerifySignature:
    """Tests for HMAC signature verification."""

    def test_valid_signature(self):
        body = b'{"event":"test"}'
        sig = _sign(body)
        assert _verify_signature(body, sig, TEST_SECRET) is True

    def test_invalid_signature(self):
        body = b'{"event":"test"}'
        assert _verify_signature(body, "sha256=bad", TEST_SECRET) is False

    def test_missing_signature(self):
        assert _verify_signature(b"data", "", TEST_SECRET) is False

    def test_missing_secret(self):
        assert _verify_signature(b"data", "sha256=abc", "") is False

    def test_wrong_prefix(self):
        assert _verify_signature(b"data", "md5=abc", TEST_SECRET) is False


class TestBillingWebhook:
    """Integration tests for the billing_webhook view."""

    def setup_method(self):
        self.factory = APIRequestFactory()

    def _post(self, data: dict, secret: str = TEST_SECRET, sig: str | None = None):
        body = json.dumps(data).encode()
        if sig is None:
            sig = _sign(body, secret)
        request = self.factory.post(
            "/api/v1/billing/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_DHANAM_SIGNATURE=sig,
        )
        return request

    @override_settings(DHANAM_WEBHOOK_SECRET=TEST_SECRET)
    def test_invalid_signature_returns_403(self):
        data = {
            "event": "subscription.activated",
            "plan": "tezca_academic",
            "user_id": "x",
        }
        request = self._post(data, sig="sha256=invalid")
        response = billing_webhook(request)
        assert response.status_code == 403

    @override_settings(DHANAM_WEBHOOK_SECRET="")
    def test_missing_secret_rejects_all(self):
        data = {
            "event": "subscription.activated",
            "plan": "tezca_academic",
            "user_id": "x",
        }
        request = self._post(data, sig="sha256=anything")
        response = billing_webhook(request)
        assert response.status_code == 500
        assert "not configured" in response.data["error"]

    @override_settings(DHANAM_WEBHOOK_SECRET=TEST_SECRET)
    def test_missing_fields_returns_400(self):
        data = {"event": "subscription.activated"}  # no user_id
        request = self._post(data)
        response = billing_webhook(request)
        assert response.status_code == 400

    @override_settings(DHANAM_WEBHOOK_SECRET=TEST_SECRET)
    @pytest.mark.parametrize(
        "event", ["activated", "upgraded", "cancelled", "downgraded"]
    )
    def test_a_subscription_in_the_older_body_is_refused(self, event):
        data = {
            "event": f"subscription.{event}",
            "plan": "tezca_academic",
            "user_id": "usr_123",
        }
        response = billing_webhook(self._post(data))
        assert response.status_code == 422
        assert response.data["code"] == BODY_RETIRED

    @override_settings(DHANAM_WEBHOOK_SECRET=TEST_SECRET)
    @pytest.mark.parametrize("body", [[], "text", 7, None])
    def test_a_body_that_is_not_an_object_returns_400(self, body):
        assert billing_webhook(self._post(body)).status_code == 400

    @override_settings(DHANAM_WEBHOOK_SECRET=TEST_SECRET)
    def test_unknown_event_ignored(self):
        data = {
            "event": "invoice.paid",
            "plan": "tezca_academic",
            "user_id": "usr_123",
        }
        request = self._post(data)
        response = billing_webhook(request)
        assert response.status_code == 200
        assert response.data["status"] == "ignored"

    # ------------------------------------------------------------------
    # Promo plan mapping tests
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Trial CC extension tests
    # ------------------------------------------------------------------

    @override_settings(
        DHANAM_WEBHOOK_SECRET=TEST_SECRET, TRIAL_DURATION_WITH_CC_DAYS=21
    )
    @patch("apps.api.billing_views.APIKey.objects")
    def test_cc_provided_extends_trial(self, mock_qs):
        """trial.cc_provided event extends trial_ends_at to trial_started_at + 21 days."""
        trial_start = datetime(2026, 3, 10, 12, 0, 0, tzinfo=timezone.utc)
        mock_key = MagicMock()
        mock_key.trial_started_at = trial_start
        mock_key.trial_cc_provided = False
        mock_key.trial_ends_at = trial_start + timedelta(days=3)

        mock_qs.filter.return_value = [mock_key]

        data = {
            "event": "trial.cc_provided",
            "plan": "tezca_academic",
            "user_id": "usr_trial_cc",
        }
        request = self._post(data)
        response = billing_webhook(request)

        assert response.status_code == 200
        assert response.data["keys_updated"] == 1
        assert mock_key.trial_cc_provided is True
        assert mock_key.trial_ends_at == trial_start + timedelta(days=21)
        mock_key.save.assert_called_once_with(
            update_fields=["trial_cc_provided", "trial_ends_at"]
        )

    @override_settings(
        DHANAM_WEBHOOK_SECRET=TEST_SECRET, TRIAL_DURATION_WITH_CC_DAYS=21
    )
    @patch("apps.api.billing_views.APIKey.objects")
    def test_cc_provided_no_active_trial_ignored(self, mock_qs):
        """trial.cc_provided with no active trial keys returns ok with keys_updated=0."""
        mock_qs.filter.return_value = []

        data = {
            "event": "trial.cc_provided",
            "plan": "tezca_academic",
            "user_id": "usr_no_trial",
        }
        request = self._post(data)
        response = billing_webhook(request)

        assert response.status_code == 200
        assert response.data["keys_updated"] == 0

    @override_settings(
        DHANAM_WEBHOOK_SECRET=TEST_SECRET, TRIAL_DURATION_WITH_CC_DAYS=21
    )
    @patch("apps.api.billing_views.APIKey.objects")
    def test_cc_provided_without_trial_started_at_skipped(self, mock_qs):
        """Key with trial_tier but no trial_started_at is not extended."""
        mock_key = MagicMock()
        mock_key.trial_started_at = None
        mock_key.trial_tier = "academic"

        mock_qs.filter.return_value = [mock_key]

        data = {
            "event": "trial.cc_provided",
            "plan": "tezca_academic",
            "user_id": "usr_no_start",
        }
        request = self._post(data)
        response = billing_webhook(request)

        assert response.status_code == 200
        assert response.data["keys_updated"] == 0
        mock_key.save.assert_not_called()

    # ------------------------------------------------------------------
    # Edge case tests
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # PostHog tracking tests
    # ------------------------------------------------------------------

    @override_settings(
        DHANAM_WEBHOOK_SECRET=TEST_SECRET, TRIAL_DURATION_WITH_CC_DAYS=21
    )
    @patch("apps.api.billing_views.track")
    @patch("apps.api.billing_views.APIKey.objects")
    def test_cc_provided_tracks_posthog_event(self, mock_qs, mock_track):
        """trial.cc_provided fires trial.cc_provided PostHog event."""
        trial_start = datetime(2026, 3, 10, 12, 0, 0, tzinfo=timezone.utc)
        mock_key = MagicMock()
        mock_key.trial_started_at = trial_start
        mock_key.trial_cc_provided = False
        mock_key.trial_ends_at = trial_start + timedelta(days=3)
        mock_qs.filter.return_value = [mock_key]

        data = {
            "event": "trial.cc_provided",
            "plan": "tezca_academic",
            "user_id": "usr_ph_cc",
        }
        request = self._post(data)
        billing_webhook(request)
        mock_track.assert_called_once_with(
            "usr_ph_cc",
            "trial.cc_provided",
            {"keys_updated": 1},
        )
