"""Local-disk PDF storage for the EC2 demo.

Kept behind a tiny interface so it can be swapped for S3 in the serverless
target without touching callers.
"""
from __future__ import annotations

import os
from pathlib import Path

from app.core.config import settings


def _ensure_dir() -> Path:
    path = Path(settings.storage_dir)
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_pdf(document_id: str, data: bytes) -> str:
    target = _ensure_dir() / f"{document_id}.pdf"
    target.write_bytes(data)
    return str(target)


def read_pdf(storage_path: str) -> bytes:
    return Path(storage_path).read_bytes()


def delete_pdf(storage_path: str) -> None:
    try:
        os.remove(storage_path)
    except FileNotFoundError:
        pass
