import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("identity", "0003_login_verified_event")]

    operations = [
        migrations.CreateModel(
            name="IdentitySession",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("deleted_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("provider", models.CharField(max_length=64)),
                ("provider_subject", models.CharField(max_length=255)),
                ("auth_time", models.PositiveBigIntegerField()),
                ("last_seen_at", models.DateTimeField()),
                ("expires_at", models.DateTimeField()),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("device", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="sessions", to="identity.identitydevice")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="sessions", to="identity.nexorauser")),
            ],
            options={"db_table": "identity_sessions"},
        ),
        migrations.AddConstraint(
            model_name="identitysession",
            constraint=models.UniqueConstraint(fields=("user", "provider", "auth_time", "device"), name="identity_session_auth_device_unique"),
        ),
        migrations.AddIndex(
            model_name="identitysession",
            index=models.Index(fields=["user", "last_seen_at"], name="identity_session_user_seen_idx"),
        ),
        migrations.AddIndex(
            model_name="identitysession",
            index=models.Index(fields=["expires_at", "revoked_at"], name="identity_session_expiry_idx"),
        ),
    ]
