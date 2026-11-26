"""Accounts, sessions, authentication failures and the admin audit trail (schema v3).

Mixed into :class:`~app.database.repository.SqliteLearnerRepository`, sharing its connection and
lock. Rules kept here so no caller can get them wrong:

- ``password_hash`` is only ever returned by :meth:`get_user_credentials` (used to verify a
  sign-in). Every other method returns :data:`USER_COLUMNS`, which leaves it out.
- Session tokens are never stored: callers pass the SHA-256 hash.
- Multi-table changes (sign-up, linking, password reset) run in one transaction.
- All SQL is parameterised.
"""

from __future__ import annotations

import json
import secrets
import sqlite3
from datetime import datetime, timezone
from typing import Any, Optional

# Columns that are safe to return anywhere (no password hash).
USER_COLUMNS = ("id, username, display_name, role, learner_id, created_at, last_active, is_demo, "
                "disabled, password_changed_at")
ROLES = ("learner", "developer")


class UsernameTakenError(ValueError):
    """The username (compared case-insensitively) already belongs to an account."""


class LinkError(ValueError):
    """A learner record cannot be linked to an account (the message says why)."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_learner_id() -> str:
    """Unguessable learner id for a new account, never derived from the username."""
    return f"u_{secrets.token_hex(8)}"


class AuthStoreMixin:
    _conn: sqlite3.Connection

    # ------------------------------------------------------------------ users

    def create_user_with_learner(self, username: str, display_name: str, password_hash: str) -> dict[str, Any]:
        """Create a learner account and its own new learner record, atomically.

        The role is always ``learner``: no caller can create a developer through this method.
        Raises :class:`UsernameTakenError` when the username exists (case-insensitive).
        """
        username = username.strip().lower()
        now = _now()
        try:
            with self.transaction() as conn:  # type: ignore[attr-defined]
                if conn.execute("SELECT 1 FROM users WHERE username = ? COLLATE NOCASE", (username,)).fetchone():
                    raise UsernameTakenError(username)
                learner_id = new_learner_id()
                while conn.execute("SELECT 1 FROM learners WHERE learner_id = ?", (learner_id,)).fetchone():
                    learner_id = new_learner_id()
                conn.execute("INSERT INTO learners (learner_id, current_level, level_source, created_at, "
                             "updated_at, is_demo) VALUES (?, 'A1', 'estimated', ?, ?, 0)",
                             (learner_id, now, now))
                cursor = conn.execute(
                    "INSERT INTO users (username, display_name, password_hash, role, learner_id, created_at, "
                    "last_active, password_changed_at) VALUES (?, ?, ?, 'learner', ?, ?, ?, ?)",
                    (username, display_name.strip(), password_hash, learner_id, now, now, now))
                user_id = cursor.lastrowid
        except sqlite3.IntegrityError as exc:  # a concurrent sign-up won the race
            raise UsernameTakenError(username) from exc
        return self.get_user(user_id)  # type: ignore[arg-type]

    def get_user(self, user_id: int) -> Optional[dict[str, Any]]:
        rows = self._rows(f"SELECT {USER_COLUMNS} FROM users WHERE id = ?", (user_id,))  # type: ignore[attr-defined]
        return rows[0] if rows else None

    def get_user_by_username(self, username: str) -> Optional[dict[str, Any]]:
        rows = self._rows(f"SELECT {USER_COLUMNS} FROM users WHERE username = ? COLLATE NOCASE",  # type: ignore[attr-defined]
                          (username.strip().lower(),))
        return rows[0] if rows else None

    def get_user_credentials(self, username: str) -> Optional[dict[str, Any]]:
        """The account *with* its password hash. Only for verifying a sign-in; never return it."""
        rows = self._rows(f"SELECT {USER_COLUMNS}, password_hash FROM users WHERE username = ? COLLATE NOCASE",  # type: ignore[attr-defined]
                          (username.strip().lower(),))
        return rows[0] if rows else None

    def touch_user(self, user_id: int) -> None:
        self._run("UPDATE users SET last_active = ? WHERE id = ?", (_now(), user_id))  # type: ignore[attr-defined]

    def update_password_hash(self, user_id: int, password_hash: str, *, revoke_sessions: bool = True) -> None:
        """Store a new hash (e.g. Argon2 parameter upgrade or password reset)."""
        now = _now()
        with self.transaction() as conn:  # type: ignore[attr-defined]
            conn.execute("UPDATE users SET password_hash = ?, password_changed_at = ? WHERE id = ?",
                         (password_hash, now, user_id))
            if revoke_sessions:
                conn.execute("UPDATE auth_sessions SET revoked_at = ?, revoke_reason = 'password_changed' "
                             "WHERE user_id = ? AND revoked_at IS NULL", (now, user_id))

    def rehash_password(self, user_id: int, password_hash: str) -> None:
        """Silent Argon2 parameter upgrade at sign-in: same password, sessions stay valid."""
        self._run("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, user_id))  # type: ignore[attr-defined]

    def set_role(self, user_id: int, role: str, *, actor: str, actor_user_id: Optional[int] = None) -> dict[str, Any]:
        """Change a role. Only reachable from the server-side admin command, never from an API body."""
        if role not in ROLES:
            raise ValueError(f"unknown role {role!r}")
        now = _now()
        with self.transaction() as conn:  # type: ignore[attr-defined]
            row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
            if row is None:
                raise LookupError("no such account")
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
            # A role change ends every existing session so the new role applies from the next sign-in.
            conn.execute("UPDATE auth_sessions SET revoked_at = ?, revoke_reason = 'role_changed' "
                         "WHERE user_id = ? AND revoked_at IS NULL", (now, user_id))
            self._audit_in(conn, actor=actor, actor_user_id=actor_user_id, action="role_change",
                           target_type="user", target_id=str(user_id),
                           detail={"from": row["role"], "to": role})
        return self.get_user(user_id)  # type: ignore[return-value]

    def set_disabled(self, user_id: int, disabled: bool, *, actor: str, actor_user_id: Optional[int] = None) -> None:
        now = _now()
        with self.transaction() as conn:  # type: ignore[attr-defined]
            if conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is None:
                raise LookupError("no such account")
            conn.execute("UPDATE users SET disabled = ? WHERE id = ?", (int(disabled), user_id))
            if disabled:
                conn.execute("UPDATE auth_sessions SET revoked_at = ?, revoke_reason = 'disabled' "
                             "WHERE user_id = ? AND revoked_at IS NULL", (now, user_id))
            self._audit_in(conn, actor=actor, actor_user_id=actor_user_id,
                           action="account_disabled" if disabled else "account_enabled",
                           target_type="user", target_id=str(user_id), detail={})

    def link_learner(self, user_id: int, learner_id: str, *, actor: str, actor_user_id: int,
                     ip_hash: Optional[str] = None) -> dict[str, Any]:
        """Point an account at an existing learner record (developer action, audited).

        The target record and its progress are not changed apart from clearing ``is_demo`` (it now
        belongs to a real account). Nothing is merged: the account's previous learner record is kept
        as it was, unlinked, and named in the audit entry. Raises :class:`LinkError` when the
        account or record does not exist, or the record already belongs to an account.
        """
        with self.transaction() as conn:  # type: ignore[attr-defined]
            user = conn.execute("SELECT id, username, learner_id FROM users WHERE id = ?", (user_id,)).fetchone()
            if user is None:
                raise LinkError("The account does not exist.")
            learner = conn.execute("SELECT learner_id, is_demo FROM learners WHERE learner_id = ?",
                                   (learner_id,)).fetchone()
            if learner is None:
                raise LinkError("The learner record does not exist.")
            if user["learner_id"] == learner_id:
                raise LinkError("The account is already linked to this learner record.")
            owner = conn.execute("SELECT id FROM users WHERE learner_id = ?", (learner_id,)).fetchone()
            if owner is not None:
                raise LinkError("The learner record is already linked to another account.")
            previous = user["learner_id"]
            conn.execute("UPDATE users SET learner_id = ? WHERE id = ?", (learner_id, user_id))
            conn.execute("UPDATE learners SET is_demo = 0 WHERE learner_id = ?", (learner_id,))
            # Sessions carry no learner id (it is read from the account), but end them anyway so the
            # person signs in again and sees the linked record from a clean start.
            conn.execute("UPDATE auth_sessions SET revoked_at = ?, revoke_reason = 'learner_linked' "
                         "WHERE user_id = ? AND revoked_at IS NULL", (_now(), user_id))
            self._audit_in(conn, actor=actor, actor_user_id=actor_user_id, action="link_learner",
                           target_type="user", target_id=str(user_id), ip_hash=ip_hash,
                           detail={"username": user["username"], "learner_id": learner_id,
                                   "previous_learner_id": previous, "was_demo": bool(learner["is_demo"])})
        return self.get_user(user_id)  # type: ignore[return-value]

    def learner_is_demo(self, learner_id: str) -> bool:
        rows = self._rows("SELECT is_demo FROM learners WHERE learner_id = ?", (learner_id,))  # type: ignore[attr-defined]
        return bool(rows and rows[0]["is_demo"])

    # ------------------------------------------------------------------ sessions

    def create_auth_session(self, *, token_hash: str, user_id: int, kind: str, expires_at: str,
                            key_fingerprint: Optional[str] = None, user_agent: Optional[str] = None,
                            ip_hash: Optional[str] = None) -> str:
        session_id = secrets.token_hex(12)
        now = _now()
        self._run("""INSERT INTO auth_sessions (id, token_hash, user_id, kind, created_at, last_seen_at,
                         expires_at, key_fingerprint, user_agent, ip_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",  # type: ignore[attr-defined]
                  (session_id, token_hash, user_id, kind, now, now, expires_at, key_fingerprint,
                   (user_agent or "")[:200] or None, ip_hash))
        return session_id

    def get_auth_session(self, token_hash: str) -> Optional[dict[str, Any]]:
        """Session joined with its account (no password hash)."""
        rows = self._rows(  # type: ignore[attr-defined]
            """SELECT s.id AS session_id, s.kind, s.created_at AS session_created_at, s.last_seen_at,
                      s.expires_at, s.revoked_at, s.key_fingerprint,
                      u.id AS user_id, u.username, u.display_name, u.role, u.learner_id, u.disabled,
                      u.is_demo
               FROM auth_sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?""",
            (token_hash,))
        return rows[0] if rows else None

    def touch_auth_session(self, session_id: str) -> None:
        self._run("UPDATE auth_sessions SET last_seen_at = ? WHERE id = ?", (_now(), session_id))  # type: ignore[attr-defined]

    def revoke_auth_session(self, token_hash: str, reason: str = "logout") -> bool:
        cursor = self._run("UPDATE auth_sessions SET revoked_at = ?, revoke_reason = ? "  # type: ignore[attr-defined]
                           "WHERE token_hash = ? AND revoked_at IS NULL", (_now(), reason, token_hash))
        return cursor.rowcount == 1

    def revoke_user_sessions(self, user_id: int, kind: Optional[str] = None, reason: str = "revoked") -> int:
        if kind:
            cursor = self._run("UPDATE auth_sessions SET revoked_at = ?, revoke_reason = ? "  # type: ignore[attr-defined]
                               "WHERE user_id = ? AND kind = ? AND revoked_at IS NULL", (_now(), reason, user_id, kind))
        else:
            cursor = self._run("UPDATE auth_sessions SET revoked_at = ?, revoke_reason = ? "  # type: ignore[attr-defined]
                               "WHERE user_id = ? AND revoked_at IS NULL", (_now(), reason, user_id))
        return cursor.rowcount

    def purge_auth_sessions(self, older_than: str) -> int:
        """Delete sessions that expired or were revoked before ``older_than`` (no account data)."""
        cursor = self._run("DELETE FROM auth_sessions WHERE expires_at < ? OR (revoked_at IS NOT NULL AND revoked_at < ?)",  # type: ignore[attr-defined]
                           (older_than, older_than))
        return cursor.rowcount

    # ------------------------------------------------------------------ failures (rate limiting)

    def record_auth_failure(self, scope: str, username: Optional[str], ip_hash: Optional[str]) -> None:
        self._run("INSERT INTO auth_failures (scope, username, ip_hash, created_at) VALUES (?, ?, ?, ?)",  # type: ignore[attr-defined]
                  (scope, (username or "").strip().lower()[:64] or None, ip_hash, _now()))

    def auth_failure_stats(self, scope: str, username: Optional[str], ip_hash: Optional[str],
                           since: str) -> dict[str, Any]:
        """Failures since ``since`` for this username and for this address (count and latest time)."""
        def one(column: str, value: Optional[str]) -> tuple[int, Optional[str]]:
            if not value:
                return 0, None
            row = self._rows(f"SELECT COUNT(*) AS n, MAX(created_at) AS last FROM auth_failures "  # type: ignore[attr-defined]
                             f"WHERE scope = ? AND {column} = ? AND created_at >= ?", (scope, value, since))[0]
            return int(row["n"]), row["last"]
        user_n, user_last = one("username", (username or "").strip().lower() or None)
        ip_n, ip_last = one("ip_hash", ip_hash)
        return {"user_count": user_n, "user_last": user_last, "ip_count": ip_n, "ip_last": ip_last}

    def clear_auth_failures(self, scope: str, username: str) -> None:
        self._run("DELETE FROM auth_failures WHERE scope = ? AND username = ?",  # type: ignore[attr-defined]
                  (scope, username.strip().lower()))

    def purge_auth_failures(self, older_than: str) -> int:
        return self._run("DELETE FROM auth_failures WHERE created_at < ?", (older_than,)).rowcount  # type: ignore[attr-defined]

    # ------------------------------------------------------------------ audit

    @staticmethod
    def _audit_in(conn: sqlite3.Connection, *, actor: str, action: str, actor_user_id: Optional[int] = None,
                  target_type: Optional[str] = None, target_id: Optional[str] = None,
                  detail: Optional[dict[str, Any]] = None, ip_hash: Optional[str] = None) -> None:
        conn.execute("""INSERT INTO admin_audit (created_at, actor_user_id, actor, action, target_type,
                            target_id, detail, ip_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                     (_now(), actor_user_id, actor, action, target_type, target_id,
                      json.dumps(detail or {}, ensure_ascii=False, default=str), ip_hash))

    def audit(self, *, actor: str, action: str, actor_user_id: Optional[int] = None,
              target_type: Optional[str] = None, target_id: Optional[str] = None,
              detail: Optional[dict[str, Any]] = None, ip_hash: Optional[str] = None) -> None:
        with self.transaction() as conn:  # type: ignore[attr-defined]
            self._audit_in(conn, actor=actor, action=action, actor_user_id=actor_user_id,
                           target_type=target_type, target_id=target_id, detail=detail, ip_hash=ip_hash)
