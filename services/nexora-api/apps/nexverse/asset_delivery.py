from __future__ import annotations

from datetime import timedelta

from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry

from .assets import NexverseUploadSession


PREVIEW_URL_TTL = timedelta(minutes=5)
PREVIEWABLE_CONTENT_TYPES = {
    "application/pdf",
    "image/jpeg",
    "image/png",
    "image/webp",
}


class NexverseCreatorAssetPreviewView(APIView):
    """Issue a short-lived Storage URL only for a creator's clean, ready asset."""

    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        session = NexverseUploadSession.objects.filter(
            pk=session_id,
            owner=request.user,
            work__author__user=request.user,
            status=NexverseUploadSession.Status.READY,
            malware_scan_status=NexverseUploadSession.MalwareScanStatus.CLEAN,
            deleted_at__isnull=True,
        ).select_related("work").first()
        if session is None:
            return Response(
                {"detail": "Asset is unavailable for preview.", "code": "ASSET_PREVIEW_UNAVAILABLE"},
                status=404,
            )
        if session.content_type not in PREVIEWABLE_CONTENT_TYPES:
            return Response(
                {"detail": "This file type does not support inline preview.", "code": "ASSET_PREVIEW_UNSUPPORTED"},
                status=415,
            )

        reference = ObjectReference(
            namespace="nexverse",
            key=session.storage_path.removeprefix("nexverse/"),
        )
        expires_at = timezone.now() + PREVIEW_URL_TTL
        try:
            storage = FirebaseProviderRegistry().storage()
            if not storage.exists(reference):
                return Response(
                    {"detail": "Asset is unavailable for preview.", "code": "ASSET_PREVIEW_UNAVAILABLE"},
                    status=404,
                )
            access = storage.create_access_reference(
                reference,
                expires_at=expires_at,
            )
        except Exception:
            return Response(
                {"detail": "Asset preview is temporarily unavailable.", "code": "ASSET_PREVIEW_UNAVAILABLE"},
                status=503,
            )
        if not access.url:
            return Response(
                {"detail": "Asset preview is temporarily unavailable.", "code": "ASSET_PREVIEW_UNAVAILABLE"},
                status=503,
            )

        response = Response({
            "url": access.url,
            "filename": session.original_filename,
            "contentType": session.content_type,
            "expiresAt": expires_at.isoformat(),
            "expiresInSeconds": int(PREVIEW_URL_TTL.total_seconds()),
        })
        response["Cache-Control"] = "private, no-store"
        response["Pragma"] = "no-cache"
        return response
