from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("dating_social_professional", "0024_dating_moment_media_cleanup"),
    ]

    operations = [
        migrations.AddField(
            model_name="datingmessage",
            name="client_message_id",
            field=models.UUIDField(null=True, blank=True, editable=False),
        ),
        migrations.AddConstraint(
            model_name="datingmessage",
            constraint=models.UniqueConstraint(
                fields=("conversation", "sender", "client_message_id"),
                condition=Q(client_message_id__isnull=False),
                name="dating_msg_client_key_uniq",
            ),
        ),
    ]
