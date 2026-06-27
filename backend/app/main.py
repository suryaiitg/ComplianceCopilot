"""Compliance Copilot API entrypoint."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, chat, documents, health, summary
from app.core.config import settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging, get_logger

configure_logging(settings.log_level)
logger = get_logger("app.main")

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Upload compliance PDFs, ask grounded questions (RAG), and generate risk summaries.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)
app.include_router(chat.router)
app.include_router(summary.router)


@app.on_event("startup")
async def _startup() -> None:
    logger.info(
        "api_startup",
        extra={
            "environment": settings.environment,
            "auth_mode": settings.auth_mode,
            "region": settings.aws_region,
            "chat_model": settings.bedrock_chat_model_id,
        },
    )
