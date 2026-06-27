"""Amazon Bedrock client: Titan embeddings + Nova chat (Converse API).

Boto3 is synchronous, so calls are run in a worker thread to stay async-friendly.
Retries cover transient throttling/5xx.
"""
from __future__ import annotations

import asyncio
import json

import boto3
from botocore.config import Config
from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger("app.bedrock")

_client = None


def _get_client():
    global _client
    if _client is None:
        kwargs = {
            "region_name": settings.aws_region,
            "config": Config(retries={"max_attempts": 3, "mode": "standard"}),
        }
        if settings.aws_access_key_id and settings.aws_secret_access_key:
            kwargs["aws_access_key_id"] = settings.aws_access_key_id
            kwargs["aws_secret_access_key"] = settings.aws_secret_access_key
        _client = boto3.client("bedrock-runtime", **kwargs)
    return _client


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
def _embed_sync(text: str) -> list[float]:
    body = json.dumps(
        {"inputText": text, "dimensions": settings.embed_dimensions, "normalize": True}
    )
    resp = _get_client().invoke_model(modelId=settings.bedrock_embed_model_id, body=body)
    payload = json.loads(resp["body"].read())
    return payload["embedding"]


async def embed_text(text: str) -> list[float]:
    return await asyncio.to_thread(_embed_sync, text)


async def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed sequentially (Titan has no batch endpoint); keeps memory bounded."""
    out: list[list[float]] = []
    for chunk in texts:
        out.append(await embed_text(chunk))
    return out


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10))
def _converse_sync(
    model_id: str,
    system_prompt: str,
    user_message: str,
    max_tokens: int,
    temperature: float,
) -> str:
    resp = _get_client().converse(
        modelId=model_id,
        system=[{"text": system_prompt}],
        messages=[{"role": "user", "content": [{"text": user_message}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": temperature},
    )
    parts = resp["output"]["message"]["content"]
    return "".join(p.get("text", "") for p in parts).strip()


async def converse(
    *,
    system_prompt: str,
    user_message: str,
    model_id: str | None = None,
    max_tokens: int = 1024,
    temperature: float = 0.2,
) -> str:
    model = model_id or settings.bedrock_chat_model_id
    return await asyncio.to_thread(
        _converse_sync, model, system_prompt, user_message, max_tokens, temperature
    )
