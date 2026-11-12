"""Persistent learner-progress store, separate from the static learning content.

:class:`LearnerRepository` is the storage contract the Supervisor depends on;
:class:`SqliteLearnerRepository` is the first implementation. The SQL is deliberately plain
(no SQLite-only features beyond ``INSERT OR IGNORE`` / ``ON CONFLICT``) so a PostgreSQL
implementation can reuse the same contract and almost the same statements.

What is stored: learner profile, sessions, attempts (with the Critic decision), per-skill
mastery, vocabulary and grammar mastery, the spaced-repetition schedule and recommendations.
What is never stored: raw audio, API keys, or any secret. Answers are truncated text.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

SCHEMA_VERSION = 2
MAX_ANSWER_CHARS = 2000

MIGRATIONS: dict[int, list[str]] = {
    1: [
        """CREATE TABLE IF NOT EXISTS learners (
               learner_id TEXT PRIMARY KEY,
               current_level TEXT NOT NULL DEFAULT 'A1',
               level_source TEXT NOT NULL DEFAULT 'estimated',
               created_at TEXT NOT NULL,
               updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS sessions (
               session_id TEXT PRIMARY KEY,
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               started_at TEXT NOT NULL,
               last_active_at TEXT NOT NULL,
               request_count INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS attempts (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               attempt_key TEXT NOT NULL UNIQUE,
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               session_id TEXT,
               skill TEXT NOT NULL,
               activity_id TEXT NOT NULL,
               task TEXT,
               level TEXT,
               answer TEXT,
               correct INTEGER,
               score REAL,
               critic_decision TEXT NOT NULL,
               critic_approved INTEGER NOT NULL,
               state_updated INTEGER NOT NULL,
               revisions INTEGER NOT NULL DEFAULT 0,
               error_tags TEXT NOT NULL DEFAULT '[]',
               metrics TEXT NOT NULL DEFAULT '{}',
               created_at TEXT NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS idx_attempts_learner ON attempts(learner_id, created_at)",
        """CREATE TABLE IF NOT EXISTS skill_mastery (
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               skill TEXT NOT NULL,
               mastery REAL NOT NULL,
               approved_attempts INTEGER NOT NULL DEFAULT 0,
               correct_attempts INTEGER NOT NULL DEFAULT 0,
               updated_at TEXT NOT NULL,
               PRIMARY KEY (learner_id, skill))""",
        """CREATE TABLE IF NOT EXISTS vocabulary_mastery (
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               word TEXT NOT NULL,
               status TEXT NOT NULL DEFAULT 'learning',
               correct_streak INTEGER NOT NULL DEFAULT 0,
               exposures INTEGER NOT NULL DEFAULT 0,
               review_interval_days INTEGER NOT NULL DEFAULT 1,
               last_seen TEXT,
               next_review TEXT,
               PRIMARY KEY (learner_id, word))""",
        """CREATE TABLE IF NOT EXISTS grammar_mastery (
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               topic TEXT NOT NULL,
               attempts INTEGER NOT NULL DEFAULT 0,
               correct INTEGER NOT NULL DEFAULT 0,
               mastery REAL NOT NULL DEFAULT 0.2,
               last_seen TEXT,
               PRIMARY KEY (learner_id, topic))""",
        """CREATE TABLE IF NOT EXISTS review_schedule (
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               item_type TEXT NOT NULL,
               item_id TEXT NOT NULL,
               due_at TEXT NOT NULL,
               interval_days INTEGER NOT NULL DEFAULT 1,
               repetitions INTEGER NOT NULL DEFAULT 0,
               last_result TEXT,
               updated_at TEXT NOT NULL,
               PRIMARY KEY (learner_id, item_type, item_id))""",
        """CREATE TABLE IF NOT EXISTS mistakes (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               skill TEXT NOT NULL,
               tag TEXT NOT NULL,
               activity_id TEXT NOT NULL,
               created_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS recommendations (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               created_at TEXT NOT NULL,
               payload TEXT NOT NULL)""",
    ],
    2: [
        """CREATE TABLE IF NOT EXISTS placement_sessions (
               session_id TEXT PRIMARY KEY,
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               status TEXT NOT NULL,
               payload TEXT NOT NULL,
               updated_at TEXT NOT NULL)""",
        """CREATE TABLE IF NOT EXISTS placements (
               id INTEGER PRIMARY KEY AUTOINCREMENT,
               session_id TEXT NOT NULL,
               learner_id TEXT NOT NULL REFERENCES learners(learner_id),
               overall_level TEXT,
               skill_levels TEXT NOT NULL,
               report TEXT NOT NULL,
               created_at TEXT NOT NULL)""",
        "CREATE INDEX IF NOT EXISTS idx_placements_learner ON placements(learner_id, id)",
    ],
}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class LearnerRepository(ABC):
    """Storage contract. Implementations must be safe to call from several threads."""

    @abstractmethod
    def ensure_learner(self, learner_id: str) -> dict[str, Any]: ...

    @abstractmethod
    def set_level(self, learner_id: str, level: str, source: str) -> None: ...

    @abstractmethod
    def touch_session(self, session_id: str, learner_id: str) -> None: ...

    @abstractmethod
    def record_attempt(self, attempt: dict[str, Any]) -> bool:
        """Insert an attempt. Returns ``False`` (and stores nothing) for a duplicate key."""

    @abstractmethod
    def attempts(self, learner_id: str, limit: int = 50) -> list[dict[str, Any]]: ...

    @abstractmethod
    def save_skill_mastery(self, learner_id: str, skill: str, mastery: float,
                           correct: Optional[bool]) -> None: ...

    @abstractmethod
    def skill_mastery(self, learner_id: str) -> dict[str, dict[str, Any]]: ...

    @abstractmethod
    def save_vocabulary(self, learner_id: str, word: str, item: dict[str, Any]) -> None: ...

    @abstractmethod
    def vocabulary(self, learner_id: str) -> dict[str, dict[str, Any]]: ...

    @abstractmethod
    def save_grammar(self, learner_id: str, topic: str, correct: bool) -> dict[str, Any]: ...

    @abstractmethod
    def grammar(self, learner_id: str) -> dict[str, dict[str, Any]]: ...

    @abstractmethod
    def schedule_review(self, learner_id: str, item_type: str, item_id: str, due_at: str,
                        interval_days: int, result: str) -> None: ...

    @abstractmethod
    def reviews(self, learner_id: str, due_before: Optional[str] = None) -> list[dict[str, Any]]: ...

    @abstractmethod
    def add_mistake(self, learner_id: str, skill: str, tag: str, activity_id: str) -> None: ...

    @abstractmethod
    def mistakes(self, learner_id: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    def save_recommendations(self, learner_id: str, items: list[dict[str, Any]]) -> None: ...

    @abstractmethod
    def recommendations(self, learner_id: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    def sessions(self, learner_id: str) -> list[dict[str, Any]]: ...

    @abstractmethod
    def save_placement_session(self, session_id: str, learner_id: str, status: str,
                               payload: dict[str, Any]) -> None: ...

    @abstractmethod
    def load_placement_session(self, session_id: str) -> Optional[dict[str, Any]]: ...

    @abstractmethod
    def save_placement_result(self, session_id: str, learner_id: str, report: dict[str, Any]) -> None: ...

    @abstractmethod
    def placements(self, learner_id: str) -> list[dict[str, Any]]:
        """Placement reports, newest first."""

    @abstractmethod
    def summary(self) -> dict[str, Any]: ...


class SqliteLearnerRepository(LearnerRepository):
    """SQLite implementation. ``":memory:"`` gives an isolated database for tests."""

    def __init__(self, path: Path | str = ":memory:") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self.migrate()

    # ------------------------------------------------------------------ schema

    def schema_version(self) -> int:
        with self._lock:
            self._conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
            row = self._conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
            return int(row["v"] or 0)

    def migrate(self) -> int:
        """Apply pending migrations in order. Safe to call on every start; never drops data."""
        with self._lock:
            current = self.schema_version()
            for version in sorted(MIGRATIONS):
                if version <= current:
                    continue
                with self._conn:
                    for statement in MIGRATIONS[version]:
                        self._conn.execute(statement)
                    self._conn.execute("INSERT INTO schema_version (version) VALUES (?)", (version,))
            return self.schema_version()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _run(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        with self._lock, self._conn:
            return self._conn.execute(sql, tuple(params))

    def _rows(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(row) for row in self._conn.execute(sql, tuple(params)).fetchall()]

    # ------------------------------------------------------------------ learners / sessions

    def ensure_learner(self, learner_id: str) -> dict[str, Any]:
        now = utcnow()
        self._run("INSERT OR IGNORE INTO learners (learner_id, created_at, updated_at) VALUES (?, ?, ?)",
                  (learner_id, now, now))
        return self._rows("SELECT * FROM learners WHERE learner_id = ?", (learner_id,))[0]

    def set_level(self, learner_id: str, level: str, source: str) -> None:
        self.ensure_learner(learner_id)
        self._run("UPDATE learners SET current_level = ?, level_source = ?, updated_at = ? "
                  "WHERE learner_id = ?", (level, source, utcnow(), learner_id))

    def touch_session(self, session_id: str, learner_id: str) -> None:
        self.ensure_learner(learner_id)
        now = utcnow()
        self._run("""INSERT INTO sessions (session_id, learner_id, started_at, last_active_at, request_count)
                     VALUES (?, ?, ?, ?, 1)
                     ON CONFLICT(session_id) DO UPDATE SET last_active_at = excluded.last_active_at,
                         request_count = sessions.request_count + 1""",
                  (session_id, learner_id, now, now))

    def sessions(self, learner_id: str) -> list[dict[str, Any]]:
        return self._rows("SELECT * FROM sessions WHERE learner_id = ? ORDER BY last_active_at DESC",
                          (learner_id,))

    # ------------------------------------------------------------------ attempts

    def record_attempt(self, attempt: dict[str, Any]) -> bool:
        self.ensure_learner(attempt["learner_id"])
        answer = attempt.get("answer")
        cursor = self._run(
            """INSERT OR IGNORE INTO attempts (attempt_key, learner_id, session_id, skill, activity_id,
                   task, level, answer, correct, score, critic_decision, critic_approved,
                   state_updated, revisions, error_tags, metrics, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (attempt["attempt_key"], attempt["learner_id"], attempt.get("session_id"),
             attempt["skill"], attempt["activity_id"], attempt.get("task"), attempt.get("level"),
             answer[:MAX_ANSWER_CHARS] if isinstance(answer, str) else None,
             None if attempt.get("correct") is None else int(bool(attempt["correct"])),
             attempt.get("score"), attempt["critic_decision"], int(bool(attempt["critic_approved"])),
             int(bool(attempt["state_updated"])), int(attempt.get("revisions", 0)),
             json.dumps(attempt.get("error_tags", []), ensure_ascii=False),
             json.dumps(attempt.get("metrics", {}), ensure_ascii=False, default=str),
             attempt.get("created_at") or utcnow()))
        return cursor.rowcount == 1

    def attempts(self, learner_id: str, limit: int = 50) -> list[dict[str, Any]]:
        rows = self._rows("SELECT * FROM attempts WHERE learner_id = ? ORDER BY id DESC LIMIT ?",
                          (learner_id, limit))
        for row in rows:
            row["error_tags"] = json.loads(row["error_tags"])
            row["metrics"] = json.loads(row["metrics"])
            row["correct"] = None if row["correct"] is None else bool(row["correct"])
            row["critic_approved"] = bool(row["critic_approved"])
            row["state_updated"] = bool(row["state_updated"])
        return rows

    # ------------------------------------------------------------------ mastery

    def save_skill_mastery(self, learner_id: str, skill: str, mastery: float,
                           correct: Optional[bool]) -> None:
        self.ensure_learner(learner_id)
        attempted = 0 if correct is None else 1
        self._run("""INSERT INTO skill_mastery (learner_id, skill, mastery, approved_attempts,
                         correct_attempts, updated_at) VALUES (?, ?, ?, ?, ?, ?)
                     ON CONFLICT(learner_id, skill) DO UPDATE SET mastery = excluded.mastery,
                         approved_attempts = skill_mastery.approved_attempts + excluded.approved_attempts,
                         correct_attempts = skill_mastery.correct_attempts + excluded.correct_attempts,
                         updated_at = excluded.updated_at""",
                  (learner_id, skill, float(mastery), attempted, int(bool(correct)), utcnow()))

    def skill_mastery(self, learner_id: str) -> dict[str, dict[str, Any]]:
        return {row["skill"]: row for row in
                self._rows("SELECT * FROM skill_mastery WHERE learner_id = ?", (learner_id,))}

    def save_vocabulary(self, learner_id: str, word: str, item: dict[str, Any]) -> None:
        self.ensure_learner(learner_id)
        streak = int(item.get("correct_streak", 0))
        status = "known" if streak >= 3 else ("learning" if item.get("exposures", 1) else "new")
        self._run("""INSERT INTO vocabulary_mastery (learner_id, word, status, correct_streak, exposures,
                         review_interval_days, last_seen, next_review) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                     ON CONFLICT(learner_id, word) DO UPDATE SET status = excluded.status,
                         correct_streak = excluded.correct_streak, exposures = excluded.exposures,
                         review_interval_days = excluded.review_interval_days,
                         last_seen = excluded.last_seen, next_review = excluded.next_review""",
                  (learner_id, word, status, streak, int(item.get("exposures", 1)),
                   int(item.get("review_interval_days", 1)), item.get("last_seen"),
                   item.get("next_review")))

    def vocabulary(self, learner_id: str) -> dict[str, dict[str, Any]]:
        rows = self._rows("SELECT * FROM vocabulary_mastery WHERE learner_id = ?", (learner_id,))
        return {row.pop("word"): {k: v for k, v in row.items() if k != "learner_id"} for row in rows}

    def save_grammar(self, learner_id: str, topic: str, correct: bool) -> dict[str, Any]:
        from app.services.learner_model import update_mastery  # local: avoids an import cycle
        self.ensure_learner(learner_id)
        existing = self._rows("SELECT * FROM grammar_mastery WHERE learner_id = ? AND topic = ?",
                              (learner_id, topic))
        prior = existing[0]["mastery"] if existing else 0.2
        mastery = update_mastery(prior, correct)
        self._run("""INSERT INTO grammar_mastery (learner_id, topic, attempts, correct, mastery, last_seen)
                     VALUES (?, ?, 1, ?, ?, ?)
                     ON CONFLICT(learner_id, topic) DO UPDATE SET attempts = grammar_mastery.attempts + 1,
                         correct = grammar_mastery.correct + excluded.correct,
                         mastery = excluded.mastery, last_seen = excluded.last_seen""",
                  (learner_id, topic, int(correct), mastery, utcnow()))
        return self.grammar(learner_id)[topic]

    def grammar(self, learner_id: str) -> dict[str, dict[str, Any]]:
        rows = self._rows("SELECT * FROM grammar_mastery WHERE learner_id = ?", (learner_id,))
        return {row.pop("topic"): {k: v for k, v in row.items() if k != "learner_id"} for row in rows}

    # ------------------------------------------------------------------ reviews / mistakes

    def schedule_review(self, learner_id: str, item_type: str, item_id: str, due_at: str,
                        interval_days: int, result: str) -> None:
        self.ensure_learner(learner_id)
        self._run("""INSERT INTO review_schedule (learner_id, item_type, item_id, due_at, interval_days,
                         repetitions, last_result, updated_at) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                     ON CONFLICT(learner_id, item_type, item_id) DO UPDATE SET due_at = excluded.due_at,
                         interval_days = excluded.interval_days,
                         repetitions = review_schedule.repetitions + 1,
                         last_result = excluded.last_result, updated_at = excluded.updated_at""",
                  (learner_id, item_type, item_id, due_at, int(interval_days), result, utcnow()))

    def reviews(self, learner_id: str, due_before: Optional[str] = None) -> list[dict[str, Any]]:
        if due_before is None:
            return self._rows("SELECT * FROM review_schedule WHERE learner_id = ? ORDER BY due_at",
                              (learner_id,))
        return self._rows("SELECT * FROM review_schedule WHERE learner_id = ? AND due_at <= ? "
                          "ORDER BY due_at", (learner_id, due_before))

    def add_mistake(self, learner_id: str, skill: str, tag: str, activity_id: str) -> None:
        self.ensure_learner(learner_id)
        self._run("INSERT INTO mistakes (learner_id, skill, tag, activity_id, created_at) "
                  "VALUES (?, ?, ?, ?, ?)", (learner_id, skill, tag, activity_id, utcnow()))

    def mistakes(self, learner_id: str) -> list[dict[str, Any]]:
        return self._rows("SELECT skill, tag, activity_id, created_at FROM mistakes "
                          "WHERE learner_id = ? ORDER BY id", (learner_id,))

    # ------------------------------------------------------------------ recommendations

    def save_recommendations(self, learner_id: str, items: list[dict[str, Any]]) -> None:
        self.ensure_learner(learner_id)
        self._run("INSERT INTO recommendations (learner_id, created_at, payload) VALUES (?, ?, ?)",
                  (learner_id, utcnow(), json.dumps(items, ensure_ascii=False, default=str)))
        # Keep the latest 20 snapshots per learner.
        self._run("""DELETE FROM recommendations WHERE learner_id = ? AND id NOT IN (
                         SELECT id FROM recommendations WHERE learner_id = ? ORDER BY id DESC LIMIT 20)""",
                  (learner_id, learner_id))

    def recommendations(self, learner_id: str) -> list[dict[str, Any]]:
        rows = self._rows("SELECT payload FROM recommendations WHERE learner_id = ? "
                          "ORDER BY id DESC LIMIT 1", (learner_id,))
        return json.loads(rows[0]["payload"]) if rows else []

    # ------------------------------------------------------------------ placement

    def save_placement_session(self, session_id: str, learner_id: str, status: str,
                               payload: dict[str, Any]) -> None:
        self.ensure_learner(learner_id)
        self._run("""INSERT INTO placement_sessions (session_id, learner_id, status, payload, updated_at)
                     VALUES (?, ?, ?, ?, ?)
                     ON CONFLICT(session_id) DO UPDATE SET status = excluded.status,
                         payload = excluded.payload, updated_at = excluded.updated_at""",
                  (session_id, learner_id, status, json.dumps(payload, ensure_ascii=False, default=str), utcnow()))

    def load_placement_session(self, session_id: str) -> Optional[dict[str, Any]]:
        rows = self._rows("SELECT payload FROM placement_sessions WHERE session_id = ?", (session_id,))
        return json.loads(rows[0]["payload"]) if rows else None

    def save_placement_result(self, session_id: str, learner_id: str, report: dict[str, Any]) -> None:
        self.ensure_learner(learner_id)
        self._run("""INSERT INTO placements (session_id, learner_id, overall_level, skill_levels, report, created_at)
                     VALUES (?, ?, ?, ?, ?, ?)""",
                  (session_id, learner_id, report.get("overall_level"),
                   json.dumps(report.get("skill_levels", {}), ensure_ascii=False),
                   json.dumps(report, ensure_ascii=False, default=str), utcnow()))

    def placements(self, learner_id: str) -> list[dict[str, Any]]:
        rows = self._rows("SELECT * FROM placements WHERE learner_id = ? ORDER BY id DESC", (learner_id,))
        for row in rows:
            row["skill_levels"] = json.loads(row["skill_levels"])
            row["report"] = json.loads(row["report"])
        return rows

    def summary(self) -> dict[str, Any]:
        tables = ["learners", "sessions", "attempts", "skill_mastery", "vocabulary_mastery",
                  "grammar_mastery", "review_schedule", "mistakes", "recommendations",
                  "placement_sessions", "placements"]
        counts = {t: self._rows(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] for t in tables}
        return {"backend": "sqlite", "path": self.path if self.path == ":memory:" else Path(self.path).name,
                "schema_version": self.schema_version(), "rows": counts}
