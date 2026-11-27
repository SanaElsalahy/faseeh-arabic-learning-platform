"""Authentication endpoints used by the React sign-in page.

- ``POST /auth/signup``: new learner account + its own new learner record (role always ``learner``).
- ``POST /auth/login``: learner sign-in.
- ``POST /auth/developer/login``: developer sign-in. Needs all of: a valid account with the
  ``developer`` role, a username in ``DEVELOPER_USERNAMES`` and the ``DEVELOPER_KEY``. Every failure
  gives the same answer, so a caller cannot tell which part was wrong.
- ``POST /auth/logout``: revokes the server-side session(s) and clears the cookies.
- ``GET /auth/session``: who is signed in (safe fields only).

Responses never contain password hashes, session tokens or the developer key. Sessions are opaque
random tokens in HttpOnly cookies; only their SHA-256 hash is stored (see ``app/auth/sessions.py``).
Failed attempts are rate-limited with persistent lockouts (``app/auth/security.py``).
"""

from __future__ import annotations

import hmac
import re
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from app.auth import passwords
from app.auth.deps import Principal, get_repository, optional_user
from app.auth.security import check_lockout, enforce_csrf, ip_hash, purge_old_failures, too_many_attempts
from app.auth.sessions import (COOKIES, clear_session_cookies, expiry_for, key_fingerprint, new_token,
                               set_session_cookie, token_hash)
from app.auth.bootstrap import ensure_developer_account
from app.config import MIN_DEVELOPER_KEY, developer_key, developer_key_for, developer_keys, get_auth_settings
from app.database.auth_store import UsernameTakenError

router = APIRouter(prefix="/auth", tags=["auth"])

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
INVALID_CREDENTIALS = {"code": "invalid_credentials", "message": "The username or password is incorrect."}
DEVELOPER_DENIED = {"code": "developer_auth_failed", "message": "Developer sign-in failed."}


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)


class SignupRequest(Credentials):
    @field_validator("username")
    @classmethod
    def _username(cls, value: str) -> str:
        value = value.strip()
        if not USERNAME_PATTERN.fullmatch(value):
            raise ValueError("Use 3-32 letters, digits, dots, dashes or underscores.")
        return value

    @field_validator("password")
    @classmethod
    def _password(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("The password cannot be only spaces.")
        return value


class DeveloperCredentials(BaseModel):
    """Personal-key developers send username + key; the shared-key (legacy) mode also needs a password."""
    username: str = Field(min_length=3, max_length=32)
    password: Optional[str] = Field(default=None, max_length=128)
    developer_key: str = Field(min_length=1, max_length=512)


# ---------------------------------------------------------------------- helpers

def session_payload(principal: Optional[Principal] = None, *, user: Optional[dict[str, Any]] = None,
                    kind: Optional[str] = None) -> dict[str, Any]:
    """The only shape in which an account leaves the server."""
    if principal is not None:
        user = {"id": principal.user_id, "username": principal.username, "display_name": principal.display_name,
                "role": principal.role, "learner_id": principal.learner_id}
        kind = principal.kind
    if not user:
        return {"authenticated": False, "auth_available": True, "user": None}
    role = "developer" if kind == "developer" else "learner"
    return {"authenticated": True, "auth_available": True,
            "user": {"id": user["id"], "username": user["display_name"] or user["username"],
                     "display_name": user["display_name"] or user["username"], "role": role,
                     "learner_id": user["learner_id"], "session": kind}}


def _start_session(request: Request, response: Response, repo: Any, user: dict[str, Any], kind: str) -> None:
    token = new_token()
    repo.create_auth_session(token_hash=token_hash(token), user_id=user["id"], kind=kind,
                             expires_at=expiry_for(kind),
                             key_fingerprint=key_fingerprint(developer_key_for(user["username"]))
                             if kind == "developer" else None,
                             user_agent=request.headers.get("user-agent"), ip_hash=ip_hash(request))
    set_session_cookie(response, request, kind, token)
    repo.touch_user(user["id"])


def _end_existing(request: Request, repo: Any, kind: str) -> None:
    token = request.cookies.get(COOKIES[kind])
    if token:
        repo.revoke_auth_session(token_hash(token), reason="replaced")


def _verify(repo: Any, username: str, password: str) -> Optional[dict[str, Any]]:
    """The account when the password matches and the account is enabled, else None (constant work)."""
    record = repo.get_user_credentials(username)
    ok = passwords.verify_password(record["password_hash"] if record else None, password)
    if not ok or record is None or record["disabled"]:
        return None
    if passwords.needs_rehash(record["password_hash"]):
        repo.rehash_password(record["id"], passwords.hash_password(password))
    return {k: v for k, v in record.items() if k != "password_hash"}


# ---------------------------------------------------------------------- endpoints

@router.get("/session")
def session(principal: Optional[Principal] = Depends(optional_user)) -> dict:
    return session_payload(principal)


@router.post("/signup", status_code=201)
def signup(body: SignupRequest, request: Request, response: Response) -> dict:
    enforce_csrf(request)
    repo = get_repository()
    address = ip_hash(request)
    lock = check_lockout(repo, "signup", None, address)
    if lock.locked:
        raise too_many_attempts(lock.retry_after)
    try:
        user = repo.create_user_with_learner(body.username.lower(), body.username,
                                             passwords.hash_password(body.password))
    except UsernameTakenError:
        # Counted per address so the endpoint cannot be used to enumerate usernames quickly.
        repo.record_auth_failure("signup", None, address)
        raise HTTPException(status_code=409, detail={"code": "username_taken",
                                                     "message": "That username is already taken."}) from None
    _end_existing(request, repo, "learner")
    _start_session(request, response, repo, user, "learner")
    return session_payload(user=user, kind="learner")


@router.post("/login")
def login(body: Credentials, request: Request, response: Response) -> dict:
    enforce_csrf(request)
    repo = get_repository()
    username = body.username.strip().lower()
    address = ip_hash(request)
    lock = check_lockout(repo, "learner", username, address)
    if lock.locked:
        raise too_many_attempts(lock.retry_after)
    user = _verify(repo, username, body.password)
    if user is None:
        repo.record_auth_failure("learner", username, address)
        purge_old_failures(repo)
        raise HTTPException(status_code=401, detail=INVALID_CREDENTIALS)
    repo.clear_auth_failures("learner", username)
    _end_existing(request, repo, "learner")
    _start_session(request, response, repo, user, "learner")
    return session_payload(user=user, kind="learner")


@router.post("/developer/login")
def developer_login(body: DeveloperCredentials, request: Request, response: Response) -> dict:
    enforce_csrf(request)
    repo = get_repository()
    username = body.username.strip().lower()
    address = ip_hash(request)
    lock = check_lockout(repo, "developer", username, address)
    if lock.locked:
        raise too_many_attempts(lock.retry_after)
    settings = get_auth_settings()
    own_key = developer_keys().get(username)
    if own_key is not None:
        # Personal key (DEVELOPERS=name:key): username + this developer's own key, no password.
        key_ok = hmac.compare_digest(body.developer_key.encode("utf-8"), own_key.encode("utf-8"))
        user = ensure_developer_account(repo, username) if key_ok else None
        if user is not None and user.get("disabled"):
            user = None
        allowed = key_ok and user is not None
    else:
        # Shared key (legacy): account with the developer role + listed username + password + key.
        # Evaluate every condition (password hashing included) so failures take similar time.
        configured_key = developer_key()
        key_ok = len(configured_key) >= MIN_DEVELOPER_KEY and hmac.compare_digest(
            body.developer_key.encode("utf-8"), configured_key.encode("utf-8"))
        user = _verify(repo, username, body.password or "")
        listed = username in settings.developer_usernames
        allowed = key_ok and listed and user is not None and user["role"] == "developer"
    if not allowed:
        repo.record_auth_failure("developer", username, address)
        purge_old_failures(repo)
        repo.audit(actor=username or "unknown", action="developer_login_failed", target_type="user",
                   target_id=str(user["id"]) if user else None, ip_hash=address, detail={})
        raise HTTPException(status_code=401, detail=DEVELOPER_DENIED)
    repo.clear_auth_failures("developer", username)
    _end_existing(request, repo, "developer")
    _start_session(request, response, repo, user, "developer")
    repo.audit(actor=user["username"], actor_user_id=user["id"], action="developer_login", target_type="user",
               target_id=str(user["id"]), ip_hash=address, detail={})
    return session_payload(user=user, kind="developer")


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    enforce_csrf(request)
    tokens = [request.cookies.get(name) for name in COOKIES.values()]
    if any(tokens):
        repo = get_repository()
        for token in tokens:
            if token:
                repo.revoke_auth_session(token_hash(token), reason="logout")
    clear_session_cookies(response, request)
    return {"ok": True}
