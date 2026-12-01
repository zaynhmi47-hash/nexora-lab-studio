from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.finance.models import FinanceAccount
from apps.finance.services.exchange_rate_service import FinanceExchangeRateService
from apps.identity.models import NexoraUser


class FinanceExchangeRateServiceTests(TestCase):
    def setUp(self):
        self.user = NexoraUser.objects.create(email="fx-owner@example.test")
        self.account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="FX wallet",
            currency="USD",
        )
        self.other_account = FinanceAccount.objects.create(
            ownership_type=FinanceAccount.OwnershipType.PERSONAL,
            owner_user=self.user,
            name="Other FX wallet",
            currency="EUR",
        )
    def test_records_and_resolves_historical_pair_rate(self):
        observed_at = timezone.now() - timedelta(minutes=2)
        snapshot = FinanceExchangeRateService.record_rate(
            base_currency="USD",
            quote_currency="IDR",
            rate="15875.250000000000",
            observed_at=observed_at,
            source="manual treasury quote",
            reference="QUOTE-001",
        )

        result = FinanceExchangeRateService.get_rate(
            base_currency="USD",
            quote_currency="IDR",
            at=timezone.now(),
        )

        self.assertEqual(result["snapshot_id"], snapshot.pk)
        self.assertEqual(result["rate"], Decimal("15875.250000000000"))
        self.assertEqual(result["source"], "manual treasury quote")

    def test_does_not_invert_or_infer_missing_currency_pair(self):
        FinanceExchangeRateService.record_rate(
            base_currency="USD",
            quote_currency="IDR",
            rate="15800",
            observed_at=timezone.now(),
            source="manual",
        )
        with self.assertRaises(ValidationError):
            FinanceExchangeRateService.get_rate(
                base_currency="IDR",
                quote_currency="USD",
            )

    def test_rejects_stale_rate_when_max_age_is_requested(self):
        FinanceExchangeRateService.record_rate(
            base_currency="EUR",
            quote_currency="IDR",
            rate="17000",
            observed_at=timezone.now() - timedelta(days=2),
            source="manual",
        )
        with self.assertRaises(ValidationError):
            FinanceExchangeRateService.get_rate(
                base_currency="EUR",
                quote_currency="IDR",
                max_age=timedelta(hours=1),
            )

    def test_same_currency_uses_identity_rate_without_persisting_snapshot(self):
        result = FinanceExchangeRateService.get_rate(
            base_currency="JPY",
            quote_currency="JPY",
        )
        self.assertEqual(result["rate"], Decimal("1"))
        self.assertIsNone(result["snapshot_id"])

    def test_rejects_non_positive_or_same_currency_quotes(self):
        for base, quote, rate in (
            ("USD", "USD", "1"),
            ("USD", "IDR", "0"),
            ("USD", "IDR", "-1"),
            ("USD", "IDR", "NaN"),
        ):
            with self.subTest(base=base, quote=quote, rate=rate), self.assertRaises(ValidationError):
                FinanceExchangeRateService.record_rate(
                    base_currency=base,
                    quote_currency=quote,
                    rate=rate,
                    observed_at=timezone.now(),
                    source="manual",
                )

    def test_exchange_rate_snapshots_are_immutable(self):
        snapshot = FinanceExchangeRateService.record_rate(
            base_currency="GBP",
            quote_currency="IDR",
            rate="20000",
            observed_at=timezone.now(),
            source="manual",
        )
        snapshot.rate = Decimal("21000")
        with self.assertRaises(ValidationError):
            snapshot.save()
        with self.assertRaises(ValidationError):
            snapshot.delete()

    def test_rejects_timezone_naive_observation_time(self):
        with self.assertRaises(ValidationError):
            FinanceExchangeRateService.record_rate(
                base_currency="USD",
                quote_currency="IDR",
                rate="15000",
                observed_at=timezone.now().replace(tzinfo=None),
                source="manual",
            )

    def test_converts_minor_units_using_source_and_target_currency_exponents(self):
        FinanceExchangeRateService.record_rate(
            base_currency="USD",
            quote_currency="IDR",
            rate="15800",
            observed_at=timezone.now(),
            source="manual treasury quote",
        )
        result = FinanceExchangeRateService.convert_minor_amount(
            amount_minor=1250,
            base_currency="USD",
            quote_currency="IDR",
        )
        self.assertEqual(result["base_amount_minor"], 1250)
        self.assertEqual(result["quote_amount_minor"], 197500)
        self.assertEqual(result["rounding_difference_minor"], "0")

    def test_conversion_rounds_target_minor_units_half_up_and_reports_rounding(self):
        FinanceExchangeRateService.record_rate(
            base_currency="USD",
            quote_currency="JPY",
            rate="150.5",
            observed_at=timezone.now(),
            source="manual",
        )
        result = FinanceExchangeRateService.convert_minor_amount(
            amount_minor=1,
            base_currency="USD",
            quote_currency="JPY",
        )
        self.assertEqual(result["quote_amount_minor"], 2)
        self.assertEqual(result["rounding_difference_minor"], "0.495")

    def test_conversion_rejects_zero_or_non_integer_minor_units(self):
        for amount in (0, -1, 1.5, True):
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                FinanceExchangeRateService.convert_minor_amount(
                    amount_minor=amount,
                    base_currency="USD",
                    quote_currency="IDR",
                )


    def test_account_scoped_rate_is_not_visible_to_another_account(self):
        FinanceExchangeRateService.record_rate(
            base_currency="USD",
            quote_currency="IDR",
            rate="15800",
            observed_at=timezone.now(),
            source="account treasury quote",
            account=self.account,
        )
        result = FinanceExchangeRateService.get_rate(
            base_currency="USD",
            quote_currency="IDR",
            account=self.account,
        )
        self.assertEqual(result["rate"], Decimal("15800"))
        with self.assertRaises(ValidationError):
            FinanceExchangeRateService.get_rate(
                base_currency="USD",
                quote_currency="IDR",
                account=self.other_account,
            )

    def test_account_scoped_conversion_uses_only_that_accounts_quote(self):
        FinanceExchangeRateService.record_rate(
            base_currency="USD",
            quote_currency="IDR",
            rate="16000",
            observed_at=timezone.now(),
            source="account-specific quote",
            account=self.account,
        )
        result = FinanceExchangeRateService.convert_minor_amount(
            amount_minor=100,
            base_currency="USD",
            quote_currency="IDR",
            account=self.account,
        )
        self.assertEqual(result["quote_amount_minor"], 1600000)
        self.assertEqual(result["source"], "account-specific quote")
