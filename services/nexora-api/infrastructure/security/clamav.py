"""Provider-neutral fail-closed ClamAV INSTREAM scanner shared by Nexora domains."""
from __future__ import annotations

import os
import socket
import struct


CHUNK_BYTES = 64 * 1024
MAX_SCAN_BYTES = 50 * 1024 * 1024


class MalwareScannerUnavailable(RuntimeError):
    """The scanner could not provide a trustworthy verdict; retry the job."""


class MalwareDetected(Exception):
    """ClamAV reported a malware signature match."""


def scan_upload_bytes(data: bytes) -> str:
    """Return a clean engine label or raise; never treat scanner failure as clean."""
    if not data or len(data) > MAX_SCAN_BYTES:
        raise MalwareScannerUnavailable("Upload size is outside the malware scanner limit.")

    host = os.environ.get("NEXORA_CLAMAV_HOST", os.environ.get("NEXVERSE_CLAMAV_HOST", "127.0.0.1")).strip()
    try:
        port = int(os.environ.get("NEXORA_CLAMAV_PORT", os.environ.get("NEXVERSE_CLAMAV_PORT", "3310")))
        timeout = float(os.environ.get("NEXORA_CLAMAV_TIMEOUT_SECONDS", os.environ.get("NEXVERSE_CLAMAV_TIMEOUT_SECONDS", "60")))
    except ValueError as exc:
        raise MalwareScannerUnavailable("ClamAV connection settings are invalid.") from exc
    if not host or not 1 <= port <= 65535 or not 1 <= timeout <= 180:
        raise MalwareScannerUnavailable("ClamAV connection settings are invalid.")

    try:
        with socket.create_connection((host, port), timeout=timeout) as connection:
            connection.settimeout(timeout)
            connection.sendall(b"zINSTREAM\0")
            for offset in range(0, len(data), CHUNK_BYTES):
                chunk = data[offset:offset + CHUNK_BYTES]
                connection.sendall(struct.pack("!I", len(chunk)))
                connection.sendall(chunk)
            connection.sendall(struct.pack("!I", 0))
            response = bytearray()
            while len(response) < 4096:
                part = connection.recv(1024)
                if not part:
                    break
                response.extend(part)
                if b"\0" in part or b"\n" in part:
                    break
    except (OSError, socket.timeout) as exc:
        raise MalwareScannerUnavailable("Malware scanner is temporarily unavailable.") from exc

    verdict = bytes(response).decode("utf-8", errors="replace").strip("\0\r\n ")
    if verdict.endswith(" OK"):
        return "clamav"
    if " FOUND" in verdict:
        raise MalwareDetected("Upload ditolak karena terdeteksi sebagai file berbahaya.")
    raise MalwareScannerUnavailable("Malware scanner returned an invalid verdict.")
