import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("academic", "0017_yudisium_sessions_and_committee"),
    ]

    operations = [
        migrations.AddField(
            model_name="academicgraduationdecision",
            name="yudisium_session",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.PROTECT,
                related_name="graduation_decisions", to="academic.academicyudisiumsession",
            ),
        ),
    ]
