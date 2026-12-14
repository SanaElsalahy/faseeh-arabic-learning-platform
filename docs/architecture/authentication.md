# Accounts, sessions and developer access

This guide explains how sign-in works in Faseeh and how to set it up. It is written for team
members who have not worked on the security code. For what changed in Stage 2 and the test
results, see [stage-2-implementation.md](../project/stage-2-accounts-security.md).

## The short version

- Learners **create an account** (username + password) on the sign-in page. Each account gets its
  own new learner record, and only that account can read or change it.
- Passwords are stored only as **Argon2id hashes**. Nobody, including developers, can read them.
- After signing in, the browser holds an **HttpOnly session cookie**. JavaScript cannot read it,
  and the database stores only a SHA-256 hash of it.
- **Developers** sign in on the Developer tab. They need three things: an account that was given the
  developer role on the server, a username on the allow-list (`DEVELOPER_USERNAMES`) and the
  developer key (`DEVELOPER_KEY`).
- The developer dashboard shows real database records and is **read-only for learning data**.

## 1. Learner accounts

| Step | What happens |
|---|---|
| Sign up (`POST /auth/signup`) | Username: 3–32 English letters, digits, `.`, `-`, `_`. Password: 8–128 characters. The username is stored in lower case for uniqueness (`Samir` and `samir` are the same account) and as typed for display. A new learner record with an unguessable id (`u_` + 16 hex characters) is created in the same database transaction, starting at A1 ("estimated"), so the app opens on onboarding. The role is always `learner`: a `role` field sent by the browser is ignored. |
| Sign in (`POST /auth/login`) | Wrong password and unknown username get the same answer (`401 invalid_credentials`) and take about the same time. Unknown usernames never create accounts. |
| Sign out (`POST /auth/logout`) | The server marks the session as revoked and clears the cookies. The old cookie no longer works, even if someone copied it. |
| Who am I (`GET /auth/session`) | Returns `authenticated`, the account id, display name, role and learner id. Never password hashes, tokens or keys. |

## 2. Sessions

| | Learner session | Developer session |
|---|---|---|
| Cookie name | `faseeh_session` | `faseeh_dev_session` |
| Ends after inactivity | 7 days | 30 minutes |
| Ends at the latest | 30 days | 8 hours |
| Also ends when | signing out, password reset, role change, account disabled, learner record linked | all of those, plus: removed from `DEVELOPER_USERNAMES`, developer role removed, or `DEVELOPER_KEY` changed |

- Tokens are 32 random bytes from Python's `secrets` module. The database stores only their SHA-256
  hash (`auth_sessions.token_hash`), so a copy of the database cannot be used to sign in.
- Cookies are `HttpOnly`, `SameSite=Lax` and `Path=/`, and `Secure` on every host except
  `localhost` / `127.0.0.1` (plain-HTTP development). `SESSION_SECURE_COOKIES=true|false` overrides it.
- Nothing about the session is kept in `localStorage` or `sessionStorage`. The language choice is the
  only thing the browser remembers.
- When a session ends while the app is open, the next request gets `401 session_expired`. The app
  returns to the sign-in page and shows "Your session has ended. Please sign in again."

## 3. Who may access what

Every request is checked on the server from the session cookie. Nothing the browser can edit
(URL, query string, local storage, request body) grants access by itself.

| Route | Who |
|---|---|
| `GET /health` | everyone |
| `/auth/*` | everyone (that is how you sign in) |
| `/learners/{learner_id}/…` | only the account whose learner record is `{learner_id}` (otherwise `403`) |
| `/placement/{session_id}/…` | only the owner of that placement session (otherwise `404`) |
| content, speech, grammar topics, vocabulary search, audio | any signed-in account |
| `/system/status`, `/dev/*` | a verified developer session only (`401` signed out, `403` learner) |

The FastAPI dependencies live in [app/auth/deps.py](../../app/auth/deps.py): `require_user`,
`require_developer`, `learner_access`, `placement_access`.

**Developers cannot change learner progress.** The `/dev` API has no endpoint that writes learning
data, and a developer session can only use `/learners/{id}/…` for the developer's own record.

## 4. CSRF, origins and rate limiting

- **CSRF.** Every `POST`/`PUT`/`DELETE` must send the header `X-Faseeh-Request: 1`. The React app adds it
  automatically. Other websites cannot add custom headers without permission from the backend, and
  HTML forms cannot add them at all. If the browser sends an `Origin`, it must be an allowed origin
  (the local Vite addresses, `CORS_ORIGINS`, `ALLOWED_ORIGINS`) or the app's own host behind the
  `/api` proxy. Otherwise the answer is `403 origin_not_allowed`. Cookies are also `SameSite=Lax`.
- **CORS** allows credentials only for the explicit origin list. In production the app and API share
  one origin (`/api` proxy), so CORS is not involved at all.
- **Rate limiting.** Each failed sign-in is stored in `auth_failures`. Counts and lockouts therefore
  survive restarts and are shared by every backend process that uses the same database. Defaults:
  5 failures per username, 20 per address, 3 per developer username, within 15 minutes. After that the
  username (or address) is locked for 30 s, then 60 s, 120 s and so on, up to 15 minutes (`429` with
  `Retry-After`). A successful sign-in clears that username's failures. Records older than a day
  are deleted. Addresses are stored hashed.
- **Single-process note.** Lockout counting lives in SQLite. Several workers on one machine share it.
  Several *machines* would each need their own database, which this SQLite setup does not support anyway.

## 5. Developer access

Developer sign-in requires all three of the following. The answer is the same whichever one is wrong.

1. **An account with the developer role.** The person signs up like a learner. Someone with access
   to the server then runs `python -m app.auth.admin grant-developer <username>`. There is no API
   for this, so nobody can promote themselves from the browser.
2. **The username in `DEVELOPER_USERNAMES`** (backend environment).
3. **The developer key `DEVELOPER_KEY`** (backend environment, at least 32 characters, compared in
   constant time with `hmac.compare_digest`). The key is never sent to the frontend, never returned,
   never logged and never written to the database. Developer sessions store only a one-way
   fingerprint, so changing the key ends them.

Every developer request re-checks the role, the allow-list and the key fingerprint, so removing a
name or rotating the key takes effect immediately. Developer sign-ins (successful and failed),
role changes, password resets, record links and session revocations are written to `admin_audit`.
Secrets are never written there.

### Set up developer access locally (step by step)

1. **Create a key** (do not share it, do not paste it into chat or tickets):
   - macOS / Linux: `openssl rand -base64 48`
   - Windows PowerShell or any system with Python: `python -c "import secrets; print(secrets.token_urlsafe(48))"`
2. **Open the `.env` file in the repository root** (copy `.env.example` to `.env` if you have none)
   and set:
   ```ini
   DEVELOPER_KEY=<paste the key here>
   DEVELOPER_USERNAMES=yourname
   ```
   `.env` is git-ignored. Never put the key in `frontend/.env`: everything there is public.
3. **Restart the backend** (stop it with Ctrl+C, then run
   `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` again). The `--reload` watcher does
   not notice `.env` changes.
4. **Create your account** in the app: open <http://127.0.0.1:5173>, choose *Create account* and
   sign up as `yourname`.
5. **Grant the developer role** (same machine, repository root, virtual environment active):
   ```powershell
   python -m app.auth.admin grant-developer yourname
   python -m app.auth.admin check-developer-setup     # shows configured / missing, never the key
   ```
6. **Test it**: sign out, open the *Developer* tab, enter your username, your password and the key.
   The sidebar now shows *Dashboard*. A wrong key shows "Sign-in failed".

### Rotate the developer key

1. Create a new key (step 1 above).
2. Replace `DEVELOPER_KEY` in `.env` (or in the Zeabur backend service variables) and restart the
   backend.
3. Every developer session admitted by the old key ends immediately. Developers sign in again with
   the new key, which you share with them through a private channel.

Rotate the key when someone leaves the team, when it may have been exposed, or on a schedule.

## 6. Existing learner records and linking

Learner records created before accounts existed (on the team database: `Arwa`, `arwa`, `demo`,
`demo_student`) were kept exactly as they were. Migration v3 only set the new `is_demo` column to 1
for them. No account was created for them, nothing was merged (`Arwa` and `arwa` stay separate) and
nothing was claimed automatically by a similar username. A new account named `arwa` gets a **new**
learner record.

Demo records are invisible to learners and readable by developers (dashboard *Learners*, filter
*Demo records = true*; select a record for its full read-only overview).

**Linking a record to a real account** (for example, so the owner of `Arwa` keeps that progress):

1. The owner creates a normal account in the app.
2. A developer opens *Dashboard → User accounts*, selects the account, types the learner id (for
   example `Arwa`) under *Link existing learner record* and confirms.
3. The server checks, in one transaction, that the account exists, the learner record exists, and
   the record is not already linked to any account. It then points the account at that record,
   clears its demo flag, ends the account's sessions and writes `link_learner` to the audit log,
   including the account's previous learner id.
4. The owner signs in again and sees the linked progress.

Progress is never copied, merged or overwritten. The account's previous (usually empty) learner
record stays in the database, unlinked.

## 7. Configuration reference (backend `.env` only)

| Variable | Default | Meaning |
|---|---|---|
| `DEVELOPER_KEY` | (empty: developer sign-in off) | at least 32 characters, secret |
| `DEVELOPER_USERNAMES` | (empty) | comma-separated allow-list, case-insensitive |
| `LEARNER_SESSION_IDLE_DAYS` / `LEARNER_SESSION_MAX_DAYS` | 7 / 30 | learner session limits |
| `DEVELOPER_SESSION_IDLE_MINUTES` / `DEVELOPER_SESSION_MAX_HOURS` | 30 / 8 | developer session limits |
| `SESSION_SECURE_COOKIES` | `auto` | `auto`: Secure except on localhost |
| `CORS_ORIGINS`, `ALLOWED_ORIGINS` | (empty) | extra browser origins allowed to call the API with cookies |
| `TRUST_PROXY_HEADERS` | `false` | `true` only when the backend is reachable *only* through the nginx `/api` proxy |
| `AUTH_FAILURE_WINDOW_MINUTES`, `AUTH_MAX_FAILURES_PER_USER`, `AUTH_MAX_FAILURES_PER_IP`, `AUTH_MAX_DEVELOPER_FAILURES`, `AUTH_LOCKOUT_BASE_SECONDS`, `AUTH_LOCKOUT_MAX_SECONDS` | 15, 5, 20, 3, 30, 900 | sign-in protection |
| `MONITORING_ENABLED`, `MONITORING_RETENTION_DAYS`, `MONITORING_MAX_AGENT_EVENTS`, `MONITORING_MAX_APP_LOGS` | true, 30, 50000, 20000 | monitoring storage (section 9) |

## 8. Database: schema, backup and restore

Schema version **4** (`schema_version` table). Migrations are in
[app/database/repository.py](../../app/database/repository.py) and
[app/database/migrations_v3_v4.py](../../app/database/migrations_v3_v4.py). They run automatically when
the backend starts.

| Version | Adds |
|---|---|
| v3 | `users` (unique case-insensitive username, Argon2id hash, role `learner`/`developer`, foreign key to `learners`, one account per learner record), `auth_sessions` (token hashes only), `auth_failures`, `admin_audit`, column `learners.is_demo` (existing learners marked 1) |
| v4 | `agent_events`, `app_logs` (monitoring) |

**Safety rules built into `migrate()`:**

- Before upgrading a database that already has data, it writes a copy with SQLite's online backup
  API to `var/backups/faseeh_learners.pre-v4.<timestamp>.sqlite3`. It then **verifies** the copy
  (`PRAGMA integrity_check`, same schema version, same row counts in every learner table). If the
  copy cannot be verified, nothing is migrated.
- Each migration runs in one transaction. If any step fails, or a learner table would end up with
  fewer rows, everything is rolled back and the backend reports the error.
- Migrations only add tables, indexes and one column. Nothing is dropped or rewritten.

**Back up any time:**

```powershell
python -m app.auth.admin backup        # writes and verifies var/backups/faseeh_learners.manual.<time>.sqlite3
```

**Restore a backup:**

1. Stop the backend.
2. Keep the current file aside: `Rename-Item var\faseeh_learners.sqlite3 faseeh_learners.broken.sqlite3`.
3. Copy the backup into place: `Copy-Item var\backups\<backup file> var\faseeh_learners.sqlite3`.
4. Start the backend. If the backup is from before v4, it is migrated again (with a new backup first).

On Zeabur the database lives on the `/data` volume (`LEARNER_DB_PATH=/data/faseeh_learners.sqlite3`).
Backups go to `/data/backups/`.

## 9. Monitoring

- **AI runs.** Every Supervisor graph run writes `agent_events`: `graph_start`, the Supervisor's
  `routing` decision, one `agent` event per node (with its duration), the `critic` decision and
  failed checks, an `error` event when something fails, and a `graph_end` summary (flow, routed
  agent, status, total time, Critic decision, revisions). Monitoring only *reads* the trace the graph
  already produced, so routing and agent logic are unchanged. If monitoring fails, the learning
  request still succeeds.
- **Application logs.** A logging handler stores WARNING and above in `app_logs`. Middleware adds
  API 5xx errors, unhandled exceptions, and security refusals (`403`, `429`) with method, path
  (never the query string) and status. It does not store bodies, cookies or headers.
- **Privacy.** Learner answers and transcripts are not copied into events. Secret-looking fields
  (password, token, key, cookie, authorization, hash) are replaced with `[redacted]`. API keys,
  bearer tokens and Argon2 hashes inside text are masked. Long text is cut to 500 characters.
- **Retention.** Rows older than `MONITORING_RETENTION_DAYS` (30) and rows beyond the caps (50 000
  events, 20 000 logs, newest kept) are deleted at start-up and every 200 writes. Retention never
  touches learner progress, accounts or the audit log.

## 10. Tests

```powershell
python -m pytest -q tests/test_auth.py tests/test_auth_isolation.py tests/test_migrations_stage2.py tests/test_monitoring.py tests/test_auth_admin.py
python -m pytest -q        # everything
```

The functional API tests (`tests/test_api*.py` and others using the `client` fixture) replace only
*who the caller is* with FastAPI dependency overrides, so they keep testing learning behaviour by
learner name. The security tests above use no overrides.

## Personal developer keys (since 27 Nov 2026, recommended)

`DEVELOPERS=sana:<key>,remaz:<key>` in `.env` gives each developer their own key (32+ characters).
On the *Developer* tab a developer enters **username + their own key** — no password. A key works only
with its own username; the account is created with the developer role when the backend starts (or at
the first sign-in). Each developer session stores a fingerprint of that developer's key, so changing
one key signs out only that developer. The shared-key mode above (`DEVELOPER_KEY` +
`DEVELOPER_USERNAMES` + password + `grant-developer`) still works for usernames not in `DEVELOPERS`.
Learners are unchanged: username + password.
