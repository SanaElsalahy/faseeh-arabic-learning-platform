# Stage 2 plan: accounts, developer access and monitoring

Status: **implemented (2026-11-27).** This is the plan as written before the work. What was built,
and where it differs from this plan, is in [stage-2-implementation.md](stage-2-implementation.md);
how it works and how to configure it is in [authentication.md](authentication.md).

Stage 2 adds real accounts, server-side sessions, developer authorization, learner data isolation
and monitoring storage. It is the first stage that changes the SQLite schema.

## 0. Ground rules

- Migrations are additive (`CREATE TABLE`, `ALTER TABLE … ADD COLUMN`). No table or row is dropped,
  renamed or rewritten.
- The four existing learner records (`Arwa`, `arwa`, `demo`, `demo_student`) and all of their
  attempts, mastery, placements and recommendations stay exactly as they are. See section 5.
- **Back up `var/faseeh_learners.sqlite3` before the first start of the Stage 2 backend.**
  `SqliteLearnerRepository.migrate()` runs automatically on start.
- The learner-progress architecture does not change: `Supervisor` → `MemoryStore` /
  `LearnerState` (`app/services/shared_memory.py`) → `LearnerRepository`. Accounts sit *in front
  of* `learner_id`; agents keep receiving a `learner_id`.

## 1. Database migrations

Add to `MIGRATIONS` in `app/database/repository.py` and set `SCHEMA_VERSION = 4`.

### Migration v3: accounts

```sql
CREATE TABLE users (
    user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    username       TEXT NOT NULL,                 -- as typed, for display
    username_key   TEXT NOT NULL UNIQUE,          -- lower-cased, for uniqueness and lookup
    password_hash  TEXT NOT NULL,                 -- Argon2id PHC string; never selected by read APIs
    role           TEXT NOT NULL DEFAULT 'learner' CHECK (role IN ('learner', 'developer')),
    learner_id     TEXT NOT NULL UNIQUE REFERENCES learners(learner_id),
    created_at     TEXT NOT NULL,
    last_active_at TEXT,
    disabled       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE auth_sessions (
    token_hash   TEXT PRIMARY KEY,                -- SHA-256 hex of the opaque token; the token is never stored
    user_id      INTEGER NOT NULL REFERENCES users(user_id),
    kind         TEXT NOT NULL CHECK (kind IN ('learner', 'developer')),
    created_at   TEXT NOT NULL,
    last_seen_at TEXT NOT NULL,
    expires_at   TEXT NOT NULL,
    revoked_at   TEXT,
    user_agent   TEXT,
    ip_hash      TEXT                             -- hashed, for audit only
);
CREATE INDEX idx_auth_sessions_user ON auth_sessions(user_id, kind);

CREATE TABLE auth_failures (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    scope        TEXT NOT NULL CHECK (scope IN ('learner', 'developer')),
    username_key TEXT,
    ip_hash      TEXT,
    created_at   TEXT NOT NULL
);
CREATE INDEX idx_auth_failures_user ON auth_failures(username_key, created_at);
CREATE INDEX idx_auth_failures_ip ON auth_failures(ip_hash, created_at);

CREATE TABLE admin_audit (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    actor_id    INTEGER REFERENCES users(user_id),
    action      TEXT NOT NULL,                    -- e.g. developer_login, password_reset, link_learner
    target      TEXT,
    detail      TEXT NOT NULL DEFAULT '{}',       -- JSON, never contains passwords, keys or tokens
    created_at  TEXT NOT NULL
);

ALTER TABLE learners ADD COLUMN is_demo INTEGER NOT NULL DEFAULT 0;
UPDATE learners SET is_demo = 1;                  -- every learner that exists before accounts
```

The last statement marks the four existing records (and any other pre-account record) as demo
records. It changes only the new column. Nothing else in those rows changes.

### Migration v4: monitoring

```sql
CREATE TABLE agent_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at   TEXT NOT NULL,
    flow         TEXT NOT NULL,                   -- select | submit | request | placement
    learner_id   TEXT,
    session_id   TEXT,
    agent        TEXT,                            -- reading | … | critic | progress | supervisor
    routed_to    TEXT,
    intent       TEXT NOT NULL DEFAULT '{}',      -- JSON: skill, level, task, method, confidence
    input_summary  TEXT,                          -- truncated, no secrets
    output_summary TEXT,                          -- truncated
    critic_decision TEXT,
    revisions    INTEGER,
    duration_ms  REAL,
    status       TEXT NOT NULL CHECK (status IN ('ok', 'error')),
    error        TEXT,
    trace        TEXT NOT NULL DEFAULT '[]'       -- JSON graph steps with timings
);
CREATE INDEX idx_agent_events_time ON agent_events(created_at);
CREATE INDEX idx_agent_events_agent ON agent_events(agent, status, created_at);
CREATE INDEX idx_agent_events_learner ON agent_events(learner_id, created_at);

CREATE TABLE app_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    level      TEXT NOT NULL,                     -- WARNING | ERROR | CRITICAL
    kind       TEXT NOT NULL,                     -- backend | api | agent
    logger     TEXT,
    route      TEXT,
    status     INTEGER,
    message    TEXT NOT NULL                      -- scrubbed of secrets before insert
);
CREATE INDEX idx_app_logs_time ON app_logs(created_at);
CREATE INDEX idx_app_logs_level ON app_logs(level, kind, created_at);
```

Retention: keep the latest N rows (e.g. 50 000 events, 20 000 logs), trimmed on insert like
`save_recommendations` already does.

## 2. Backend files and functions

| File | Status | Work |
|---|---|---|
| `requirements.txt`, `requirements-deploy.txt`, `pyproject.toml` | change | add `argon2-cffi` |
| `app/config.py` | change | settings: `developer_key_present`, `developer_usernames`, session lifetimes, `cookie_secure`; `public_status()` reports the key only as configured/missing |
| `app/database/repository.py` | change | migrations v3/v4; new methods: `create_user`, `get_user_by_username`, `get_user`, `touch_user`, `set_password_hash`, `create_session`, `get_session`, `touch_session_token`, `revoke_session`, `revoke_user_sessions`, `record_auth_failure`, `recent_auth_failures`, `audit`, `record_agent_event`, `record_app_log`, read-only `dev_*` list queries with paging and filters; `summary()` gains the new tables |
| `app/auth/passwords.py` | new | `hash_password`, `verify_password`, `needs_rehash` (Argon2id via `argon2.PasswordHasher`) |
| `app/auth/sessions.py` | new | `new_token()` (`secrets.token_urlsafe(32)`), `token_hash()` (SHA-256), cookie names `faseeh_session` / `faseeh_dev_session`, `set_session_cookie()` (HttpOnly, SameSite=Lax, Secure outside localhost, Path=/), expiry: learner 7 days idle; developer 30 min idle and 8 h absolute |
| `app/auth/security.py` | new | rate limit and lockout (per username and per IP, from `auth_failures`, exponential back-off); `check_origin()` against `CORS_ORIGINS` and local origins; required header `X-Faseeh-Request: 1` on POST/PUT/DELETE; constant-time `developer_key_ok()` with `hmac.compare_digest` |
| `app/auth/deps.py` | new | FastAPI dependencies: `current_user`, `require_learner_access(learner_id)` (path id must equal the session's learner, or a developer session for read-only routes), `require_developer` (developer session + role + username in `DEVELOPER_USERNAMES`), `require_placement_owner(session_id)` |
| `app/api/auth_routes.py` | change | replace the Stage 1 `501` bodies: `/auth/signup`, `/auth/login`, `/auth/developer/login`, `/auth/logout`, `/auth/session`; `auth_available: true`; generic error messages; developer failures always identical |
| `app/api/dev_routes.py` | change | implement every section in `SECTIONS` behind `require_developer`; read-only; password/hash/token columns are never selected; developer password reset `POST /dev/users/{id}/password-reset` writes `admin_audit` |
| `app/main.py` | change | attach `require_learner_access` to every `/learners/{learner_id}/…` route, `require_placement_owner` to `/placement/{session_id}/…`, login-required on `/activities/*/lesson`, `/speech/*`, `/vocabulary/search`, `/grammar/topics`, `/content/stats`, `/nlp/analyze`; `/system/status` → developer only; `/health` stays public; CORS `allow_credentials=True` with an explicit origin list and the custom header allowed; error middleware → `app_logs` |
| `app/services/monitoring.py` | new | `logging.Handler` writing WARNING+ to `app_logs`; `record_run(flow, output, error)`; secret scrubbing (keys, cookies, `Authorization`) |
| `app/agents/supervisor.py` | change (small) | after `run_select`, `submit`, `handle_request`: call `monitoring.record_run(...)` with intent, routed agent, trace, Critic decision and timings. No change to agent logic |
| `app/placement/engine.py` | none | ownership is checked in `app/main.py` before calling it |
| `app/services/shared_memory.py` | none | still keyed by `learner_id` |

## 3. Frontend integration points (already prepared in Stage 1)

| Where | What Stage 2 needs to do |
|---|---|
| `frontend/src/services/api.ts`, `authApi` | Nothing in the contract: it already calls `/auth/session`, `/auth/login`, `/auth/signup`, `/auth/developer/login`, `/auth/logout` with `credentials: 'same-origin'`. Add the `X-Faseeh-Request: 1` header in `request()` when the backend starts requiring it |
| `frontend/src/components/AuthContext.tsx` | Works unchanged: when `/auth/session` returns `auth_available: true`, the "continue without an account" path disappears and only server-confirmed sessions are accepted. `isDeveloper` comes only from the server's `role` |
| `frontend/src/pages/LoginPage.tsx` | Error mapping already handles 401, 409 (username taken), 429 (lockout) and generic developer failures |
| `frontend/src/pages/DevDashboardPage.tsx` | Calls `GET /dev/<section>?q=&<filters>` and renders `{items, total, next_cursor}`. Add paging (`next_cursor`) and the password-reset action |
| `frontend/src/App.tsx`, `canOpenDeveloperDashboard` | Drop the `import.meta.env.DEV` preview branch once developer sign-in exists |
| `frontend/nginx.conf.template` | Production must be **same-origin**: add `location /api/ { proxy_pass <backend>/; }` and build with `VITE_API_BASE_URL=/api`. A cross-site frontend/backend pair would need `SameSite=None` cookies, which Safari blocks |

## 4. Environment variables (backend `.env` only)

| Name | Required | Notes |
|---|---|---|
| `DEVELOPER_KEY` | yes, for developer sign-in | Generate: `python -c "import secrets; print(secrets.token_urlsafe(48))"`. Never in `frontend/.env`. Rotate by replacing the value and restarting; all developer sessions should then be revoked (`revoke_user_sessions` for developers) |
| `DEVELOPER_USERNAMES` | recommended | Comma-separated allow-list. A developer needs a valid account **and** a listed username **and** the key |
| `SESSION_SECURE_COOKIES` | optional | Default: Secure unless the request host is localhost/127.0.0.1 |

## 5. Existing learner records

| learner_id | Plan |
|---|---|
| `Arwa` | `is_demo = 1`. The owner can claim it: an audited, developer-only `link_learner` action creates a `users` row whose `learner_id` is `Arwa`, so the existing placement and progress carry over |
| `arwa` | Stays a separate demo record. Usernames are case-insensitive (`username_key`), so a new account named `arwa` gets a **new** learner id (see below) instead of silently taking over either record |
| `demo`, `demo_student` | `is_demo = 1`, visible to developers only, never linked to an account |

New accounts get a new, unguessable `learner_id` (e.g. `u_<random>`), never the username. That way
a username can never collide with or capture an existing learner record. Linking an old record is
always an explicit, audited developer action.

Once accounts exist, the Stage 1 "continue without an account" path is closed by the frontend
automatically (`auth_available: true`). Whether prototype names can still create learners on the
server is decided by `require_learner_access`. Recommended: no.

## 6. Tests to add

- Signup, login, duplicate username (case-insensitive), invalid credentials, logout.
- Password stored as Argon2id; no API response contains `password_hash`.
- Session cookie flags (HttpOnly, SameSite=Lax, Secure rule); expiry and idle timeout; revocation.
- Developer login: wrong key, unlisted username and wrong password all return the same message;
  lockout after repeated failures; developer session separate from the learner session.
- Every `/dev/*` route: 401 without a session, 403 for a learner session, 200 for a developer.
- Learner isolation: user A cannot read or write `/learners/<B>/…` or B's placement session.
- Migration test: a copy of a v2 database upgrades to v4 with every existing row unchanged and
  `is_demo = 1` on the old learners.
- Progress persists across logout/login and backend restart (already true for the SQLite
  repository; re-test through the authenticated routes).
