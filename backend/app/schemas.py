"""Pydantic request/response DTOs."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


# ---- Auth ----
class DevLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: str


# ---- Documents ----
class DocumentOut(BaseModel):
    id: str
    filename: str
    status: str
    page_count: int
    chunk_count: int
    error: str | None = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# ---- Chat ----
class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


class Citation(BaseModel):
    chunk_id: str
    page_number: int
    snippet: str
    score: float


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]


# ---- Summary ----
class SummaryOut(BaseModel):
    document_id: str
    key_obligations: list[str]
    potential_risks: list[str]
    missing_information: list[str]
    recommended_actions: list[str]
    model: str | None = None
    generated_at: datetime | None = None
