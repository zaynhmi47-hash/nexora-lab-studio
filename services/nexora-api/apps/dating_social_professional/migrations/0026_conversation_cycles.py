from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    # Conversation-cycle and message-idempotency changes are independent;
    # both migrations branch from the shared 0024 state.
    dependencies = [
        ("dating_social_professional", "0024_dating_moment_media_cleanup"),
    ]

    operations = [
        migrations.AlterField(
            model_name="datingconversation",
            name="match",
            field=models.ForeignKey(
                db_index=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="conversations",
                to="dating_social_professional.datingmatch",
            ),
        ),
        migrations.AddConstraint(
            model_name="datingconversation",
            constraint=models.UniqueConstraint(
                fields=("match",),
                condition=models.Q(active=True),
                name="dating_one_active_conversation_per_match",
            ),
        ),
    ]
