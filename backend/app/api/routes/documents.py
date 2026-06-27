"""Document upload, processing status, and listing (per-user scoped)."""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, UploadFile
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import NotFoundError, ValidationError
from app.core.security import AuthUser, get_current_user
from app.db.models import Document
from app.db.session import SessionLocal, get_session
from app.rag import pipeline
from app.schemas import DocumentOut
from app.services import storage

router = APIRouter(prefix="/documents", tags=["documents"])


async def _get_owned_document(
    session: AsyncSession, document_id: str, user: AuthUser
) -> Document:
    doc = await session.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise NotFoundError("Document not found.")
    return doc


async def _process_in_background(document_id: str) -> None:
    """Runs after the response is sent; uses its own DB session."""
    async with SessionLocal() as session:
        await pipeline.process_document(session, document_id)


@router.post("", response_model=DocumentOut, status_code=201)
async def upload_document(
    background: BackgroundTasks,
    file: UploadFile,
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
) -> DocumentOut:
    if (file.content_type or "") not in ("application/pdf", "application/octet-stream"):
        raise ValidationError("Only PDF files are accepted.")

    data = await file.read()
    if not data:
        raise ValidationError("Uploaded file is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ValidationError(f"File exceeds {settings.max_upload_mb} MB limit.")

    doc = Document(
        user_id=user.id,
        filename=file.filename or "document.pdf",
        storage_path="",
        status="uploaded",
    )
    session.add(doc)
    await session.flush()  # assigns doc.id
    doc.storage_path = storage.save_pdf(doc.id, data)
    await session.commit()
    await session.refresh(doc)

    background.add_task(_process_in_background, doc.id)
    return DocumentOut.model_validate(doc)


@router.get("", response_model=list[DocumentOut])
async def list_documents(
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
) -> list[DocumentOut]:
    stmt = (
        select(Document)
        .where(Document.user_id == user.id)
        .order_by(Document.created_at.desc())
    )
    docs = (await session.execute(stmt)).scalars().all()
    return [DocumentOut.model_validate(d) for d in docs]


@router.get("/{document_id}", response_model=DocumentOut)
async def get_document(
    document_id: str,
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
) -> DocumentOut:
    doc = await _get_owned_document(session, document_id, user)
    return DocumentOut.model_validate(doc)


@router.post("/{document_id}/reprocess", response_model=DocumentOut)
async def reprocess_document(
    document_id: str,
    background: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
) -> DocumentOut:
    doc = await _get_owned_document(session, document_id, user)
    doc.status = "uploaded"
    await session.commit()
    background.add_task(_process_in_background, doc.id)
    return DocumentOut.model_validate(doc)


@router.delete("/{document_id}", status_code=204, response_class=Response)
async def delete_document(
    document_id: str,
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
):
    doc = await _get_owned_document(session, document_id, user)
    storage.delete_pdf(doc.storage_path)
    await session.delete(doc)
    await session.commit()
    return Response(status_code=204)
