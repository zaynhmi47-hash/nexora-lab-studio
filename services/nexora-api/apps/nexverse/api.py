from datetime import timedelta

from django.core.paginator import EmptyPage, PageNotAnInteger, Paginator
from django.db.models import Count, F, Prefetch, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry

from .assets import NexverseUploadSession
from .models import NexverseChapter, NexverseEntitlement, NexversePurchase, NexverseWork
from .monetization import user_has_chapter_entitlement


def author_payload(author):
    return {
        "id": str(author.id),
        "slug": author.slug,
        "name": author.pen_name,
        "bio": author.bio,
        "avatarUrl": author.avatar_url,
        "verified": author.is_verified,
    }


def work_payload(work, include_chapters=False):
    chapter_count = getattr(work, "published_chapter_count", None)
    if chapter_count is None:
        chapter_count = work.chapters.filter(status=NexverseChapter.Status.PUBLISHED).count()

    payload = {
        "id": str(work.id),
        "slug": work.slug,
        "title": work.title,
        "synopsis": work.synopsis,
        "coverImageUrl": work.cover_image_url,
        "language": work.language_code,
        "genre": work.genre,
        "status": work.status,
        "contentRating": work.content_rating,
        "author": author_payload(work.author),
        "chapterCount": chapter_count,
        "viewCount": work.view_count,
        "publishedAt": work.published_at.isoformat() if work.published_at else None,
    }
    if include_chapters:
        payload["documentAvailable"] = getattr(work, "document_available", False)
        chapters = getattr(work, "published_chapters", None)
        if chapters is None:
            chapters = work.chapters.filter(status=NexverseChapter.Status.PUBLISHED)
        payload["chapters"] = [
            {
                "id": str(chapter.id),
                "number": chapter.chapter_number,
                "slug": chapter.slug,
                "title": chapter.title,
                "summary": chapter.summary,
                "freePreview": chapter.is_free_preview,
                "publishedAt": chapter.published_at.isoformat() if chapter.published_at else None,
            }
            for chapter in chapters
        ]
    return payload


class NexverseCatalogView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        queryset = NexverseWork.objects.filter(
            status__in=(NexverseWork.Status.PUBLISHED, NexverseWork.Status.COMPLETED),
            review_status=NexverseWork.ReviewStatus.APPROVED,
            visibility=NexverseWork.Visibility.PUBLIC,
        ).select_related("author").order_by("-published_at", "-created_at", "id").annotate(
            published_chapter_count=Count(
                "chapters", filter=Q(chapters__status=NexverseChapter.Status.PUBLISHED)
            )
        )
        query = request.query_params.get("q", "").strip()[:120]
        genre = request.query_params.get("genre", "").strip()[:64]
        language = request.query_params.get("language", "").strip()[:12]
        if query:
            queryset = queryset.filter(Q(title__icontains=query) | Q(author__pen_name__icontains=query))
        if genre:
            queryset = queryset.filter(genre__iexact=genre)
        if language:
            queryset = queryset.filter(language_code__iexact=language)

        try:
            page_number = max(1, int(request.query_params.get("page", "1")))
        except (TypeError, ValueError):
            page_number = 1
        try:
            page_size = min(30, max(1, int(request.query_params.get("page_size", "12"))))
        except (TypeError, ValueError):
            page_size = 12
        paginator = Paginator(queryset, page_size)
        try:
            page = paginator.page(page_number)
        except (EmptyPage, PageNotAnInteger):
            page = paginator.page(paginator.num_pages or 1)

        return Response({
            "items": [work_payload(work) for work in page.object_list],
            "pagination": {
                "page": page.number,
                "pageSize": page_size,
                "totalItems": paginator.count,
                "totalPages": paginator.num_pages,
                "hasNext": page.has_next(),
                "hasPrevious": page.has_previous(),
            },
        })


class NexverseWorkDetailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request, work_slug):
        work = get_object_or_404(
            NexverseWork.objects.select_related("author")
            .annotate(
                published_chapter_count=Count(
                    "chapters", filter=Q(chapters__status=NexverseChapter.Status.PUBLISHED)
                )
            )
            .prefetch_related(
                Prefetch(
                    "chapters",
                    queryset=NexverseChapter.objects.filter(status=NexverseChapter.Status.PUBLISHED),
                    to_attr="published_chapters",
                )
            ),
            slug=work_slug,
            status__in=(NexverseWork.Status.PUBLISHED, NexverseWork.Status.COMPLETED),
            review_status=NexverseWork.ReviewStatus.APPROVED,
            visibility=NexverseWork.Visibility.PUBLIC,
        )
        work.document_available = NexverseUploadSession.objects.filter(
            work=work,
            owner=work.author.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            content_type__in=("application/pdf", "application/epub+zip"),
            is_published_source=True,
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            deleted_at__isnull=True,
        ).exists()
        NexverseWork.objects.filter(pk=work.pk).update(view_count=F("view_count") + 1)
        work.view_count += 1
        return Response(work_payload(work, include_chapters=True))


class NexverseChapterContentView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = [FirebaseIdentityAuthentication]

    def get(self, request, work_slug, chapter_id):
        chapter = get_object_or_404(
            NexverseChapter.objects.select_related("work"),
            pk=chapter_id,
            work__slug=work_slug,
            work__status__in=(NexverseWork.Status.PUBLISHED, NexverseWork.Status.COMPLETED),
            work__review_status=NexverseWork.ReviewStatus.APPROVED,
            work__visibility=NexverseWork.Visibility.PUBLIC,
            status=NexverseChapter.Status.PUBLISHED,
        )
        if not chapter.is_free_preview and not user_has_chapter_entitlement(request.user, chapter):
            return Response(
                {
                    "code": "ENTITLEMENT_REQUIRED",
                    "detail": "This chapter requires an active Nexverse entitlement.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )
        return Response({
            "id": str(chapter.id),
            "workSlug": chapter.work.slug,
            "number": chapter.chapter_number,
            "title": chapter.title,
            "content": chapter.content,
            "freePreview": chapter.is_free_preview,
        })


class NexversePublishedDocumentView(APIView):
    """Issue a short-lived document URL only when every published chapter is readable."""

    permission_classes = [AllowAny]
    authentication_classes = [FirebaseIdentityAuthentication]

    def get(self, request, work_slug):
        work = get_object_or_404(
            NexverseWork.objects.filter(
                status__in=(NexverseWork.Status.PUBLISHED, NexverseWork.Status.COMPLETED),
                review_status=NexverseWork.ReviewStatus.APPROVED,
                visibility=NexverseWork.Visibility.PUBLIC,
            ),
            slug=work_slug,
        )
        document = NexverseUploadSession.objects.filter(
            work=work,
            owner=work.author.user,
            asset_type=NexverseUploadSession.AssetType.MANUSCRIPT,
            content_type__in=("application/pdf", "application/epub+zip"),
            is_published_source=True,
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            deleted_at__isnull=True,
        ).order_by("-processed_at", "-created_at").first()
        if document is None:
            return Response(
                {"detail": "Published document is unavailable.", "code": "DOCUMENT_UNAVAILABLE"},
                status=status.HTTP_404_NOT_FOUND,
            )

        chapters = list(work.chapters.filter(status=NexverseChapter.Status.PUBLISHED).only("id", "is_free_preview"))
        if not chapters:
            return Response(
                {"detail": "Published document is unavailable.", "code": "DOCUMENT_UNAVAILABLE"},
                status=status.HTTP_404_NOT_FOUND,
            )
        free_chapter_ids = {chapter.id for chapter in chapters if chapter.is_free_preview}
        readable_ids = set(free_chapter_ids)
        if getattr(request.user, "is_authenticated", False):
            now = timezone.now()
            readable_ids.update(
                NexverseEntitlement.objects.filter(
                    user=request.user,
                    chapter__in=chapters,
                    status=NexverseEntitlement.Status.ACTIVE,
                    purchase__status=NexversePurchase.Status.PAID,
                    starts_at__lte=now,
                    deleted_at__isnull=True,
                ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
                .values_list("chapter_id", flat=True)
            )
        if len(readable_ids) != len(chapters):
            return Response(
                {"detail": "Full document access requires access to every published chapter.", "code": "DOCUMENT_ENTITLEMENT_REQUIRED"},
                status=status.HTTP_403_FORBIDDEN,
            )

        reference = ObjectReference(
            namespace="nexverse",
            key=document.storage_path.removeprefix("nexverse/"),
        )
        expires_at = timezone.now() + timedelta(minutes=5)
        try:
            storage = FirebaseProviderRegistry().storage()
            if not storage.exists(reference):
                return Response(
                    {"detail": "Published document is unavailable.", "code": "DOCUMENT_UNAVAILABLE"},
                    status=status.HTTP_404_NOT_FOUND,
                )
            access = storage.create_access_reference(reference, expires_at=expires_at)
        except Exception:
            return Response(
                {"detail": "Document delivery is temporarily unavailable.", "code": "DOCUMENT_DELIVERY_UNAVAILABLE"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not access.url:
            return Response(
                {"detail": "Document delivery is temporarily unavailable.", "code": "DOCUMENT_DELIVERY_UNAVAILABLE"},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        metadata = document.processing_metadata if isinstance(document.processing_metadata, dict) else {}
        raw_page_count = metadata.get("pageCount")
        page_count = (
            raw_page_count
            if isinstance(raw_page_count, int) and not isinstance(raw_page_count, bool)
            and 1 <= raw_page_count <= 500 and document.content_type == "application/pdf"
            else None
        )
        raw_title = metadata.get("title")
        document_title = raw_title.strip()[:255] if isinstance(raw_title, str) else ""
        response = Response({
            "documentId": str(document.id),
            "url": access.url,
            "filename": document.original_filename,
            "contentType": document.content_type,
            "format": "PDF" if document.content_type == "application/pdf" else "EPUB",
            "title": document_title,
            "pageCount": page_count,
            "sizeBytes": document.uploaded_size_bytes or document.expected_size_bytes,
            "expiresAt": expires_at.isoformat(),
            "expiresInSeconds": 300,
        })
        response["Cache-Control"] = "private, no-store"
        response["Pragma"] = "no-cache"
        return response
