# Stage 1: interface improvements (no database changes)

Stage 1 improves the learner interface and prepares accounts. **It does not change the database
schema or any learner data.** Real accounts, sessions and developer access are Stage 2
([stage-2-accounts-security.md](stage-2-accounts-security.md)).

## What changed

### React is the learner product; Streamlit is a local tool

- The React app (`frontend/`) is the only learner interface.
- Streamlit (`app/demo/`) is a local development tool. It listens on `127.0.0.1` only
  (`.streamlit/config.toml`) and is not in the production image. Its sidebar "Developer mode"
  switch and the `?dev=1` URL flag are gone. Developer pages appear only when the Streamlit
  process is started with `FASEEH_DEVELOPER_MODE=true`.
- Every client-side developer switch in React is removed: the Settings checkbox, `?dev=1` and
  `VITE_DEVELOPER_TOOLS`. Developer details (agent trace, Critic checks) now appear only for a
  developer session confirmed by the server. That session type arrives in Stage 2, so in Stage 1
  they are not shown in React.

### Sign-in screen

The first screen offers **Learner** (sign in / create account) and **Developer** (username,
password, developer key), with an English/Arabic switch.

The forms are complete (validation, loading and error states) and call the real endpoints:
`/auth/login`, `/auth/signup`, `/auth/developer/login`. **In Stage 1 the backend answers
`501 auth_not_available`**, and the page says that accounts are not available yet. Nothing
pretends a sign-in succeeded, and no password or key is stored in the browser.

Until accounts exist, **Continue without an account** keeps the platform's existing behaviour:
progress is saved under a learner name, with no password. It is labelled as such on the sign-in
page, in the top bar ("No account") and in Settings. It is shown only while the server reports
`auth_available: false`. The chosen name is kept for the browser tab (sessionStorage).

### Navigation and pages

| Before | After |
|---|---|
| Overview, Placement test, four skills, Vocabulary, Grammar, Progress, Next steps, Learning guide, My profile, Settings, Developer console | **Learn:** Home, Reading, Writing, Listening, Speaking, Vocabulary, Grammar. **You:** Progress, Learning guide, Settings. **Developer:** Dashboard |

- **Home** keeps the six skill launchers, the level and the top suggestions. History and the
  level rail moved to Progress (they were shown twice).
- **Progress** absorbs My profile (grammar topics practised) and Next steps (all recommendations).
- **Placement test** is reached from onboarding, Home and Progress. New learners (no level, no
  practice) start on onboarding.
- **Skill pages** lost the repeated skill tabs, the summary strip and both side cards
  ("How X works", "A gentle reminder"). Speaking now shows only the exercise.
- **Settings** keeps language, reading speed and account. The API address field and
  "switch learner" box are gone (the API address is a build setting; the learner comes from sign-in).
- Taglines that appeared in both the sidebar and the footer appear once.
- Wording was rewritten to be shorter and plainer.
- The reading-speed setting now actually applies to text-to-speech. Before, it was saved but
  never read.
- After the placement test the result is shown before returning to Home. Before, the app jumped
  straight to Home and the result screen was never visible.

### English and Arabic interface

- All learner-facing text is in `frontend/src/i18n/en.ts` and `ar.ts`. `ar.ts` is typed against
  `en.ts`, so a missing Arabic string fails the TypeScript build.
- The switch (sign-in page, top bar, Settings) sets `<html lang dir>`. The layout uses CSS logical
  properties, so the sidebar, alignment and arrows mirror in Arabic.
- The choice is remembered in the browser (`localStorage`, key `faseeh.lang`). It is a display
  preference, not account data.
- Numbers are written as "label: n" in Arabic, so plural agreement is never wrong.
- **Limitation:** text produced by the server (exercise prompts and instructions, feedback,
  lesson notes, placement explanations) is written in English in the content data and by the
  agents. Inside the Arabic interface it is isolated with `dir="auto"` so it reads correctly, but
  it is not translated. Recommendation reasons are the exception: the Arabic interface shows an
  Arabic sentence for the recommendation's priority.
- The developer dashboard is English only.

### Left-side scrollbar

The main content area (`.main-area`) is its own scroll container, so the page body never scrolls
and there is one vertical scrollbar. The container is right-to-left, which places the scrollbar
on the left in browsers; its inner wrapper (`.main-area__inner`) restores the interface direction.
In Chrome and Safari the bar is styled with `::-webkit-scrollbar`, which keeps it visible even
with macOS overlay scrollbars. Firefox gets `scrollbar-width`/`scrollbar-color`.

### Writing answer box (`frontend/src/components/AnswerBox.tsx`)

- Toolbar: **Bold** (`**text**`, also Ctrl/Cmd+B), **bulleted list** (`- `) and
  **numbered list** (`1. `). Each button toggles the marker on the selected lines.
- Shown for open writing tasks (free writing and feedback prompts). Dictation and translation are
  compared with a target text, so they have no toolbar.
- The markers stay in the text the learner sees and is sent. A preview renders them from parsed
  data with React text nodes, so nothing typed is ever treated as HTML.
- The server removes the markers before grading (`strip_formatting`), so the assessment sees only
  the Arabic text.

### Arabic-only answers

Applies to: writing exercises, translate-to-Arabic (including vocabulary English → Arabic),
dictation, writing items in the placement test, and typed answers in Speaking.
Not applied to: usernames, passwords, search, the learning guide, English-answer tasks
(meaning/translation into English) or multiple-choice items.

| Allowed | Rejected |
|---|---|
| Arabic letters and diacritics (all Arabic Unicode blocks, including Persian-form letters), Arabic and Western digits, Arabic punctuation (، ؛ ؟ « »), common punctuation, spaces and line breaks, joiners/direction marks, the formatting markers | Latin letters, any other script (Cyrillic, Hebrew, Chinese, …), emoji and symbols |

- **Browser** (`frontend/src/lib/arabicInput.ts`, used by `AnswerBox`): typed non-Arabic
  characters are not inserted and a short message explains why. Pasted or dropped text keeps its
  Arabic part, and the message says how many characters were left out. Anything that still gets
  in (e.g. an input-method composition) is listed and blocks submission. Existing text is never
  cleared. This is a convenience only.
- **Server** (`app/services/arabic_input.py`): `checked_answer()` in `app/main.py` validates
  `/learners/{id}/submit` and `/placement/{id}/answer` before grading. It returns `422` with
  `arabic_only_disallowed`, `arabic_only_no_arabic` or `arabic_only_empty`, then passes the
  marker-free text to the agents. Streamlit uses the same service. **This is the check that
  counts.**
- Both validators are tested against the same cases: `tests/fixtures/arabic_input_cases.json`.

### Developer dashboard (`frontend/src/pages/DevDashboardPage.tsx`)

- Sections: learners, user accounts, progress, skill mastery, lessons and activities,
  assessment attempts, placement results, recommendations, agent activity, Supervisor routing,
  Critic decisions, application logs, errors. There is also a live configuration panel
  (`/system/status`, which already existed).
- Each section has search and filters and reads `GET /dev/<section>`. **In Stage 1 the backend
  returns `501 dev_api_not_available` for every section, and the page shows "Not connected yet".**
  No records are invented.
- Columns that look like passwords, hashes, tokens or keys are always masked on the page as a
  second line of defence.
- Visible only to a server-confirmed developer session (Stage 2) or, as a layout preview, in the
  local Vite dev server. Production builds do not include the preview entry (verified).

## Database: intentionally unchanged

No migration, no new table and no change to existing rows. `var/faseeh_learners.sqlite3` was
fingerprinted (SHA-256) before and after Stage 1 work and is identical. Browser testing used a copy.

## Running

```bash
# backend (repository root)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# frontend: http://127.0.0.1:5173 (API calls go to /api, forwarded to :8000 by vite.config.ts)
cd frontend && npm install && npm run dev

# tests
python -m pytest -q          # backend
cd frontend && npm test      # browser-side Arabic validator (Node test runner)
cd frontend && npm run build # TypeScript check + production build

# optional local developer tool
FASEEH_DEVELOPER_MODE=true streamlit run app/demo/streamlit_app.py
```

If the backend runs elsewhere, start Vite with `FASEEH_BACKEND_URL=http://host:port npm run dev`.

## Still pending (Stage 2)

> **Update (2026-11-27): all of this is now implemented.** See [stage-2-implementation.md](stage-2-accounts-security.md).

Secure sign-up and sign-in, Argon2id password storage, server-side sessions and cookies,
developer authorization (`DEVELOPER_KEY`, `DEVELOPER_USERNAMES`), rate limiting and lockout,
CSRF/Origin checks, learner ownership checks on every learner route, the `/dev/*` data API,
monitoring storage (`agent_events`, `app_logs`), and linking the existing learner records.
Until then, **anyone who can reach the API can read or change any learner's progress by name**,
exactly as before Stage 1.
