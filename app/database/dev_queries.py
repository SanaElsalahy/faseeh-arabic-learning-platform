"""Read-only queries behind the developer dashboard (``GET /dev/<section>``).

Every section is one fixed ``SELECT``; callers choose only the section name, a search string,
whitelisted filters and paging, all passed as parameters. Nothing here writes, and no query selects
``password_hash``, ``token_hash``, ``key_fingerprint`` or any other secret column.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Optional

MAX_PAGE = 200
BOOL_VALUES = {"true": 1, "false": 0, "1": 1, "0": 0, "yes": 1, "no": 0}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


# Filter kinds: "eq" (exact), "bool" (true/false -> 1/0), "notnull" (true -> IS NOT NULL), "gte" (>=).
SECTIONS: dict[str, dict[str, Any]] = {
    "learners": {
        "sql": """SELECT l.learner_id, l.current_level, l.level_source, l.is_demo, l.created_at, l.updated_at,
                         u.id AS user_id, u.username,
                         (SELECT COUNT(*) FROM attempts a WHERE a.learner_id = l.learner_id) AS attempts,
                         COALESCE(u.last_active,
                                  (SELECT MAX(s.last_active_at) FROM sessions s WHERE s.learner_id = l.learner_id),
                                  l.updated_at) AS last_active
                  FROM learners l LEFT JOIN users u ON u.learner_id = l.learner_id""",
        "search": ["learner_id", "username"],
        "filters": {"level": ("current_level", "eq"), "is_demo": ("is_demo", "bool"),
                    "linked": ("user_id", "notnull"), "learner_id": ("learner_id", "eq")},
        "order": "last_active DESC, learner_id",
    },
    "users": {
        "sql": """SELECT u.id AS user_id, u.username, u.display_name, u.role, u.learner_id, u.is_demo, u.disabled,
                         u.created_at, u.last_active, u.password_changed_at,
                         (SELECT COUNT(*) FROM auth_sessions s WHERE s.user_id = u.id AND s.revoked_at IS NULL
                              AND s.expires_at > :now) AS active_sessions
                  FROM users u""",
        "search": ["username", "display_name", "learner_id"],
        "filters": {"role": ("role", "eq"), "disabled": ("disabled", "bool"), "learner_id": ("learner_id", "eq")},
        "order": "created_at DESC",
    },
    "progress": {
        "sql": """SELECT k.learner_id, k.skill, m.mastery,
                         (SELECT COUNT(*) FROM attempts a WHERE a.learner_id = k.learner_id AND a.skill = k.skill) AS attempts,
                         (SELECT COUNT(*) FROM attempts a WHERE a.learner_id = k.learner_id AND a.skill = k.skill
                              AND a.critic_approved = 1) AS approved_attempts,
                         (SELECT COUNT(*) FROM attempts a WHERE a.learner_id = k.learner_id AND a.skill = k.skill
                              AND a.critic_approved = 1 AND a.correct = 1) AS correct_attempts,
                         (SELECT ROUND(1.0 * SUM(a.correct) / NULLIF(COUNT(a.correct), 0), 3) FROM attempts a
                              WHERE a.learner_id = k.learner_id AND a.skill = k.skill AND a.critic_approved = 1) AS accuracy,
                         COALESCE((SELECT MAX(a.created_at) FROM attempts a WHERE a.learner_id = k.learner_id
                              AND a.skill = k.skill), m.updated_at) AS last_attempt_at
                  FROM (SELECT learner_id, skill FROM skill_mastery UNION SELECT learner_id, skill FROM attempts) k
                  LEFT JOIN skill_mastery m ON m.learner_id = k.learner_id AND m.skill = k.skill""",
        "search": ["learner_id"],
        "filters": {"skill": ("skill", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "last_attempt_at DESC, learner_id, skill",
    },
    "mastery": {
        "sql": """SELECT learner_id, 'skill' AS kind, skill AS item, mastery, NULL AS status, updated_at
                  FROM skill_mastery
                  UNION ALL
                  SELECT learner_id, 'vocabulary', word, MIN(1.0, correct_streak / 3.0), status, last_seen
                  FROM vocabulary_mastery
                  UNION ALL
                  SELECT learner_id, 'grammar', topic, mastery, correct || '/' || attempts || ' correct', last_seen
                  FROM grammar_mastery""",
        "search": ["learner_id", "item"],
        "filters": {"kind": ("kind", "eq"), "skill": ("item", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "updated_at DESC, learner_id, kind, item",
    },
    "attempts": {
        "sql": """SELECT id, created_at, learner_id, session_id AS learning_session, skill, activity_id, task, level,
                         substr(answer, 1, 200) AS answer, correct, score, critic_decision, critic_approved,
                         state_updated, revisions, error_tags
                  FROM attempts""",
        "search": ["learner_id", "activity_id", "task"],
        "filters": {"skill": ("skill", "eq"), "critic_decision": ("critic_decision", "eq"),
                    "level": ("level", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "id DESC",
    },
    "placements": {
        "sql": """SELECT p.created_at, p.learner_id, p.overall_level, p.skill_levels, p.session_id AS placement_id,
                         COALESCE(ps.status, 'finished') AS status
                  FROM placements p LEFT JOIN placement_sessions ps ON ps.session_id = p.session_id
                  UNION ALL
                  SELECT ps.updated_at, ps.learner_id, NULL, NULL, ps.session_id, ps.status
                  FROM placement_sessions ps
                  WHERE NOT EXISTS (SELECT 1 FROM placements p WHERE p.session_id = ps.session_id)""",
        "search": ["learner_id", "placement_id"],
        "filters": {"level": ("overall_level", "eq"), "status": ("status", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "created_at DESC",
    },
    "recommendations": {
        "sql": """SELECT r.created_at, r.learner_id, json_extract(j.value, '$.skill') AS skill,
                         json_extract(j.value, '$.priority') AS priority, json_extract(j.value, '$.reason') AS reason,
                         json_extract(j.value, '$.level') AS level
                  FROM recommendations r, json_each(r.payload) j
                  WHERE r.id = (SELECT MAX(r2.id) FROM recommendations r2 WHERE r2.learner_id = r.learner_id)""",
        "search": ["learner_id", "reason"],
        "filters": {"priority": ("priority", "eq"), "skill": ("skill", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "created_at DESC, learner_id",
    },
    "sessions": {
        "sql": """SELECT session_id AS learning_session, learner_id, started_at, last_active_at, request_count
                  FROM sessions""",
        "search": ["learner_id", "learning_session"],
        "filters": {"learner_id": ("learner_id", "eq")},
        "order": "last_active_at DESC",
    },
    "runs": {
        "sql": """SELECT run_id, created_at, flow, learner_id, user_id, routed_to, status, duration_ms,
                         critic_decision, revisions, error
                  FROM agent_events WHERE event_type = 'graph_end'""",
        "search": ["run_id", "learner_id", "routed_to", "error"],
        "filters": {"flow": ("flow", "eq"), "status": ("status", "eq"), "routed_to": ("routed_to", "eq"),
                    "learner_id": ("learner_id", "eq")},
        "order": "created_at DESC, run_id",
    },
    "agents": {
        "sql": """SELECT id, created_at, run_id, event_type, node, agent, flow, learner_id, status, duration_ms, error
                  FROM agent_events WHERE event_type IN ('agent', 'critic', 'error')""",
        "search": ["run_id", "agent", "node", "learner_id", "error"],
        "filters": {"agent": ("agent", "eq"), "status": ("status", "eq"), "event_type": ("event_type", "eq"),
                    "learner_id": ("learner_id", "eq")},
        "order": "id DESC",
    },
    "routing": {
        "sql": """SELECT id, created_at, run_id, flow, learner_id, routed_to,
                         json_extract(detail, '$.skill') AS intent_skill, json_extract(detail, '$.level') AS intent_level,
                         json_extract(detail, '$.method') AS method, json_extract(detail, '$.reason') AS reason,
                         duration_ms
                  FROM agent_events WHERE event_type = 'routing'""",
        "search": ["run_id", "learner_id", "routed_to", "reason"],
        "filters": {"method": ("method", "eq"), "routed_to": ("routed_to", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "id DESC",
    },
    "critic": {
        "sql": """SELECT id, created_at, run_id, learner_id, agent, critic_decision AS decision, revisions,
                         json_extract(detail, '$.activity_id') AS activity_id,
                         json_extract(detail, '$.failed_checks') AS failed_checks,
                         json_extract(detail, '$.reviewed_by') AS reviewed_by, duration_ms
                  FROM agent_events WHERE event_type = 'critic'""",
        "search": ["run_id", "learner_id", "activity_id"],
        "filters": {"decision": ("decision", "eq"), "agent": ("agent", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "id DESC",
    },
    "logs": {
        "sql": """SELECT id, created_at, level, logger, event_type, method, route, status, request_id, learner_id,
                         message, error, metadata
                  FROM app_logs""",
        "search": ["message", "logger", "route", "error"],
        "filters": {"level": ("level", "eq"), "event_type": ("event_type", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "id DESC",
    },
    "errors": {
        "sql": """SELECT id, created_at, level, logger, event_type AS kind, method, route, status, request_id,
                         learner_id, message, error
                  FROM app_logs WHERE level IN ('ERROR', 'CRITICAL') OR status >= 500
                  UNION ALL
                  SELECT 100000000000 + id, created_at, 'ERROR', 'agent_events', 'agent', NULL, node, NULL, run_id,
                         learner_id, COALESCE(agent, node, 'graph') || ' failed', error
                  FROM agent_events WHERE status = 'error' AND event_type IN ('agent', 'critic', 'error')""",
        "search": ["message", "route", "error", "logger"],
        "filters": {"kind": ("kind", "eq"), "level": ("level", "eq"), "learner_id": ("learner_id", "eq")},
        "order": "created_at DESC",
    },
    "audit": {
        "sql": """SELECT id, created_at, actor, actor_user_id, action, target_type, target_id, detail
                  FROM admin_audit""",
        "search": ["actor", "action", "target_id", "detail"],
        "filters": {"action": ("action", "eq"), "actor": ("actor", "eq")},
        "order": "id DESC",
    },
}

JSON_COLUMNS = {"skill_levels", "error_tags", "metadata", "detail"}


def _decode(row: dict[str, Any]) -> dict[str, Any]:
    for key in JSON_COLUMNS & row.keys():
        if isinstance(row[key], str):
            try:
                row[key] = json.loads(row[key])
            except ValueError:
                pass
    for key in ("is_demo", "disabled", "critic_approved", "state_updated"):
        if key in row and row[key] is not None:
            row[key] = bool(row[key])
    if "correct" in row and row["correct"] is not None:
        row["correct"] = bool(row["correct"])
    return row


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class DevQueriesMixin:
    _rows: Callable[..., list[dict[str, Any]]]

    def dev_list(self, section: str, *, q: Optional[str] = None, filters: Optional[dict[str, str]] = None,
                 limit: int = 50, offset: int = 0) -> dict[str, Any]:
        """One page of a developer section: ``{items, total, next_cursor, limit, offset}``."""
        spec = SECTIONS[section]
        limit = max(1, min(int(limit), MAX_PAGE))
        offset = max(0, int(offset))
        params: dict[str, Any] = {"now": _now()}
        where: list[str] = []
        needle = (q or "").strip()
        if needle:
            params["q"] = f"%{_escape_like(needle.lower())}%"
            where.append("(" + " OR ".join(f"lower(CAST(t.{c} AS TEXT)) LIKE :q ESCAPE '\\'" for c in spec["search"]) + ")")
        for index, (name, value) in enumerate((filters or {}).items()):
            if name not in spec["filters"] or value in (None, ""):
                continue
            column, kind = spec["filters"][name]
            key = f"f{index}"
            if kind == "bool" or kind == "notnull":
                flag = BOOL_VALUES.get(str(value).lower())
                if flag is None:
                    continue
                if kind == "bool":
                    params[key] = flag
                    where.append(f"t.{column} = :{key}")
                else:
                    where.append(f"t.{column} IS {'NOT ' if flag else ''}NULL")
            else:
                params[key] = value
                where.append(f"t.{column} = :{key}")
        clause = f" WHERE {' AND '.join(where)}" if where else ""
        base = f"SELECT * FROM ({spec['sql']}) AS t{clause}"  # noqa: S608 - fixed SQL, values are parameters
        total = self._rows(f"SELECT COUNT(*) AS n FROM ({base})", params)[0]["n"]
        order = ", ".join(f"t.{part.strip()}" for part in spec["order"].split(","))
        items = [_decode(row) for row in self._rows(f"{base} ORDER BY {order} LIMIT :limit OFFSET :offset",
                                                    {**params, "limit": limit, "offset": offset})]
        next_offset = offset + len(items)
        return {"items": items, "total": total, "limit": limit, "offset": offset,
                "next_cursor": str(next_offset) if next_offset < total else None}

    def dev_run_events(self, run_id: str) -> list[dict[str, Any]]:
        """Every event of one graph run, in order (full trace detail)."""
        rows = self._rows("""SELECT id, created_at, run_id, flow, event_type, learner_id, user_id, node, agent,
                                    routed_to, status, started_at, ended_at, duration_ms, critic_decision,
                                    revisions, detail, error
                             FROM agent_events WHERE run_id = ? ORDER BY id""", (run_id,))
        return [_decode(row) for row in rows]

    def dev_learner_overview(self, learner_id: str) -> Optional[dict[str, Any]]:
        """Everything a developer needs to inspect one learner record (read-only)."""
        learners = self.dev_list("learners", filters={"learner_id": learner_id}, limit=1)["items"]
        if not learners:
            return None
        def section(name: str, limit: int = 50) -> list[dict[str, Any]]:
            return self.dev_list(name, filters={"learner_id": learner_id}, limit=limit)["items"]
        return {"learner": learners[0], "progress": section("progress"), "mastery": section("mastery", 200),
                "placements": section("placements"), "recommendations": section("recommendations"),
                "attempts": section("attempts", 20), "sessions": section("sessions", 20)}
