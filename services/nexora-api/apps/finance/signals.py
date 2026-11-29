from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.finance.models import FinanceTransaction
from apps.finance.services.ledger_service import FinanceLedgerService


@receiver(
    post_save,
    sender=FinanceTransaction,
    dispatch_uid="finance.post_account_transaction_to_ledger",
)
def post_account_transaction_to_ledger(sender, instance, created, **kwargs):
    if created and instance.status == FinanceTransaction.Status.POSTED and instance.account_id:
        FinanceLedgerService.post_transaction(transaction_record=instance)
