from unittest.mock import patch

from rest_framework.test import APITestCase

from apps.identity.models import NexoraUser
from .models import DatingMatch, DatingRelationshipMilestone


class DatingRelationshipJourneyApiTests(APITestCase):
    def setUp(self):
        self.user_a = NexoraUser.objects.create(
            email="journey-a@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.user_b = NexoraUser.objects.create(
            email="journey-b@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.unrelated = NexoraUser.objects.create(
            email="journey-unrelated@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.match = DatingMatch.objects.create(
            user_a=self.user_a,
            user_b=self.user_b,
        )
        self.url = (
            f"/api/v1/dating/matches/{self.match.id}/relationship-milestones/"
        )
        self.client.force_authenticate(user=self.user_a)

    def test_participant_can_read_all_unconfirmed_stages(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["stage"] for item in response.data["items"]],
            [stage for stage, _ in DatingRelationshipMilestone.Stage.choices],
        )
        self.assertTrue(
            all(not item["acknowledged_by_me"] for item in response.data["items"])
        )
        self.assertTrue(
            all(not item["acknowledged_by_partner"] for item in response.data["items"])
        )

    @patch(
        "apps.dating_social_professional.date_planner_api."
        "DatingNotificationService.create_and_dispatch"
    )
    def test_stage_requires_both_participants_for_mutual_acknowledgement(
        self, dispatch
    ):
        stage = DatingRelationshipMilestone.Stage.FIRST_HELLO
        first = self.client.post(self.url, {"stage": stage}, format="json")

        self.assertEqual(first.status_code, 200)
        item = next(item for item in first.data["items"] if item["stage"] == stage)
        self.assertTrue(item["acknowledged_by_me"])
        self.assertFalse(item["acknowledged_by_partner"])
        self.assertFalse(item["mutually_acknowledged"])
        dispatch.assert_called_once()

        # Repeating an acknowledgement is idempotent and does not notify twice.
        repeated = self.client.post(self.url, {"stage": stage}, format="json")
        self.assertEqual(repeated.status_code, 200)
        dispatch.assert_called_once()

        self.client.force_authenticate(user=self.user_b)
        partner = self.client.post(self.url, {"stage": stage}, format="json")
        self.assertEqual(partner.status_code, 200)
        item = next(item for item in partner.data["items"] if item["stage"] == stage)
        self.assertTrue(item["acknowledged_by_me"])
        self.assertTrue(item["acknowledged_by_partner"])
        self.assertTrue(item["mutually_acknowledged"])
        dispatch.assert_called_once()

    def test_unrelated_account_cannot_read_or_acknowledge_milestones(self):
        self.client.force_authenticate(user=self.unrelated)

        read = self.client.get(self.url)
        write = self.client.post(
            self.url,
            {"stage": DatingRelationshipMilestone.Stage.FIRST_HELLO},
            format="json",
        )

        self.assertEqual(read.status_code, 404)
        self.assertEqual(write.status_code, 404)
        self.assertEqual(DatingRelationshipMilestone.objects.count(), 0)

    def test_invalid_stage_is_rejected_without_creating_a_milestone(self):
        response = self.client.post(
            self.url,
            {"stage": "relationship_status_confirmed"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(DatingRelationshipMilestone.objects.count(), 0)

    def test_inactive_match_cannot_be_read_or_updated(self):
        self.match.active = False
        self.match.save(update_fields=("active", "updated_at"))

        read = self.client.get(self.url)
        write = self.client.post(
            self.url,
            {"stage": DatingRelationshipMilestone.Stage.FIRST_HELLO},
            format="json",
        )

        self.assertEqual(read.status_code, 404)
        self.assertEqual(write.status_code, 404)
        self.assertEqual(DatingRelationshipMilestone.objects.count(), 0)
