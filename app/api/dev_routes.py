"""Developer dashboard API (``/dev/*``), protected by a verified developer session.

Every route depends on :func:`~app.auth.deps.require_developer`, which re-checks the session, the
``developer`` role, ``DEVELOPER_USERNAMES`` and the current ``DEVELOPER_KEY`` on each request.

Learner data is **read-only** here: the GET sections never write. The only write routes change
account configuration (link an existing learner record, reset a password, end sessions). Each one
needs the custom CSRF header, runs in a database transaction and is recorded in ``admin_audit``.
No response contains password hashes, session tokens, key fingerprints or secrets: the queries
in ``app/database/dev_queries.py`` never select those columns.
"""

from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.auth import passwords
from app.auth.deps import Principal, get_repository, require_developer
from app.auth.security import enforce_csrf, ip_hash
from app.content.store import get_content_store
from app.database.auth_store import LinkError
from app.database.dev_queries import MAX_PAGE, SECTIONS as DB_SECTIONS

router = APIRouter(prefix="/dev", tags=["developer"])

SECTION_SOURCES: dict[str, str] = {
    "learners": "learners (+ is_demo) joined with users",
    "users": "users (password_hash is never selected)",
    "progress": "attempts and skill_mastery per learner and skill",
    "mastery": "skill_mastery, vocabulary_mastery, grammar_mastery",
    "activities": "content store records (lessons and activities)",
    "attempts": "attempts (answer truncated, score, Critic decision)",
    "placements": "placements and placement_sessions",
    "recommendations": "latest recommendation snapshot per learner",
    "sessions": "learning sessions per learner",
    "runs": "agent_events: one row per Supervisor graph run",
    "agents": "agent_events: agent activations, timings and failures",
    "routing": "agent_events: Supervisor routing decisions",
    "critic": "agent_events: Critic decisions and failed checks",
    "logs": "app_logs (warning and above)",
    "errors": "app_logs errors, API 5xx and agent failures",
    "audit": "admin_audit (developer sign-ins, account changes)",
}
RESERVED_PARAMS = {"q", "limit", "cursor", "offset"}


class LinkRequest(BaseModel):
    learner_id: str = Field(min_length=1, max_length=128)
    confirm: bool = False


class PasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


def _paging(cursor: Optional[str], offset: int) -> int:
    if cursor:
        try:
            return max(0, int(cursor))
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid cursor") from None
    return max(0, offset)


def _activities(q: str, filters: dict[str, str], limit: int, offset: int) -> dict[str, Any]:
    store = get_content_store()
    needle = q.strip().lower()
    rows = []
    for skill, records in store.records.items():
        if filters.get("skill") and skill != filters["skill"]:
            continue
        for r in records:
            if filters.get("level") and r.level != filters["level"]:
                continue
            row = {"activity_id": r.id, "skill": r.skill, "task": r.task, "level": r.level,
                   "source": r.source, "review_status": getattr(r.review_status, "value", r.review_status),
                   "title": r.title, "created_at": r.created_at}
            if needle and not any(needle in str(v).lower() for v in (r.id, r.task, r.title, r.source)):
                continue
            rows.append(row)
    page = rows[offset:offset + limit]
    next_offset = offset + len(page)
    return {"items": page, "total": len(rows), "limit": limit, "offset": offset,
            "next_cursor": str(next_offset) if next_offset < len(rows) else None}


@router.get("")
def sections(_: Principal = Depends(require_developer)) -> dict:
    return {"available": True, "sections": [{"id": key, "source": value, "available": True}
                                            for key, value in SECTION_SOURCES.items()]}


@router.get("/runs/{run_id}/events")
def run_events(run_id: str, _: Principal = Depends(require_developer)) -> dict:
    events = get_repository().dev_run_events(run_id)
    if not events:
        raise HTTPException(status_code=404, detail="Unknown run")
    return {"run_id": run_id, "events": events}


@router.get("/learners/{learner_id}/overview")
def learner_overview(learner_id: str, _: Principal = Depends(require_developer)) -> dict:
    overview = get_repository().dev_learner_overview(learner_id)
    if overview is None:
        raise HTTPException(status_code=404, detail="Unknown learner record")
    return overview


@router.get("/{section}")
def section(section: str, request: Request, q: str = Query("", max_length=200),
            limit: int = Query(50, ge=1, le=MAX_PAGE), cursor: Optional[str] = None, offset: int = 0,
            _: Principal = Depends(require_developer)) -> dict:
    if section not in SECTION_SOURCES:
        raise HTTPException(status_code=404, detail="Unknown developer section")
    filters = {k: v for k, v in request.query_params.items() if k not in RESERVED_PARAMS and v}
    start = _paging(cursor, offset)
    if section == "activities":
        return _activities(q, filters, limit, start)
    if section not in DB_SECTIONS:
        raise HTTPException(status_code=404, detail="Unknown developer section")
    return get_repository().dev_list(section, q=q, filters=filters, limit=limit, offset=start)


# ---------------------------------------------------------------------- account actions (audited)

@router.post("/users/{user_id}/link-learner")
def link_learner(user_id: int, body: LinkRequest, request: Request,
                 developer: Principal = Depends(require_developer)) -> dict:
    """Link an existing learner record (e.g. a demo record) to an account. Explicit and audited."""
    enforce_csrf(request)
    if not body.confirm:
        raise HTTPException(status_code=400, detail={"code": "confirmation_required",
                                                     "message": "Set confirm to true to link this record."})
    try:
        user = get_repository().link_learner(user_id, body.learner_id.strip(), actor=developer.username,
                                             actor_user_id=developer.user_id, ip_hash=ip_hash(request))
    except LinkError as exc:
        raise HTTPException(status_code=409, detail={"code": "link_refused", "message": str(exc)}) from exc
    return {"ok": True, "user": {k: user[k] for k in ("id", "username", "display_name", "role", "learner_id")}}


@router.post("/users/{user_id}/password-reset")
def password_reset(user_id: int, body: PasswordResetRequest, request: Request,
                   developer: Principal = Depends(require_developer)) -> dict:
    """Set a new password chosen by the developer; every session of that account ends."""
    enforce_csrf(request)
    repo = get_repository()
    target = repo.get_user(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Unknown account")
    repo.update_password_hash(user_id, passwords.hash_password(body.new_password), revoke_sessions=True)
    repo.audit(actor=developer.username, actor_user_id=developer.user_id, action="password_reset",
               target_type="user", target_id=str(user_id), ip_hash=ip_hash(request),
               detail={"username": target["username"]})
    return {"ok": True}


@router.post("/users/{user_id}/revoke-sessions")
def revoke_sessions(user_id: int, request: Request, developer: Principal = Depends(require_developer)) -> dict:
    enforce_csrf(request)
    repo = get_repository()
    target = repo.get_user(user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Unknown account")
    count = repo.revoke_user_sessions(user_id, reason="revoked_by_developer")
    repo.audit(actor=developer.username, actor_user_id=developer.user_id, action="sessions_revoked",
               target_type="user", target_id=str(user_id), ip_hash=ip_hash(request),
               detail={"username": target["username"], "sessions": count})
    return {"ok": True, "revoked": count}
