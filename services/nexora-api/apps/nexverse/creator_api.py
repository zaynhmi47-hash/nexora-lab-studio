from __future__ import annotations

import re
from uuid import uuid4

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.text import slugify
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication

from .models import NexverseAuthor, NexverseChapter, NexverseChapterPrice, NexverseChapterRevision, NexverseWork


def _author_for(user):
    return NexverseAuthor.objects.filter(user=user).first()


def _work_payload(work, include_chapters=False):
    data = {
        "id": str(work.id),
        "slug": work.slug,
        "title": work.title,
        "synopsis": work.synopsis,
        "coverImageUrl": work.cover_image_url,
        "language": work.language_code,
        "genre": work.genre,
        "visibility": work.visibility,
        "contentRating": work.content_rating,
        "publicationStatus": work.status,
        "reviewStatus": work.review_status,
        "reviewNote": work.review_note,
        "submittedAt": work.submitted_at.isoformat() if work.submitted_at else None,
        "createdAt": work.created_at.isoformat(),
        "updatedAt": work.updated_at.isoformat(),
    }
    if include_chapters:
        data["chapters"] = [_chapter_payload(chapter) for chapter in work.chapters.all()]
    return data


def _chapter_payload(chapter):
    return {
        "id": str(chapter.id),
        "number": chapter.chapter_number,
        "slug": chapter.slug,
        "title": chapter.title,
        "summary": chapter.summary,
        "content": chapter.content,
        "freePreview": chapter.is_free_preview,
        "status": chapter.status,
        "publishedAt": chapter.published_at.isoformat() if chapter.published_at else None,
        "updatedAt": chapter.updated_at.isoformat(),
    }


def _owned_work(user, work_id):
    return NexverseWork.objects.filter(author__user=user, pk=work_id).first()


def _is_published_or_approved(work):
    return (
        work.review_status == NexverseWork.ReviewStatus.APPROVED
        or work.status in (NexverseWork.Status.PUBLISHED, NexverseWork.Status.COMPLETED)
    )


class NexverseCreatorProfileView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        author = _author_for(request.user)
        if author is None:
            return Response({"isCreator": False})
        return Response({
            "isCreator": True,
            "id": str(author.id),
            "slug": author.slug,
            "penName": author.pen_name,
            "bio": author.bio,
            "avatarUrl": author.avatar_url,
            "verified": author.is_verified,
        })

    def post(self, request):
        pen_name = str(request.data.get("penName", "")).strip()
        if not pen_name or len(pen_name) > 160:
            return Response({"detail": "penName is required and must be at most 160 characters."}, status=400)
        if _author_for(request.user):
            return Response({"detail": "Creator profile already exists."}, status=409)
        base_slug = slugify(pen_name)[:80] or "creator"
        with transaction.atomic():
            slug = f"{base_slug}-{uuid4().hex[:8]}"
            author = NexverseAuthor.objects.create(
                user=request.user,
                slug=slug,
                pen_name=pen_name,
                bio=str(request.data.get("bio", ""))[:5000],
                avatar_url=str(request.data.get("avatarUrl", ""))[:2048],
            )
        return Response({
            "isCreator": True,
            "id": str(author.id),
            "slug": author.slug,
            "penName": author.pen_name,
            "bio": author.bio,
            "avatarUrl": author.avatar_url,
            "verified": author.is_verified,
        }, status=status.HTTP_201_CREATED)


class NexverseCreatorWorkListView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        author = _author_for(request.user)
        if author is None:
            return Response({"detail": "Create a creator profile first."}, status=409)
        works = NexverseWork.objects.filter(author=author).order_by("-updated_at")
        return Response({"items": [_work_payload(work) for work in works]})

    def post(self, request):
        author = _author_for(request.user)
        if author is None:
            return Response({"detail": "Create a creator profile first."}, status=409)
        title = str(request.data.get("title", "")).strip()
        if not title or len(title) > 255:
            return Response({"detail": "title is required and must be at most 255 characters."}, status=400)
        slug = f"{slugify(title)[:140] or 'work'}-{uuid4().hex[:8]}"
        work = NexverseWork.objects.create(
            author=author,
            slug=slug,
            title=title,
            synopsis=str(request.data.get("synopsis", ""))[:20000],
            cover_image_url=str(request.data.get("coverImageUrl", ""))[:2048],
            language_code=str(request.data.get("language", "id"))[:12],
            genre=str(request.data.get("genre", ""))[:64],
            content_rating=str(request.data.get("contentRating", "general"))[:16],
            visibility=request.data.get("visibility", NexverseWork.Visibility.PUBLIC)
            if request.data.get("visibility") in NexverseWork.Visibility.values
            else NexverseWork.Visibility.PUBLIC,
        )
        return Response(_work_payload(work, include_chapters=True), status=201)


class NexverseCreatorWorkDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, work_id):
        work = _owned_work(request.user, work_id)
        if work is None:
            return Response({"detail": "Work not found."}, status=404)
        return Response(_work_payload(work, include_chapters=True))

    def patch(self, request, work_id):
        work = _owned_work(request.user, work_id)
        if work is None:
            return Response({"detail": "Work not found."}, status=404)
        if work.review_status == NexverseWork.ReviewStatus.SUBMITTED:
            return Response({"detail": "A submitted work cannot be edited until review is complete."}, status=409)
        if _is_published_or_approved(work):
            return Response({"detail": "Published works are locked. A revision workflow is required before editing."}, status=409)
        fields = {
            "title": ("title", 255),
            "synopsis": ("synopsis", 20000),
            "coverImageUrl": ("cover_image_url", 2048),
            "language": ("language_code", 12),
            "genre": ("genre", 64),
            "contentRating": ("content_rating", 16),
        }
        for input_key, (model_field, max_length) in fields.items():
            if input_key in request.data:
                value = str(request.data[input_key]).strip()
                if len(value) > max_length or (input_key == "title" and not value):
                    return Response({"detail": f"Invalid {input_key}."}, status=400)
                setattr(work, model_field, value)
        if "visibility" in request.data and request.data["visibility"] in NexverseWork.Visibility.values:
            work.visibility = request.data["visibility"]
        if work.review_status == NexverseWork.ReviewStatus.REJECTED:
            work.review_status = NexverseWork.ReviewStatus.DRAFT
            work.review_note = ""
            work.reviewed_at = None
        work.save()
        return Response(_work_payload(work, include_chapters=True))


class NexverseCreatorChapterListView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, work_id):
        work = _owned_work(request.user, work_id)
        if work is None:
            return Response({"detail": "Work not found."}, status=404)
        return Response({"items": [_chapter_payload(chapter) for chapter in work.chapters.all()]})

    def post(self, request, work_id):
        work = _owned_work(request.user, work_id)
        if work is None:
            return Response({"detail": "Work not found."}, status=404)
        if work.review_status == NexverseWork.ReviewStatus.SUBMITTED:
            return Response({"detail": "A submitted work cannot be edited until review is complete."}, status=409)
        if _is_published_or_approved(work):
            return Response({"detail": "Published works are locked. A revision workflow is required before editing."}, status=409)
        try:
            number = int(request.data.get("number"))
        except (TypeError, ValueError):
            return Response({"detail": "number must be a positive integer."}, status=400)
        title = str(request.data.get("title", "")).strip()
        content = str(request.data.get("content", ""))
        if number < 1 or not title or len(title) > 255 or not content or len(content) > 500000:
            return Response({"detail": "Valid number, title, and content are required."}, status=400)
        chapter_slug = f"{slugify(title)[:140] or 'chapter'}-{uuid4().hex[:8]}"
        free_preview = request.data.get("freePreview", False)
        if not isinstance(free_preview, bool):
            return Response({"detail": "freePreview must be a boolean."}, status=400)
        try:
            chapter = NexverseChapter.objects.create(
                work=work,
                chapter_number=number,
                slug=chapter_slug,
                title=title,
                summary=str(request.data.get("summary", ""))[:500],
                content=content,
                is_free_preview=free_preview,
            )
        except IntegrityError:
            return Response({"detail": "Chapter number already exists for this work."}, status=409)
        if work.review_status == NexverseWork.ReviewStatus.REJECTED:
            work.review_status = NexverseWork.ReviewStatus.DRAFT
            work.review_note = ""
            work.reviewed_at = None
            work.save(update_fields=("review_status", "review_note", "reviewed_at", "updated_at"))
        return Response(_chapter_payload(chapter), status=201)


class NexverseCreatorChapterDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def patch(self, request, work_id, chapter_id):
        expected_updated_at = request.data.get("expectedUpdatedAt")
        if expected_updated_at is not None and not isinstance(expected_updated_at, str):
            return Response({"detail": "expectedUpdatedAt must be an ISO timestamp."}, status=400)

        with transaction.atomic():
            work = NexverseWork.objects.select_for_update().filter(
                author__user=request.user, pk=work_id
            ).first()
            if work is None:
                return Response({"detail": "Work not found."}, status=404)
            if work.review_status == NexverseWork.ReviewStatus.SUBMITTED:
                return Response({"detail": "A submitted work cannot be edited until review is complete."}, status=409)
            if _is_published_or_approved(work):
                return Response({"detail": "Published works are locked. A revision workflow is required before editing."}, status=409)
            chapter = work.chapters.select_for_update().filter(pk=chapter_id).first()
            if chapter is None:
                return Response({"detail": "Chapter not found."}, status=404)

            current_version = chapter.updated_at.isoformat()
            if expected_updated_at is not None and expected_updated_at != current_version:
                return Response({
                    "detail": "This chapter changed after it was loaded. Reload the server version before saving again.",
                    "code": "CHAPTER_VERSION_CONFLICT",
                    "currentUpdatedAt": current_version,
                }, status=409)

            previous_values = {
                "title": chapter.title,
                "summary": chapter.summary,
                "content": chapter.content,
                "is_free_preview": chapter.is_free_preview,
            }
            fields = {"title": (255, False), "summary": (500, True), "content": (500000, False)}
            for key, (limit, allow_empty) in fields.items():
                if key in request.data:
                    value = str(request.data[key])
                    if len(value) > limit or (not allow_empty and not value.strip()):
                        return Response({"detail": f"Invalid {key}."}, status=400)
                    setattr(chapter, key, value)
            if "freePreview" in request.data:
                if not isinstance(request.data["freePreview"], bool):
                    return Response({"detail": "freePreview must be a boolean."}, status=400)
                chapter.is_free_preview = request.data["freePreview"]

            changed_fields = [
                field for field, previous in previous_values.items()
                if getattr(chapter, field) != previous
            ]
            if changed_fields:
                NexverseChapterRevision.objects.create(
                    chapter=chapter,
                    created_by=request.user,
                    version_updated_at=chapter.updated_at,
                    title=previous_values["title"],
                    summary=previous_values["summary"],
                    content=previous_values["content"],
                    is_free_preview=previous_values["is_free_preview"],
                )
                chapter.save()
                if work.review_status == NexverseWork.ReviewStatus.REJECTED:
                    work.review_status = NexverseWork.ReviewStatus.DRAFT
                    work.review_note = ""
                    work.reviewed_at = None
                    work.save(update_fields=("review_status", "review_note", "reviewed_at", "updated_at"))
        return Response(_chapter_payload(chapter))


class NexverseSubmitWorkView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, work_id):
        work = _owned_work(request.user, work_id)
        if work is None:
            return Response({"detail": "Work not found."}, status=404)
        if work.review_status == NexverseWork.ReviewStatus.SUBMITTED:
            return Response({"detail": "Work is already awaiting review."}, status=409)
        if _is_published_or_approved(work):
            return Response({"detail": "Published works cannot be resubmitted. Use the revision workflow."}, status=409)
        if not work.title.strip() or not work.synopsis.strip():
            return Response({"detail": "Add a title and synopsis before submitting."}, status=400)
        if not work.chapters.exists():
            return Response({"detail": "Add at least one chapter before submitting."}, status=400)
        work.review_status = NexverseWork.ReviewStatus.SUBMITTED
        work.submitted_at = timezone.now()
        work.reviewed_at = None
        work.review_note = ""
        work.save(update_fields=("review_status", "submitted_at", "reviewed_at", "review_note", "updated_at"))
        return Response(_work_payload(work), status=202)



class NexverseCreatorChapterPriceView(APIView):
    """Creator-managed chapter price; purchase intents retain immutable price snapshots."""

    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def _chapter(self, request, work_id, chapter_id):
        return (
            NexverseChapter.objects.select_related("work", "work__author")
            .filter(pk=chapter_id, work_id=work_id, work__author__user=request.user)
            .first()
        )

    def get(self, request, work_id, chapter_id):
        chapter = self._chapter(request, work_id, chapter_id)
        if chapter is None:
            return Response({"detail": "Chapter not found."}, status=404)
        price = NexverseChapterPrice.objects.filter(
            chapter=chapter, deleted_at__isnull=True
        ).first()
        if price is None:
            return Response({"isPriced": False, "price": None})
        return Response({
            "isPriced": price.is_active,
            "price": {
                "currency": price.currency,
                "amountMinor": price.amount_minor,
                "isActive": price.is_active,
            },
        })

    def put(self, request, work_id, chapter_id):
        chapter = self._chapter(request, work_id, chapter_id)
        if chapter is None:
            return Response({"detail": "Chapter not found."}, status=404)
        if chapter.is_free_preview:
            return Response({"detail": "Free-preview chapters cannot have a paid price."}, status=409)

        amount = request.data.get("amountMinor")
        currency = str(request.data.get("currency", "IDR")).strip().upper()
        if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0 or amount > 10_000_000_000:
            return Response({"detail": "amountMinor must be a positive integer within the supported limit."}, status=400)
        if not re.fullmatch(r"[A-Z]{3}", currency):
            return Response({"detail": "currency must be a three-letter uppercase currency code."}, status=400)

        with transaction.atomic():
            chapter = NexverseChapter.objects.select_for_update().get(pk=chapter.pk)
            price, _ = NexverseChapterPrice.objects.select_for_update().get_or_create(
                chapter=chapter,
                defaults={"currency": currency, "amount_minor": amount, "is_active": True},
            )
            price.currency = currency
            price.amount_minor = amount
            price.is_active = True
            price.deleted_at = None
            price.save(update_fields=("currency", "amount_minor", "is_active", "deleted_at", "updated_at"))

        return Response({
            "isPriced": True,
            "price": {
                "currency": price.currency,
                "amountMinor": price.amount_minor,
                "isActive": price.is_active,
            },
        })

    def delete(self, request, work_id, chapter_id):
        chapter = self._chapter(request, work_id, chapter_id)
        if chapter is None:
            return Response({"detail": "Chapter not found."}, status=404)
        updated = NexverseChapterPrice.objects.filter(
            chapter=chapter, deleted_at__isnull=True, is_active=True
        ).update(is_active=False, updated_at=timezone.now())
        return Response({"isPriced": False, "deactivated": bool(updated)})


class NexverseCreatorChapterOrderView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def put(self, request, work_id):
        chapter_ids = request.data.get("chapterIds")
        if not isinstance(chapter_ids, list) or not chapter_ids or len(chapter_ids) > 500:
            return Response({"detail": "chapterIds must contain between 1 and 500 chapter IDs."}, status=400)
        if any(not isinstance(value, str) for value in chapter_ids) or len(set(chapter_ids)) != len(chapter_ids):
            return Response({"detail": "chapterIds must be unique string IDs."}, status=400)

        with transaction.atomic():
            work = NexverseWork.objects.select_for_update().filter(
                pk=work_id, author__user=request.user
            ).first()
            if work is None:
                return Response({"detail": "Work not found."}, status=404)
            if work.status != NexverseWork.Status.DRAFT or work.review_status not in (
                NexverseWork.ReviewStatus.DRAFT, NexverseWork.ReviewStatus.REJECTED
            ):
                return Response({"detail": "Chapter order can only change while the work is an editable draft."}, status=409)

            chapters = list(work.chapters.select_for_update().order_by("chapter_number"))
            existing_ids = {str(chapter.id) for chapter in chapters}
            if set(chapter_ids) != existing_ids:
                return Response({"detail": "chapterIds must include every chapter in this work exactly once."}, status=400)
            if any(chapter.status != NexverseChapter.Status.DRAFT for chapter in chapters):
                return Response({"detail": "Published chapters cannot be reordered."}, status=409)

            by_id = {str(chapter.id): chapter for chapter in chapters}
            temporary_start = max((chapter.chapter_number for chapter in chapters), default=0) + len(chapters) + 1
            for index, chapter_id in enumerate(chapter_ids):
                NexverseChapter.objects.filter(pk=by_id[chapter_id].pk).update(
                    chapter_number=temporary_start + index
                )
            for index, chapter_id in enumerate(chapter_ids, start=1):
                NexverseChapter.objects.filter(pk=by_id[chapter_id].pk).update(
                    chapter_number=index, updated_at=timezone.now()
                )

            ordered = list(work.chapters.order_by("chapter_number"))
        return Response({"items": [_chapter_payload(chapter) for chapter in ordered]})
