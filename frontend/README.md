# Faseeh (فصيح) frontend

React + TypeScript + Vite client for the FastAPI backend. It is the learner product: the browser
displays backend state, requests activities and submits answers. Activity selection, grading, the
Critic and mastery updates stay in FastAPI.

## Run

Backend (repository root, Terminal 1):

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend (Terminal 2):

```bash
cd frontend
npm install
npm run dev        # http://127.0.0.1:5173
```

The app calls the API at the same origin under `/api`; the Vite dev server forwards that to
`http://127.0.0.1:8000` (`vite.config.ts`). For another backend address:
`FASEEH_BACKEND_URL=http://host:port npm run dev`. `VITE_API_BASE_URL` (build time, see
`.env.example`) overrides `/api` when the frontend and backend are deployed separately. Nothing in
`frontend/.env` is secret, and secrets must never be put there.

## Check

```bash
npm test           # Arabic-only input rules, shared cases with the backend (Node test runner)
npm run build      # TypeScript check + production build
```

## Structure

| Path | Purpose |
|---|---|
| `src/App.tsx` | sign-in gate and page routing |
| `src/components/AuthContext.tsx` | who is using the app (server session, or Stage 1 "no account" mode) |
| `src/pages/LoginPage.tsx` | learner / developer sign-in, sign-up, continue without an account |
| `src/i18n/` | English and Arabic text (`en.ts`, `ar.ts`), `useI18n()`, RTL/LTR switching |
| `src/lib/arabicInput.ts` | Arabic-only rules, formatting-marker parsing (mirrors `app/services/arabic_input.py`) |
| `src/components/AnswerBox.tsx` | answer box with Arabic-only input and bold/list toolbar |
| `src/pages/DevDashboardPage.tsx` | developer monitoring dashboard (reads `/dev/*`, Stage 2) |
| `src/services/api.ts` | API client, structured errors, auth and developer API contracts |

## Status

Learners sign in with a username and password; developers with their username and personal
key. Server-generated text (exercise prompts, feedback) is English in both interface languages.
Details: [`docs/project/stage-1-interface.md`](../docs/project/stage-1-interface.md),
[`docs/project/stage-2-accounts-security.md`](../docs/project/stage-2-accounts-security.md),
[`docs/architecture/authentication.md`](../docs/architecture/authentication.md).
