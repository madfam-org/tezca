"""
Write the messages that the daily task does not write by itself.

    # The text Tezca shows of these laws was corrected.
    python manage.py notify_followers --corrected lisr cpeum

    # The last day brought more laws than usual, and people should know.
    python manage.py notify_followers --even-if-many

While LAW_ALERTS_ENABLED is off it counts the messages and writes none.
"""

from django.core.management.base import BaseCommand

from apps.api.alerts import notify_changes, notify_corrections


class Command(BaseCommand):
    help = "Tell people about changes in the laws they follow"

    def add_arguments(self, parser):
        parser.add_argument("--corrected", nargs="+", metavar="LAW_ID")
        parser.add_argument("--even-if-many", action="store_true")

    def handle(self, *args, **options):
        many = options["even_if_many"]
        if options["corrected"]:
            result = notify_corrections(options["corrected"], even_if_many=many)
        else:
            result = notify_changes(even_if_many=many)
        self.stdout.write(str(result))
