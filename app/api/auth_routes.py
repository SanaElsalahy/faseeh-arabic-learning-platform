"""Authentication endpoints: the contract the React login page uses.

STAGE 1 (current): accounts are NOT implemented. There is no users table, no password storage and
no session storage yet, so every sign-in, sign-up and developer sign-in request answers
``501 Not Implemented`` with the stable code ``auth_not_available``. ``GET /auth/session`` reports
``auth_available: false`` so the frontend can say so honestly instead of pretending to log in.

STAGE 2 replaces the bodies below (see docs/stage-2-plan.md):
- Argon2id password hashing (argon2-cffi); usernames unique and case-insensitive.
- Opaque random session tokens; only their SHA-256 hash is stored (``auth_sessions``).
- ``faseeh_session`` / ``faseeh_dev_session`` cookies: HttpOnly, SameSite=Lax, Secure outside
  localhost; learner and developer sessions are separate, developer sessions are short-lived.
- Developer sign-in needs a valid account, a username in ``DEVELOPER_USERNAMES`` and the
  ``DEVELOPER_KEY`` (compared with ``hmac.compare_digest``); every failure returns the same
  generic message. Failures are rate-limited and locked out (``auth_failures``).
- CSRF: Origin allow-list plus a required custom header on state-changing requests.

The request models are already final so the frontend contract does not change in Stage 2.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/auth", tags=["auth"])

NOT_AVAILABLE = {
    "code": "auth_not_available",
    "message": "Accounts are not available on this server yet.",
}


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)


class DeveloperCredentials(Credentials):
    developer_key: str = Field(min_length=1, max_length=512)


@router.get("/session")
def session() -> dict:
    """Who is signed in. Stage 1: nobody can be, and the response says so."""
    return {"authenticated": False, "auth_available": False, "user": None}


@router.post("/signup", status_code=501)
def signup(_: Credentials) -> dict:
    raise HTTPException(status_code=501, detail=NOT_AVAILABLE)


@router.post("/login", status_code=501)
def login(_: Credentials) -> dict:
    raise HTTPException(status_code=501, detail=NOT_AVAILABLE)


@router.post("/developer/login", status_code=501)
def developer_login(_: DeveloperCredentials) -> dict:
    raise HTTPException(status_code=501, detail=NOT_AVAILABLE)


@router.post("/logout")
def logout() -> dict:
    # Nothing to end yet; answering OK keeps sign-out in the frontend simple and idempotent.
    return {"ok": True}
