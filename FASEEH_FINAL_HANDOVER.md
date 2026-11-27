# Faseeh — Final Handover

Practical guide for the team: set up, run, test, collaborate. Commands were run on Windows 11 with
Python 3.12.2 and Node 26.13.1 on 27 November 2026. (The previous handover of 14 November is in Git
history.)

## 1. Requirements

| Tool | Version | Check |
|---|---|---|
| Python | 3.12 (3.11+ supported by `pyproject.toml`) | `py -3.12 --version` |
| Node.js | 20.19+ or 22.12+ (Vite 6); 26 works | `node --version` |
| Git | any recent | `git --version` |
| Disk | ~2 GB (Python packages, Whisper model cache) | |

Install Node on Windows with `winget install OpenJS.NodeJS.LTS`, then **close every VS Code window
and reopen it** so terminals see `npm`.

## 2. First-time setup (PowerShell, in the repository folder)

```powershell
git clone https://github.com/arabic-ai-learning-platform/arabic-ai-learning-platform.git
cd arabic-ai-learning-platform
git checkout feature/reading-agent
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
camel_data -i morphology-db-msa-r13      # optional: CAMeL MSA morphology database (~40 MB)
Copy-Item .env.example .env
cd frontend; npm install; cd ..
```

## 3. Environment variables (`.env`)

Edit `.env` yourself; never commit it or paste keys into chat or tickets.

| Variable | Needed for | Notes |
|---|---|---|
| `GEMINI_API_KEY` | free writing/speaking rubrics, meaning checks, second opinions | Without it those answers are held for review; everything else works |
| `DEFAULT_MODEL`, `GEMINI_FALLBACK_MODELS` | model choice | e.g. `gemini-3.5-flash` with `gemini-3.5-flash-lite,...` as fallbacks |
| `GEMINI_THINKING_LEVEL` | speed | default `low`; set empty to disable |
| `DEVELOPERS` | developer sign-in | `DEVELOPERS=sana:<key>,remaz:<key>`: each developer signs in with their username + their own key (32+ characters, no password); accounts are created at start-up. Generate a key: `.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"` |
| `DEVELOPER_KEY`, `DEVELOPER_USERNAMES` | older shared-key mode | still supported (needs password + developer role); prefer `DEVELOPERS` |
| `FASEEH_DEVELOPER_MODE` | Streamlit developer pages | `true` shows them; note that one Streamlit test expects `false` |
| `PRONUNCIATION_ENABLED` | read-aloud pronunciation feedback | default `true`; the phoneme model (~1.3 GB) downloads on the first spoken answer and needs ~1.3 GB RAM |
| `LEARNER_DB_PATH` | database location | default `var/faseeh_learners.sqlite3` |

## 4. Database

Created automatically on the first backend start (`var\faseeh_learners.sqlite3`). An older database
is upgraded to schema v4 after a verified backup is written to `var\backups\`. Manual backup:
`python -m app.auth.admin backup`.

## 5. Run the system (two terminals; a third for Streamlit)

```powershell
# Terminal 1 — backend API (http://127.0.0.1:8000, docs at /docs)
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 — learner app (http://127.0.0.1:5173)
cd frontend
npm run dev

# Terminal 3 (optional) — local Streamlit tool (http://localhost:8501)
.\.venv\Scripts\Activate.ps1
streamlit run app/demo/streamlit_app.py
```

Restart the backend after changing `.env` or re-importing content (content is loaded at start-up;
`--reload` only watches Python files).

**Developer account:** add `DEVELOPERS=yourname:<your key>` to `.env` and restart the backend; on the
Developer tab sign in with that username and key. Check with
`python -m app.auth.admin check-developer-setup`. **Learners** sign up / sign in with a username and
password; developers can reset a learner's password from the dashboard (Users → reset password).

## 6. Verify it works

```powershell
curl http://127.0.0.1:8000/health                # {"status":"ok"}
curl -I http://127.0.0.1:5173/api/health          # 200 through the Vite proxy
```

In the browser: create an account → take the placement test → open Reading → answer → see feedback
→ Home shows the updated suggestion.

## 7. Tests

```powershell
$env:FASEEH_DEVELOPER_MODE="false"; python -m pytest -q        # 847 tests, offline, ~2 min
python -m app.data.importers.cli validate                      # content and audio integrity
python -m app.evaluation.run --offline                         # benchmark -> docs/reports/
cd frontend; npm test; npm run build                           # 36 tests + type check + build
```

## 8. Content pipeline

```powershell
python -m app.data.importers.cli import            # rebuild from local caches (~5 min)
python -m app.data.importers.cli import --online   # also download missing audio and check new clips (~15–30 min)
```

Run the full import, not `--only`, so other sources' quarantine files are kept.

Level review: `python -m app.content.level_review ai` (rates new corpus items with Gemini, cached),
`python -m app.content.level_review learners` (after a pilot, from real answers), then re-import.
Pilot with real users: `docs/pilot-testing.md`. Raw caches live in
`data/raw_cache/` (git-ignored); reviewed decisions are committed in
`app/data/learning_content/manifests/` (`clip_review.json`, `topic_review.json`,
`speaker_screening.json`).

## 9. Common problems

| Symptom | Fix |
|---|---|
| `npm` is not recognized | Install Node, then close all VS Code windows and reopen; or run `$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")` |
| "Gemini request failed … ServerError" in the log | Google's model is busy; the client switches to the next model. Persistent: check the key and `GEMINI_FALLBACK_MODELS` |
| Free writing says "saved for review" | No Gemini key, or Gemini was busy for 45 s |
| Port already in use | Another copy is running: stop it (Ctrl+C) or use `--port 8001` / `npm run dev -- --port 5174` |
| Developer sign-in fails | Key shorter than 32 characters, username not listed, role not granted, or backend not restarted |
| Microphone does not work | Browser permission; recording needs `localhost`/`127.0.0.1` or HTTPS |
| One Streamlit test fails | `FASEEH_DEVELOPER_MODE=true` in `.env`; run tests with it set to `false` |

## 10. GitHub workflow

- Never commit to `main` directly; never force-push; never commit `.env`, keys or databases.
- Pull before you start: `git pull --ff-only`.
- Work on a branch: `git checkout -b feature/<short-name>`; commit small, clear messages.
- Push your branch: `git push -u origin feature/<short-name>`, open a pull request into
  `feature/reading-agent` (or `main` when the team agrees), ask a teammate to review, run the tests.
- See `CONTRIBUTING.md` for the full rules.

## 11. Deployment

Docker files exist: `Dockerfile` (backend), `frontend/Dockerfile` + `nginx.conf.template` (frontend
with `/api` proxy) and `zbpack.json` (Zeabur). **Nothing has been deployed or verified in this
audit.** Remaining steps (see `docs/deployment.md`): build both images, set `GEMINI_API_KEY`,
`DEVELOPER_KEY`, `DEVELOPER_USERNAMES`, `ALLOWED_ORIGINS`, `TRUST_PROXY_HEADERS=true` and a
persistent volume for `var/` in Zeabur, deploy, then run the checks in section 6 against the public
URL. Whisper needs ~1 GB RAM on the backend.
