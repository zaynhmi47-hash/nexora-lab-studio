from __future__ import annotations

from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


class ResumableSessionEncryptionError(Exception):
    """Raised when a provider resumable URI cannot be safely encrypted/decrypted."""


def _validate_provider_uri(uri: str) -> None:
    try:
        parsed = urlsplit(uri)
        host = (parsed.hostname or "").lower()
        port = parsed.port
    except ValueError as exc:
        raise ResumableSessionEncryptionError("Provider session URI is invalid.") from exc

    allowed_hosts = {
        str(value).strip().lower()
        for value in getattr(settings, "NEXVERSE_RESUMABLE_ALLOWED_HOSTS", [])
        if str(value).strip()
    }
    if (
        parsed.scheme != "https"
        or not host
        or host not in allowed_hosts
        or parsed.username is not None
        or parsed.password is not None
        or port not in (None, 443)
        or parsed.fragment
    ):
        raise ResumableSessionEncryptionError("Provider session URI host or format is not allowed.")


def _cipher() -> Fernet:
    key = getattr(settings, "NEXVERSE_RESUMABLE_ENCRYPTION_KEY", "")
    if not key:
        raise ResumableSessionEncryptionError(
            "Resumable upload encryption is not configured."
        )
    try:
        return Fernet(key.encode("ascii"))
    except (AttributeError, UnicodeEncodeError, TypeError, ValueError) as exc:
        raise ResumableSessionEncryptionError(
            "Resumable upload encryption key is invalid."
        ) from exc


def encrypt_provider_session_uri(uri: str) -> str:
    if not isinstance(uri, str) or not uri.strip():
        raise ResumableSessionEncryptionError("Provider session URI is required.")
    _validate_provider_uri(uri)
    token = _cipher().encrypt(uri.encode("utf-8"))
    return token.decode("ascii")


def decrypt_provider_session_uri(ciphertext: str) -> str:
    if not isinstance(ciphertext, str) or not ciphertext:
        raise ResumableSessionEncryptionError("Encrypted provider session URI is missing.")
    try:
        uri = _cipher().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError, ValueError) as exc:
        raise ResumableSessionEncryptionError(
            "Encrypted provider session URI cannot be decrypted."
        ) from exc
    _validate_provider_uri(uri)
    return uri
