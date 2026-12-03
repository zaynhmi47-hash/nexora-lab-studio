from unittest.mock import patch

from django.test import TestCase
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from .conversation_service import DatingConversationService
from .models import DatingMatch, DatingMessage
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
