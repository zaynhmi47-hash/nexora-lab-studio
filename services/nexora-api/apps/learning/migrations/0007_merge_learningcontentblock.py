from django.db import migrations


class Migration(migrations.Migration):
    """Join the content-block branch with the seeded learning/index branch."""

    dependencies = [
        ("learning", "0002_learningcontentblock"),
        ("learning", "0006_merge_seed_and_index_hardening"),
    ]

    operations = []
