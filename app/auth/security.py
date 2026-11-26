"""Request-level protection: CSRF / Origin checks, client address, rate limiting and lockouts.

CSRF defence has three layers:

1. Session cookies are ``SameSite=Lax``, so other sites cannot send them with a POST.
2. Every state-changing request (POST, PUT, PATCH, DELETE) must carry ``X-Faseeh-Request: 1``.
   A cross-site page cannot add a custom header without a CORS preflight, which the backend refuses
   for unknown origins. Plain HTML forms cannot add headers at all.
3. When the browser sends ``Origin`` (or only ``Referer``), it must be one of the allowed origins
   (local Vite origins + ``CORS_ORIGINS`` / ``ALLOWED_ORIGINS``) or the request's own host
   (same-origin behind the ``/api`` reverse proxy).

Rate limiting is persistent: every failed sign-in is a row in ``auth_failures``, so counts and
lockouts survive restarts and are shared by every worker process that uses the same SQLite file.
After ``max`` failures inside the window, the username (or address) is locked for
``base * 2^(failures - max)`` seconds, capped at ``lockout_max_seconds``.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

from app.auth.sessions import request_host
from app.config import get_auth_settings

CSRF_HEADER = "x-faseeh-request"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def client_ip(request: Request) -> str:
    """The caller's address. Behind the nginx proxy (``TRUST_PROXY_HEADERS=true``) this is the last
    address nginx appended to ``X-Forwarded-For``; otherwise the TCP peer."""
    if get_auth_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-forwarded-for", "")
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if hops:
            return hops[-1]
        real = request.headers.get("x-real-ip")
        if real:
            return real.strip()
    return request.client.host if request.client else "unknown"


def ip_hash(request: Request) -> str:
    """Addresses are stored hashed (rate limiting and audit only), never in clear text."""
    return hashlib.sha256(f"faseeh-ip|{client_ip(request)}".encode()).hexdigest()[:32]


def _origin_of(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower() if parts.scheme and parts.netloc else ""


def origin_allowed(request: Request) -> bool:
    origin = request.headers.get("origin") or _origin_of(request.headers.get("referer", ""))
    if not origin or origin == "null":
        # No browser origin at all: a non-browser client (curl, tests). It still needs the custom
        # header and, for anything private, a session cookie it can only get by signing in.
        return origin != "null"
    origin = origin.rstrip("/").lower()
    if origin in {o.rstrip("/").lower() for o in get_auth_settings().allowed_origins}:
        return True
    host = urlsplit(origin).hostname or ""
    return bool(host) and host == request_host(request)


def enforce_csrf(request: Request) -> None:
    """Raise 403 for a state-changing request without the custom header or from a foreign origin."""
    if request.method.upper() in SAFE_METHODS:
        return
    if request.headers.get(CSRF_HEADER) != "1":
        raise HTTPException(status_code=403, detail={"code": "csrf_header_missing",
                                                     "message": "The request is missing a required header."})
    if not origin_allowed(request):
        raise HTTPException(status_code=403, detail={"code": "origin_not_allowed",
                                                     "message": "Requests from this origin are not allowed."})


# ---------------------------------------------------------------------- rate limiting

@dataclass(frozen=True)
class Lockout:
    locked: bool
    retry_after: int = 0


def _lock_seconds(failures: int, maximum: int) -> int:
    s = get_auth_settings()
    if failures < maximum:
        return 0
    return int(min(s.lockout_max_seconds, s.lockout_base_seconds * math.pow(2, failures - maximum)))


def check_lockout(repo: Any, scope: str, username: Optional[str], address_hash: str) -> Lockout:
    """Whether this username or address is currently locked out for ``scope``."""
    s = get_auth_settings()
    at = datetime.now(timezone.utc)
    since = (at - timedelta(seconds=s.failure_window_seconds)).isoformat()
    stats = repo.auth_failure_stats(scope, username, address_hash, since)
    user_max = s.max_developer_failures if scope == "developer" else s.max_failures_per_user
    waits = []
    for count, last, maximum in ((stats["user_count"], stats["user_last"], user_max),
                                 (stats["ip_count"], stats["ip_last"], s.max_failures_per_ip)):
        seconds = _lock_seconds(count, maximum)
        if seconds and last:
            remaining = (datetime.fromisoformat(last) + timedelta(seconds=seconds) - at).total_seconds()
            if remaining > 0:
                waits.append(math.ceil(remaining))
    return Lockout(True, max(waits)) if waits else Lockout(False)


def too_many_attempts(retry_after: int) -> HTTPException:
    return HTTPException(status_code=429, headers={"Retry-After": str(max(1, retry_after))},
                         detail={"code": "too_many_attempts",
                                 "message": "Too many attempts. Please wait and try again.",
                                 "retry_after": max(1, retry_after)})


def purge_old_failures(repo: Any) -> None:
    """Failures older than a day can no longer lock anyone out; drop them."""
    repo.purge_auth_failures((datetime.now(timezone.utc) - timedelta(days=1)).isoformat())
