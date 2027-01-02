"""
Subscribe a URL to Tezca's webhooks with a secret that nobody reads.

``POST /api/v1/webhooks/`` makes the signing secret and answers with it, so
somebody has to carry it to the receiver. Here the secret already exists where
both sides can read it, this command takes it from an environment variable, and
neither the command line nor the output ever holds it.

The subscription hangs from an API key made for it. That key is thrown away
unseen and is not active, so nothing can sign in with it: this command is the
way to change the subscription.

Dry run by default. Run it again with ``--apply`` to change the events or the
laws, to take a new secret, or to turn on again a subscription that ten failed
deliveries turned off: there is one for each URL.

Usage:
    python manage.py subscribe_webhook \
        --name "Example: law changes" \
        --email ops@example.com \
        --url https://api.example.com/webhooks/tezca \
        --events version.created \
        --laws lft,cff \
        --secret-env WEBHOOK_SECRET_EXAMPLE
    python manage.py subscribe_webhook … --apply

``resend_law_version`` then sends it a real message.
"""

import os

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.api.apikeys import generate_api_key
from apps.api.models import APIKey, Law, WebhookSubscription
from apps.api.utils.url_validation import UnsafeURLError, validate_webhook_url
from apps.api.webhook_views import VALID_EVENTS

MIN_SECRET = 32
MAX_SECRET = WebhookSubscription._meta.get_field("secret").max_length


def _listed(text):
    """``"a, b,a"`` → ``["a", "b"]``."""
    return list(dict.fromkeys(part.strip() for part in text.split(",") if part.strip()))


class Command(BaseCommand):
    help = "Subscribe a URL to webhooks, with a secret read from the environment"

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True, help="Who receives, and what for")
        parser.add_argument("--email", required=True, help="Who answers for it")
        parser.add_argument("--url", required=True)
        parser.add_argument(
            "--events",
            required=True,
            help=f"Comma-separated: {', '.join(VALID_EVENTS)}",
        )
        parser.add_argument(
            "--laws", default="", help="Comma-separated law ids (empty = every law)"
        )
        parser.add_argument(
            "--secret-env",
            required=True,
            help="NAME of the environment variable with the secret, never the secret",
        )
        parser.add_argument("--apply", action="store_true", help="Write (default: no)")

    def handle(self, **options):
        url = options["url"]
        try:
            validate_webhook_url(url)
        except UnsafeURLError as error:
            raise CommandError(str(error)) from error
        events = self._events(options["events"])
        laws = self._laws(options["laws"])
        secret = self._secret(options["secret_env"])
        found = self._existing(url)

        self.stdout.write(f"{options['name']} → {url}")
        self.stdout.write(f"  events: {', '.join(events)}")
        self.stdout.write(f"  laws:   {', '.join(laws) or 'every law'}")
        self.stdout.write(f"  secret: read from {options['secret_env']}")
        if found:
            state = "active" if found.is_active else "turned off"
            self.stdout.write(
                f"  subscription {found.pk} exists ({state}, "
                f"{found.failure_count} failures): it is updated"
            )
        else:
            self.stdout.write("  no subscription for this URL: one is created")

        if not options["apply"]:
            self.stdout.write("Dry run: nothing was written.")
            return

        with transaction.atomic():
            key = found.api_key if found else self._key()
            key.name = options["name"]
            key.owner_email = options["email"]
            key.save()
            subscription = found or WebhookSubscription(api_key=key, url=url)
            subscription.events = events
            subscription.law_id_filter = laws
            subscription.domain_filter = []
            subscription.secret = secret
            subscription.is_active = True
            subscription.failure_count = 0
            subscription.save()
        self.stdout.write(self.style.SUCCESS(f"Subscription {subscription.pk} is on."))

    def _events(self, text):
        events = _listed(text)
        unknown = [event for event in events if event not in VALID_EVENTS]
        if unknown or not events:
            raise CommandError(
                f"Unknown events: {', '.join(unknown) or 'none given'}. "
                f"Valid: {', '.join(VALID_EVENTS)}"
            )
        return events

    def _laws(self, text):
        laws = _listed(text)
        known = set(
            Law.objects.filter(official_id__in=laws).values_list(
                "official_id", flat=True
            )
        )
        unknown = [law for law in laws if law not in known]
        if unknown:
            raise CommandError(f"Unknown laws: {', '.join(unknown)}")
        return laws

    def _secret(self, variable):
        """The value is never part of a message, not even of an error."""
        secret = os.environ.get(variable, "")
        if not secret:
            raise CommandError(f"The environment variable {variable} is not set")
        if secret != secret.strip():
            raise CommandError(f"{variable} starts or ends with white space")
        if not MIN_SECRET <= len(secret) <= MAX_SECRET:
            raise CommandError(
                f"{variable} must have between {MIN_SECRET} and {MAX_SECRET} characters"
            )
        return secret

    def _existing(self, url):
        found = list(
            WebhookSubscription.objects.filter(url=url).select_related("api_key")[:2]
        )
        if len(found) > 1:
            raise CommandError("This URL has more than one subscription: remove one")
        if found and found[0].api_key.is_active:
            raise CommandError(
                f"Subscription {found[0].pk} belongs to an API key in use "
                f"({found[0].api_key.prefix}…): its owner changes it through the API"
            )
        return found[0] if found else None

    def _key(self):
        """A key for the subscription to hang from. Nobody sees it, or can use it."""
        _, prefix, hashed = generate_api_key()
        return APIKey(
            prefix=prefix,
            hashed_key=hashed,
            tier=APIKey.Tier.FREE_MEMBER,
            own_tier=APIKey.Tier.FREE_MEMBER,
            own_tier_by_operator=True,
            scopes=[],
            is_active=False,
        )
