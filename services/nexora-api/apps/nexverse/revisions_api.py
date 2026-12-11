from __future__ import annotations

import difflib
import uuid

from django.db import transaction
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication
from .models import NexverseChapter, NexverseChapterRevision, NexverseWork


def _revision_payload(revision):
    return {
        "id": str(revision.id),
        "createdAt": revision.created_at.isoformat(),
        "versionUpdatedAt": revision.version_updated_at.isoformat(),
        "title": revision.title,
        "summary": revision.summary,
        "content": revision.content,
        "freePreview": revision.is_free_preview,
    }


class NexverseCreatorChapterRevisionView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def _chapter(self, request, work_id, chapter_id):
        return NexverseChapter.objects.select_related("work").filter(
            pk=chapter_id, work_id=work_id, work__author__user=request.user
        ).first()

    def get(self, request, work_id, chapter_id):
        chapter = self._chapter(request, work_id, chapter_id)
        if chapter is None:
            return Response({"detail": "Chapter not found."}, status=404)
        revisions = chapter.revisions.active().filter(created_by=request.user)[:50]
        return Response({"items": [_revision_payload(item) for item in revisions]})

    def post(self, request, work_id, chapter_id):
        revision_id = request.data.get("revisionId")
        expected_updated_at = request.data.get("expectedUpdatedAt")
        if not isinstance(revision_id, str) or not isinstance(expected_updated_at, str):
            return Response({"detail": "revisionId and expectedUpdatedAt are required."}, status=400)

        with transaction.atomic():
            work = NexverseWork.objects.select_for_update().filter(
                pk=work_id, author__user=request.user
            ).first()
            if work is None:
                return Response({"detail": "Work not found."}, status=404)
            if work.review_status not in (
                NexverseWork.ReviewStatus.DRAFT, NexverseWork.ReviewStatus.REJECTED
            ) or work.status != NexverseWork.Status.DRAFT:
                return Response({"detail": "Only editable draft works can restore revisions."}, status=409)
            chapter = NexverseChapter.objects.select_for_update().filter(
                pk=chapter_id, work=work
            ).first()
            if chapter is None:
                return Response({"detail": "Chapter not found."}, status=404)
            if chapter.updated_at.isoformat() != expected_updated_at:
                return Response({
                    "detail": "Chapter changed since it was loaded.",
                    "code": "CHAPTER_VERSION_CONFLICT",
                    "currentUpdatedAt": chapter.updated_at.isoformat(),
                }, status=409)
            revision = chapter.revisions.active().filter(
                pk=revision_id, created_by=request.user
            ).first()
            if revision is None:
                return Response({"detail": "Revision not found."}, status=404)

            NexverseChapterRevision.objects.create(
                chapter=chapter,
                created_by=request.user,
                version_updated_at=chapter.updated_at,
                title=chapter.title,
                summary=chapter.summary,
                content=chapter.content,
                is_free_preview=chapter.is_free_preview,
            )
            chapter.title = revision.title
            chapter.summary = revision.summary
            chapter.content = revision.content
            chapter.is_free_preview = revision.is_free_preview
            chapter.updated_at = timezone.now()
            chapter.save(update_fields=(
                "title", "summary", "content", "is_free_preview", "updated_at"
            ))
            if work.review_status == NexverseWork.ReviewStatus.REJECTED:
                work.review_status = NexverseWork.ReviewStatus.DRAFT
                work.review_note = ""
                work.reviewed_at = None
                work.save(update_fields=(
                    "review_status", "review_note", "reviewed_at", "updated_at"
                ))

        return Response({
            "id": str(chapter.id),
            "title": chapter.title,
            "summary": chapter.summary,
            "content": chapter.content,
            "freePreview": chapter.is_free_preview,
            "updatedAt": chapter.updated_at.isoformat(),
        })


class NexverseCreatorChapterRevisionCompareView(NexverseCreatorChapterRevisionView):
    """Compare two active snapshots owned by the authenticated chapter creator."""

    def get(self, request, work_id, chapter_id):
        chapter = self._chapter(request, work_id, chapter_id)
        if chapter is None:
            return Response({"detail": "Chapter not found."}, status=404)

        before_id = request.query_params.get("beforeRevisionId", "")
        after_id = request.query_params.get("afterRevisionId", "")
        try:
            before_uuid = uuid.UUID(before_id)
            after_uuid = uuid.UUID(after_id)
        except (ValueError, TypeError, AttributeError):
            return Response(
                {"detail": "Valid beforeRevisionId and afterRevisionId are required."},
                status=400,
            )
        if before_uuid == after_uuid:
            return Response(
                {"detail": "Choose two different revisions to compare."}, status=400
            )

        revisions = {
            str(item.id): item
            for item in chapter.revisions.active().filter(
                pk__in=(before_uuid, after_uuid), created_by=request.user
            )
        }
        before = revisions.get(str(before_uuid))
        after = revisions.get(str(after_uuid))
        if before is None or after is None:
            return Response({"detail": "One or both revisions were not found."}, status=404)

        before_lines = before.content.splitlines()
        after_lines = after.content.splitlines()
        if (
            len(before.content) > 100_000
            or len(after.content) > 100_000
            or len(before_lines) > 2_000
            or len(after_lines) > 2_000
        ):
            return Response(
                {"detail": "These revisions are too large for an inline comparison."},
                status=413,
            )

        matcher = difflib.SequenceMatcher(
            None, before_lines, after_lines, autojunk=True
        )
        diff_rows = []
        added = 0
        removed = 0
        for group in matcher.get_grouped_opcodes(3):
            for tag, i1, i2, j1, j2 in group:
                if tag == "equal":
                    for offset in range(i2 - i1):
                        diff_rows.append({
                            "kind": "context",
                            "text": before_lines[i1 + offset],
                            "beforeLine": i1 + offset + 1,
                            "afterLine": j1 + offset + 1,
                        })
                else:
                    if tag in ("replace", "delete"):
                        removed += i2 - i1
                        for index in range(i1, i2):
                            diff_rows.append({
                                "kind": "removed",
                                "text": before_lines[index],
                                "beforeLine": index + 1,
                                "afterLine": None,
                            })
                    if tag in ("replace", "insert"):
                        added += j2 - j1
                        for index in range(j1, j2):
                            diff_rows.append({
                                "kind": "added",
                                "text": after_lines[index],
                                "beforeLine": None,
                                "afterLine": index + 1,
                            })

        return Response({
            "before": _revision_payload(before),
            "after": _revision_payload(after),
            "fields": {
                "title": {"before": before.title, "after": after.title, "changed": before.title != after.title},
                "summary": {"before": before.summary, "after": after.summary, "changed": before.summary != after.summary},
                "freePreview": {"before": before.is_free_preview, "after": after.is_free_preview, "changed": before.is_free_preview != after.is_free_preview},
            },
            "contentDiff": {
                "addedLines": added,
                "removedLines": removed,
                "rows": diff_rows[:800],
                "truncated": len(diff_rows) > 800,
            },
        })
