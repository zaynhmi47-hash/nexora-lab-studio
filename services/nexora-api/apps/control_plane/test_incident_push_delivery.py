from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.test import SimpleTestCase
from django.utils import timezone

from infrastructure.common.exceptions import MessagingError

from .incident_push_delivery import (
    MAX_ATTEMPTS,
    _claim_delivery,
    _invalid_token_error,
    _safe_error_code,
    _send_one,
    process_incident_push_deliveries,
)
from .security_incidents import ControlPlaneIncidentPushDelivery


class UnregisteredError(Exception):
    pass


class TemporaryProviderError(Exception):
    pass


class IncidentPushDeliveryUnitTests(SimpleTestCase):
    def setUp(self):
        self.key = Fernet.generate_key().decode("ascii")
        token = "fcm-device-token-for-unit-tests"
        self.device = SimpleNamespace(
            pk="device-id",
            push_enabled=True,
            revoked_at=None,
            deleted_at=None,
            push_token_ciphertext=Fernet(self.key.encode("ascii")).encrypt(token.encode()).decode("ascii"),
            platform="android",
        )
        self.notification = SimpleNamespace(
            pk="notification-id",
            incident_id="incident-id",
            title="Security incident",
            body="Operator action requires review.",
        )
        self.delivery = SimpleNamespace(
            pk="delivery-id",
            device=self.device,
            notification=self.notification,
            attempt_count=1,
        )

    def test_error_metadata_uses_exception_type_not_message(self):
        error = MessagingError("token=must-never-be-recorded")
        error.__cause__ = TemporaryProviderError("sensitive provider response")
        self.assertEqual(_safe_error_code(error), "TemporaryProviderError")
        self.assertFalse(_invalid_token_error(error))

    def test_unregistered_token_is_disabled_without_retry(self):
        error = MessagingError("FCM delivery failed")
        error.__cause__ = UnregisteredError("invalid token details")
        with (
            patch("apps.control_plane.incident_push_delivery.settings.NEXORA_PUSH_TOKEN_ENCRYPTION_KEY", self.key),
            patch("apps.control_plane.incident_push_delivery.FirebaseProviderRegistry") as registry,
            patch("apps.control_plane.incident_push_delivery.IdentityDevice.objects.filter") as device_filter,
            patch("apps.control_plane.incident_push_delivery._finish") as finish,
        ):
            registry.return_value.messaging.return_value.send.side_effect = error
            result = _send_one(self.delivery, now=timezone.now())
        self.assertEqual(result, "failed")
        device_filter.assert_called_once_with(pk=self.device.pk)
        self.assertEqual(device_filter.return_value.update.call_args.kwargs["push_enabled"], False)
        self.assertEqual(finish.call_args.kwargs["status"], ControlPlaneIncidentPushDelivery.Status.FAILED)
        self.assertEqual(finish.call_args.kwargs["error_code"], "InvalidDeviceToken")

    def test_transient_provider_error_schedules_retry(self):
        error = MessagingError("temporary provider failure")
        error.__cause__ = TemporaryProviderError("upstream detail")
        now = timezone.now()
        with (
            patch("apps.control_plane.incident_push_delivery.settings.NEXORA_PUSH_TOKEN_ENCRYPTION_KEY", self.key),
            patch("apps.control_plane.incident_push_delivery.FirebaseProviderRegistry") as registry,
            patch("apps.control_plane.incident_push_delivery._finish") as finish,
        ):
            registry.return_value.messaging.return_value.send.side_effect = error
            result = _send_one(self.delivery, now=now)
        self.assertEqual(result, "retry")
        self.assertEqual(finish.call_args.kwargs["status"], ControlPlaneIncidentPushDelivery.Status.RETRY)
        self.assertGreater(finish.call_args.kwargs["next_attempt_at"], now)

    def test_batch_limit_is_bounded(self):
        with self.assertRaises(ValueError):
            process_incident_push_deliveries(limit=0)
        with self.assertRaises(ValueError):
            process_incident_push_deliveries(limit=1001)


    def test_stale_claim_at_attempt_limit_is_failed_without_resending(self):
        now = timezone.now()
        delivery = SimpleNamespace(
            pk="delivery-id",
            status=ControlPlaneIncidentPushDelivery.Status.SENDING,
            last_attempt_at=now - timedelta(minutes=11),
            next_attempt_at=now,
            attempt_count=MAX_ATTEMPTS,
            save=SimpleNamespace(),
        )
        delivery.save = __import__("unittest.mock", fromlist=["Mock"]).Mock()
        with (
            patch("apps.control_plane.incident_push_delivery.transaction.atomic", return_value=nullcontext()),
            patch("apps.control_plane.incident_push_delivery.ControlPlaneIncidentPushDelivery.objects.select_for_update") as query,
        ):
            query.return_value.select_related.return_value.filter.return_value.first.return_value = delivery
            claimed = _claim_delivery(delivery.pk, now=now)

        self.assertIsNone(claimed)
        self.assertEqual(delivery.status, ControlPlaneIncidentPushDelivery.Status.FAILED)
        self.assertEqual(delivery.last_error_code, "AttemptsExhausted")
        delivery.save.assert_called_once_with(update_fields=["status", "last_error_code"])

    def test_send_uses_stable_notification_tag_for_android_redelivery(self):
        with (
            patch("apps.control_plane.incident_push_delivery.settings.NEXORA_PUSH_TOKEN_ENCRYPTION_KEY", self.key),
            patch("apps.control_plane.incident_push_delivery.FirebaseProviderRegistry") as registry,
            patch("apps.control_plane.incident_push_delivery._finish") as finish,
        ):
            registry.return_value.messaging.return_value.send.return_value = SimpleNamespace(
                accepted=True, provider_message_id="fcm-message-id"
            )
            result = _send_one(self.delivery, now=timezone.now())

        self.assertEqual(result, "sent")
        request = registry.return_value.messaging.return_value.send.call_args.args[0]
        self.assertEqual(
            request.payload.notification_tag,
            "nexora-incident-notification-id",
        )
        self.assertEqual(finish.call_args.kwargs["status"], ControlPlaneIncidentPushDelivery.Status.SENT)


class IncidentPushDeliverySummaryTests(SimpleTestCase):
    def test_mixed_device_outcomes_are_reported_as_partial(self):
        from apps.control_plane.mobile_api import ControlCenterMobileSecurityIncidentsView

        notification = SimpleNamespace(
            push_deliveries=SimpleNamespace(
                values_list=lambda *args, **kwargs: [
                    ControlPlaneIncidentPushDelivery.Status.SENT,
                    ControlPlaneIncidentPushDelivery.Status.FAILED,
                ]
            )
        )
        summary = ControlCenterMobileSecurityIncidentsView._push_delivery_summary(notification)
        self.assertEqual(summary["status"], "partial")
        self.assertEqual(summary["devices"], 2)
        self.assertEqual(summary["counts"]["sent"], 1)
        self.assertEqual(summary["counts"]["failed"], 1)

    def test_active_device_delivery_takes_precedence_over_partial_success(self):
        from apps.control_plane.mobile_api import ControlCenterMobileSecurityIncidentsView

        notification = SimpleNamespace(
            push_deliveries=SimpleNamespace(
                values_list=lambda *args, **kwargs: [
                    ControlPlaneIncidentPushDelivery.Status.SENT,
                    ControlPlaneIncidentPushDelivery.Status.RETRY,
                ]
            )
        )
        summary = ControlCenterMobileSecurityIncidentsView._push_delivery_summary(notification)
        self.assertEqual(summary["status"], "pending")
