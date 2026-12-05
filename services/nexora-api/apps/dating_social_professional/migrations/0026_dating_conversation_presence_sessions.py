import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("dating_social_professional", "0025_dating_message_idempotency"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DatingConversationPresenceSession",
            fields=[
                ("id", models.UUIDField(default=__import__("uuid").uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("session_id", models.UUIDField()),
                ("active", models.BooleanField(default=True)),
                ("last_seen_at", models.DateTimeField()),
                ("conversation", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="presence_sessions", to="dating_social_professional.datingconversation")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="dating_conversation_presence_sessions", to=settings.AUTH_USER_MODEL)),
            ],
            options={"db_table": "dating_conversation_presence_sessions"},
        ),
        migrations.AddConstraint(
            model_name="datingconversationpresencesession",
            constraint=models.UniqueConstraint(fields=("user", "session_id"), name="dating_presence_user_session_uniq"),
        ),
        migrations.AddIndex(
            model_name="datingconversationpresencesession",
            index=models.Index(fields=["conversation", "active", "last_seen_at"], name="dating_presence_sess_conv_idx"),
        ),
        migrations.AddIndex(
            model_name="datingconversationpresencesession",
            index=models.Index(fields=["user", "active", "last_seen_at"], name="dating_presence_sess_user_idx"),
        ),
    ]
