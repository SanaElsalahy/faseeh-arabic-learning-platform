# Faseeh (فصيح) — multi-agent Arabic learning platform

Faseeh teaches **Modern Standard Arabic** to English speakers through four skills — **Reading,
Writing, Listening and Speaking** — with **Vocabulary** (inside Reading) and **Grammar** (inside
Writing) as support skills, at CEFR
levels **A1–C2**. A LangGraph **Supervisor** routes every request to a specialist agent; a
**Critic** reviews every assessment before it is shown or allowed to change the learner's
mastery; a **Progress agent** owns mastery, spaced repetition and recommendations. An adaptive
**placement test** gives each learner a separate starting level per skill.

> Status (2026-11-27): working prototype, audited. **Stage 1** (interface, English/Arabic,
> Arabic-only answers), **Stage 2** (accounts, sessions, learner isolation, developer dashboard,
> monitoring) and the **final audit** (meaning-based grading, faster Gemini, writing ladder in
> placement, go-back in placement, easier A1/A2, dark mode, simpler Home) are done.
> Read first: [FASEEH_FINAL_AUDIT_REPORT.md](FASEEH_FINAL_AUDIT_REPORT.md) ·
> [FASEEH_COMPLETE_SYSTEM_DOCUMENTATION.md](FASEEH_COMPLETE_SYSTEM_DOCUMENTATION.md) ·
> [FASEEH_FINAL_HANDOVER.md](FASEEH_FINAL_HANDOVER.md) · [FASEEH_REMAINING_WORK.md](FASEEH_REMAINING_WORK.md).
>
> Not claimed: prosody (stress/intonation) scoring, validated CEFR certification, a verified public
> deployment. Pilot with real users: [docs/pilot-testing.md](docs/pilot-testing.md).

## What is in the box

| Part | Where | Notes |
|---|---|---|
| FastAPI backend | `app/main.py` | learner, placement, content, speech, system endpoints |
| LangGraph Supervisor | `app/agents/graph.py`, `app/agents/supervisor.py` | select / submit flows, bounded Critic revision loop, per-session checkpoints |
| Six skill agents | `app/agents/*_agent.py` | Reading, Writing, Listening, Speaking, Vocabulary, Grammar |
| Critic, Progress agent | `app/services/critic.py`, `app/agents/progress_agent.py` | |
| Placement test | `app/placement/engine.py` | adaptive staircase (reading, listening, speaking), writing ladder (word → sentence → paragraph), go back to any question, per-skill estimates with confidence |
| Meaning check | `app/services/answer_judge.py` | short answers in other words / with typos judged by meaning (LLM), re-checked by the Critic |
| Approved content (885 records) | `app/data/learning_content/` | unified schema, licence-gated importers, topic filter, Whisper clip checks, AI level review + learner calibration (`app/content/level_review.py`), manifests, quarantine |
| Learner database | `app/database/repository.py` | SQLite with migrations; PostgreSQL-ready contract |
| Gemini | `app/integrations/gemini_client.py`, `app/integrations/llm.py` | retries, model fallback, schema-validated output, mock for tests |
| Speech | `app/speech/` | local faster-whisper STT, WER/CER; **pronunciation scoring** of read-aloud items with an Arabic phoneme model (`pronunciation.py`); listening uses human recordings only |
| Arabic text & NLP | `app/services/arabic_text.py`, `app/services/arabic_nlp.py` | normalization profiles; CAMeL Tools morphology with fallback |
| React frontend (learner product) | `frontend/` | sign-in, Home (level ring + four skills), Reading (+ Vocabulary tab), Writing (+ Grammar tab), Listening, Speaking, progress, learning guide, settings, placement test, developer dashboard; English/Arabic (LTR/RTL); light/dark mode |
| Arabic-only answer check | `app/services/arabic_input.py`, `frontend/src/lib/arabicInput.ts` | server check before grading + browser input guard, shared test cases |
| Accounts and access control | `app/auth/`, `app/api/auth_routes.py` | Argon2id, HttpOnly session cookies, CSRF/origin checks, persistent lockouts, ownership checks on every learner route |
| Developer API | `app/api/dev_routes.py`, `app/database/dev_queries.py` | `/dev/*` behind a verified developer session; read-only learner data; audited account actions |
| Monitoring | `app/services/monitoring.py` | `agent_events` (every Supervisor run) and `app_logs` (warnings, API errors) with retention |
| Streamlit app (local tool) | `app/demo/streamlit_app.py`, `app/demo/app_pages/`, `app/demo/ui.py` | local only (127.0.0.1); developer pages only with `FASEEH_DEVELOPER_MODE=true` |
| Evaluation | `app/evaluation/` | offline + live benchmarks, reports in `docs/reports/` |

## Quick start (Windows PowerShell, Python 3.12, Node 20.19+ or 22.12+)

```powershell
git clone https://github.com/arabic-ai-learning-platform/arabic-ai-learning-platform.git
cd arabic-ai-learning-platform
git checkout feature/reading-agent
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
camel_data -i morphology-db-msa-r13          # optional: CAMeL MSA morphology (~40 MB)
Copy-Item .env.example .env                   # then put your GEMINI_API_KEY in .env
```

On first start the backend upgrades an existing learner database to schema v4, after writing a
verified backup to `var\backups\` ([details](docs/authentication.md#8-database-schema-backup-and-restore)).

Terminal 1 — backend (creates `var\faseeh_learners.sqlite3` on first start):

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend (calls the API at `/api`, forwarded to port 8000 by `vite.config.ts`):

```powershell
cd frontend
npm install
npm run dev                                   # http://127.0.0.1:5173
```

Terminal 3 — local Streamlit tool (optional; developer pages need the environment variable):

```powershell
.\.venv\Scripts\Activate.ps1
$env:FASEEH_DEVELOPER_MODE="true"; streamlit run app/demo/streamlit_app.py   # http://localhost:8501
```

API docs: <http://127.0.0.1:8000/docs>. Without a Gemini key everything runs except rubric
scoring of free writing / speaking scenarios, which is then held for teacher review.

**Accounts.** Learners open <http://127.0.0.1:5173>, choose *Create account* and sign in with their
username and password; each account has its own progress. **Developers** get a personal key: add
`DEVELOPERS=name:<32+ character key>,name2:<key>` to `.env`, restart the backend, and sign in on the
*Developer* tab with username + key (no password). Share with testers:
`powershell -ExecutionPolicy Bypass -File scripts\share.ps1` ([docs/pilot-testing.md](docs/pilot-testing.md)).

## Tests and benchmarks

```powershell
$env:FASEEH_DEVELOPER_MODE="false"; python -m pytest -q   # full offline suite (847 tests, no keys, no network)
python -m app.evaluation.run --offline        # deterministic benchmark -> docs/reports/
python -m app.evaluation.run --live           # adds Gemini rubric + Whisper WER checks
python -m app.data.importers.cli validate     # content schema / licence / audio integrity
python -m pytest -q tests/test_auth.py tests/test_auth_isolation.py tests/test_migrations_stage2.py tests/test_monitoring.py
cd frontend; npm test                         # browser-side Arabic validator (Node test runner)
cd frontend; npm run build                    # TypeScript check + production build
```

## Documentation

| Topic | File |
|---|---|
| Final audit: issues, fixes, tests, risks, comparison with similar apps | [FASEEH_FINAL_AUDIT_REPORT.md](FASEEH_FINAL_AUDIT_REPORT.md) |
| Complete system documentation | [FASEEH_COMPLETE_SYSTEM_DOCUMENTATION.md](FASEEH_COMPLETE_SYSTEM_DOCUMENTATION.md) |
| Handover: setup, run, test, troubleshooting, GitHub, deployment | [FASEEH_FINAL_HANDOVER.md](FASEEH_FINAL_HANDOVER.md) |
| Remaining work | [FASEEH_REMAINING_WORK.md](FASEEH_REMAINING_WORK.md) |
| Earlier implementation report (14 Nov 2026) | [FASEEH_FINAL_IMPLEMENTATION_REPORT.md](FASEEH_FINAL_IMPLEMENTATION_REPORT.md) |
| Stage 1 (interface, bilingual UI, Arabic-only answers) | [docs/stage-1-implementation.md](docs/stage-1-implementation.md) |
| Stage 2 (accounts, sessions, developer access, monitoring): what changed | [docs/stage-2-implementation.md](docs/stage-2-implementation.md) |
| Accounts, sessions, developer access, backups: how it works and how to set it up | [docs/authentication.md](docs/authentication.md) |
| Stage 2 plan (written before implementation) | [docs/stage-2-plan.md](docs/stage-2-plan.md) |
| Team workflow, branches, commits | [CONTRIBUTING.md](CONTRIBUTING.md) |
| Architecture | [docs/architecture.md](docs/architecture.md) |
| MSA listening/writing data review (approved and imported 24 Nov 2026) | [docs/data-review/README.md](docs/data-review/README.md) |
| Data architecture, sources, import guide | [docs/data-architecture.md](docs/data-architecture.md), [docs/data-sources.md](docs/data-sources.md), [docs/data-import-guide.md](docs/data-import-guide.md) |
| Learner progress & placement | [docs/learner-progress.md](docs/learner-progress.md), [docs/placement-test.md](docs/placement-test.md) |
| Speech | [docs/speech-architecture.md](docs/speech-architecture.md) |
| Testing agents, benchmarks | [docs/agent-testing-guide.md](docs/agent-testing-guide.md), [docs/benchmarking.md](docs/benchmarking.md) |
| Agent reports | [docs/reports/agents/](docs/reports/agents/) |
| Deployment (Docker / Zeabur) | [docs/deployment.md](docs/deployment.md) |
| Design artifacts (hi-fi wireframes, design system) | [docs/design/](docs/design/) |

## Licensing of content

Learner-facing records come only from sources whose licence allows redistribution (Tatoeba
CC BY 2.0 FR, BAREC CC BY-SA 4.0, Nahw.ai speech CC BY 4.0, Arabic Speech Corpus CC BY 4.0,
Mozilla Common Voice CC0 (allow-listed speakers), TyDi QA Apache-2.0 / Wikipedia CC BY-SA,
Wiktionary via Kaikki CC BY-SA 4.0) plus team-authored drafts. Religious, political and other
sensitive topics are filtered out of all content. Every record carries its source,
licence and attribution. Sources without a verifiable licence (ArabiaWikiReading) or with a
non-commercial licence (UD Arabic-PADT) are quarantined and not committed. Details:
[docs/data-sources.md](docs/data-sources.md).
