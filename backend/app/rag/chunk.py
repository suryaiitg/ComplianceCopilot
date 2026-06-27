"""Chunking.

Strategy: chunk *within* a page so every chunk maps to exactly one page number
(clean citations). Each page is split on paragraph/sentence boundaries into
windows of ~``chunk_tokens`` with ``chunk_overlap_tokens`` of overlap to preserve
context across boundaries. Token counts are estimated as ~4 chars/token, which is
sufficient for sizing without a tokenizer dependency.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.core.config import settings

_CHARS_PER_TOKEN = 4


@dataclass
class TextChunk:
    chunk_index: int
    page_number: int
    content: str
    token_count: int


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // _CHARS_PER_TOKEN)


def _split_units(text: str) -> list[str]:
    """Split into paragraphs, then sentences, so windows respect boundaries."""
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        if estimate_tokens(para) <= settings.chunk_tokens:
            units.append(para)
        else:
            units.extend(s.strip() for s in re.split(r"(?<=[.!?])\s+", para) if s.strip())
    return units


def chunk_pages(pages: list[tuple[int, str]]) -> list[TextChunk]:
    target = settings.chunk_tokens
    overlap = settings.chunk_overlap_tokens
    chunks: list[TextChunk] = []
    index = 0

    for page_number, text in pages:
        units = _split_units(text)
        buffer: list[str] = []
        buf_tokens = 0

        def flush(buf: list[str]) -> None:
            nonlocal index
            content = " ".join(buf).strip()
            if content:
                chunks.append(
                    TextChunk(index, page_number, content, estimate_tokens(content))
                )
                index += 1

        for unit in units:
            unit_tokens = estimate_tokens(unit)
            if buf_tokens + unit_tokens > target and buffer:
                flush(buffer)
                # Carry overlap: keep trailing units up to ``overlap`` tokens.
                carry: list[str] = []
                carry_tokens = 0
                for prev in reversed(buffer):
                    t = estimate_tokens(prev)
                    if carry_tokens + t > overlap:
                        break
                    carry.insert(0, prev)
                    carry_tokens += t
                buffer = carry
                buf_tokens = carry_tokens
            buffer.append(unit)
            buf_tokens += unit_tokens

        flush(buffer)

    return chunks
