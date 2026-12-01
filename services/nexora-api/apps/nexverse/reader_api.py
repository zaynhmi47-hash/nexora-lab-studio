from __future__ import annotations

from django.db import transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication

from .models import (
    NexverseBookmark,
    NexverseEntitlement,
    NexverseChapter,
    NexverseReadingProgress,
    NexverseReadingBookmark,
    NexverseDocumentReadingProgress,
    NexverseDocumentPageBookmark,
    NexverseUploadSession,
    NexversePurchase,
    NexverseWork,
)


def _readable_work_queryset():
    return NexverseWork.objects.filter(
        status__in=(NexverseWork.Status.PUBLISHED, NexverseWork.Status.COMPLETED),
        review_status=NexverseWork.ReviewStatus.APPROVED,
        visibility=NexverseWork.Visibility.PUBLIC,
    )


def _readable_progress_queryset(user):
    now = timezone.now()
    active_entitlement = (
        Q(
            chapter__entitlements__user=user,
            chapter__entitlements__status=NexverseEntitlement.Status.ACTIVE,
            chapter__entitlements__purchase__status=NexversePurchase.Status.PAID,
            chapter__entitlements__starts_at__lte=now,
            chapter__entitlements__deleted_at__isnull=True,
        )
        & (
            Q(chapter__entitlements__expires_at__isnull=True)
            | Q(chapter__entitlements__expires_at__gt=now)
        )
    )
    return (
        NexverseReadingProgress.objects.filter(
            chapter__status=NexverseChapter.Status.PUBLISHED,
            work__in=_readable_work_queryset(),
        )
        .filter(Q(chapter__is_free_preview=True) | active_entitlement)
        .distinct()
    )


def _progress_payload(progress):
    return {
        "workId": str(progress.work_id),
        "workSlug": progress.work.slug,
        "workTitle": progress.work.title,
        "chapterId": str(progress.chapter_id),
        "chapterNumber": progress.chapter.chapter_number,
        "chapterTitle": progress.chapter.title,
        "positionChars": progress.position_chars,
        "progressPercent": progress.progress_percent,
        "updatedAt": progress.updated_at.isoformat(),
    }


class NexverseReadingProgressListView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        progress_items = (
            _readable_progress_queryset(request.user)
            .filter(user=request.user)
            .select_related("work", "chapter")
            .order_by("-updated_at")[:100]
        )
        return Response({"items": [_progress_payload(item) for item in progress_items]})


class NexverseReadingProgressDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, work_id):
        work = get_object_or_404(_readable_work_queryset(), pk=work_id)
        progress = (
            _readable_progress_queryset(request.user)
            .filter(user=request.user, work=work)
            .select_related("work", "chapter")
            .first()
        )
        if progress is None:
            return Response({"item": None})
        return Response({"item": _progress_payload(progress)})

    def put(self, request, work_id):
        work = get_object_or_404(_readable_work_queryset(), pk=work_id)
        chapter_id = request.data.get("chapterId")
        try:
            position_chars = int(request.data.get("positionChars", 0))
            progress_percent = int(request.data.get("progressPercent", 0))
        except (TypeError, ValueError):
            return Response(
                {"detail": "positionChars and progressPercent must be integers."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if position_chars < 0 or not 0 <= progress_percent <= 100:
            return Response(
                {"detail": "Reading position must be non-negative and progress must be between 0 and 100."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        now = timezone.now()
        entitled_chapter = (
            Q(entitlements__user=request.user)
            & Q(entitlements__status=NexverseEntitlement.Status.ACTIVE)
            & Q(entitlements__purchase__status=NexversePurchase.Status.PAID)
            & Q(entitlements__starts_at__lte=now)
            & Q(entitlements__deleted_at__isnull=True)
            & (Q(entitlements__expires_at__isnull=True) | Q(entitlements__expires_at__gt=now))
        )
        chapter = get_object_or_404(
            NexverseChapter.objects.filter(
                work=work,
                status=NexverseChapter.Status.PUBLISHED,
            ).filter(Q(is_free_preview=True) | entitled_chapter).distinct(),
            pk=chapter_id,
        )
        if position_chars > len(chapter.content):
            return Response(
                {"detail": "positionChars cannot exceed the chapter content length."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            progress, _ = NexverseReadingProgress.objects.update_or_create(
                user=request.user,
                work=work,
                defaults={
                    "chapter": chapter,
                    "position_chars": position_chars,
                    "progress_percent": progress_percent,
                },
            )
        progress = NexverseReadingProgress.objects.select_related("work", "chapter").get(
            pk=progress.pk
        )
        return Response({"item": _progress_payload(progress)})


class NexverseBookmarkListView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        bookmarks = (
            NexverseBookmark.objects.filter(
                user=request.user,
                work__in=_readable_work_queryset(),
            )
            .select_related("work", "work__author")
            .order_by("-created_at")[:200]
        )
        return Response(
            {
                "items": [
                    {
                        "workId": str(item.work_id),
                        "workSlug": item.work.slug,
                        "title": item.work.title,
                        "author": item.work.author.pen_name,
                        "coverImageUrl": item.work.cover_image_url,
                        "genre": item.work.genre,
                        "bookmarkedAt": item.created_at.isoformat(),
                    }
                    for item in bookmarks
                ]
            }
        )


class NexverseBookmarkDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, work_id):
        work = get_object_or_404(_readable_work_queryset(), pk=work_id)
        _, created = NexverseBookmark.objects.get_or_create(user=request.user, work=work)
        return Response(
            {"bookmarked": True, "created": created, "workId": str(work.id)},
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )

    def delete(self, request, work_id):
        work = get_object_or_404(_readable_work_queryset(), pk=work_id)
        deleted, _ = NexverseBookmark.objects.filter(user=request.user, work=work).delete()
        return Response(
            {"bookmarked": False, "deleted": bool(deleted), "workId": str(work.id)}
        )


class NexverseReadingBookmarkListCreateView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        now = timezone.now()
        entitled = (
            Q(chapter__entitlements__user=request.user)
            & Q(chapter__entitlements__status=NexverseEntitlement.Status.ACTIVE)
            & Q(chapter__entitlements__purchase__status=NexversePurchase.Status.PAID)
            & Q(chapter__entitlements__starts_at__lte=now)
            & Q(chapter__entitlements__deleted_at__isnull=True)
            & (Q(chapter__entitlements__expires_at__isnull=True)
               | Q(chapter__entitlements__expires_at__gt=now))
        )
        items = (
            NexverseReadingBookmark.objects.filter(
                user=request.user,
                work__in=_readable_work_queryset(),
                chapter__status=NexverseChapter.Status.PUBLISHED,
            )
            .filter(Q(chapter__is_free_preview=True) | entitled)
            .select_related("work", "chapter")
            .order_by("-created_at")[:100]
        )
        return Response({"items": [{
            "id": str(item.id),
            "workId": str(item.work_id),
            "workSlug": item.work.slug,
            "workTitle": item.work.title,
            "chapterId": str(item.chapter_id),
            "chapterNumber": item.chapter.chapter_number,
            "chapterTitle": item.chapter.title,
            "positionChars": item.position_chars,
            "label": item.label,
            "createdAt": item.created_at.isoformat(),
        } for item in items]})

    def post(self, request):
        chapter_id = request.data.get("chapterId")
        label = request.data.get("label", "")
        try:
            position_chars = int(request.data.get("positionChars", 0))
        except (TypeError, ValueError):
            return Response(
                {"detail": "positionChars must be an integer."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if position_chars < 0 or not isinstance(label, str) or len(label) > 100:
            return Response(
                {"detail": "Bookmark position or label is invalid."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        now = timezone.now()
        entitled = (
            Q(entitlements__user=request.user)
            & Q(entitlements__status=NexverseEntitlement.Status.ACTIVE)
            & Q(entitlements__purchase__status=NexversePurchase.Status.PAID)
            & Q(entitlements__starts_at__lte=now)
            & Q(entitlements__deleted_at__isnull=True)
            & (Q(entitlements__expires_at__isnull=True)
               | Q(entitlements__expires_at__gt=now))
        )
        chapter = get_object_or_404(
            NexverseChapter.objects.filter(
                work__in=_readable_work_queryset(),
                status=NexverseChapter.Status.PUBLISHED,
            ).filter(Q(is_free_preview=True) | entitled).select_related("work").distinct(),
            pk=chapter_id,
        )
        if position_chars > len(chapter.content):
            return Response(
                {"detail": "positionChars cannot exceed the chapter content length."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        item = NexverseReadingBookmark.objects.create(
            user=request.user,
            work=chapter.work,
            chapter=chapter,
            position_chars=position_chars,
            label=label.strip(),
        )
        return Response(
            {"id": str(item.id), "createdAt": item.created_at.isoformat()},
            status=status.HTTP_201_CREATED,
        )


class NexverseReadingBookmarkDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request, bookmark_id):
        deleted, _ = NexverseReadingBookmark.objects.filter(
            pk=bookmark_id,
            user=request.user,
        ).delete()
        if not deleted:
            return Response({"detail": "Bookmark not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"deleted": True, "id": str(bookmark_id)})


def _parse_document_page_number(value):
    """Accept integer JSON values or digit-only strings; reject booleans and floats."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        normalized = value.strip()
        if normalized.isdecimal():
            try:
                return int(normalized)
            except ValueError:
                return None
    return None


def _document_page_count(document):
    metadata = document.processing_metadata if isinstance(document.processing_metadata, dict) else {}
    value = metadata.get("pageCount")
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 500:
        return None
    return value


def _readable_pdf_document(user, document_id):
    document = get_object_or_404(
        NexverseUploadSession.objects.filter(
            pk=document_id,
            work__in=_readable_work_queryset(),
            owner=F("work__author__user"),
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            content_type="application/pdf",
            is_published_source=True,
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            deleted_at__isnull=True,
        ).select_related("work"),
    )
    page_count = _document_page_count(document)
    if page_count is None:
        from rest_framework.exceptions import NotFound
        raise NotFound("PDF page metadata is unavailable.")

    chapters = list(
        document.work.chapters.filter(status=NexverseChapter.Status.PUBLISHED)
        .only("id", "is_free_preview")
    )
    if not chapters:
        from rest_framework.exceptions import NotFound
        raise NotFound("Published document is unavailable.")
    free_ids = {chapter.id for chapter in chapters if chapter.is_free_preview}
    now = timezone.now()
    entitled_ids = set(
        NexverseEntitlement.objects.filter(
            user=user,
            chapter__in=chapters,
            status=NexverseEntitlement.Status.ACTIVE,
            purchase__status=NexversePurchase.Status.PAID,
            starts_at__lte=now,
            deleted_at__isnull=True,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .values_list("chapter_id", flat=True)
    )
    if len(free_ids | entitled_ids) != len(chapters):
        from rest_framework.exceptions import PermissionDenied
        raise PermissionDenied("Full document access requires access to every published chapter.")
    return document, page_count


def _document_progress_payload(item):
    return {
        "documentId": str(item.document_id),
        "workId": str(item.work_id),
        "currentPage": item.current_page,
        "totalPages": item.total_pages,
        "progressPercent": item.progress_percent,
        "updatedAt": item.updated_at.isoformat(),
    }


class NexverseDocumentReadingProgressView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document, page_count = _readable_pdf_document(request.user, document_id)
        item = NexverseDocumentReadingProgress.objects.filter(
            user=request.user, document=document
        ).first()
        if item is None:
            return Response({"item": None, "totalPages": page_count, "staleProgress": False})
        if item.total_pages != page_count or item.current_page > page_count:
            return Response({"item": None, "totalPages": page_count, "staleProgress": True})
        return Response({
            "item": _document_progress_payload(item),
            "totalPages": page_count,
            "staleProgress": False,
        })

    def put(self, request, document_id):
        document, page_count = _readable_pdf_document(request.user, document_id)
        current_page = _parse_document_page_number(request.data.get("currentPage"))
        if current_page is None:
            return Response({"detail": "currentPage must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if not 1 <= current_page <= page_count:
            return Response(
                {"detail": "currentPage is outside the published PDF page range."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        percent = min(100, round(current_page / page_count * 100))
        with transaction.atomic():
            item, _ = NexverseDocumentReadingProgress.objects.update_or_create(
                user=request.user,
                document=document,
                defaults={
                    "work": document.work,
                    "current_page": current_page,
                    "total_pages": page_count,
                    "progress_percent": percent,
                },
            )
        return Response({"item": _document_progress_payload(item)})


class NexverseDocumentPageBookmarkListCreateView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document, page_count = _readable_pdf_document(request.user, document_id)
        items = NexverseDocumentPageBookmark.objects.filter(
            user=request.user,
            document=document,
            page_number__lte=page_count,
        ).order_by("page_number", "created_at")[:200]
        return Response({"items": [{
            "id": str(item.id),
            "documentId": str(item.document_id),
            "pageNumber": item.page_number,
            "label": item.label,
            "createdAt": item.created_at.isoformat(),
        } for item in items], "totalPages": page_count})

    def post(self, request, document_id):
        document, page_count = _readable_pdf_document(request.user, document_id)
        page_number = _parse_document_page_number(request.data.get("pageNumber"))
        label = request.data.get("label", "")
        if page_number is None:
            return Response({"detail": "pageNumber must be an integer."}, status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(label, str) or len(label) > 100:
            return Response({"detail": "Page number or label is invalid."}, status=status.HTTP_400_BAD_REQUEST)
        if not 1 <= page_number <= page_count:
            return Response({"detail": "pageNumber is outside the published PDF page range."}, status=status.HTTP_400_BAD_REQUEST)
        item, created = NexverseDocumentPageBookmark.objects.get_or_create(
            user=request.user,
            document=document,
            page_number=page_number,
            defaults={
                "work": document.work,
                "label": label.strip(),
            },
        )
        if not created and label.strip() and item.label != label.strip():
            item.label = label.strip()
            item.save(update_fields=("label", "updated_at"))
        return Response({
            "id": str(item.id),
            "documentId": str(item.document_id),
            "pageNumber": item.page_number,
            "label": item.label,
            "createdAt": item.created_at.isoformat(),
        }, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class NexverseDocumentPageBookmarkDetailView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def delete(self, request, bookmark_id):
        deleted, _ = NexverseDocumentPageBookmark.objects.filter(
            pk=bookmark_id, user=request.user
        ).delete()
        if not deleted:
            return Response({"detail": "Page bookmark not found."}, status=status.HTTP_404_NOT_FOUND)
        return Response({"deleted": True, "id": str(bookmark_id)})
