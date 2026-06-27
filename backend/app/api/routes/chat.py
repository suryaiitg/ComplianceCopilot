"""Question answering over a document (RAG)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError, ValidationError
from app.core.security import AuthUser, get_current_user
from app.db.models import Document, Message
from app.db.session import get_session
from app.rag import pipeline
from app.schemas import ChatRequest, ChatResponse

router = APIRouter(prefix="/documents", tags=["chat"])


@router.post("/{document_id}/chat", response_model=ChatResponse)
async def chat(
    document_id: str,
    body: ChatRequest,
    session: AsyncSession = Depends(get_session),
    user: AuthUser = Depends(get_current_user),
) -> ChatResponse:
    doc = await session.get(Document, document_id)
    if doc is None or doc.user_id != user.id:
        raise NotFoundError("Document not found.")
    if doc.status != "ready":
        raise ValidationError(f"Document is not ready (status: {doc.status}).")

    result = await pipeline.answer_question(session, document_id, body.question)

    # Persist the turn for history (best-effort, non-blocking semantics).
    session.add(
        Message(document_id=document_id, user_id=user.id, role="user", content=body.question)
    )
    session.add(
        Message(
            document_id=document_id,
            user_id=user.id,
            role="assistant",
            content=result["answer"],
            citations={"items": result["citations"]},
        )
    )
    await session.commit()
    return ChatResponse(**result)
