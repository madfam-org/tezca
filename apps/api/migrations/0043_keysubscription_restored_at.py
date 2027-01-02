from django.db import migrations, models


class Migration(migrations.Migration):
    """Additive and nullable: the previous build ignores the column."""

    dependencies = [
        ("api", "0042_apikey_own_tier"),
    ]

    operations = [
        migrations.AddField(
            model_name="keysubscription",
            name="restored_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
