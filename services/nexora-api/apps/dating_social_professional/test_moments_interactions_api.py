from django.test import TestCase
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from .models import DatingMoment, DatingMomentComment, DatingProfile


class DatingMomentCommentApiTests(TestCase):
    def setUp(self):
        self.author = NexoraUser.objects.create(
            email="moment-author@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.commenter = NexoraUser.objects.create(
            email="moment-commenter@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        self.other_user = NexoraUser.objects.create(
            email="moment-other@example.test",
            status=NexoraUser.Status.ACTIVE,
        )
        DatingProfile.objects.create(
            user=self.author,
            display_name="Moment Author",
            birth_date="1990-01-01",
        )
        self.moment = DatingMoment.objects.create(
            author=self.author,
            caption="A public Moment",
            visibility=DatingMoment.Visibility.PUBLIC,
            moderation_status=DatingMoment.ModerationStatus.APPROVED,
        )
        self.comment = DatingMomentComment.objects.create(
            moment=self.moment,
            author=self.commenter,
            body="A comment",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.commenter)
        self.comments_url = (
            f"/api/v1/dating/moments/{self.moment.id}/comments/"
        )

    def test_comment_payload_exposes_ownership_for_mobile_actions(self):
        response = self.client.get(self.comments_url)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["items"][0]["is_own"])

    def test_comment_author_can_delete_own_comment(self):
        response = self.client.delete(
            self.comments_url,
            {"comment_id": str(self.comment.id)},
        )

        self.assertEqual(response.status_code, 200)
        self.comment.refresh_from_db()
        self.assertIsNotNone(self.comment.deleted_at)

    def test_other_user_cannot_delete_someone_elses_comment(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.delete(
            self.comments_url,
            {"comment_id": str(self.comment.id)},
        )

        self.assertEqual(response.status_code, 404)
        self.comment.refresh_from_db()
        self.assertIsNone(self.comment.deleted_at)
