"""Opaque session tokens and the session cookies.

- A token is 32 random bytes from :mod:`secrets` (URL-safe text). The browser holds it in an
  HttpOnly cookie that JavaScript cannot read; the database holds only its SHA-256 hash.
- Learner and developer sessions use separate cookies (``faseeh_session`` and
  ``faseeh_dev_session``) and separate lifetimes: learners 7 days of inactivity (30 days at most),
  developers 30 minutes of inactivity and 8 hours at most (all configurable, see ``app/config.py``).
- Cookies: ``HttpOnly``, ``SameSite=Lax``, ``Path=/``, and ``Secure`` on every host except
  localhost / 127.0.0.1 (``SESSION_SECURE_COOKIES=true|false`` overrides the automatic choice).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import Request, Response

from app.config import AuthSettings, developer_key, get_auth_settings

LEARNER_COOKIE = "faseeh_session"
DEVELOPER_COOKIE = "faseeh_dev_session"
COOKIES = {"learner": LEARNER_COOKIE, "developer": DEVELOPER_COOKIE}
# Writing last_seen_at on every request would turn each read into a write; once a minute is enough.
TOUCH_INTERVAL_SECONDS = 60
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def key_fingerprint(key: Optional[str] = None) -> str:
    """Short one-way fingerprint of the developer key, stored on developer sessions.

    Rotating ``DEVELOPER_KEY`` changes the fingerprint, which ends every developer session that the
    old key admitted. The key cannot be recovered from it.
    """
    value = developer_key() if key is None else key
    return hmac.new(b"faseeh-developer-key-fingerprint", value.encode("utf-8"), hashlib.sha256).hexdigest()[:32]


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts)


def now() -> datetime:
    return datetime.now(timezone.utc)


def lifetimes(kind: str, settings: Optional[AuthSettings] = None) -> tuple[int, int]:
    """(idle seconds, absolute seconds) for a session kind."""
    s = settings or get_auth_settings()
    if kind == "developer":
        return s.developer_idle_seconds, s.developer_max_seconds
    return s.learner_idle_seconds, s.learner_max_seconds


def expiry_for(kind: str) -> str:
    _, absolute = lifetimes(kind)
    return (now() + timedelta(seconds=absolute)).isoformat()


def session_state(row: dict[str, Any], *, at: Optional[datetime] = None) -> str:
    """``valid``, ``revoked``, ``expired`` (absolute limit) or ``idle`` (inactivity limit)."""
    at = at or now()
    if row.get("revoked_at"):
        return "revoked"
    if at >= _parse(row["expires_at"]):
        return "expired"
    idle, _ = lifetimes(row["kind"])
    if (at - _parse(row["last_seen_at"])).total_seconds() > idle:
        return "idle"
    return "valid"


def should_touch(row: dict[str, Any], *, at: Optional[datetime] = None) -> bool:
    return ((at or now()) - _parse(row["last_seen_at"])).total_seconds() >= TOUCH_INTERVAL_SECONDS


def request_host(request: Request) -> str:
    settings = get_auth_settings()
    host = request.headers.get("x-forwarded-host") if settings.trust_proxy_headers else None
    host = (host or request.headers.get("host") or request.url.hostname or "").split(",")[0].strip()
    if host.startswith("["):  # [::1]:8000
        return host[1:].split("]")[0].lower()
    return host.rsplit(":", 1)[0].lower() if host.count(":") == 1 else host.lower()


def secure_cookie(request: Request) -> bool:
    mode = get_auth_settings().secure_cookies
    if mode in {"true", "1", "yes", "on"}:
        return True
    if mode in {"false", "0", "no", "off"}:
        return False
    return request_host(request) not in LOCAL_HOSTS


def set_session_cookie(response: Response, request: Request, kind: str, token: str) -> None:
    idle, absolute = lifetimes(kind)
    response.set_cookie(COOKIES[kind], token, max_age=absolute if kind == "learner" else min(absolute, idle * 16),
                        path="/", httponly=True, samesite="lax", secure=secure_cookie(request))


def clear_session_cookies(response: Response, request: Request) -> None:
    for name in COOKIES.values():
        response.delete_cookie(name, path="/", httponly=True, samesite="lax", secure=secure_cookie(request))
