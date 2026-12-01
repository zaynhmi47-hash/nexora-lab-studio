from django.core.exceptions import ValidationError
from django.test import TestCase
from apps.finance.models import FinanceAccount
from apps.identity.models import NexoraUser
from apps.organizations.models import Organization

class FinanceAccountOwnershipTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(email="personal@example.test", status=NexoraUser.Status.ACTIVE)
        self.organization = Organization.objects.create(name="Business Co", slug="business-co")
    def test_personal_account_belongs_only_to_user(self):
        account = FinanceAccount.objects.create(ownership_type="personal", owner_user=self.user, name="Cash")
        self.assertEqual(account.owner_user_id, self.user.id)
        self.assertIsNone(account.organization_id)
    def test_business_account_belongs_only_to_organization(self):
        account = FinanceAccount.objects.create(ownership_type="business", organization=self.organization, name="Operating Bank")
        self.assertEqual(account.organization_id, self.organization.id)
        self.assertIsNone(account.owner_user_id)
    def test_personal_account_requires_owner(self):
        with self.assertRaises(ValidationError):
            FinanceAccount.objects.create(ownership_type="personal", name="Unowned")
    def test_business_account_requires_organization(self):
        with self.assertRaises(ValidationError):
            FinanceAccount.objects.create(ownership_type="business", name="Unowned Business")
