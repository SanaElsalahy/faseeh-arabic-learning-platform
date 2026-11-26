# Stage 2: database, accounts, security and monitoring

Stage 2 turns the Stage 1 sign-in screen into real accounts. Each learner has their own protected
progress, developers have a verified read-only dashboard, and every AI run is recorded. How it works
and how to configure it: [authentication.md](authentication.md). The plan written beforehand:
[stage-2-plan.md](stage-2-plan.md).

## What changed

| Area | Result |
|---|---|
| Database | Migrations v3 (accounts) and v4 (monitoring), additive only; automatic verified backup before upgrading; each migration is one transaction with a row-loss guard |
| Existing learners | All kept unchanged and marked `is_demo = 1`. None merged or claimed. Linking a record to an account is an explicit, audited developer action |
| Sign-up / sign-in | Argon2id (argon2-cffi), case-insensitive unique usernames, a new learner record per account (role always `learner`), generic errors, persistent lockout with exponential back-off |
| Sessions | Opaque random tokens in HttpOnly, SameSite=Lax cookies (Secure outside localhost). Only SHA-256 hashes are stored. Learner sessions: 7 days idle, 30 days max. Developer sessions: 30 min idle, 8 h max. Revocation on logout, password reset, role change, disable, link |
| Developer access | Account with the developer role (granted only by `python -m app.auth.admin`) + `DEVELOPER_USERNAMES` + `DEVELOPER_KEY` (`hmac.compare_digest`), re-checked on every request; key rotation ends developer sessions |
| CSRF / CORS | Required `X-Faseeh-Request: 1` header on state-changing requests, Origin allow-list or same host, credentialed CORS only for listed origins |
| Data isolation | Every `/learners/{id}/…` route checks ownership. Placement sessions are owner-only. Content and speech need sign-in. `/system/status` and `/dev/*` need a developer. `/health` stays public |
| Developer dashboard | Real `/dev/*` data (16 sections) with search, filters and paging, run traces and learner overviews. Account actions: link record, reset password, end sessions (audited). No endpoint writes learner progress |
| Monitoring | Supervisor runs → `agent_events` (start, routing, agents, Critic, errors, end). WARNING+ logs, API 5xx and 403/429 → `app_logs`. Secrets redacted, learner answers not stored, retention by age and row caps |
| Frontend | Stage 1 components connected: real sign-in/sign-up, server-confirmed sessions, CSRF header, return to sign-in with a message when a session ends, dashboard only for developer sessions (the local preview branch is removed) |
| Deployment | nginx `/api` reverse proxy (same origin), frontend built with `/api`, `BACKEND_URL` at runtime; Zeabur variables documented |

## Differences from the plan

- `users` has `id`, `username` (lower case, `COLLATE NOCASE` unique index), `display_name`,
  `last_active` and `is_demo`, as the Stage 2 brief asked, instead of the plan's
  `user_id`/`username_key`.
- `auth_sessions` has a random `id` plus a unique `token_hash`, a `revoke_reason`, and a
  `key_fingerprint` so rotating `DEVELOPER_KEY` ends developer sessions.
- `auth_failures` also covers `signup` (repeated "username taken" answers from one address).
- `agent_events` has one row per event with a shared `run_id` (graph start, routing, each agent,
  Critic, error, graph end) rather than one row per run, so the dashboard can show runs, agents,
  routing and Critic decisions separately.
- Developer roles are granted with a server command, not through the API.
- Developer password reset: the developer chooses the new password (nothing is generated or shown
  back). All of that account's sessions end.
- Three extra dashboard sections: learning sessions, graph executions, audit log.

## Existing learner records

| Database | Before | After |
|---|---|---|
| This machine's `var/faseeh_learners.sqlite3` | schema v2; one learner, `demo_student` (B1 from placement, 6 skill-mastery rows, 20 recommendation snapshots, 1 placement) | schema v4; `demo_student` unchanged and `is_demo = 1`; no accounts |
| The team database described in the brief (`Arwa`, `arwa`, `demo`, `demo_student`) | not on this machine | the same migration will mark all four `is_demo = 1` on first start, after its own verified backup. Covered by `tests/test_migrations_stage2.py` with exactly these four records |

Backups on this machine (`var/backups/`, git-ignored):

- `faseeh_learners.pre-stage2-manual.sqlite3`: manual copy before any Stage 2 code ran (schema v2).
- `faseeh_learners.pre-v4.<time>.sqlite3`: the automatic backup written by the migration.
- `faseeh_learners.pre-log-cleanup.<time>.sqlite3`: before removing test log rows (see Known issues).

## New and changed files

New: `app/auth/` (`passwords.py`, `sessions.py`, `security.py`, `deps.py`, `context.py`, `admin.py`),
`app/database/auth_store.py`, `dev_queries.py`, `monitoring_store.py`, `migrations_v3_v4.py`,
`app/services/monitoring.py`, `docs/authentication.md`, this file, and the tests
`tests/test_auth.py`, `test_auth_isolation.py`, `test_migrations_stage2.py`, `test_monitoring.py`,
`test_auth_admin.py`.

Changed: `app/main.py` (route protection, CSRF guard, CORS, monitoring middleware),
`app/api/auth_routes.py`, `app/api/dev_routes.py` (Stage 1 stubs replaced),
`app/database/repository.py` (v3/v4, backup, transactions), `app/config.py`,
`app/agents/supervisor.py` (monitoring wrapper only), requirements files and `pyproject.toml`
(`argon2-cffi`), `.env.example`, frontend (`services/api.ts`, `AuthContext.tsx`, `LoginPage.tsx`,
`App.tsx`, `DevDashboardPage.tsx`, `i18n/en.ts`, `i18n/ar.ts`, `styles.css`, `package.json`,
`Dockerfile`, `nginx.conf.template`), `README.md`, `docs/deployment.md`, `docs/stage-2-plan.md`,
`tests/conftest.py`, `tests/test_arabic_input.py`.

## Tests

| Suite | Before Stage 2 | After |
|---|---|---|
| Backend (`python -m pytest -q`) | 640 passed, 2 failed, 17 skipped | 711 passed, 2 failed, 17 skipped |
| Frontend (`npm test`) | could not run (script bug, see below) | 36 passed |
| TypeScript + production build (`npm run build`) | passed | passed |

The 2 failures are the known topic-filter / phonetic-spelling cases in
`tests/test_msa_speech_import.py`, unchanged by this work.

Four Stage 1 tests in `tests/test_arabic_input.py` asserted the `501` placeholders. They were
replaced with the same guarantees against the real endpoints: failed sign-in sets no cookie and
creates no session, and the developer API returns no data without a developer session. The
functional API tests keep using learner names through dependency overrides of *who the caller
is* (documented in `tests/conftest.py`); the new security tests use no overrides.

End-to-end checks through the Vite `/api` proxy, run against a copy of the database with a
throw-away key:

- **A, new learner:** sign up, activity, logout/login, backend restart. Progress kept (12/12).
- **B, isolation:** two accounts, cross-access refused, foreign placement hidden, CSRF refusals (9/9).
- **C, developer:** wrong key refused, sign-in, every section, run traces, no secrets in any
  response, read-only, logout closes access (26/26). The key was confirmed absent from the
  database and the server output.
- **E, learning:** all six skill agents routed and assessed by the Critic, progress, recommendations,
  free-text routing, full placement flow (18/18).
- **D, existing data:** the real database at schema v4, every pre-existing row unchanged (compared
  table by table with the automatic backup), demo flag set, no accounts created.

## Known issues and manual steps

- **Manual configuration:** `DEVELOPER_KEY`, `DEVELOPER_USERNAMES` and the first
  `grant-developer` command (local `.env` and Zeabur). See [authentication.md](authentication.md#5-developer-access)
  and [deployment.md](deployment.md).
- **Not verified in a browser on this machine:** the UI was checked with the TypeScript build and
  the HTTP flows the UI uses, not by clicking through the pages. Please sign up, sign in and open
  the dashboard once in both languages.
- **Docker/Zeabur not built or deployed here** (Docker is not installed).
- **Test-suite fix:** `tests/conftest.py` imported `app.main` before redirecting the database, so
  test runs opened `var/faseeh_learners.sqlite3`. Once migrations and the log handler existed, the
  first Stage 2 test run migrated the real database (with its verified backup, data unchanged)
  and wrote 171 test warnings into its new `app_logs` table. The conftest now redirects the database
  first (verified: the real file is byte-identical after a full run), and those 171 rows were
  deleted after a verified backup.
- **`npm test` script:** `node --test tests/` does not run on Node 24 (it is treated as a file). It is
  now `node --test "tests/*.test.ts"`.
- **Server-produced text** (feedback, prompts) is still English inside the Arabic interface, as
  noted in Stage 1.
- **Sign-up flooding:** sign-ups from one address are limited only through repeated "username taken"
  answers. A general per-address sign-up cap could be added if the site becomes public.
