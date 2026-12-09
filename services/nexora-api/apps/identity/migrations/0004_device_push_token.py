from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("identity", "0003_login_verified_event")]

    operations = [
        migrations.AddField(
            model_name="identitydevice",
            name="push_token_ciphertext",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="identitydevice",
            name="push_token_hash",
            field=models.CharField(blank=True, default="", max_length=64),
        ),
        migrations.AddField(
            model_name="identitydevice",
            name="push_token_updated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="identitydevice",
            name="push_enabled",
            field=models.BooleanField(default=False),
        ),
        migrations.AddIndex(
            model_name="identitydevice",
            index=models.Index(fields=["push_enabled", "revoked_at"], name="identity_device_push_enabled_idx"),
        ),
    ]
