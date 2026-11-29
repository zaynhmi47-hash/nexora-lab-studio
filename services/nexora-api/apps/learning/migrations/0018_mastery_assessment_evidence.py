import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("learning", "0017_link_development_task_evidence_to_portfolio"),
    ]

    operations = [
        migrations.AddField(
            model_name="learningmasteryassessmentevent",
            name="evidence",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="mastery_assessment_events",
                to="learning.learningevidence",
            ),
        ),
    ]
