from __future__ import annotations

import hashlib
import re
from datetime import timedelta
from pathlib import PurePath
from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.identity.authentication import FirebaseIdentityAuthentication
from apps.control_plane.audit import ControlPlaneAuditEventType, record_control_plane_audit
from infrastructure.common.types import ObjectReference
from infrastructure.firebase.registry import FirebaseProviderRegistry

from infrastructure.firebase.providers.resumable_storage import (
    CHUNK_ALIGNMENT_BYTES,
    DEFAULT_CHUNK_SIZE_BYTES,
    GoogleCloudResumableUploadTransport,
    ResumableUploadConflict,
    ResumableUploadProviderError,
)

from .assets import NexverseUploadSession
from .models import NexverseAssetProcessingJob, NexverseWork


MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_ACTIVE_UPLOADS = 5
MAX_LIBRARY_ITEMS = 100
COMPLETION_VERIFICATION_LEASE = timedelta(minutes=10)
ALLOWED_ASSETS = {
    NexverseUploadSession.AssetType.MANUSCRIPT: {
        "application/pdf": {".pdf"},
        "application/epub+zip": {".epub"},
        "text/plain": {".txt"},
    },
    NexverseUploadSession.AssetType.COVER: {
        "image/jpeg": {".jpg", ".jpeg"},
        "image/png": {".png"},
        "image/webp": {".webp"},
    },
    NexverseUploadSession.AssetType.ATTACHMENT: {
        "application/pdf": {".pdf"},
        "image/jpeg": {".jpg", ".jpeg"},
        "image/png": {".png"},
    },
}


def _record_transfer_failure(*, session, actor, stage: str, error: Exception):
    """Persist a sanitized transfer incident; never store provider response data."""
    record_control_plane_audit(
        event_type=ControlPlaneAuditEventType.NEXVERSE_UPLOAD_TRANSFER_FAILED,
        actor=actor,
        target=session.owner,
        success=False,
        metadata={
            "session_id": str(session.pk),
            "failure_stage": stage,
            "error_type": error.__class__.__name__[:64],
        },
    )


def _firebase_uid(user):
    account = user.provider_accounts.filter(provider="firebase").only("provider_subject").first()
    return account.provider_subject if account else None


def _safe_filename(value: str) -> str:
    name = PurePath(value.replace("\\", "/")).name.strip()
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", name)[:180].strip(".-")
    return name or "upload"


def _is_valid_sha256(value: str) -> bool:
    return bool(re.fullmatch(r"[a-f0-9]{64}", value))


def _sha256_storage_object(storage, reference: ObjectReference) -> str:
    """Hash the completed Cloud Storage object using bounded-memory reads."""
    digest = hashlib.sha256()
    blob = storage.bucket.blob(
        f"{reference.namespace.rstrip('/')}/{reference.key.lstrip('/')}"
    )
    with blob.open("rb", chunk_size=1024 * 1024) as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _clear_completion_verification(session):
    session.completion_verification_token = None
    session.completion_verification_started_at = None


def _restore_upload_verification(session_id, verification_token):
    with transaction.atomic():
        session = NexverseUploadSession.objects.select_for_update().filter(
            pk=session_id,
            status=NexverseUploadSession.Status.VERIFYING,
            completion_verification_token=verification_token,
        ).first()
        if session is None:
            return False
        if session.expires_at <= timezone.now():
            session.status = NexverseUploadSession.Status.EXPIRED
            _clear_resumable_state(session)
        else:
            session.status = NexverseUploadSession.Status.CREATED
        _clear_completion_verification(session)
        session.save(update_fields=(
            "status",
            "resumable_session_uri_encrypted",
            "resumable_offset_bytes",
            "resumable_session_created_at",
            "completion_verification_token",
            "completion_verification_started_at",
            "updated_at",
        ))
        return True


def _finalize_upload_verification(session_id, verification_token, status_value):
    with transaction.atomic():
        session = NexverseUploadSession.objects.select_for_update().filter(
            pk=session_id,
            status=NexverseUploadSession.Status.VERIFYING,
            completion_verification_token=verification_token,
        ).first()
        if session is None:
            return False
        session.status = status_value
        _clear_resumable_state(session)
        _clear_completion_verification(session)
        session.save(update_fields=(
            "status",
            "resumable_session_uri_encrypted",
            "resumable_offset_bytes",
            "resumable_session_created_at",
            "completion_verification_token",
            "completion_verification_started_at",
            "updated_at",
        ))
        return True


def _clear_resumable_state(session):
    """Discard encrypted provider bearer credentials after a terminal transition."""
    session.resumable_session_uri_encrypted = ""
    session.resumable_offset_bytes = 0
    session.resumable_session_created_at = None


def _session_payload(session, *, include_storage_path=False):
    payload = {
        "id": str(session.id),
        "assetType": session.asset_type,
        "filename": session.original_filename,
        "contentType": session.content_type,
        "expectedSizeBytes": session.expected_size_bytes,
        "uploadedSizeBytes": session.uploaded_size_bytes,
        "checksum": session.checksum_md5 or None,
        "status": session.status,
        "expiresAt": session.expires_at.isoformat(),
        "createdAt": session.created_at.isoformat(),
        "uploadedAt": session.uploaded_at.isoformat() if session.uploaded_at else None,
        "malwareScan": {
            "status": session.malware_scan_status,
            "scannedAt": session.malware_scanned_at.isoformat() if session.malware_scanned_at else None,
            "engine": session.malware_scan_engine or None,
        },
        "processingMetadata": session.processing_metadata,
        "processingError": session.processing_error or None,
        "processingJob": _processing_job_payload(session),
        "processedAt": session.processed_at.isoformat() if session.processed_at else None,
    }
    if include_storage_path:
        payload["storagePath"] = session.storage_path
    return payload


def _processing_job_payload(session):
    try:
        job = session.processing_job
    except NexverseAssetProcessingJob.DoesNotExist:
        return None
    return {
        "status": job.status,
        "attempts": job.attempts,
        "availableAt": job.available_at.isoformat(),
        "lockedAt": job.locked_at.isoformat() if job.locked_at else None,
        "completedAt": job.completed_at.isoformat() if job.completed_at else None,
    }


class NexverseUploadSessionListCreateView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, work_id):
        work = NexverseWork.objects.filter(
            pk=work_id, author__user=request.user, deleted_at__isnull=True
        ).first()
        if work is None:
            return Response({"detail": "Work not found."}, status=404)

        sessions = NexverseUploadSession.objects.filter(
            work=work, owner=request.user, deleted_at__isnull=True
        ).select_related("processing_job")
        asset_type = request.query_params.get("assetType")
        if asset_type:
            if asset_type not in NexverseUploadSession.AssetType.values:
                return Response(
                    {"detail": "Unknown asset type.", "code": "INVALID_ASSET_TYPE"},
                    status=400,
                )
            sessions = sessions.filter(asset_type=asset_type)

        upload_status = request.query_params.get("status")
        if upload_status:
            if upload_status not in NexverseUploadSession.Status.values:
                return Response(
                    {"detail": "Unknown upload status.", "code": "INVALID_UPLOAD_STATUS"},
                    status=400,
                )
            sessions = sessions.filter(status=upload_status)

        items = list(sessions.order_by("-created_at")[:MAX_LIBRARY_ITEMS])
        counts = {
            value: NexverseUploadSession.objects.filter(
                work=work,
                owner=request.user,
                deleted_at__isnull=True,
                status=value,
            ).count()
            for value, _label in NexverseUploadSession.Status.choices
        }
        return Response({
            "items": [_session_payload(item) for item in items],
            "counts": counts,
            "limit": MAX_LIBRARY_ITEMS,
        })

    def post(self, request, work_id):
        work = NexverseWork.objects.filter(pk=work_id, author__user=request.user).first()
        if work is None:
            return Response({"detail": "Work not found."}, status=404)
        if work.review_status == NexverseWork.ReviewStatus.SUBMITTED or work.status != NexverseWork.Status.DRAFT:
            return Response({"detail": "Only draft works can receive new uploads."}, status=409)

        uid = _firebase_uid(request.user)
        if not uid:
            return Response({"detail": "Firebase identity is not linked to this Nexora account.", "code": "FIREBASE_IDENTITY_MISSING"}, status=409)

        asset_type = request.data.get("assetType")
        content_type = str(request.data.get("contentType", "")).lower().strip()
        filename = _safe_filename(str(request.data.get("filename", "")))
        try:
            size_bytes = int(request.data.get("sizeBytes", 0))
        except (TypeError, ValueError):
            size_bytes = 0
        expected_sha256 = str(request.data.get("sha256", "")).strip().lower()
        if expected_sha256 and not _is_valid_sha256(expected_sha256):
            return Response({"detail": "SHA-256 must be a 64-character hexadecimal digest.", "code": "INVALID_SHA256"}, status=400)

        rules = ALLOWED_ASSETS.get(asset_type)
        extension = PurePath(filename).suffix.lower()
        if not rules or extension not in rules.get(content_type, set()):
            return Response({"detail": "File type is not allowed for this asset.", "code": "UNSUPPORTED_FILE_TYPE"}, status=400)
        if size_bytes < 1 or size_bytes > MAX_UPLOAD_BYTES:
            return Response({"detail": "File size must be between 1 byte and 50 MB.", "code": "FILE_SIZE_LIMIT"}, status=400)

        now = timezone.now()
        active_uploads = NexverseUploadSession.objects.filter(
            owner=request.user,
            status=NexverseUploadSession.Status.CREATED,
            expires_at__gt=now,
            deleted_at__isnull=True,
        ).count()
        if active_uploads >= MAX_ACTIVE_UPLOADS:
            return Response({"detail": "You already have five active uploads. Complete or wait for an existing session to expire.", "code": "ACTIVE_UPLOAD_LIMIT"}, status=429)

        session_id = uuid4()
        expires_at = now + timedelta(minutes=20)
        storage_path = f"nexverse/{uid}/uploads/{session_id}/{filename}"
        session = NexverseUploadSession.objects.create(
            id=session_id,
            work=work,
            owner=request.user,
            asset_type=asset_type,
            original_filename=filename,
            content_type=content_type,
            expected_size_bytes=size_bytes,
            expected_sha256=expected_sha256,
            storage_path=storage_path,
            expires_at=expires_at,
        )
        return Response(_session_payload(session, include_storage_path=True), status=status.HTTP_201_CREATED)


class NexverseUploadCompleteView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        # Claim verification under a short row lock, then release the lock before
        # network I/O. The lease token makes the final transition conditional.
        with transaction.atomic():
            session = NexverseUploadSession.objects.select_for_update().filter(
                pk=session_id,
                owner=request.user,
                work__author__user=request.user,
                deleted_at__isnull=True,
            ).first()
            if session is None:
                return Response({"detail": "Upload session not found."}, status=404)
            if session.status == NexverseUploadSession.Status.UPLOADED:
                if session.resumable_session_uri_encrypted:
                    _clear_resumable_state(session)
                    session.save(update_fields=(
                        "resumable_session_uri_encrypted",
                        "resumable_offset_bytes",
                        "resumable_session_created_at",
                        "updated_at",
                    ))
                return Response(_session_payload(session))
            if session.status == NexverseUploadSession.Status.VERIFYING:
                lease_started_at = session.completion_verification_started_at
                lease_expired = (
                    lease_started_at is None
                    or lease_started_at <= timezone.now() - COMPLETION_VERIFICATION_LEASE
                )
                if not lease_expired:
                    return Response(
                        {"detail": "Upload completion is already being verified.", "code": "UPLOAD_VERIFICATION_IN_PROGRESS"},
                        status=409,
                    )
                # Recover a lease left behind by a crashed worker. The old
                # verifier cannot finalize after this token is replaced.
                session.status = NexverseUploadSession.Status.CREATED
                _clear_completion_verification(session)
                session.save(update_fields=(
                    "status",
                    "completion_verification_token",
                    "completion_verification_started_at",
                    "updated_at",
                ))
            if session.status != NexverseUploadSession.Status.CREATED:
                return Response({"detail": "Upload session is not active.", "code": "UPLOAD_SESSION_INACTIVE"}, status=409)
            if session.expires_at <= timezone.now():
                session.status = NexverseUploadSession.Status.EXPIRED
                _clear_resumable_state(session)
                session.save(update_fields=(
                    "status",
                    "resumable_session_uri_encrypted",
                    "resumable_offset_bytes",
                    "resumable_session_created_at",
                    "updated_at",
                ))
                return Response({"detail": "Upload session expired. Start a new upload.", "code": "UPLOAD_SESSION_EXPIRED"}, status=410)

            verification_token = uuid4()
            session.status = NexverseUploadSession.Status.VERIFYING
            session.completion_verification_token = verification_token
            session.completion_verification_started_at = timezone.now()
            session.save(update_fields=(
                "status",
                "completion_verification_token",
                "completion_verification_started_at",
                "updated_at",
            ))
            reference = ObjectReference(
                namespace="nexverse",
                key=session.storage_path.removeprefix("nexverse/"),
            )
            expected_size_bytes = session.expected_size_bytes
            expected_content_type = session.content_type
            expected_sha256 = session.expected_sha256

        # Firebase metadata and content reads can take seconds. They deliberately
        # happen outside the database transaction and row lock.
        try:
            storage = FirebaseProviderRegistry().storage()
            metadata = storage.metadata(reference)
        except Exception:
            if not _restore_upload_verification(session_id, verification_token):
                return Response({"detail": "Upload state changed during verification.", "code": "UPLOAD_VERIFICATION_LEASE_LOST"}, status=409)
            return Response({"detail": "File was not found in Firebase Storage yet.", "code": "UPLOAD_OBJECT_NOT_FOUND"}, status=409)

        if metadata.size_bytes != expected_size_bytes or metadata.content_type != expected_content_type:
            if not _finalize_upload_verification(
                session_id,
                verification_token,
                NexverseUploadSession.Status.REJECTED,
            ):
                return Response({"detail": "Upload state changed during verification.", "code": "UPLOAD_VERIFICATION_LEASE_LOST"}, status=409)
            return Response({"detail": "Uploaded object metadata does not match the upload session.", "code": "UPLOAD_METADATA_MISMATCH"}, status=400)

        if expected_sha256:
            try:
                actual_sha256 = _sha256_storage_object(storage, reference)
            except Exception:
                if not _restore_upload_verification(session_id, verification_token):
                    return Response({"detail": "Upload state changed during verification.", "code": "UPLOAD_VERIFICATION_LEASE_LOST"}, status=409)
                return Response({"detail": "Uploaded object checksum could not be verified.", "code": "UPLOAD_CHECKSUM_UNAVAILABLE"}, status=503)
            if actual_sha256 != expected_sha256:
                if not _finalize_upload_verification(
                    session_id,
                    verification_token,
                    NexverseUploadSession.Status.REJECTED,
                ):
                    return Response({"detail": "Upload state changed during verification.", "code": "UPLOAD_VERIFICATION_LEASE_LOST"}, status=409)
                return Response({"detail": "Uploaded object SHA-256 does not match the declared source fingerprint.", "code": "UPLOAD_CHECKSUM_MISMATCH"}, status=400)

        with transaction.atomic():
            current = NexverseUploadSession.objects.select_for_update().filter(
                pk=session_id,
                owner=request.user,
                work__author__user=request.user,
                deleted_at__isnull=True,
            ).first()
            if (
                current is None
                or current.status != NexverseUploadSession.Status.VERIFYING
                or current.completion_verification_token != verification_token
            ):
                return Response(
                    {"detail": "Upload state changed while completion was being verified.", "code": "UPLOAD_VERIFICATION_LEASE_LOST"},
                    status=409,
                )
            if current.expires_at <= timezone.now():
                current.status = NexverseUploadSession.Status.EXPIRED
                _clear_resumable_state(current)
                _clear_completion_verification(current)
                current.save(update_fields=(
                    "status",
                    "resumable_session_uri_encrypted",
                    "resumable_offset_bytes",
                    "resumable_session_created_at",
                    "completion_verification_token",
                    "completion_verification_started_at",
                    "updated_at",
                ))
                return Response({"detail": "Upload session expired during verification.", "code": "UPLOAD_SESSION_EXPIRED"}, status=410)

            current.status = NexverseUploadSession.Status.UPLOADED
            current.uploaded_size_bytes = metadata.size_bytes
            current.checksum_md5 = metadata.checksum or ""
            current.uploaded_at = timezone.now()
            _clear_resumable_state(current)
            _clear_completion_verification(current)
            current.save(update_fields=(
                "status",
                "uploaded_size_bytes",
                "checksum_md5",
                "uploaded_at",
                "resumable_session_uri_encrypted",
                "resumable_offset_bytes",
                "resumable_session_created_at",
                "completion_verification_token",
                "completion_verification_started_at",
                "updated_at",
            ))
            return Response(_session_payload(current), status=200)



class NexverseResumableUploadStartView(APIView):
    """Create the provider session without ever returning its bearer URI."""

    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        with transaction.atomic():
            session = NexverseUploadSession.objects.select_for_update().filter(
                pk=session_id,
                owner=request.user,
                work__author__user=request.user,
                deleted_at__isnull=True,
            ).first()
            if session is None:
                return Response({"detail": "Upload session not found."}, status=404)
            if session.status != NexverseUploadSession.Status.CREATED:
                return Response({"detail": "Upload session is not active.", "code": "UPLOAD_SESSION_INACTIVE"}, status=409)
            if session.expires_at <= timezone.now():
                session.status = NexverseUploadSession.Status.EXPIRED
                _clear_resumable_state(session)
                session.save(update_fields=(
                    "status",
                    "resumable_session_uri_encrypted",
                    "resumable_offset_bytes",
                    "resumable_session_created_at",
                    "updated_at",
                ))
                return Response({"detail": "Upload session expired.", "code": "UPLOAD_SESSION_EXPIRED"}, status=410)
            if session.resumable_session_uri_encrypted:
                return Response({
                    "sessionId": str(session.pk),
                    "chunkSizeBytes": session.resumable_chunk_size_bytes,
                    "expectedSizeBytes": session.expected_size_bytes,
                    "acknowledgedOffsetBytes": session.resumable_offset_bytes,
                    "expiresAt": session.expires_at.isoformat(),
                })

            if not getattr(settings, "NEXVERSE_RESUMABLE_ENCRYPTION_KEY", ""):
                return Response({"detail": "Resumable uploads are not configured.", "code": "RESUMABLE_UPLOAD_UNAVAILABLE"}, status=503)
            try:
                storage = FirebaseProviderRegistry().storage()
                transport = GoogleCloudResumableUploadTransport(storage.bucket)
                reference = ObjectReference(
                    namespace="nexverse",
                    key=session.storage_path.removeprefix("nexverse/"),
                )
                ciphertext = transport.create_session(
                    reference,
                    content_type=session.content_type,
                    expected_size_bytes=session.expected_size_bytes,
                    chunk_size_bytes=DEFAULT_CHUNK_SIZE_BYTES,
                )
            except Exception as exc:
                _record_transfer_failure(
                    session=session,
                    actor=request.user,
                    stage="resumable_start",
                    error=exc,
                )
                return Response({"detail": "Could not initialize resumable upload.", "code": "RESUMABLE_UPLOAD_START_FAILED"}, status=503)

            session.resumable_session_uri_encrypted = ciphertext
            session.resumable_offset_bytes = 0
            session.resumable_chunk_size_bytes = DEFAULT_CHUNK_SIZE_BYTES
            session.resumable_session_created_at = timezone.now()
            session.save(update_fields=(
                "resumable_session_uri_encrypted",
                "resumable_offset_bytes",
                "resumable_chunk_size_bytes",
                "resumable_session_created_at",
                "updated_at",
            ))
            return Response({
                "sessionId": str(session.pk),
                "chunkSizeBytes": session.resumable_chunk_size_bytes,
                "expectedSizeBytes": session.expected_size_bytes,
                "acknowledgedOffsetBytes": 0,
                "expiresAt": session.expires_at.isoformat(),
            }, status=201)


class NexverseResumableUploadStatusView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request, session_id):
        with transaction.atomic():
            session = NexverseUploadSession.objects.select_for_update().filter(
                pk=session_id,
                owner=request.user,
                work__author__user=request.user,
                deleted_at__isnull=True,
            ).first()
            if session is None:
                return Response({"detail": "Upload session not found."}, status=404)
            if session.status != NexverseUploadSession.Status.CREATED:
                return Response({"detail": "Upload session is not active.", "code": "UPLOAD_SESSION_INACTIVE"}, status=409)
            if session.expires_at <= timezone.now():
                session.status = NexverseUploadSession.Status.EXPIRED
                _clear_resumable_state(session)
                session.save(update_fields=(
                    "status",
                    "resumable_session_uri_encrypted",
                    "resumable_offset_bytes",
                    "resumable_session_created_at",
                    "updated_at",
                ))
                return Response({"detail": "Upload session expired.", "code": "UPLOAD_SESSION_EXPIRED"}, status=410)
            if not session.resumable_session_uri_encrypted:
                return Response({"detail": "Resumable upload has not been initialized.", "code": "RESUMABLE_UPLOAD_NOT_STARTED"}, status=409)
            try:
                storage = FirebaseProviderRegistry().storage()
                state = GoogleCloudResumableUploadTransport(storage.bucket).get_status(
                    session.resumable_session_uri_encrypted,
                    expected_size_bytes=session.expected_size_bytes,
                )
            except ResumableUploadProviderError as exc:
                _record_transfer_failure(
                    session=session,
                    actor=request.user,
                    stage="status_reconciliation",
                    error=exc,
                )
                return Response({"detail": "Could not reconcile upload status.", "code": "RESUMABLE_STATUS_FAILED"}, status=502)
            session.resumable_offset_bytes = state.acknowledged_offset_bytes
            session.save(update_fields=("resumable_offset_bytes", "updated_at"))
            return Response({
                "sessionId": str(session.pk),
                "acknowledgedOffsetBytes": state.acknowledged_offset_bytes,
                "expectedSizeBytes": session.expected_size_bytes,
                "complete": state.complete,
                "expiresAt": session.expires_at.isoformat(),
            })


class NexverseResumableUploadChunkView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]
    RANGE_PATTERN = re.compile(r"^bytes (\d+)-(\d+)/(\d+)$")

    def put(self, request, session_id):
        content_length = request.META.get("CONTENT_LENGTH")
        try:
            body_length = int(content_length or 0)
        except (TypeError, ValueError):
            body_length = 0
        if body_length < 1 or body_length > DEFAULT_CHUNK_SIZE_BYTES:
            return Response({"detail": "Chunk size is outside the allowed range.", "code": "INVALID_CHUNK_SIZE"}, status=413)
        match = self.RANGE_PATTERN.fullmatch(request.headers.get("Content-Range", "").strip())
        if not match:
            return Response({"detail": "A valid Content-Range header is required.", "code": "INVALID_CONTENT_RANGE"}, status=400)
        start, end, total = (int(value) for value in match.groups())
        if end - start + 1 != body_length:
            return Response({"detail": "Content-Range does not match the request body size.", "code": "CONTENT_RANGE_SIZE_MISMATCH"}, status=400)

        # Read only after the declared size and range have been bounded.
        # DRF's Request wraps Django's HttpRequest; consume the bounded raw body
        # directly so octet-stream chunks do not require a JSON/Form parser.
        chunk = request._request.body
        if len(chunk) != body_length:
            return Response({"detail": "Chunk body size does not match Content-Length.", "code": "CONTENT_LENGTH_MISMATCH"}, status=400)

        with transaction.atomic():
            session = NexverseUploadSession.objects.select_for_update().filter(
                pk=session_id,
                owner=request.user,
                work__author__user=request.user,
                deleted_at__isnull=True,
            ).first()
            if session is None:
                return Response({"detail": "Upload session not found."}, status=404)
            if session.status != NexverseUploadSession.Status.CREATED:
                return Response({"detail": "Upload session is not active.", "code": "UPLOAD_SESSION_INACTIVE"}, status=409)
            if session.expires_at <= timezone.now():
                session.status = NexverseUploadSession.Status.EXPIRED
                _clear_resumable_state(session)
                session.save(update_fields=(
                    "status",
                    "resumable_session_uri_encrypted",
                    "resumable_offset_bytes",
                    "resumable_session_created_at",
                    "updated_at",
                ))
                return Response({"detail": "Upload session expired.", "code": "UPLOAD_SESSION_EXPIRED"}, status=410)
            if not session.resumable_session_uri_encrypted:
                return Response({"detail": "Resumable upload has not been initialized.", "code": "RESUMABLE_UPLOAD_NOT_STARTED"}, status=409)
            if total != session.expected_size_bytes or end >= total:
                return Response({"detail": "Content-Range does not match the upload session.", "code": "UPLOAD_RANGE_MISMATCH"}, status=400)
            if body_length > session.resumable_chunk_size_bytes:
                return Response({"detail": "Chunk exceeds the configured session chunk size.", "code": "INVALID_CHUNK_SIZE"}, status=413)
            if end + 1 < total and body_length % CHUNK_ALIGNMENT_BYTES:
                return Response({"detail": "Non-final chunks must align to 256 KiB.", "code": "INVALID_CHUNK_ALIGNMENT"}, status=400)
            if start != session.resumable_offset_bytes:
                return Response({
                    "detail": "Upload offset changed. Reconcile the provider status before sending another chunk.",
                    "code": "UPLOAD_OFFSET_CONFLICT",
                    "acknowledgedOffsetBytes": session.resumable_offset_bytes,
                }, status=409)

            try:
                storage = FirebaseProviderRegistry().storage()
                transport = GoogleCloudResumableUploadTransport(storage.bucket)
                provider_state = transport.get_status(
                    session.resumable_session_uri_encrypted,
                    expected_size_bytes=session.expected_size_bytes,
                )
                if provider_state.acknowledged_offset_bytes != session.resumable_offset_bytes:
                    session.resumable_offset_bytes = provider_state.acknowledged_offset_bytes
                    session.save(update_fields=("resumable_offset_bytes", "updated_at"))
                    return Response({
                        "detail": "Provider offset was reconciled. Retry from the acknowledged offset.",
                        "code": "UPLOAD_OFFSET_RECONCILED",
                        "acknowledgedOffsetBytes": provider_state.acknowledged_offset_bytes,
                    }, status=409)
                if provider_state.complete:
                    session.resumable_offset_bytes = session.expected_size_bytes
                    session.save(update_fields=("resumable_offset_bytes", "updated_at"))
                    return Response({"detail": "Upload is already complete.", "code": "UPLOAD_ALREADY_COMPLETE", "acknowledgedOffsetBytes": session.expected_size_bytes}, status=409)

                state = transport.upload_chunk(
                    session.resumable_session_uri_encrypted,
                    chunk,
                    start_offset_bytes=start,
                    expected_offset_bytes=provider_state.acknowledged_offset_bytes,
                    expected_size_bytes=session.expected_size_bytes,
                    chunk_size_bytes=session.resumable_chunk_size_bytes,
                )
            except ResumableUploadConflict:
                return Response({"detail": "Upload offset conflict. Reconcile status and retry.", "code": "UPLOAD_OFFSET_CONFLICT"}, status=409)
            except ResumableUploadProviderError as exc:
                _record_transfer_failure(
                    session=session,
                    actor=request.user,
                    stage="chunk_transfer",
                    error=exc,
                )
                return Response({"detail": "Chunk transfer failed. Reconcile provider status before retrying.", "code": "RESUMABLE_CHUNK_FAILED"}, status=502)

            # Persist only the offset acknowledged by Cloud Storage.
            session.resumable_offset_bytes = state.acknowledged_offset_bytes
            session.save(update_fields=("resumable_offset_bytes", "updated_at"))
            return Response({
                "sessionId": str(session.pk),
                "acknowledgedOffsetBytes": state.acknowledged_offset_bytes,
                "expectedSizeBytes": session.expected_size_bytes,
                "complete": state.complete,
            })


class NexverseAssetProcessView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        session = NexverseUploadSession.objects.filter(
            pk=session_id,
            owner=request.user,
            work__author__user=request.user,
            deleted_at__isnull=True,
        ).select_related("work").first()
        if session is None:
            return Response({"detail": "Asset not found."}, status=404)
        if (
            session.status == NexverseUploadSession.Status.READY
            and session.malware_scan_status != NexverseUploadSession.MalwareScanStatus.LEGACY_UNSCANNED
        ):
            return Response(_session_payload(session))
        if session.status == NexverseUploadSession.Status.PROCESSING:
            return Response(_session_payload(session), status=status.HTTP_202_ACCEPTED)
        if session.status not in {
            NexverseUploadSession.Status.UPLOADED,
            NexverseUploadSession.Status.FAILED,
        } and not (
            session.status == NexverseUploadSession.Status.READY
            and session.malware_scan_status == NexverseUploadSession.MalwareScanStatus.LEGACY_UNSCANNED
        ):
            return Response(
                {"detail": "Only uploaded assets can be processed.", "code": "ASSET_NOT_UPLOADED"},
                status=409,
            )

        # Claim the upload and create/reset its durable job in one transaction.
        with transaction.atomic():
            claimed = NexverseUploadSession.objects.filter(
                pk=session.pk,
                owner=request.user,
                deleted_at__isnull=True,
            ).filter(
                Q(status__in=(
                    NexverseUploadSession.Status.UPLOADED,
                    NexverseUploadSession.Status.FAILED,
                )) | Q(
                    status=NexverseUploadSession.Status.READY,
                    malware_scan_status=NexverseUploadSession.MalwareScanStatus.LEGACY_UNSCANNED,
                )
            ).update(
                status=NexverseUploadSession.Status.PROCESSING,
                malware_scan_status=NexverseUploadSession.MalwareScanStatus.PENDING,
                malware_scanned_at=None,
                malware_scan_engine="",
                processing_error="",
                updated_at=timezone.now(),
            )
            if claimed == 1:
                job, created = NexverseAssetProcessingJob.objects.get_or_create(
                    session_id=session.pk,
                    defaults={
                        "status": NexverseAssetProcessingJob.Status.QUEUED,
                        "available_at": timezone.now(),
                    },
                )
                if not created:
                    job.status = NexverseAssetProcessingJob.Status.QUEUED
                    job.attempts = 0
                    job.available_at = timezone.now()
                    job.locked_at = None
                    job.claim_token = None
                    job.completed_at = None
                    job.last_error = ""
                    job.save(update_fields=(
                        "status", "attempts", "available_at", "locked_at",
                        "claim_token", "completed_at", "last_error", "updated_at",
                    ))

        session.refresh_from_db()
        if session.status == NexverseUploadSession.Status.PROCESSING:
            return Response(_session_payload(session), status=status.HTTP_202_ACCEPTED)
        if session.status == NexverseUploadSession.Status.READY:
            return Response(_session_payload(session))
        return Response(
            {"detail": "This asset is already being processed or its state changed. Refresh the upload library.", "code": "ASSET_PROCESSING_CONFLICT"},
            status=409,
        )


class NexverseUploadCancelView(APIView):
    authentication_classes = [FirebaseIdentityAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, session_id):
        # Serialize cancellation with status/chunk operations. A conditional
        # UPDATE alone can race a chunk request that already holds stale state.
        with transaction.atomic():
            session = NexverseUploadSession.objects.select_for_update().filter(
                pk=session_id,
                owner=request.user,
                work__author__user=request.user,
                deleted_at__isnull=True,
            ).first()
            if session is None:
                return Response({"detail": "Upload session not found."}, status=404)

            if session.status == NexverseUploadSession.Status.EXPIRED:
                if session.resumable_session_uri_encrypted or session.completion_verification_token:
                    _clear_resumable_state(session)
                    _clear_completion_verification(session)
                    session.save(update_fields=(
                        "resumable_session_uri_encrypted",
                        "resumable_offset_bytes",
                        "resumable_session_created_at",
                        "completion_verification_token",
                        "completion_verification_started_at",
                        "updated_at",
                    ))
                return Response(_session_payload(session))

            if session.status not in {
                NexverseUploadSession.Status.CREATED,
                NexverseUploadSession.Status.VERIFYING,
            }:
                return Response(
                    {"detail": "Only an unfinished upload can be cancelled.", "code": "UPLOAD_NOT_CANCELLABLE"},
                    status=409,
                )

            session.status = NexverseUploadSession.Status.EXPIRED
            _clear_resumable_state(session)
            _clear_completion_verification(session)
            session.save(update_fields=(
                "status",
                "resumable_session_uri_encrypted",
                "resumable_offset_bytes",
                "resumable_session_created_at",
                "completion_verification_token",
                "completion_verification_started_at",
                "updated_at",
            ))
            return Response(_session_payload(session))
