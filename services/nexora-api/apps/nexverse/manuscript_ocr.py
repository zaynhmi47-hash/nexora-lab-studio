"""Bounded OCR adapter for scanned PDF manuscript pages.

The OCR engine is an external Tesseract binary. Imports are lazy so TXT/EPUB
and text-based PDF extraction do not require OCR packages at import time.
"""
from __future__ import annotations

from io import BytesIO
import math
import os

MAX_OCR_PAGES = 50
MAX_RENDER_PIXELS = 16_000_000
OCR_DPI = 144
OCR_PAGE_TIMEOUT_SECONDS = 10
MIN_NATIVE_TEXT_CHARS = 40


def extract_scanned_pdf_pages(data: bytes, page_texts: list[str]) -> dict[int, str]:
    """OCR only pages with little native text; return {zero_based_page: text}."""
    targets = [
        index for index, value in enumerate(page_texts)
        if len((value or "").strip()) < MIN_NATIVE_TEXT_CHARS
    ]
    if not targets:
        return {}
    if len(targets) > MAX_OCR_PAGES:
        raise ValueError(
            f"PDF memiliki lebih dari {MAX_OCR_PAGES} halaman hasil pemindaian. "
            "Pecah dokumen menjadi beberapa berkas."
        )

    try:
        import fitz
        from PIL import Image
        import pytesseract
    except ImportError as exc:
        raise ValueError(
            "Komponen OCR belum terpasang. Pasang dependensi PyMuPDF, Pillow, "
            "pytesseract, dan binary Tesseract pada worker."
        ) from exc

    language = os.environ.get("NEXVERSE_OCR_LANG", "eng+ind").strip() or "eng"
    try:
        document = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValueError("PDF tidak dapat dirender untuk OCR.") from exc

    if document.page_count != len(page_texts):
        document.close()
        raise ValueError("Jumlah halaman PDF berubah saat proses OCR.")

    extracted: dict[int, str] = {}
    try:
        for index in targets:
            page = document.load_page(index)
            scale = OCR_DPI / 72
            bounds = page.rect
            estimated_pixels = math.ceil(bounds.width * scale) * math.ceil(bounds.height * scale)
            if estimated_pixels > MAX_RENDER_PIXELS:
                raise ValueError(
                    f"Resolusi halaman {index + 1} terlalu besar untuk OCR."
                )
            pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            if pixmap.width * pixmap.height > MAX_RENDER_PIXELS:
                raise ValueError(
                    f"Resolusi halaman {index + 1} terlalu besar untuk OCR."
                )
            image_bytes = pixmap.tobytes("png")
            with Image.open(BytesIO(image_bytes)) as image:
                try:
                    text = pytesseract.image_to_string(
                        image, lang=language, config="--psm 3",
                        timeout=OCR_PAGE_TIMEOUT_SECONDS,
                    )
                except pytesseract.TesseractNotFoundError as exc:
                    raise ValueError(
                        "Binary Tesseract tidak ditemukan pada worker OCR."
                    ) from exc
                except pytesseract.TesseractError as exc:
                    raise RuntimeError(
                        f"Mesin OCR gagal memproses halaman {index + 1}."
                    ) from exc
            extracted[index] = text or ""
    finally:
        document.close()
    return extracted
