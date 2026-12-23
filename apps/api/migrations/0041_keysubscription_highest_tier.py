from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError
from django.db.models import F


def start_from_the_recorded_tier(apps, schema_editor):
    """Rows written before this column: the recorded tier is the one known."""
    rows = apps.get_model("api", "KeySubscription").objects.filter(highest_tier="")
    rows.update(highest_tier=F("tier"))


def keep_recorded_tiers(apps, schema_editor):
    """Refuse to drop what the plans gave. An earlier build ignores the column."""
    if apps.get_model("api", "KeySubscription").objects.exists():
        raise IrreversibleError("KeySubscription has rows. Leave the column in place.")


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0040_key_subscriptions"),
    ]

    operations = [
        migrations.AddField(
            model_name="keysubscription",
            name="highest_tier",
            field=models.CharField(
                blank=True,
                choices=[
                    ("free_member", "Free Member"),
                    ("community", "Community"),
                    ("essentials", "Essentials"),
                    ("academic", "Academic"),
                    ("institutional", "Institutional"),
                    ("madfam", "MADFAM (Internal)"),
                ],
                db_default="",
                default="",
                max_length=20,
            ),
        ),
        migrations.RunPython(start_from_the_recorded_tier, keep_recorded_tiers),
    ]
