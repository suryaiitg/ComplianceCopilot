"""Vector retrieval over pgvector (cosine distance), scoped to one document."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import Chunk
from app.services import bedrock


@dataclass
class RetrievedChunk:
    chunk_id: str
    page_number: int
    content: str
    distance: float


async def retrieve(
    session: AsyncSession,
    document_id: str,
    query: str,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    k = top_k or settings.retrieval_top_k
    query_embedding = await bedrock.embed_text(query)

    distance = Chunk.embedding.cosine_distance(query_embedding).label("distance")
    stmt = (
        select(Chunk, distance)
        .where(Chunk.document_id == document_id)
        .order_by(distance)
        .limit(k)
    )
    rows = (await session.execute(stmt)).all()

    results: list[RetrievedChunk] = []
    for chunk, dist in rows:
        if dist is not None and dist <= settings.retrieval_max_distance:
            results.append(
                RetrievedChunk(chunk.id, chunk.page_number, chunk.content, float(dist))
            )
    return results
