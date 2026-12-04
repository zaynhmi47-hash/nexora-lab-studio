from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from apps.identity.models import NexoraUser
from .models import DatingMoment, DatingMomentComment, DatingMomentReaction, DatingNotification, DatingProfile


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
        for user, display_name in (
            (self.author, "Moment Author"),
            (self.commenter, "Moment Commenter"),
            (self.other_user, "Moment Other"),
        ):
            DatingProfile.objects.create(
                user=user,
                display_name=display_name,
                birth_date=date(1990, 1, 1),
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
            f"{self.comments_url}?comment_id={self.comment.id}"
        )

        self.assertEqual(response.status_code, 200)
        self.comment.refresh_from_db()
        self.assertIsNotNone(self.comment.deleted_at)

    def test_other_user_cannot_delete_someone_elses_comment(self):
        self.client.force_authenticate(user=self.other_user)

        response = self.client.delete(
            f"{self.comments_url}?comment_id={self.comment.id}"
        )

        self.assertEqual(response.status_code, 404)
        self.comment.refresh_from_db()
        self.assertIsNone(self.comment.deleted_at)

    def test_reply_is_attached_to_a_top_level_comment(self):
        response = self.client.post(
            self.comments_url,
            {"body": "A reply", "parent_id": str(self.comment.id)},
            format="json",
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["parent_id"], str(self.comment.id))
        self.assertTrue(
            DatingMomentComment.objects.filter(
                id=response.data["id"], parent=self.comment, moment=self.moment
            ).exists()
        )

    def test_reply_cannot_target_a_comment_from_another_moment(self):
        other_moment = DatingMoment.objects.create(
            author=self.author,
            caption="Another Moment",
            visibility=DatingMoment.Visibility.PUBLIC,
            moderation_status=DatingMoment.ModerationStatus.APPROVED,
        )

        response = self.client.post(
            f"/api/v1/dating/moments/{other_moment.id}/comments/",
            {"body": "Cross-moment reply", "parent_id": str(self.comment.id)},
            format="json",
        )

        self.assertEqual(response.status_code, 400)


class DatingMomentReactionApiTests(DatingMomentCommentApiTests):
    def test_like_is_idempotent_and_does_not_duplicate_notifications(self):
        first = self.client.post(
            f"/api/v1/dating/moments/{self.moment.id}/reactions/"
        )
        second = self.client.post(
            f"/api/v1/dating/moments/{self.moment.id}/reactions/"
        )

        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(
            DatingMomentReaction.objects.filter(
                moment=self.moment, user=self.commenter, deleted_at__isnull=True
            ).count(),
            1,
        )
        self.assertEqual(
            DatingNotification.objects.filter(
                recipient=self.author, data__momentId=str(self.moment.id)
            ).count(),
            1,
        )

    def test_unlike_is_idempotent_and_allows_a_later_relike(self):
        self.client.post(f"/api/v1/dating/moments/{self.moment.id}/reactions/")
        first = self.client.delete(f"/api/v1/dating/moments/{self.moment.id}/reactions/")
        second = self.client.delete(f"/api/v1/dating/moments/{self.moment.id}/reactions/")
        relike = self.client.post(f"/api/v1/dating/moments/{self.moment.id}/reactions/")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(relike.status_code, 201)
        self.assertEqual(
            DatingMomentReaction.objects.filter(
                moment=self.moment, user=self.commenter, deleted_at__isnull=True
            ).count(),
            1,
        )

    def test_blocked_author_moment_is_not_interactable(self):
        from .models import DatingBlock

        DatingBlock.objects.create(blocker=self.author, blocked=self.commenter)

        response = self.client.post(
            f"/api/v1/dating/moments/{self.moment.id}/reactions/"
        )

        self.assertEqual(response.status_code, 404)
        self.assertFalse(
            DatingMomentReaction.objects.filter(
                moment=self.moment, user=self.commenter, deleted_at__isnull=True
            ).exists()
        )
