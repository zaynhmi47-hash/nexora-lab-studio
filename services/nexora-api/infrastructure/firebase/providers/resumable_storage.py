from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from infrastructure.common.types import ObjectReference

from apps.nexverse.resumable_upload_security import (
    ResumableSessionEncryptionError,
    decrypt_provider_session_uri,
    encrypt_provider_session_uri,
)


CHUNK_ALIGNMENT_BYTES = 256 * 1024
DEFAULT_CHUNK_SIZE_BYTES = 5 * 1024 * 1024
HTTP_TIMEOUT_SECONDS = 30


class ResumableUploadProviderError(Exception):
    """Safe provider error; never includes the bearer session URI or response body."""


class ResumableUploadConflict(ResumableUploadProviderError):
    """The provider's committed offset differs from the caller's expected offset."""


@dataclass(frozen=True, slots=True)
class ProviderUploadState:
    acknowledged_offset_bytes: int
    complete: bool


class GoogleCloudResumableUploadTransport:
    """Backend-only transport for the documented Cloud Storage resumable protocol.

    The provider session URI is encrypted before this class returns from
    create_session. All subsequent requests decrypt it only for the duration of
    a backend-to-provider HTTP call. Never serialize or log the URI.
    """

    def __init__(self, bucket: Any, *, http_session: Any | None = None):
        self.bucket = bucket
        self.http = http_session or requests.Session()

    @staticmethod
    def _object_path(reference: ObjectReference) -> str:
        return f"{reference.namespace.rstrip('/')}/{reference.key.lstrip('/')}"

    def create_session(
        self,
        reference: ObjectReference,
        *,
        content_type: str,
        expected_size_bytes: int,
        chunk_size_bytes: int = DEFAULT_CHUNK_SIZE_BYTES,
    ) -> str:
        if expected_size_bytes < 1:
            raise ResumableUploadProviderError("Expected upload size must be positive.")
        if chunk_size_bytes < CHUNK_ALIGNMENT_BYTES or chunk_size_bytes % CHUNK_ALIGNMENT_BYTES:
            raise ResumableUploadProviderError("Chunk size must be a positive 256 KiB multiple.")

        blob = self.bucket.blob(self._object_path(reference))
        try:
            session_uri = blob.create_resumable_upload_session(
                content_type=content_type,
                size=expected_size_bytes,
                if_generation_match=0,
                timeout=HTTP_TIMEOUT_SECONDS,
            )
            # Encrypt and validate immediately. Plaintext is never returned.
            return encrypt_provider_session_uri(session_uri)
        except ResumableSessionEncryptionError:
            raise
        except Exception as exc:
            raise ResumableUploadProviderError(
                "Cloud Storage could not create a resumable upload session."
            ) from exc

    @staticmethod
    def _session_uri(ciphertext: str) -> str:
        try:
            return decrypt_provider_session_uri(ciphertext)
        except ResumableSessionEncryptionError as exc:
            raise ResumableUploadProviderError(
                "Resumable upload session credentials are unavailable."
            ) from exc

    @staticmethod
    def _acknowledged_offset(response: Any, expected_size_bytes: int) -> ProviderUploadState:
        if response.status_code in (200, 201):
            return ProviderUploadState(expected_size_bytes, True)
        if response.status_code != 308:
            raise ResumableUploadProviderError(
                f"Cloud Storage resumable request failed (HTTP {response.status_code})."
            )

        value = response.headers.get("Range", "")
        if not value:
            offset = 0
        else:
            # Cloud Storage returns Range: bytes=0-N for the committed prefix.
            prefix = "bytes=0-"
            if not value.startswith(prefix):
                raise ResumableUploadProviderError(
                    "Cloud Storage returned an invalid upload range."
                )
            try:
                offset = int(value[len(prefix):]) + 1
            except ValueError as exc:
                raise ResumableUploadProviderError(
                    "Cloud Storage returned an invalid upload range."
                ) from exc
        if offset < 0 or offset > expected_size_bytes:
            raise ResumableUploadProviderError(
                "Cloud Storage returned an out-of-bounds upload offset."
            )
        return ProviderUploadState(offset, False)

    def get_status(self, ciphertext: str, *, expected_size_bytes: int) -> ProviderUploadState:
        if expected_size_bytes < 1:
            raise ResumableUploadProviderError("Expected upload size must be positive.")
        uri = self._session_uri(ciphertext)
        try:
            response = self.http.put(
                uri,
                data=b"",
                headers={
                    "Content-Length": "0",
                    "Content-Range": f"bytes */{expected_size_bytes}",
                },
                timeout=HTTP_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ResumableUploadProviderError(
                "Cloud Storage upload status could not be checked."
            ) from exc
        return self._acknowledged_offset(response, expected_size_bytes)

    def upload_chunk(
        self,
        ciphertext: str,
        chunk: bytes,
        *,
        start_offset_bytes: int,
        expected_offset_bytes: int,
        expected_size_bytes: int,
        chunk_size_bytes: int = DEFAULT_CHUNK_SIZE_BYTES,
    ) -> ProviderUploadState:
        if not isinstance(chunk, bytes) or not chunk:
            raise ResumableUploadProviderError("Upload chunk must contain bytes.")
        if expected_size_bytes < 1 or start_offset_bytes < 0:
            raise ResumableUploadProviderError("Upload range is invalid.")
        if start_offset_bytes != expected_offset_bytes:
            raise ResumableUploadConflict("Upload offset changed; reconcile provider status first.")
        end_offset = start_offset_bytes + len(chunk) - 1
        if end_offset >= expected_size_bytes:
            raise ResumableUploadProviderError("Upload chunk exceeds the expected file size.")
        is_final_chunk = end_offset + 1 == expected_size_bytes
        if len(chunk) > chunk_size_bytes:
            raise ResumableUploadProviderError("Upload chunk exceeds the configured chunk size.")
        if not is_final_chunk and len(chunk) % CHUNK_ALIGNMENT_BYTES:
            raise ResumableUploadProviderError("Non-final upload chunks must align to 256 KiB.")

        uri = self._session_uri(ciphertext)
        try:
            response = self.http.put(
                uri,
                data=chunk,
                headers={
                    "Content-Length": str(len(chunk)),
                    "Content-Range": (
                        f"bytes {start_offset_bytes}-{end_offset}/{expected_size_bytes}"
                    ),
                },
                timeout=HTTP_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ResumableUploadProviderError(
                "Cloud Storage chunk transfer failed; reconcile provider status before retrying."
            ) from exc
        return self._acknowledged_offset(response, expected_size_bytes)
