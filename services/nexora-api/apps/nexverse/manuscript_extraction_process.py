"""Isolated child process for bounded manuscript parsing."""

from __future__ import annotations

import json
import os
import sys


def main() -> int:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
    import django

    django.setup()

    from .manuscript_pipeline import extract_chapter_proposals

    content_type = sys.argv[1]
    filename = sys.argv[2]
    data = sys.stdin.buffer.read(50 * 1024 * 1024 + 1)
    if len(data) > 50 * 1024 * 1024:
        sys.stderr.write("Input exceeds extraction process limit.")
        return 2
    try:
        proposals = extract_chapter_proposals(data, content_type, filename)
    except ValueError as exc:
        sys.stderr.write(str(exc)[:500])
        return 2

    encoded = json.dumps(proposals, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > 8 * 1024 * 1024:
        sys.stderr.write("Extraction output exceeds the 8 MiB result limit.")
        return 2
    sys.stdout.buffer.write(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
