"""
Send one subscriber the ``version.created`` of a law's latest stored version again.

It is the message the subscriber got, or would have got, when that version was
loaded: same event, same fields, signed with the subscription's secret. It
proves a new subscription end to end, where ``test.ping`` proves only that the
URL answers. Only this subscriber receives it, and nothing is tried again.

Dry run by default: it prints the message and sends nothing.

Usage:
    python manage.py resend_law_version --url https://api.example.com/webhooks/tezca --law-id lft
    python manage.py resend_law_version --url … --law-id lft --send
"""

import json

from django.core.management.base import BaseCommand, CommandError

from apps.api.models import LawVersion, WebhookSubscription
from apps.api.signals import version_payload
from apps.api.tasks import deliver_webhook

EVENT = "version.created"


class Command(BaseCommand):
    help = "Send one webhook subscriber a law's latest version.created again"

    def add_arguments(self, parser):
        parser.add_argument("--url", required=True, help="URL of the subscription")
        parser.add_argument("--law-id", required=True)
        parser.add_argument("--send", action="store_true", help="Send (default: no)")

    def handle(self, **options):
        law_id = options["law_id"]
        try:
            subscription = WebhookSubscription.objects.get(
                url=options["url"], is_active=True
            )
        except WebhookSubscription.DoesNotExist as error:
            raise CommandError("No active subscription has this URL") from error
        except WebhookSubscription.MultipleObjectsReturned as error:
            raise CommandError("This URL has more than one subscription") from error
        if EVENT not in subscription.events:
            raise CommandError(f"The subscription is not for {EVENT}")
        if subscription.law_id_filter and law_id not in subscription.law_id_filter:
            raise CommandError(f"The subscription does not ask for {law_id}")
        version = (
            LawVersion.objects.filter(law__official_id=law_id)
            .select_related("law")
            .order_by("-publication_date", "-pk")
            .first()
        )
        if version is None:
            raise CommandError(f"{law_id} has no stored version")

        payload = version_payload(version)
        self.stdout.write(f"{EVENT} → {subscription.url}")
        self.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2))
        if not options["send"]:
            self.stdout.write("Dry run: nothing was sent.")
            return

        before = subscription.last_triggered_at
        try:
            # Called here and not queued, so that the answer is known now.
            deliver_webhook(subscription.pk, EVENT, payload)
        except Exception as error:
            raise CommandError(f"Not delivered: {error}") from error
        subscription.refresh_from_db()
        if subscription.last_triggered_at == before:
            raise CommandError("Not delivered: the worker refused the URL")
        self.stdout.write(self.style.SUCCESS("Delivered."))
