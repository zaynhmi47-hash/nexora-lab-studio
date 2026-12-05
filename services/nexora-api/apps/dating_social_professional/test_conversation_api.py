from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from .conversation_service import DatingConversationService
from .services import DatingPresenceLifecycleService
from .models import DatingConversationPresence, DatingDevicePresence, DatingMatch, DatingMessage
from .services import DatingSafetyService


class DatingConversationApiTests(TestCase):
    def setUp(self):
        self.sender = NexoraUser.objects.create(
            email="conversation-sender@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.partner = NexoraUser.objects.create(
            email="conversation-partner@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.outsider = NexoraUser.objects.create(
            email="conversation-outsider@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.match = DatingMatch.objects.create(user_a=self.sender, user_b=self.partner)
        self.client = APIClient()
        self.client.force_authenticate(user=self.sender)
        self.conversation = DatingConversationService.get_or_create_for_user(
            actor=self.sender, match_id=self.match.id
        )
        self.messages_url = (
            f"/api/v1/dating/conversations/{self.conversation.id}/messages/"
        )

    def test_matches_summary_reports_unread_incoming_messages(self):
        DatingMessage.objects.create(
            conversation=self.conversation, sender=self.partner, body="Incoming"
        )
        DatingMessage.objects.create(
            conversation=self.conversation, sender=self.sender, body="Outgoing"
        )

        response = self.client.get("/api/v1/dating/matches/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"][0]["unreadCount"], 1)
        self.assertEqual(response.data["items"][0]["lastMessage"]["body"], "Outgoing")

    def test_conversation_inbox_returns_only_active_conversations(self):
        DatingMessage.objects.create(
            conversation=self.conversation, sender=self.partner, body="Inbox preview"
        )
        DatingMatch.objects.create(user_a=self.sender, user_b=self.outsider)

        response = self.client.get("/api/v1/dating/conversations/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["items"]), 1)
        self.assertEqual(response.data["items"][0]["id"], str(self.match.id))
        self.assertEqual(response.data["items"][0]["conversationId"], str(self.conversation.id))
        self.assertEqual(response.data["items"][0]["lastMessage"]["body"], "Inbox preview")

    def test_conversation_detail_exposes_counterpart_account_identity(self):
        response = self.client.get(
            f"/api/v1/dating/conversations/{self.conversation.id}/"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["counterpartUserId"], str(self.partner.id))

    def test_conversation_inbox_excludes_blocked_relationships(self):
        DatingSafetyService.block(actor=self.sender, target=self.partner)

        response = self.client.get("/api/v1/dating/conversations/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"], [])

    def test_read_endpoint_marks_only_messages_from_counterpart(self):
        incoming = DatingMessage.objects.create(
            conversation=self.conversation, sender=self.partner, body="Incoming"
        )
        outgoing = DatingMessage.objects.create(
            conversation=self.conversation, sender=self.sender, body="Outgoing"
        )

        response = self.client.post(
            f"/api/v1/dating/conversations/{self.conversation.id}/read/"
        )

        incoming.refresh_from_db()
        outgoing.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["updated"], 1)
        self.assertIsNotNone(incoming.read_at)
        self.assertIsNone(outgoing.read_at)

    def test_conversation_inbox_unread_count_clears_after_read(self):
        DatingMessage.objects.create(
            conversation=self.conversation, sender=self.partner, body="Unread inbox item"
        )
        inbox_url = "/api/v1/dating/conversations/"
        read_url = f"/api/v1/dating/conversations/{self.conversation.id}/read/"

        before = self.client.get(inbox_url)
        self.assertEqual(before.status_code, 200)
        self.assertEqual(before.data["items"][0]["unreadCount"], 1)

        marked = self.client.post(read_url)
        after = self.client.get(inbox_url)

        self.assertEqual(marked.status_code, 200)
        self.assertEqual(marked.data["updated"], 1)
        self.assertEqual(after.status_code, 200)
        self.assertEqual(after.data["items"][0]["unreadCount"], 0)

    def test_message_send_is_idempotent_for_retried_client_key(self):
        client_message_id = "9f0a7e2c-7c2b-4c14-9d88-2a6d4c8b0a11"
        payload = {"body": "Deliver this once", "client_message_id": client_message_id}

        with patch(
            "apps.dating_social_professional.conversation_service."
            "DatingNotificationService.create_and_dispatch"
        ) as dispatch:
            first = self.client.post(self.messages_url, payload, format="json")
            retry = self.client.post(self.messages_url, payload, format="json")

        self.assertEqual(first.status_code, 201)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(first.data["id"], retry.data["id"])
        self.assertEqual(retry.data["clientMessageId"], client_message_id)
        self.assertEqual(DatingMessage.objects.filter(conversation=self.conversation).count(), 1)
        dispatch.assert_called_once()

    def test_legacy_message_send_without_client_key_remains_supported(self):
        response = self.client.post(
            self.messages_url, {"body": "Legacy client message"}, format="json"
        )
        self.assertEqual(response.status_code, 201)
        self.assertIsNone(response.data["clientMessageId"])
        self.assertEqual(DatingMessage.objects.filter(conversation=self.conversation).count(), 1)

    def test_message_retry_key_cannot_be_reused_for_different_body(self):
        payload = {
            "body": "Original content",
            "client_message_id": "9f0a7e2c-7c2b-4c14-9d88-2a6d4c8b0a12",
        }
        first = self.client.post(self.messages_url, payload, format="json")
        payload["body"] = "Changed content"
        retry = self.client.post(self.messages_url, payload, format="json")

        self.assertEqual(first.status_code, 201)
        self.assertEqual(retry.status_code, 400)
        self.assertEqual(DatingMessage.objects.filter(conversation=self.conversation).count(), 1)

    def test_message_send_rejects_invalid_client_message_id(self):
        response = self.client.post(
            self.messages_url,
            {"body": "Invalid key", "client_message_id": "not-a-uuid"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_blocked_conversation_rejects_message_send(self):
        DatingSafetyService.block(actor=self.sender, target=self.partner)

        with patch(
            "apps.dating_social_professional.conversation_service."
            "DatingNotificationService.create_and_dispatch"
        ) as dispatch:
            response = self.client.post(
                self.messages_url, {"body": "Should not send"}, format="json"
            )

        self.assertEqual(response.status_code, 400)
        dispatch.assert_not_called()
        self.assertEqual(DatingMessage.objects.filter(conversation=self.conversation).count(), 0)

    def test_unmatched_conversation_rejects_message_send(self):
        self.match.active = False
        self.match.save(update_fields=["active", "updated_at"])
        self.conversation.active = False
        self.conversation.save(update_fields=["active", "updated_at"])

        with patch(
            "apps.dating_social_professional.conversation_service."
            "DatingNotificationService.create_and_dispatch"
        ) as dispatch:
            response = self.client.post(
                self.messages_url, {"body": "Should not send"}, format="json"
            )

        self.assertEqual(response.status_code, 400)
        dispatch.assert_not_called()
        self.assertEqual(DatingMessage.objects.filter(conversation=self.conversation).count(), 0)

    def test_unrelated_user_cannot_read_conversation_messages(self):
        self.client.force_authenticate(user=self.outsider)

        response = self.client.get(self.messages_url)

        self.assertEqual(response.status_code, 404)

    def test_message_history_cursor_is_stable_for_equal_timestamps(self):
        from django.utils import timezone

        messages = [
            DatingMessage.objects.create(
                conversation=self.conversation,
                sender=self.partner,
                body=f"Page item {index}",
            )
            for index in range(3)
        ]
        shared_timestamp = timezone.now()
        DatingMessage.objects.filter(
            id__in=[message.id for message in messages]
        ).update(created_at=shared_timestamp)

        first_page = self.client.get(f"{self.messages_url}?limit=2")
        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(len(first_page.data["items"]), 2)
        self.assertIsNotNone(first_page.data["next_before"])

        cursor = first_page.data["next_before"]
        second_page = self.client.get(f"{self.messages_url}?limit=2&before={cursor}")
        self.assertEqual(second_page.status_code, 200)
        self.assertEqual(len(second_page.data["items"]), 1)
        self.assertIsNone(second_page.data["next_before"])

        page_ids = [
            item["id"]
            for item in first_page.data["items"] + second_page.data["items"]
        ]
        self.assertEqual(len(page_ids), 3)
        self.assertEqual(set(page_ids), {str(message.id) for message in messages})


    def test_read_receipt_is_rejected_after_block_and_does_not_mark_messages(self):
        incoming = DatingMessage.objects.create(
            conversation=self.conversation, sender=self.partner, body="Still unread"
        )
        DatingSafetyService.block(actor=self.sender, target=self.partner)

        response = self.client.post(
            f"/api/v1/dating/conversations/{self.conversation.id}/read/"
        )

        incoming.refresh_from_db()
        self.assertEqual(response.status_code, 400)
        self.assertIsNone(incoming.read_at)

    def test_presence_heartbeat_cannot_restore_presence_after_block(self):
        presence_url = (
            f"/api/v1/dating/conversations/{self.conversation.id}/presence/"
        )
        active = self.client.post(presence_url)
        self.assertEqual(active.status_code, 200)
        self.assertTrue(
            DatingConversationPresence.objects.get(user=self.sender).active
        )

        DatingSafetyService.block(actor=self.sender, target=self.partner)
        heartbeat = self.client.post(presence_url)

        self.assertEqual(heartbeat.status_code, 404)
        self.assertFalse(
            DatingConversationPresence.objects.get(user=self.sender).active
        )

    def test_presence_heartbeat_cannot_restore_presence_after_unmatch(self):
        presence_url = (
            f"/api/v1/dating/conversations/{self.conversation.id}/presence/"
        )
        active = self.client.post(presence_url)
        self.assertEqual(active.status_code, 200)

        DatingSafetyService.unmatch(actor=self.sender, match_id=self.match.id)
        heartbeat = self.client.post(presence_url)

        self.assertEqual(heartbeat.status_code, 404)
        self.assertFalse(
            DatingConversationPresence.objects.get(user=self.sender).active
        )

    def test_presence_cleanup_is_scoped_to_the_requesting_user(self):
        presence_url = (
            f"/api/v1/dating/conversations/{self.conversation.id}/presence/"
        )
        self.client.post(presence_url)
        self.client.force_authenticate(user=self.partner)
        self.client.post(presence_url)

        self.client.force_authenticate(user=self.sender)
        response = self.client.delete(presence_url)

        self.assertEqual(response.status_code, 200)
        self.assertFalse(
            DatingConversationPresence.objects.get(user=self.sender).active
        )
        self.assertTrue(
            DatingConversationPresence.objects.get(user=self.partner).active
        )


    def test_blocked_relationship_cannot_read_conversation_detail_or_history(self):
        DatingMessage.objects.create(
            conversation=self.conversation, sender=self.partner, body="Private history"
        )
        DatingSafetyService.block(actor=self.sender, target=self.partner)

        detail = self.client.get(
            f"/api/v1/dating/conversations/{self.conversation.id}/"
        )
        history = self.client.get(self.messages_url)

        self.assertEqual(detail.status_code, 404)
        self.assertEqual(history.status_code, 404)

    def test_unmatched_relationship_cannot_read_conversation_detail_or_history(self):
        DatingMessage.objects.create(
            conversation=self.conversation, sender=self.partner, body="Private history"
        )
        DatingSafetyService.unmatch(actor=self.sender, match_id=self.match.id)

        detail = self.client.get(
            f"/api/v1/dating/conversations/{self.conversation.id}/"
        )
        history = self.client.get(self.messages_url)

        self.assertEqual(detail.status_code, 404)
        self.assertEqual(history.status_code, 404)


    def test_presence_is_independent_per_device_session(self):
        DatingConversationService.set_presence(
            actor=self.sender, conversation_id=self.conversation.id, device_id="phone"
        )
        DatingConversationService.set_presence(
            actor=self.sender, conversation_id=self.conversation.id, device_id="tablet"
        )

        self.assertEqual(
            DatingDevicePresence.objects.filter(
                user=self.sender, conversation=self.conversation, active=True
            ).count(),
            2,
        )

        still_online = DatingConversationService.clear_presence(
            actor=self.sender, conversation_id=self.conversation.id, device_id="phone"
        )
        aggregate = DatingConversationPresence.objects.get(user=self.sender)

        self.assertTrue(still_online)
        self.assertTrue(aggregate.active)
        self.assertTrue(
            DatingDevicePresence.objects.get(
                user=self.sender, conversation=self.conversation, device_id="tablet"
            ).active
        )

        still_online = DatingConversationService.clear_presence(
            actor=self.sender, conversation_id=self.conversation.id, device_id="tablet"
        )
        aggregate.refresh_from_db()
        self.assertFalse(still_online)
        self.assertFalse(aggregate.active)

    def test_presence_clear_is_scoped_to_device_id(self):
        DatingConversationService.set_presence(
            actor=self.sender, conversation_id=self.conversation.id, device_id="phone"
        )
        still_online = DatingConversationService.clear_presence(
            actor=self.sender, conversation_id=self.conversation.id, device_id="unknown-device"
        )
        self.assertTrue(still_online)
        self.assertTrue(
            DatingDevicePresence.objects.get(
                user=self.sender, conversation=self.conversation, device_id="phone"
            ).active
        )


    def test_stale_device_presence_is_expired_without_clearing_fresh_device(self):
        from datetime import timedelta
        from django.utils import timezone

        now = timezone.now()
        stale = DatingDevicePresence.objects.create(
            user=self.sender, conversation=self.conversation,
            device_id="old-phone", active=True, last_seen_at=now - timedelta(seconds=90),
        )
        fresh = DatingDevicePresence.objects.create(
            user=self.sender, conversation=self.conversation,
            device_id="active-tablet", active=True, last_seen_at=now - timedelta(seconds=10),
        )
        DatingConversationPresence.objects.update_or_create(
            user=self.sender,
            defaults={"conversation": self.conversation, "active": True, "last_seen_at": now},
        )

        expired = DatingPresenceLifecycleService.expire_stale_sessions(now=now)

        stale.refresh_from_db()
        fresh.refresh_from_db()
        aggregate = DatingConversationPresence.objects.get(user=self.sender)
        self.assertEqual(expired, 1)
        self.assertFalse(stale.active)
        self.assertTrue(fresh.active)
        self.assertTrue(aggregate.active)

    def test_block_revokes_all_device_presence_sessions(self):
        DatingDevicePresence.objects.create(
            user=self.sender, conversation=self.conversation,
            device_id="phone", active=True,
        )
        DatingDevicePresence.objects.create(
            user=self.sender, conversation=self.conversation,
            device_id="tablet", active=True,
        )

        DatingSafetyService.block(actor=self.sender, target=self.partner)

        self.assertFalse(
            DatingDevicePresence.objects.filter(
                conversation=self.conversation, active=True
            ).exists()
        )

    def test_unmatch_revokes_all_device_presence_sessions(self):
        DatingDevicePresence.objects.create(
            user=self.sender, conversation=self.conversation,
            device_id="phone", active=True,
        )

        DatingSafetyService.unmatch(actor=self.sender, match_id=self.match.id)

        self.assertFalse(
            DatingDevicePresence.objects.filter(
                conversation=self.conversation, active=True
            ).exists()
        )
