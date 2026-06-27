"""PDF text extraction (text-based PDFs). Returns text per 1-indexed page.

Scanned/image PDFs would need OCR (Textract) — documented as a future step.
"""
from __future__ import annotations

import io

from pypdf import PdfReader

from app.core.errors import ValidationError


def extract_pages(pdf_bytes: bytes) -> list[tuple[int, str]]:
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
    except Exception as exc:  # noqa: BLE001 - surface as a clean client error
        raise ValidationError("Could not read the PDF file.") from exc

    pages: list[tuple[int, str]] = []
    for idx, page in enumerate(reader.pages, start=1):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append((idx, text))

    if not pages:
        raise ValidationError(
            "No extractable text found. The PDF may be scanned images (OCR not yet supported)."
        )
    return pages
