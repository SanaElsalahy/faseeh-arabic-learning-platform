"""Persistent monitoring storage: agent events and application logs (schema v4).

Retention applies only to ``agent_events`` and ``app_logs``. It never touches learner progress,
accounts or audit rows.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Optional

AGENT_EVENT_FIELDS = ("run_id", "created_at", "flow", "event_type", "learner_id", "user_id", "node", "agent",
                      "routed_to", "status", "started_at", "ended_at", "duration_ms", "critic_decision",
                      "revisions", "detail", "error")
APP_LOG_FIELDS = ("created_at", "level", "logger", "event_type", "method", "route", "status", "request_id",
                  "learner_id", "message", "error", "metadata")


def _json(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value or {}, ensure_ascii=False, default=str)


class MonitoringStoreMixin:
    _conn: sqlite3.Connection

    def record_agent_events(self, events: Iterable[dict[str, Any]]) -> int:
        rows = [tuple(_json(e.get(f)) if f == "detail" else e.get(f) for f in AGENT_EVENT_FIELDS) for e in events]
        if not rows:
            return 0
        placeholders = ", ".join("?" for _ in AGENT_EVENT_FIELDS)
        with self.transaction() as conn:  # type: ignore[attr-defined]
            conn.executemany(f"INSERT INTO agent_events ({', '.join(AGENT_EVENT_FIELDS)}) VALUES ({placeholders})", rows)
        return len(rows)

    def record_app_log(self, entry: dict[str, Any]) -> None:
        values = tuple(_json(entry.get(f)) if f == "metadata" else entry.get(f) for f in APP_LOG_FIELDS)
        placeholders = ", ".join("?" for _ in APP_LOG_FIELDS)
        self._run(f"INSERT INTO app_logs ({', '.join(APP_LOG_FIELDS)}) VALUES ({placeholders})", values)  # type: ignore[attr-defined]

    def purge_monitoring(self, *, older_than: Optional[str], max_agent_events: int, max_app_logs: int) -> dict[str, int]:
        """Delete monitoring rows older than ``older_than`` and beyond the row caps (newest kept)."""
        removed = {"agent_events": 0, "app_logs": 0}
        with self.transaction() as conn:  # type: ignore[attr-defined]
            for table, cap in (("agent_events", max_agent_events), ("app_logs", max_app_logs)):
                if older_than:
                    removed[table] += conn.execute(f"DELETE FROM {table} WHERE created_at < ?",  # noqa: S608
                                                   (older_than,)).rowcount
                if cap > 0:
                    removed[table] += conn.execute(
                        f"DELETE FROM {table} WHERE id <= (SELECT id FROM {table} ORDER BY id DESC "  # noqa: S608
                        f"LIMIT 1 OFFSET ?)", (cap,)).rowcount
        return removed
