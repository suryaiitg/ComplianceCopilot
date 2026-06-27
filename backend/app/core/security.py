"""Pluggable authentication.

- ``AUTH_MODE=dev``    : backend issues + verifies an HS256 token. Lets the whole
                        app run locally without provisioning a Cognito pool.
- ``AUTH_MODE=cognito``: verify RS256 JWTs against the user pool's JWKS.

Both paths resolve a request to an ``AuthUser`` whose ``id`` scopes documents.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import httpx
from fastapi import Depends, Request
from jose import jwk, jwt
from jose.exceptions import JWTError

from app.core.config import settings
from app.core.errors import UnauthorizedError
from app.core.logging import get_logger

logger = get_logger("app.security")


@dataclass
class AuthUser:
    id: str
    email: str | None = None


# ---------------------------------------------------------------------------
# Dev mode
# ---------------------------------------------------------------------------
def issue_dev_token(user_id: str, email: str) -> str:
    now = int(time.time())
    claims = {
        "sub": user_id,
        "email": email,
        "iat": now,
        "exp": now + settings.jwt_ttl_minutes * 60,
        "token_use": "dev",
    }
    return jwt.encode(claims, settings.dev_jwt_secret, algorithm="HS256")


def _verify_dev_token(token: str) -> AuthUser:
    try:
        claims = jwt.decode(token, settings.dev_jwt_secret, algorithms=["HS256"])
    except JWTError as exc:
        raise UnauthorizedError("Invalid or expired token.") from exc
    return AuthUser(id=claims["sub"], email=claims.get("email"))


# ---------------------------------------------------------------------------
# Cognito mode
# ---------------------------------------------------------------------------
_jwks_cache: dict | None = None
_jwks_fetched_at: float = 0.0
_JWKS_TTL = 3600


def _cognito_issuer() -> str:
    return f"https://cognito-idp.{settings.cognito_region}.amazonaws.com/{settings.cognito_user_pool_id}"


def _get_jwks() -> dict:
    global _jwks_cache, _jwks_fetched_at
    if _jwks_cache and (time.time() - _jwks_fetched_at) < _JWKS_TTL:
        return _jwks_cache
    url = f"{_cognito_issuer()}/.well-known/jwks.json"
    resp = httpx.get(url, timeout=10)
    resp.raise_for_status()
    _jwks_cache = resp.json()
    _jwks_fetched_at = time.time()
    return _jwks_cache


def _audience_matches(claims: dict, client_id: str | None) -> bool:
    if not client_id:
        return True
    token_use = claims.get("token_use")
    if token_use == "id":
        aud = claims.get("aud")
        if aud is None:
            return False
        audiences = aud if isinstance(aud, list) else [aud]
        return client_id in audiences
    if token_use == "access":
        return claims.get("client_id") == client_id
    return False


def _verify_cognito_token(token: str) -> AuthUser:
    claims: dict
    try:
        headers = jwt.get_unverified_header(token)
        if headers.get("alg") != "RS256":
            raise UnauthorizedError("Invalid token algorithm.")

        jwks = _get_jwks()
        key_data = next(
            (k for k in jwks["keys"] if k["kid"] == headers.get("kid")), None
        )
        if key_data is None:
            raise UnauthorizedError("Signing key not found.")

        public_key = jwk.construct(key_data)
        claims = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            issuer=_cognito_issuer(),
            options={"verify_aud": False, "verify_at_hash": False},
        )

        token_use = claims.get("token_use")
        if token_use not in ("id", "access"):
            raise UnauthorizedError("Unrecognized token type.")

        if not _audience_matches(claims, settings.cognito_app_client_id):
            raise UnauthorizedError("Invalid token audience.")
    except UnauthorizedError:
        raise
    except (JWTError, KeyError, httpx.HTTPError) as exc:
        try:
            debug = jwt.get_unverified_claims(token)
            logger.warning(
                "cognito_token_verify_failed",
                extra={
                    "error": str(exc),
                    "token_use": debug.get("token_use"),
                    "aud": debug.get("aud"),
                    "client_id": debug.get("client_id"),
                    "iss": debug.get("iss"),
                },
            )
        except Exception:
            logger.warning("cognito_token_verify_failed", extra={"error": str(exc)})
        raise UnauthorizedError("Invalid or expired token.") from exc

    return AuthUser(
        id=claims["sub"],
        email=claims.get("email")
        or claims.get("username")
        or claims.get("cognito:username"),
    )


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------
def _extract_bearer(request: Request) -> str:
    header = request.headers.get("Authorization", "")
    if not header.lower().startswith("bearer "):
        raise UnauthorizedError("Missing bearer token.")
    return header.split(" ", 1)[1].strip()


async def get_current_user(request: Request) -> AuthUser:
    token = _extract_bearer(request)
    if settings.auth_mode == "cognito":
        return _verify_cognito_token(token)
    return _verify_dev_token(token)


CurrentUser = Depends(get_current_user)
