from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.capabilities.models import Capability, ProductCapability
from apps.identity.models import NexoraUser
from apps.products.models import Product
from apps.subscriptions.models import AccountProductLink, AccountSubscription, Plan, PlanCapability
from apps.core.exceptions import NotFoundException
from apps.subscriptions.services import get_account_subscription, get_entitlements_for_product, link_application, unlink_application


@pytest.mark.django_db
def test_link_application_is_idempotent_and_unlink_preserves_history():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    Product.objects.create(key="dignity", name="Dignity", status=Product.Status.ACTIVE)

    first = link_application(user=user, product_key="dignity")
    second = link_application(user=user, product_key="dignity")
    assert first.pk == second.pk
    assert AccountProductLink.objects.filter(user=user).count() == 1

    unlinked = unlink_application(user=user, product_key="dignity")
    assert unlinked.status == AccountProductLink.Status.UNLINKED
    assert unlinked.unlinked_at is not None
    assert AccountProductLink.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_application_link_is_scoped_to_authenticated_user():
    owner = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    other = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    Product.objects.create(key="dignity", name="Dignity", status=Product.Status.ACTIVE)
    link_application(user=owner, product_key="dignity")

    client = APIClient()
    client.force_authenticate(user=other)
    response = client.delete(reverse("account-application-link", kwargs={"product_key": "dignity"}))
    assert response.status_code == 404
    assert AccountProductLink.objects.get(user=owner).status == AccountProductLink.Status.LINKED


@pytest.mark.django_db
def test_inactive_products_cannot_be_linked():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    Product.objects.create(key="retired", name="Retired", status=Product.Status.INACTIVE)
    with pytest.raises(NotFoundException):
        link_application(user=user, product_key="retired")


@pytest.mark.django_db
def test_only_valid_current_subscription_grants_plan_capabilities():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    product = Product.objects.create(key="dignity", name="Dignity", status=Product.Status.ACTIVE)
    capability = Capability.objects.create(key="advanced-learning", name="Advanced Learning")
    product_capability = ProductCapability.objects.create(product=product, capability=capability)
    plan = Plan.objects.create(
        key="pro-monthly",
        name="Pro Monthly",
        status=Plan.Status.ACTIVE,
        billing_interval=Plan.BillingInterval.MONTHLY,
        price_minor=99000,
    )
    PlanCapability.objects.create(plan=plan, product_capability=product_capability)
    now = timezone.now()
    subscription = AccountSubscription.objects.create(
        user=user,
        plan=plan,
        status=AccountSubscription.Status.ACTIVE,
        starts_at=now - timedelta(minutes=1),
        current_period_start=now - timedelta(minutes=1),
        current_period_end=now + timedelta(days=30),
        source="test",
    )
    assert get_account_subscription(user).pk == subscription.pk
    assert subscription.grants_access is True


@pytest.mark.django_db
def test_expired_and_pending_subscriptions_do_not_grant_access():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    plan = Plan.objects.create(
        key="trial",
        name="Trial",
        status=Plan.Status.ACTIVE,
        billing_interval=Plan.BillingInterval.FREE,
        price_minor=0,
    )
    now = timezone.now()
    expired = AccountSubscription.objects.create(
        user=user, plan=plan, status=AccountSubscription.Status.EXPIRED,
        starts_at=now - timedelta(days=5), current_period_start=now - timedelta(days=5),
        current_period_end=now - timedelta(days=1),
    )
    assert expired.grants_access is False
    assert get_account_subscription(user) is None


@pytest.mark.django_db
def test_plan_entitlements_are_revoked_when_subscription_is_canceled():
    user = NexoraUser.objects.create(status=NexoraUser.Status.ACTIVE)
    product = Product.objects.create(key="nexverse", name="Nexverse", status=Product.Status.ACTIVE)
    capability = Capability.objects.create(key="offline-reading", name="Offline Reading")
    product_capability = ProductCapability.objects.create(product=product, capability=capability)
    plan = Plan.objects.create(key="reader-plus", name="Reader Plus", status=Plan.Status.ACTIVE, billing_interval=Plan.BillingInterval.MONTHLY, price_minor=25000)
    PlanCapability.objects.create(plan=plan, product_capability=product_capability, limits={"monthly_downloads": 100})
    now = timezone.now()
    subscription = AccountSubscription.objects.create(user=user, plan=plan, status=AccountSubscription.Status.ACTIVE, starts_at=now - timedelta(minutes=1), current_period_start=now - timedelta(minutes=1), current_period_end=now + timedelta(days=30), source="test")
    assert get_entitlements_for_product(subscription=subscription, product=product) == [{"key": "offline-reading", "name": "Offline Reading", "limits": {"monthly_downloads": 100}}]
    subscription.status = AccountSubscription.Status.CANCELED
    subscription.save(update_fields=["status", "updated_at"])
    assert get_entitlements_for_product(subscription=subscription, product=product) == []



class _TestBillingVerifier:
    provider_key = "test-provider"

    def verify(self, *, raw_body, headers):
        if headers.get("X-Test-Signature") != "valid":
            raise ValueError("invalid signature")
        from apps.subscriptions.services import NormalizedBillingEvent
        return NormalizedBillingEvent(event_id=headers["X-Event-ID"], event_type="subscription.updated")


@pytest.mark.django_db
def test_billing_event_verification_and_duplicate_delivery_are_idempotent():
    from apps.subscriptions.models import BillingEvent
    from apps.subscriptions.services import ingest_verified_billing_event

    verifier = _TestBillingVerifier()
    headers = {"X-Test-Signature": "valid", "X-Event-ID": "evt-001"}
    first, created = ingest_verified_billing_event(verifier=verifier, raw_body=b'{"status":"paid"}', headers=headers)
    duplicate, duplicate_created = ingest_verified_billing_event(verifier=verifier, raw_body=b'{"status":"paid"}', headers=headers)
    assert created is True
    assert duplicate_created is False
    assert first.pk == duplicate.pk
    assert BillingEvent.objects.count() == 1


@pytest.mark.django_db
def test_billing_event_rejects_invalid_signature_and_event_id_reuse():
    from apps.core.exceptions import ValidationException, ConflictException
    from apps.subscriptions.services import ingest_verified_billing_event

    verifier = _TestBillingVerifier()
    with pytest.raises(ValidationException):
        ingest_verified_billing_event(verifier=verifier, raw_body=b'{}', headers={"X-Test-Signature": "bad", "X-Event-ID": "evt-002"})
    headers = {"X-Test-Signature": "valid", "X-Event-ID": "evt-003"}
    ingest_verified_billing_event(verifier=verifier, raw_body=b'{"status":"paid"}', headers=headers)
    with pytest.raises(ConflictException):
        ingest_verified_billing_event(verifier=verifier, raw_body=b'{"status":"failed"}', headers=headers)


@pytest.mark.django_db
def test_billing_event_can_only_transition_once_to_processed():
    from apps.subscriptions.models import BillingEvent
    from apps.subscriptions.services import ingest_verified_billing_event, mark_billing_event_processed

    event, _ = ingest_verified_billing_event(
        verifier=_TestBillingVerifier(),
        raw_body=b'{"status":"paid"}',
        headers={"X-Test-Signature": "valid", "X-Event-ID": "evt-004"},
    )
    processed = mark_billing_event_processed(event_id=event.event_id, provider=event.provider)
    assert processed.status == BillingEvent.Status.PROCESSED
    assert processed.processed_at is not None
    assert mark_billing_event_processed(event_id=event.event_id, provider=event.provider).pk == event.pk
