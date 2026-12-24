from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def keep_own_tiers(apps, schema_editor):
    """Refuse to drop what keys return to. An earlier build ignores the columns."""
    if apps.get_model("api", "APIKey").objects.exclude(own_tier="").exists():
        raise IrreversibleError(
            "API keys have an own tier. Leave the columns in place."
        )


class Migration(migrations.Migration):

    dependencies = [
        ("api", "0041_keysubscription_highest_tier"),
    ]

    operations = [
        migrations.AddField(
            model_name="apikey",
            name="own_tier",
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
        migrations.AddField(
            model_name="apikey",
            name="own_tier_by_operator",
            field=models.BooleanField(db_default=False, default=False),
        ),
        migrations.RunPython(migrations.RunPython.noop, keep_own_tiers),
    ]
