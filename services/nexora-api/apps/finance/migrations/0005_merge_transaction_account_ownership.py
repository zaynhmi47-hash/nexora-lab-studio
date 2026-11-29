from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("finance", "0003_transaction_account_ownership"),
        ("finance", "0004_index_name_hardening"),
    ]

    operations = []
