from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.finance.models import FinanceAccount, FinanceExchangeRate
from apps.identity.models import NexoraUser


class FinanceExchangeRateAPITests(APITestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(
            email="fx-api-owner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="fx-api-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="FX USD account",
            currency="USD",
        )
        self.second_account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="FX EUR account",
            currency="EUR",
        )
        self.client.force_authenticate(user=self.user)
        self.url = f"/api/v1/finance/accounts/{self.account.pk}/exchange-rates/"
        self.second_url = f"/api/v1/finance/accounts/{self.second_account.pk}/exchange-rates/"

    def test_owner_can_record_and_list_account_exchange_rates(self):
        response = self.client.post(
            self.url,
            {
                "base_currency": "USD",
                "quote_currency": "IDR",
                "rate": "15875.250000000000",
                "observed_at": timezone.now().isoformat(),
                "source": "manual treasury quote",
                "reference": "FX-API-001",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["data"]["account_id"], str(self.account.pk))
        self.assertEqual(response.data["data"]["recorded_by_id"], str(self.user.pk))
        self.assertEqual(FinanceExchangeRate.objects.filter(account=self.account).count(), 1)

        listed = self.client.get(self.url)
        self.assertEqual(listed.status_code, 200, listed.data)
        self.assertEqual(len(listed.data["data"]), 1)

    def test_exchange_rate_list_is_isolated_between_accounts(self):
        FinanceExchangeRate.objects.create(
            account=self.account,
            base_currency="USD",
            quote_currency="IDR",
            rate="15800",
            observed_at=timezone.now(),
            source="manual",
            recorded_by=self.user,
        )

        response = self.client.get(self.second_url)

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["data"], [])

    def test_other_user_cannot_read_or_record_rates_for_personal_account(self):
        self.client.force_authenticate(user=self.other_user)

        listed = self.client.get(self.url)
        created = self.client.post(
            self.url,
            {
                "base_currency": "USD",
                "quote_currency": "IDR",
                "rate": "15800",
                "observed_at": timezone.now().isoformat(),
                "source": "unauthorized",
            },
            format="json",
        )

        self.assertEqual(listed.status_code, 403)
        self.assertEqual(created.status_code, 403)
        self.assertEqual(FinanceExchangeRate.objects.count(), 0)

    def test_rejects_same_currency_non_positive_rate_and_invalid_pair(self):
        for payload in (
            {
                "base_currency": "USD",
                "quote_currency": "USD",
                "rate": "1",
                "observed_at": timezone.now().isoformat(),
                "source": "manual",
            },
            {
                "base_currency": "USD",
                "quote_currency": "IDR",
                "rate": "0",
                "observed_at": timezone.now().isoformat(),
                "source": "manual",
            },
            {
                "base_currency": "XXX",
                "quote_currency": "IDR",
                "rate": "1",
                "observed_at": timezone.now().isoformat(),
                "source": "manual",
            },
        ):
            with self.subTest(payload=payload):
                response = self.client.post(self.url, payload, format="json")
                self.assertEqual(response.status_code, 400)
        self.assertEqual(FinanceExchangeRate.objects.count(), 0)
