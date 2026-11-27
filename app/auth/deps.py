"""FastAPI dependencies: who is calling, and may they touch this learner or placement session?

Access is decided only from the server-side session found through the HttpOnly cookie. Nothing the
browser can edit (query strings, local storage, request bodies, learner ids in the URL) grants
access by itself.

- :func:`require_user`: any valid learner or developer session (401 otherwise).
- :func:`require_developer`: a developer session whose account still has the ``developer`` role,
  whose username is still in ``DEVELOPER_USERNAMES`` and which was admitted by the current
  ``DEVELOPER_KEY``. Checked on every request, so removing a name or rotating the key takes effect
  at once.
- :func:`learner_access`: the ``{learner_id}`` in the path must be the caller's own learner record.
  Developers read other learners only through the read-only ``/dev`` API.
- :func:`placement_access`: the placement session must belong to the caller's learner record.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Any, Optional

from fastapi import Depends, HTTPException, Request

from app.auth import context
from app.auth.sessions import (COOKIES, DEVELOPER_COOKIE, LEARNER_COOKIE, key_fingerprint, session_state,
                               should_touch, token_hash)
from app.config import developer_key, get_auth_settings, developer_key_for


@dataclass(frozen=True)
class Principal:
    user_id: int
    username: str
    display_name: str
    role: str
    learner_id: str
    kind: str             # session kind: learner | developer
    session_id: str

    @property
    def is_developer(self) -> bool:
        return self.kind == "developer"


def get_repository() -> Any:
    """The SQLite repository of the running Supervisor (looked up at call time for tests)."""
    import app.main as main  # local import: app.main imports this module
    repo = getattr(getattr(main.supervisor, "memory", None), "repository", None)
    if repo is None or not hasattr(repo, "get_auth_session"):
        raise HTTPException(status_code=503, detail={"code": "accounts_unavailable",
                                                     "message": "Accounts are temporarily unavailable."})
    return repo


def _unauthorized(code: str, message: str) -> HTTPException:
    return HTTPException(status_code=401, detail={"code": code, "message": message})


def developer_authorised(row: dict[str, Any]) -> bool:
    """Every condition a developer session must still meet, re-checked on each request."""
    settings = get_auth_settings()
    key = developer_key_for(row["username"])
    return (row["kind"] == "developer" and row["role"] == "developer" and not row["disabled"]
            and settings.developer_key_configured and len(key) >= 32
            and row["username"].lower() in settings.developer_usernames
            and bool(row.get("key_fingerprint"))
            and hmac.compare_digest(row["key_fingerprint"], key_fingerprint(key)))


def _session_from_cookie(request: Request, repo: Any, cookie: str) -> tuple[Optional[Principal], Optional[str]]:
    """(principal, failure) for one cookie. failure is None when no cookie was sent."""
    token = request.cookies.get(cookie)
    if not token:
        return None, None
    hashed = token_hash(token)
    row = repo.get_auth_session(hashed)
    expected = "developer" if cookie == DEVELOPER_COOKIE else "learner"
    if row is None or row["kind"] != expected:
        return None, "invalid"
    state = session_state(row)
    if state != "valid" or row["disabled"]:
        if state in {"expired", "idle"}:
            repo.revoke_auth_session(hashed, reason=f"{state}_timeout")
        return None, "expired"
    if expected == "developer" and not developer_authorised(row):
        repo.revoke_auth_session(hashed, reason="developer_authorisation_lost")
        return None, "expired"
    if should_touch(row):
        repo.touch_auth_session(row["session_id"])
        repo.touch_user(row["user_id"])
    return Principal(user_id=row["user_id"], username=row["username"], display_name=row["display_name"],
                     role=row["role"], learner_id=row["learner_id"], kind=row["kind"],
                     session_id=row["session_id"]), None


def resolve_principal(request: Request) -> tuple[Optional[Principal], Optional[str]]:
    """The caller (developer session first, then learner session) and why there is none."""
    cached = getattr(request.state, "faseeh_principal", None)
    if cached is not None:
        return cached
    if not any(request.cookies.get(name) for name in COOKIES.values()):
        result: tuple[Optional[Principal], Optional[str]] = (None, None)
    else:
        repo = get_repository()
        principal, failure = _session_from_cookie(request, repo, DEVELOPER_COOKIE)
        if principal is None:
            learner, learner_failure = _session_from_cookie(request, repo, LEARNER_COOKIE)
            principal, failure = learner, failure or learner_failure
            if learner is not None:
                failure = None
        result = (principal, failure)
    request.state.faseeh_principal = result
    if result[0] is not None:
        context.update(user_id=result[0].user_id, learner_id=result[0].learner_id)
    return result


def optional_user(request: Request) -> Optional[Principal]:
    return resolve_principal(request)[0]


def require_user(request: Request) -> Principal:
    principal, failure = resolve_principal(request)
    if principal is None:
        if failure:
            raise _unauthorized("session_expired", "Your session has ended. Please sign in again.")
        raise _unauthorized("not_authenticated", "Please sign in.")
    return principal


def require_developer(request: Request) -> Principal:
    principal, failure = resolve_principal(request)
    if principal is None:
        if failure:
            raise _unauthorized("session_expired", "Your session has ended. Please sign in again.")
        raise _unauthorized("not_authenticated", "Developer sign-in required.")
    if not principal.is_developer:
        raise HTTPException(status_code=403, detail={"code": "developer_required",
                                                     "message": "Developer access is required."})
    return principal


def learner_access(learner_id: str, principal: Principal = Depends(require_user)) -> Principal:
    """The path's learner must be the caller's own record. Same answer whether or not it exists."""
    if not hmac.compare_digest(learner_id.encode("utf-8"), principal.learner_id.encode("utf-8")):
        raise HTTPException(status_code=403, detail={"code": "forbidden",
                                                     "message": "You can only access your own learning data."})
    return principal


def placement_access(session_id: str, principal: Principal = Depends(require_user)) -> Principal:
    """The placement session must belong to the caller. Unknown and foreign sessions both give 404."""
    import app.main as main
    try:
        session = main.supervisor.placement.get(session_id)
    except KeyError:
        session = None
    if session is None or session.learner_id != principal.learner_id:
        raise HTTPException(status_code=404, detail="Placement session not found")
    return principal
