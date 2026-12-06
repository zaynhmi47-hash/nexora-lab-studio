from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from .conversation_service import DatingConversationService
from .models import DatingConversation, DatingConversationPresence, DatingMatch, DatingMessage, DatingSafetyAuditEvent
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

    def test_database_rejects_two_active_conversations_for_one_match(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DatingConversation.objects.create(match=self.match, active=True)

        self.assertEqual(
            DatingConversation.objects.filter(match=self.match, active=True).count(),
            1,
        )

    def test_rematch_creates_a_fresh_conversation_and_keeps_old_history_private(self):
        old_message = DatingMessage.objects.create(
            conversation=self.conversation,
            sender=self.partner,
            body="Message from the previous match cycle",
        )
        DatingSafetyService.block(actor=self.sender, target=self.partner)
        DatingSafetyService.unblock(actor=self.sender, target_id=self.partner.id)

        # The reciprocal-like flow reactivates the pair's match record.
        self.match.active = True
        self.match.save(update_fields=["active", "updated_at"])
        new_conversation = DatingConversationService.get_or_create_for_user(
            actor=self.sender, match_id=self.match.id
        )

        self.assertNotEqual(new_conversation.id, self.conversation.id)
        self.assertFalse(
            DatingConversationPresence.objects.filter(
                conversation=self.conversation, active=True
            ).exists()
        )
        self.assertFalse(
            DatingConversation.objects.get(pk=self.conversation.pk).active
        )
        self.assertEqual(old_message.conversation_id, self.conversation.id)

        old_detail = self.client.get(
            f"/api/v1/dating/conversations/{self.conversation.id}/"
        )
        old_history = self.client.get(
            f"/api/v1/dating/conversations/{self.conversation.id}/messages/"
        )
        new_detail = self.client.get(
            f"/api/v1/dating/conversations/{new_conversation.id}/"
        )
        new_history = self.client.get(
            f"/api/v1/dating/conversations/{new_conversation.id}/messages/"
        )

        self.assertEqual(old_detail.status_code, 404)
        self.assertEqual(old_history.status_code, 404)
        self.assertEqual(new_detail.status_code, 200)
        self.assertEqual(new_history.status_code, 200)
        self.assertEqual(new_history.data["items"], [])

    def test_block_and_unmatch_write_safety_audit_events(self):
        DatingSafetyService.block(actor=self.sender, target=self.partner)
        block_event = DatingSafetyAuditEvent.objects.get(action="user_blocked")
        self.assertEqual(block_event.actor_id, self.sender.id)
        self.assertEqual(block_event.metadata["target_user_id"], str(self.partner.id))
        self.assertIn(str(self.match.id), block_event.metadata["match_ids"])

        DatingSafetyService.unblock(actor=self.sender, target_id=self.partner.id)
        # Unblock alone must not restore the old match.
        self.match.refresh_from_db()
        self.assertFalse(self.match.active)

        # Explicitly activate the match to exercise the unmatch audit path.
        self.match.active = True
        self.match.save(update_fields=["active", "updated_at"])
        DatingSafetyService.unmatch(actor=self.sender, match_id=self.match.id)
        unmatch_event = DatingSafetyAuditEvent.objects.get(action="match_unmatched")
        self.assertEqual(unmatch_event.actor_id, self.sender.id)
        self.assertEqual(unmatch_event.previous_state, "active")
        self.assertEqual(unmatch_event.new_state, "inactive")
        self.assertEqual(unmatch_event.metadata["match_id"], str(self.match.id))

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

    def test_conversation_inbox_excludes_blocked_relationships(self):
        DatingSafetyService.block(actor=self.sender, target=self.partner)

        response = self.client.get("/api/v1/dating/conversations/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["items"], [])
