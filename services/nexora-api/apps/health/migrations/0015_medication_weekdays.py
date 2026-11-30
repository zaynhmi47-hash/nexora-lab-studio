from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("health", "0014_access_grant_list_audit"),
    ]

    operations = [
        migrations.AddField(
            model_name="medication",
            name="days_of_week",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
