"""Orchestration: ingest a document, answer questions, generate the summary."""
from __future__ import annotations

import json
import re

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import get_logger
from app.db.models import Chunk, Document, Summary
from app.rag import retrieval
from app.rag.chunk import chunk_pages
from app.rag.extract import extract_pages
from app.rag.prompts import (
    CHAT_SYSTEM,
    SUMMARY_SYSTEM,
    build_chat_prompt,
    build_summary_prompt,
)
from app.services import bedrock, storage

logger = get_logger("app.rag.pipeline")

# Token budget for building summary context from chunks.
_SUMMARY_CONTEXT_TOKEN_BUDGET = 12000


async def process_document(session: AsyncSession, document_id: str) -> None:
    """Extract -> chunk -> embed -> store. Updates document status in place."""
    document = await session.get(Document, document_id)
    if document is None:
        logger.warning("process_missing_document", extra={"document_id": document_id})
        return

    document.status = "processing"
    document.error = None
    await session.commit()

    try:
        pdf_bytes = storage.read_pdf(document.storage_path)
        pages = extract_pages(pdf_bytes)
        chunks = chunk_pages(pages)

        # Clear any prior chunks (re-processing safety), then embed + insert.
        await session.execute(delete(Chunk).where(Chunk.document_id == document_id))

        contents = [c.content for c in chunks]
        embeddings = await bedrock.embed_texts(contents)

        for tc, emb in zip(chunks, embeddings, strict=True):
            session.add(
                Chunk(
                    document_id=document_id,
                    chunk_index=tc.chunk_index,
                    page_number=tc.page_number,
                    content=tc.content,
                    token_count=tc.token_count,
                    embedding=emb,
                )
            )

        document.page_count = len({p for p, _ in pages})
        document.chunk_count = len(chunks)
        document.status = "ready"
        await session.commit()
        logger.info(
            "document_processed",
            extra={"document_id": document_id, "chunks": len(chunks)},
        )
    except Exception as exc:  # noqa: BLE001 - record failure, surface via status
        await session.rollback()
        document = await session.get(Document, document_id)
        if document is not None:
            document.status = "failed"
            document.error = str(exc)[:1000]
            await session.commit()
        logger.exception("document_processing_failed", extra={"document_id": document_id})


async def answer_question(
    session: AsyncSession, document_id: str, question: str
) -> dict:
    retrieved = await retrieval.retrieve(session, document_id, question)

    if not retrieved:
        return {
            "answer": "I could not find this information in the document.",
            "citations": [],
        }

    context_blocks = [f"[p.{r.page_number}] {r.content}" for r in retrieved]
    answer = await bedrock.converse(
        system_prompt=CHAT_SYSTEM,
        user_message=build_chat_prompt(question, context_blocks),
        model_id=settings.bedrock_chat_model_id,
        max_tokens=800,
        temperature=0.1,
    )

    citations = [
        {
            "chunk_id": r.chunk_id,
            "page_number": r.page_number,
            "snippet": (r.content[:280] + "…") if len(r.content) > 280 else r.content,
            "score": round(1 - r.distance, 4),
        }
        for r in retrieved
    ]
    return {"answer": answer, "citations": citations}


def _parse_summary_json(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.MULTILINE).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    candidate = match.group(0) if match else cleaned
    keys = ("key_obligations", "potential_risks", "missing_information", "recommended_actions")
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError:
        return {k: [] for k in keys}
    return {k: list(data.get(k, []) or []) for k in keys}


async def generate_summary(session: AsyncSession, document_id: str) -> dict:
    stmt = (
        select(Chunk)
        .where(Chunk.document_id == document_id)
        .order_by(Chunk.chunk_index)
    )
    chunks = (await session.execute(stmt)).scalars().all()

    context_blocks: list[str] = []
    budget = 0
    for c in chunks:
        if budget + c.token_count > _SUMMARY_CONTEXT_TOKEN_BUDGET:
            break
        context_blocks.append(f"[p.{c.page_number}] {c.content}")
        budget += c.token_count

    raw = await bedrock.converse(
        system_prompt=SUMMARY_SYSTEM,
        user_message=build_summary_prompt(context_blocks),
        model_id=settings.bedrock_summary_model_id,
        max_tokens=1500,
        temperature=0.2,
    )
    payload = _parse_summary_json(raw)

    existing = (
        await session.execute(select(Summary).where(Summary.document_id == document_id))
    ).scalar_one_or_none()
    if existing:
        existing.payload = payload
        existing.model = settings.bedrock_summary_model_id
    else:
        session.add(
            Summary(
                document_id=document_id,
                payload=payload,
                model=settings.bedrock_summary_model_id,
            )
        )
    await session.commit()
    return payload
