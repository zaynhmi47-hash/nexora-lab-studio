import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("identity", "0001_initial"),
        ("organizations", "0002_add_membership_role"),
        ("learning", "0019_merge_quiz_soft_delete_and_assessment_evidence"),
    ]

    operations = [
        migrations.CreateModel(
            name="LearningEvidenceShareEvent",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("action", models.CharField(choices=[("shared", "Shared"), ("revoked", "Revoked")], max_length=12)),
                ("occurred_at", models.DateTimeField(auto_now_add=True)),
                ("actor", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="learning_evidence_share_events", to="identity.nexorauser")),
                ("evidence", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="share_events", to="learning.learningevidence")),
                ("organization", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="learning_evidence_share_events", to="organizations.organization")),
                ("share", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="events", to="learning.learningevidenceshare")),
            ],
            options={"db_table": "learning_evidence_share_events", "ordering": ("-occurred_at", "-id")},
        ),
        migrations.AddIndex(
            model_name="learningevidenceshareevent",
            index=models.Index(fields=["evidence", "-occurred_at"], name="learn_share_ev_time_idx"),
        ),
        migrations.AddIndex(
            model_name="learningevidenceshareevent",
            index=models.Index(fields=["organization", "-occurred_at"], name="learn_share_org_time_idx"),
        ),
    ]
