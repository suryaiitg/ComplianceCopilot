"""Application configuration loaded from environment variables.

All settings are environment-driven so the same image runs locally, on the
shared EC2 box, and (later) in a serverless target with only config changes.
"""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    # ---- Runtime ----
    app_name: str = "Compliance Copilot API"
    environment: str = Field(default="development")
    log_level: str = Field(default="INFO")
    cors_origins: str = Field(default="*")

    # ---- Database ----
    # Async SQLAlchemy URL, e.g. postgresql+asyncpg://cc_app:pw@localhost:5433/compliance_copilot
    database_url: str = Field(
        default="postgresql+asyncpg://cc_app:cc_dev_password@localhost:5433/compliance_copilot"
    )

    # ---- Storage ----
    storage_dir: str = Field(default="/data/uploads")
    max_upload_mb: int = Field(default=25)

    # ---- AWS Bedrock ----
    aws_region: str = Field(default="ap-south-1")
    aws_access_key_id: str | None = Field(default=None)
    aws_secret_access_key: str | None = Field(default=None)
    bedrock_embed_model_id: str = Field(default="amazon.titan-embed-text-v2:0")
    embed_dimensions: int = Field(default=1024)
    # Nova is the proven model on this account/region. Claude can be swapped in
    # once the Anthropic use-case form clears.
    bedrock_chat_model_id: str = Field(default="global.amazon.nova-2-lite-v1:0")
    bedrock_summary_model_id: str = Field(default="global.amazon.nova-2-lite-v1:0")

    # ---- RAG tuning ----
    chunk_tokens: int = Field(default=800)
    chunk_overlap_tokens: int = Field(default=100)
    retrieval_top_k: int = Field(default=5)
    # Cosine distance threshold above which a chunk is considered irrelevant.
    # (pgvector cosine distance: 0 = identical, 2 = opposite.)
    retrieval_max_distance: float = Field(default=0.55)

    # ---- Auth ----
    # dev: backend-issued HS256 token (runnable without a Cognito pool).
    # cognito: verify RS256 JWTs against a Cognito user pool's JWKS.
    auth_mode: Literal["dev", "cognito"] = Field(default="dev")
    dev_jwt_secret: str = Field(default="dev-only-change-me")
    jwt_ttl_minutes: int = Field(default=720)
    cognito_region: str | None = Field(default=None)
    cognito_user_pool_id: str | None = Field(default=None)
    cognito_app_client_id: str | None = Field(default=None)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
