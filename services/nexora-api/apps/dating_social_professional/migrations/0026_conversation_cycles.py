from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    # Keep this as a sibling of 0025_dating_message_idempotency. Both changes
    # are independent and intentionally branch from the shared 0024 state.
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
