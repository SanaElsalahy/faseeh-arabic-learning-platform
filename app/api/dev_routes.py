"""Developer dashboard data endpoints (``/dev/*``).

STAGE 1 (current): NOT implemented. Developer authorization does not exist yet, so these routes
return no data at all: each known section answers ``501`` with the code ``dev_api_not_available``.
The React developer dashboard shows a clear "not connected" placeholder for that code instead of
inventing records.

STAGE 2 implements every section behind a server-side developer-session check (never trusting the
frontend), read-only for learner data, with passwords, hashes, tokens and secrets never selected.
Monitoring sections read the new ``agent_events`` and ``app_logs`` tables (migration v4).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/dev", tags=["developer"])

# Section id -> what Stage 2 will serve from it (tables listed are the data source).
SECTIONS: dict[str, str] = {
    "learners": "learners (+ is_demo) joined with users",
    "users": "users (no password_hash column is ever selected)",
    "progress": "attempts aggregated per learner and skill",
    "mastery": "skill_mastery, vocabulary_mastery, grammar_mastery",
    "activities": "content store records (lessons and activities)",
    "attempts": "attempts (answer, score, critic decision)",
    "placements": "placements and placement_sessions",
    "recommendations": "recommendations",
    "agents": "agent_events (agent activation, inputs/outputs, timings)",
    "routing": "agent_events (Supervisor routing decisions)",
    "critic": "agent_events and attempts (Critic decisions and checks)",
    "logs": "app_logs",
    "errors": "app_logs where level >= ERROR, API errors, agent failures",
}

NOT_AVAILABLE = {
    "code": "dev_api_not_available",
    "message": "The developer data API is not available yet (planned for Stage 2).",
}


@router.get("")
def sections() -> dict:
    """Which sections exist and whether they are connected (none are in Stage 1)."""
    return {"available": False, "sections": [{"id": key, "source": value, "available": False}
                                             for key, value in SECTIONS.items()]}


@router.get("/{section}", status_code=501)
def section(section: str) -> dict:
    if section not in SECTIONS:
        raise HTTPException(status_code=404, detail="Unknown developer section")
    raise HTTPException(status_code=501, detail=NOT_AVAILABLE)
