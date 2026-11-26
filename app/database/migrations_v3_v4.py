"""Schema migrations v3 (accounts) and v4 (monitoring).

Both are additive: they create new tables and indexes and add one column (``learners.is_demo``).
No existing table or row is dropped, renamed or rewritten. The only change to existing rows is
setting the new ``is_demo`` column to 1 on every learner that exists before accounts, so records
created before Stage 2 (for example ``Arwa``, ``arwa``, ``demo`` and ``demo_student``) are marked
as demo records. Their progress, attempts, mastery and placements are untouched.

Each function runs inside the transaction opened by ``SqliteLearnerRepository.migrate()`` and is
idempotent (``IF NOT EXISTS`` and a column check), so a partially applied schema cannot break a
retry.
"""

from __future__ import annotations

import sqlite3


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}  # noqa: S608 - fixed name


def migration_v3(conn: sqlite3.Connection) -> None:
    # Learners that exist before accounts are demo records: visible to developers, never to learners.
    if "is_demo" not in _columns(conn, "learners"):
        conn.execute("ALTER TABLE learners ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0")
        conn.execute("UPDATE learners SET is_demo = 1")

    conn.execute("""CREATE TABLE IF NOT EXISTS users (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        username            TEXT NOT NULL COLLATE NOCASE,  -- normalised: lower-case
        display_name        TEXT NOT NULL,                 -- as the person typed it
        password_hash       TEXT NOT NULL,                 -- Argon2id PHC string, never a password
        role                TEXT NOT NULL DEFAULT 'learner' CHECK (role IN ('learner', 'developer')),
        learner_id          TEXT NOT NULL REFERENCES learners(learner_id),
        created_at          TEXT NOT NULL,
        last_active         TEXT,
        is_demo             INTEGER NOT NULL DEFAULT 0 CHECK (is_demo IN (0, 1)),
        disabled            INTEGER NOT NULL DEFAULT 0 CHECK (disabled IN (0, 1)),
        password_changed_at TEXT,
        CHECK (username = lower(username)),
        CHECK (length(username) BETWEEN 3 AND 32))""")
    # Case-insensitive uniqueness (the column is also stored lower-case), one account per learner.
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_username ON users(username COLLATE NOCASE)")
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_learner ON users(learner_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_users_role ON users(role)")

    conn.execute("""CREATE TABLE IF NOT EXISTS auth_sessions (
        id              TEXT PRIMARY KEY,                  -- random public id (for audit / revocation)
        token_hash      TEXT NOT NULL UNIQUE,              -- SHA-256 hex of the opaque cookie token
        user_id         INTEGER NOT NULL REFERENCES users(id),
        kind            TEXT NOT NULL CHECK (kind IN ('learner', 'developer')),
        created_at      TEXT NOT NULL,
        last_seen_at    TEXT NOT NULL,
        expires_at      TEXT NOT NULL,                     -- absolute limit
        revoked_at      TEXT,
        revoke_reason   TEXT,
        key_fingerprint TEXT,                              -- developer sessions: which key admitted them
        user_agent      TEXT,
        ip_hash         TEXT)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions(user_id, kind)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_auth_sessions_expiry ON auth_sessions(expires_at)")

    conn.execute("""CREATE TABLE IF NOT EXISTS auth_failures (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        scope       TEXT NOT NULL CHECK (scope IN ('learner', 'developer', 'signup')),
        username    TEXT,                                  -- normalised; never a password or key
        ip_hash     TEXT,
        created_at  TEXT NOT NULL)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_auth_failures_user ON auth_failures(scope, username, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_auth_failures_ip ON auth_failures(scope, ip_hash, created_at)")

    conn.execute("""CREATE TABLE IF NOT EXISTS admin_audit (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at      TEXT NOT NULL,
        actor_user_id   INTEGER REFERENCES users(id),
        actor           TEXT NOT NULL,                     -- username, or 'cli' for server commands
        action          TEXT NOT NULL,
        target_type     TEXT,
        target_id       TEXT,
        detail          TEXT NOT NULL DEFAULT '{}',        -- JSON; never passwords, keys or tokens
        ip_hash         TEXT)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_audit_time ON admin_audit(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_audit_action ON admin_audit(action, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_learners_demo ON learners(is_demo)")


def migration_v4(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS agent_events (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id          TEXT NOT NULL,                     -- one LangGraph run
        created_at      TEXT NOT NULL,
        flow            TEXT NOT NULL,                     -- select | submit | request
        event_type      TEXT NOT NULL CHECK (event_type IN
                            ('graph_start', 'routing', 'agent', 'critic', 'graph_end', 'error')),
        learner_id      TEXT,
        user_id         INTEGER,
        node            TEXT,                              -- graph node that produced the event
        agent           TEXT,                              -- reading | ... | critic | progress | supervisor
        routed_to       TEXT,                              -- Supervisor routing decision
        status          TEXT NOT NULL CHECK (status IN ('started', 'ok', 'error')),
        started_at      TEXT,
        ended_at        TEXT,
        duration_ms     REAL,
        critic_decision TEXT,
        revisions       INTEGER,
        detail          TEXT NOT NULL DEFAULT '{}',        -- JSON trace detail, redacted and truncated
        error           TEXT)""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_events_time ON agent_events(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_events_run ON agent_events(run_id)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_events_type ON agent_events(event_type, status, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_events_agent ON agent_events(agent, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_events_learner ON agent_events(learner_id, created_at)")

    conn.execute("""CREATE TABLE IF NOT EXISTS app_logs (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at  TEXT NOT NULL,
        level       TEXT NOT NULL,                         -- WARNING | ERROR | CRITICAL
        logger      TEXT,
        event_type  TEXT NOT NULL,                         -- backend | api | agent | security
        method      TEXT,
        route       TEXT,                                  -- path only, never the query string
        status      INTEGER,
        request_id  TEXT,
        learner_id  TEXT,
        message     TEXT NOT NULL,                         -- secrets redacted before insert
        error       TEXT,
        metadata    TEXT NOT NULL DEFAULT '{}')""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_app_logs_time ON app_logs(created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_app_logs_level ON app_logs(level, created_at)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_app_logs_type ON app_logs(event_type, created_at)")
