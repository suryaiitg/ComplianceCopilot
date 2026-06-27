"""Compliance risk summary generation + retrieval."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationError
from app.core.security import AuthUser, get_current_user
from app.db.models import Document, Summary
from app.db.session import get_session
from app.rag import pipeline
from app.schemas import SummaryOut

router = APIRouter(prefix="/documents", tags=["summary"])


async def _owned(session: AsyncSession, document_id: str, user: AuthUser) -> Document:
    doc = await session.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise NotFoundError("Document not found.")
    return doc


@router.post("/{document_id}/summary", response_model=SummaryOut)
async def create_summary(
    document_id: str,
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
) -> SummaryOut:
    doc = await _owned(session, document_id, user)
    if doc.status != "ready":
        raise ValidationError(f"Document is not ready (status: {doc.status}).")
    payload = await pipeline.generate_summary(session, document_id)
    return SummaryOut(document_id=document_id, **payload)


@router.get("/{document_id}/summary", response_model=SummaryOut)
async def get_summary(
    document_id: str,
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
) -> SummaryOut:
    await _owned(session, document_id, user)
    summary = (
        await session.execute(select(Summary).where(Summary.document_id == document_id))
    ).scalar_one_or_none()
    if summary is None:
        raise NotFoundError("No summary generated yet.")
    return SummaryOut(
        document_id=document_id,
        model=summary.model,
        generated_at=summary.created_at,
        **summary.payload,
    )
