"""Authentication routes.

In ``dev`` mode we issue a backend-signed token so the app is fully usable
without a Cognito pool. In ``cognito`` mode the SPA authenticates against the
Hosted UI and this endpoint is disabled (the API only verifies tokens).
"""
from __future__ import annotations

import hashlib

from fastapi import APIRouter, Depends

from app.core.config import settings
from app.core.errors import ForbiddenError
from app.core.security import AuthUser, get_current_user, issue_dev_token
from app.schemas import DevLoginRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_id_for_email(email: str) -> str:
    return "dev_" + hashlib.sha256(email.lower().encode()).hexdigest()[:24]


@router.post("/dev-login", response_model=TokenResponse)
async def dev_login(body: DevLoginRequest) -> TokenResponse:
    if settings.auth_mode != "dev":
        raise ForbiddenError("Dev login is disabled; sign in via Cognito.")
    email = body.email.strip().lower()
    user_id = _user_id_for_email(email)
    token = issue_dev_token(user_id, email)
    return TokenResponse(access_token=token, user_id=user_id, email=email)


@router.get("/me", response_model=dict)
async def me(user: AuthUser = Depends(get_current_user)) -> dict:
    return {"user_id": user.id, "email": user.email}
