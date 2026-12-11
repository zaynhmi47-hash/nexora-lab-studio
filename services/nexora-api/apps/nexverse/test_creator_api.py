from rest_framework.test import APITestCase

from apps.identity.models import NexoraUser
from .models import NexverseAuthor, NexverseChapter, NexverseChapterPrice, NexverseChapterRevision, NexverseWork


class NexverseCreatorApiTests(APITestCase):
    def setUp(self):
        self.writer = NexoraUser.objects.create(
            email="creator@example.test", status=NexoraUser.Status.ACTIVE
        )
        self.other_user = NexoraUser.objects.create(
            email="other@example.test", status=NexoraUser.Status.ACTIVE
        )
        self.client.force_authenticate(user=self.writer)

    def test_creator_can_create_profile_and_draft_work(self):
        profile = self.client.post(
            "/api/v1/nexverse/creator/profile/",
            {"penName": "Aster Writer"},
            format="json",
        )
        self.assertEqual(profile.status_code, 201)
        work_response = self.client.post(
            "/api/v1/nexverse/creator/works/",
            {"title": "The First Story", "synopsis": "A story synopsis."},
            format="json",
        )
        self.assertEqual(work_response.status_code, 201)
        self.assertEqual(work_response.data["reviewStatus"], "draft")
        self.assertEqual(work_response.data["publicationStatus"], "draft")

    def test_creator_cannot_access_another_authors_work(self):
        author = NexverseAuthor.objects.create(
            user=self.other_user, slug="other-writer", pen_name="Other Writer"
        )
        work = NexverseWork.objects.create(
            author=author, slug="private-other-work", title="Private Work"
        )
        response = self.client.patch(
            f"/api/v1/nexverse/creator/works/{work.id}/",
            {"title": "Attempted takeover"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)
        work.refresh_from_db()
        self.assertEqual(work.title, "Private Work")

    def test_published_work_is_locked_until_revision_workflow_exists(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="published-author", pen_name="Published Author"
        )
        work = NexverseWork.objects.create(
            author=author,
            slug="published-work",
            title="Published Work",
            status=NexverseWork.Status.PUBLISHED,
            review_status=NexverseWork.ReviewStatus.APPROVED,
        )
        response = self.client.patch(
            f"/api/v1/nexverse/creator/works/{work.id}/",
            {"title": "Unreviewed title change"},
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        work.refresh_from_db()
        self.assertEqual(work.title, "Published Work")

    def test_creator_can_submit_complete_work_for_review(self):
        self.client.post(
            "/api/v1/nexverse/creator/profile/",
            {"penName": "Aster Writer"},
            format="json",
        )
        created = self.client.post(
            "/api/v1/nexverse/creator/works/",
            {"title": "Reviewable Story", "synopsis": "A complete synopsis."},
            format="json",
        )
        work_id = created.data["id"]
        self.client.post(
            f"/api/v1/nexverse/creator/works/{work_id}/chapters/",
            {
                "number": 1,
                "title": "Opening",
                "content": "The first chapter.",
                "freePreview": True,
            },
            format="json",
        )
        response = self.client.post(
            f"/api/v1/nexverse/creator/works/{work_id}/submit/",
            {},
            format="json",
        )
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["reviewStatus"], "submitted")


    def test_preview_flag_rejects_string_values(self):
        self.client.post(
            "/api/v1/nexverse/creator/profile/",
            {"penName": "Boolean Author"},
            format="json",
        )
        work = self.client.post(
            "/api/v1/nexverse/creator/works/",
            {"title": "Boolean Work", "synopsis": "Synopsis"},
            format="json",
        )
        work_id = work.data["id"]
        invalid_create = self.client.post(
            f"/api/v1/nexverse/creator/works/{work_id}/chapters/",
            {
                "number": 1,
                "title": "Invalid Preview Flag",
                "content": "Chapter body",
                "freePreview": "false",
            },
            format="json",
        )
        self.assertEqual(invalid_create.status_code, 400)
        self.assertEqual(NexverseChapter.objects.filter(work_id=work_id).count(), 0)

        chapter = self.client.post(
            f"/api/v1/nexverse/creator/works/{work_id}/chapters/",
            {
                "number": 1,
                "title": "Valid Premium Chapter",
                "content": "Chapter body",
                "freePreview": False,
            },
            format="json",
        )
        self.assertEqual(chapter.status_code, 201)
        invalid_update = self.client.patch(
            f"/api/v1/nexverse/creator/works/{work_id}/chapters/{chapter.data['id']}/",
            {"freePreview": "false"},
            format="json",
        )
        self.assertEqual(invalid_update.status_code, 400)
        self.assertFalse(NexverseChapter.objects.get(pk=chapter.data["id"]).is_free_preview)

    def _create_pricing_chapter(self, *, free_preview=False, user=None):
        owner = user or self.writer
        author, _ = NexverseAuthor.objects.get_or_create(
            user=owner,
            defaults={"slug": f"author-{owner.id}", "pen_name": "Pricing Author"},
        )
        work = NexverseWork.objects.create(
            author=author, slug=f"pricing-work-{owner.id}", title="Pricing Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work,
            chapter_number=1,
            slug="pricing-chapter",
            title="Pricing Chapter",
            content="Chapter content",
            is_free_preview=free_preview,
        )
        return work, chapter

    def test_creator_can_set_update_and_deactivate_chapter_price(self):
        work, chapter = self._create_pricing_chapter()
        url = f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/price/"

        created = self.client.put(
            url, {"amountMinor": 12500, "currency": "IDR"}, format="json"
        )
        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.data["price"]["amountMinor"], 12500)
        self.assertEqual(NexverseChapterPrice.objects.filter(chapter=chapter).count(), 1)

        updated = self.client.put(
            url, {"amountMinor": 15000, "currency": "IDR"}, format="json"
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["price"]["amountMinor"], 15000)
        self.assertEqual(NexverseChapterPrice.objects.filter(chapter=chapter).count(), 1)

        removed = self.client.delete(url)
        self.assertEqual(removed.status_code, 200)
        self.assertFalse(NexverseChapterPrice.objects.get(chapter=chapter).is_active)

    def test_creator_cannot_price_free_preview_chapter(self):
        work, chapter = self._create_pricing_chapter(free_preview=True)
        response = self.client.put(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/price/",
            {"amountMinor": 10000, "currency": "IDR"},
            format="json",
        )
        self.assertEqual(response.status_code, 409)

    def test_creator_cannot_manage_another_authors_chapter_price(self):
        work, chapter = self._create_pricing_chapter(user=self.other_user)
        response = self.client.put(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/price/",
            {"amountMinor": 10000, "currency": "IDR"},
            format="json",
        )
        self.assertEqual(response.status_code, 404)

    def test_creator_price_rejects_invalid_amount_and_currency(self):
        work, chapter = self._create_pricing_chapter()
        url = f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/price/"
        for payload in (
            {"amountMinor": 0, "currency": "IDR"},
            {"amountMinor": -1, "currency": "IDR"},
            {"amountMinor": True, "currency": "IDR"},
            {"amountMinor": 10000, "currency": "ID"},
        ):
            response = self.client.put(url, payload, format="json")
            self.assertEqual(response.status_code, 400)


    def test_chapter_update_rejects_stale_editor_version(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="versioned-author", pen_name="Versioned Author"
        )
        work = NexverseWork.objects.create(
            author=author, slug="versioned-work", title="Versioned Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="versioned-chapter",
            title="Original", content="Original body",
        )
        stale_version = "2000-01-01T00:00:00+00:00"
        response = self.client.patch(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/",
            {"title": "Overwritten", "expectedUpdatedAt": stale_version},
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "CHAPTER_VERSION_CONFLICT")
        self.assertIn("currentUpdatedAt", response.data)
        chapter.refresh_from_db()
        self.assertEqual(chapter.title, "Original")

    def test_chapter_update_accepts_current_editor_version(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="current-author", pen_name="Current Author"
        )
        work = NexverseWork.objects.create(
            author=author, slug="current-work", title="Current Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="current-chapter",
            title="Original", content="Original body",
        )
        response = self.client.patch(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/",
            {"title": "Updated", "expectedUpdatedAt": chapter.updated_at.isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Updated")
        self.assertIn("updatedAt", response.data)


    def test_chapter_update_creates_creator_revision_snapshot(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="revision-author", pen_name="Revision Author"
        )
        work = NexverseWork.objects.create(
            author=author, slug="revision-work", title="Revision Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="revision-chapter",
            title="Before edit", summary="Old summary", content="Old body",
        )
        response = self.client.patch(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/",
            {"title": "After edit", "expectedUpdatedAt": chapter.updated_at.isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        revision = chapter.revisions.get()
        self.assertEqual(revision.created_by, self.writer)
        self.assertEqual(revision.title, "Before edit")
        self.assertEqual(revision.content, "Old body")

    def test_creator_can_list_and_restore_chapter_revision(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="restore-author", pen_name="Restore Author"
        )
        work = NexverseWork.objects.create(
            author=author, slug="restore-work", title="Restore Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="restore-chapter",
            title="Current title", content="Current body",
        )
        revision = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.writer, version_updated_at=chapter.updated_at,
            title="Previous title", summary="Previous summary",
            content="Previous body", is_free_preview=True,
        )
        base = f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/revisions/"
        listed = self.client.get(base)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data["items"]), 1)
        restored = self.client.post(
            base,
            {"revisionId": str(revision.id), "expectedUpdatedAt": chapter.updated_at.isoformat()},
            format="json",
        )
        self.assertEqual(restored.status_code, 200)
        self.assertEqual(restored.data["title"], "Previous title")
        self.assertEqual(restored.data["content"], "Previous body")
        self.assertEqual(chapter.revisions.count(), 2)

    def test_revision_restore_rejects_stale_chapter_version(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="stale-restore-author", pen_name="Stale Restore"
        )
        work = NexverseWork.objects.create(
            author=author, slug="stale-restore-work", title="Stale Restore"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="stale-restore-chapter",
            title="Current", content="Current body",
        )
        revision = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.writer, version_updated_at=chapter.updated_at,
            title="Old", summary="", content="Old body",
        )
        response = self.client.post(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/revisions/",
            {"revisionId": str(revision.id), "expectedUpdatedAt": "2000-01-01T00:00:00+00:00"},
            format="json",
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["code"], "CHAPTER_VERSION_CONFLICT")

    def test_unchanged_chapter_patch_does_not_create_revision(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="unchanged-author", pen_name="Unchanged Author"
        )
        work = NexverseWork.objects.create(
            author=author, slug="unchanged-work", title="Unchanged Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="unchanged-chapter",
            title="Same title", summary="Same summary", content="Same body",
        )
        version = chapter.updated_at.isoformat()
        response = self.client.patch(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/",
            {
                "title": chapter.title,
                "summary": chapter.summary,
                "content": chapter.content,
                "freePreview": chapter.is_free_preview,
                "expectedUpdatedAt": version,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(chapter.revisions.count(), 0)
        chapter.refresh_from_db()
        self.assertEqual(chapter.updated_at.isoformat(), version)

    def test_rejected_draft_can_restore_revision_and_returns_to_draft(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="rejected-restore-author", pen_name="Rejected Restore"
        )
        work = NexverseWork.objects.create(
            author=author, slug="rejected-restore-work", title="Rejected Restore",
            review_status=NexverseWork.ReviewStatus.REJECTED, review_note="Please revise",
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="rejected-restore-chapter",
            title="Current", content="Current body",
        )
        revision = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.writer, version_updated_at=chapter.updated_at,
            title="Previous", summary="", content="Previous body",
        )
        response = self.client.post(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/revisions/",
            {
                "revisionId": str(revision.id),
                "expectedUpdatedAt": chapter.updated_at.isoformat(),
            },
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        work.refresh_from_db()
        self.assertEqual(work.review_status, NexverseWork.ReviewStatus.DRAFT)
        self.assertEqual(work.review_note, "")

    def test_creator_revision_api_hides_soft_deleted_revisions(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="hidden-revision-author", pen_name="Hidden Revision"
        )
        work = NexverseWork.objects.create(
            author=author, slug="hidden-revision-work", title="Hidden Revision Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="hidden-revision-chapter",
            title="Current", content="Current body",
        )
        revision = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.writer, version_updated_at=chapter.updated_at,
            title="Archived", summary="", content="Archived body",
        )
        revision.soft_delete()
        endpoint = f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/revisions/"
        listed = self.client.get(endpoint)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["items"], [])
        restored = self.client.post(
            endpoint,
            {
                "revisionId": str(revision.id),
                "expectedUpdatedAt": chapter.updated_at.isoformat(),
            },
            format="json",
        )
        self.assertEqual(restored.status_code, 404)

    def test_creator_can_compare_two_chapter_revisions(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="compare-author", pen_name="Compare Author"
        )
        work = NexverseWork.objects.create(
            author=author, slug="compare-work", title="Compare Work"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="compare-chapter",
            title="Current", content="Current body",
        )
        before = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.writer, version_updated_at=chapter.updated_at,
            title="First title", summary="First summary",
            content="Opening line\nOld paragraph\nClosing line",
            is_free_preview=False,
        )
        after = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.writer, version_updated_at=chapter.updated_at,
            title="Second title", summary="First summary",
            content="Opening line\nNew paragraph\nClosing line\nExtra line",
            is_free_preview=True,
        )
        response = self.client.get(
            f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/revisions/compare/",
            {"beforeRevisionId": str(before.id), "afterRevisionId": str(after.id)},
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["fields"]["title"]["changed"])
        self.assertTrue(response.data["fields"]["freePreview"]["changed"])
        self.assertEqual(response.data["contentDiff"]["addedLines"], 2)
        self.assertEqual(response.data["contentDiff"]["removedLines"], 1)
        self.assertIn(
            "New paragraph",
            [row["text"] for row in response.data["contentDiff"]["rows"] if row["kind"] == "added"],
        )

    def test_revision_compare_rejects_invalid_same_and_foreign_revision_ids(self):
        author = NexverseAuthor.objects.create(
            user=self.writer, slug="compare-access-author", pen_name="Compare Access"
        )
        work = NexverseWork.objects.create(
            author=author, slug="compare-access-work", title="Compare Access"
        )
        chapter = NexverseChapter.objects.create(
            work=work, chapter_number=1, slug="compare-access-chapter",
            title="Current", content="Current body",
        )
        own = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.writer, version_updated_at=chapter.updated_at,
            title="Own", summary="", content="Own body",
        )
        foreign = NexverseChapterRevision.objects.create(
            chapter=chapter, created_by=self.other_user, version_updated_at=chapter.updated_at,
            title="Foreign", summary="", content="Foreign body",
        )
        endpoint = f"/api/v1/nexverse/creator/works/{work.id}/chapters/{chapter.id}/revisions/compare/"
        invalid = self.client.get(
            endpoint, {"beforeRevisionId": "not-a-uuid", "afterRevisionId": str(own.id)}
        )
        self.assertEqual(invalid.status_code, 400)
        same = self.client.get(
            endpoint, {"beforeRevisionId": str(own.id), "afterRevisionId": str(own.id)}
        )
        self.assertEqual(same.status_code, 400)
        hidden = self.client.get(
            endpoint, {"beforeRevisionId": str(own.id), "afterRevisionId": str(foreign.id)}
        )
        self.assertEqual(hidden.status_code, 404)
