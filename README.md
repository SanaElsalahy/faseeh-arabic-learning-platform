# Faseeh (فصيح) — multi-agent Arabic learning platform

Faseeh teaches **Modern Standard Arabic** to English speakers through four skills — **Reading,
Writing, Listening and Speaking** — with **Vocabulary** (inside Reading) and **Grammar** (inside
Writing) as support skills, at CEFR levels **A1–C2**.

- A LangGraph **Supervisor** routes every request to a specialist agent.
- A **Critic** reviews every assessment before it is shown or allowed to change the learner's mastery.
- A **Progress agent** owns mastery, spaced repetition and recommendations.
- An adaptive **placement test** gives each learner a separate starting level per skill.
- An **AI evaluation suite** scores every agent with two independent AI judges (Claude and Gemini) and checks that each part of the system works.

**Team:** Sana · Remaz Sabbagh · Ethar Balubaid · Arwa Bayaqoub — capstone project, December 2026.

> **Status (14 Dec 2026): final submission.** `main` is the submitted version.
> - Tests: 888 backend and 39 frontend, all passing.
> - Latest AI evaluation: 13/13 parts of the system working, mean quality 4.36 / 5, 87.5 % of answers rated good ([results](docs/reports/ai_evaluation_latest.md)).
>
> **Not claimed:**
> - prosody (stress/intonation) scoring;
> - certified CEFR levels (they are estimates);
> - a verified public deployment;
> - a study with real learners ([pilot guide](docs/guides/pilot-testing.md)).

## Contents

1. [What is in the box](#what-is-in-the-box)
2. [How to run it](#how-to-run-it-windows-powershell)
3. [Tests](#tests)
4. [AI evaluation](#ai-evaluation)
5. [Documentation](#documentation)
6. [Repository layout](#repository-layout)
7. [Licensing of content](#licensing-of-content)

## What is in the box

| Part | Where | Notes |
|---|---|---|
| FastAPI backend | `app/main.py`, `app/api/` | Learner, placement, content, speech, auth, developer and system endpoints; docs at `/docs` |
| LangGraph Supervisor | `app/agents/graph.py`, `app/agents/supervisor.py` | Select and submit flows, bounded Critic revision loop (≤ 2), per-session checkpoints |
| Six skill agents | `app/agents/*_agent.py` | Reading, Writing, Listening, Speaking, Vocabulary, Grammar on a shared base (`content_agent.py`) |
| Critic, Progress agent | `app/services/critic.py`, `app/agents/progress_agent.py` | Grounding and consistency checks plus an LLM second opinion; BKT mastery, spaced review, recommendations |
| Placement test | `app/placement/engine.py` | Adaptive staircase (reading, listening, speaking), writing ladder (word → sentence → paragraph), go back to any question, per-skill estimates with confidence |
| Meaning check | `app/services/answer_judge.py` | Short answers in other words or with typos are judged by meaning (LLM) and re-checked by the Critic |
| Approved content (885 records) | `app/data/learning_content/` | Licence-gated importers, topic filter, Whisper clip checks, AI level review, manifests, quarantine |
| Speech | `app/speech/` | Local faster-whisper speech-to-text; **pronunciation scoring** of read-aloud items with an Arabic phoneme model; listening uses human recordings only |
| Arabic text and NLP | `app/services/arabic_text.py`, `arabic_nlp.py`, `arabic_input.py` | Normalisation profiles, CAMeL Tools morphology, Arabic-only answer check |
| LLMs | `app/integrations/gemini_client.py`, `llm.py` | Gemini with model fallback and schema-validated output; Claude client for evaluation; mock for tests |
| Accounts and security | `app/auth/`, `app/api/auth_routes.py` | Argon2id, HttpOnly session cookies, CSRF/origin checks, lockouts, ownership checks on every learner route, personal developer keys |
| Learner database | `app/database/` | SQLite with migrations (schema v4) and verified backups |
| Monitoring and developer dashboard | `app/services/monitoring.py`, `app/api/dev_routes.py` | `agent_events` and `app_logs`; read-only developer views |
| React frontend (learner product) | `frontend/` | Sign-in, Home, four skills, progress, placement test, settings, developer dashboard; English/Arabic (LTR/RTL); light/dark mode |
| Streamlit app (local tool) | `app/demo/` | Local only (127.0.0.1); developer pages only with `FASEEH_DEVELOPER_MODE=true` |
| Evaluation | `app/evaluation/` | Offline/live benchmarks and the AI evaluation suite (judge, model comparison, system checks) |

## How to run it (Windows PowerShell)

**You need:**
- Python 3.12 (`py -3.12`);
- Node.js 20.19+ or 22.12+ (`winget install OpenJS.NodeJS.LTS`, then reopen VS Code so terminals see `npm`);
- Git;
- a Google Gemini API key from <https://aistudio.google.com/apikey>.

### 1. First-time setup

```powershell
git clone https://github.com/arabic-ai-learning-platform/arabic-ai-learning-platform.git
cd arabic-ai-learning-platform
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
camel_data -i morphology-db-msa-r13          # optional: CAMeL MSA morphology (~40 MB)
Copy-Item .env.example .env                   # then open .env and paste your GEMINI_API_KEY
cd frontend; npm install; cd ..
```

**`.env` settings:**

| Setting | Needed for | Required? |
|---|---|---|
| `GEMINI_API_KEY` | Grading free writing and speaking scenarios, meaning checks | Yes, for the AI features |
| `ANTHROPIC_API_KEY` | The AI evaluation's Claude judge and comparison | Only for the evaluation |
| `DEVELOPERS=name:<32+ character key>` | Signing in to the developer dashboard | Only for developers |

Never commit `.env`; it is git-ignored.

### 2. Start the app (two terminals)

```powershell
# Terminal 1 - backend (creates var\faseeh_learners.sqlite3 on first start)
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Terminal 2 - frontend
cd frontend
npm run dev                                   # open http://127.0.0.1:5173
```

### 3. Use it

**Learners:**
- Open <http://127.0.0.1:5173>, choose **Create account**, then take the placement test or pick a level.
- Each account has its own progress.

**Developers:**
- Add `DEVELOPERS=yourname:<32+ character key>` to `.env` and restart the backend.
- Sign in on the **Developer** tab with your username and key.

**First spoken answer:** the speech models download once (Whisper small and the phoneme model, about 1.3 GB in total).

**Without a Gemini key:** everything runs except automatic scoring of free writing and speaking scenarios. Those are held for teacher review.

**Optional:**
- Local Streamlit tool: `$env:FASEEH_DEVELOPER_MODE="true"; streamlit run app/demo/streamlit_app.py` (<http://localhost:8501>).
- Share with testers through a temporary public link: `powershell -ExecutionPolicy Bypass -File scripts\share.ps1` ([pilot guide](docs/guides/pilot-testing.md)). The link works while your laptop is on.

## Tests

```powershell
$env:FASEEH_DEVELOPER_MODE="false"; python -m pytest -q   # 888 backend tests, offline, no keys needed
cd frontend; npm test; npm run build; cd ..                # 39 frontend tests, type check, production build
python -m app.evaluation.run --offline                     # deterministic benchmark -> docs/reports/
python -m app.data.importers.cli validate                  # content schema, licences, audio integrity
```

## AI evaluation

```powershell
python -m app.evaluation.ai_eval        # needs GEMINI_API_KEY and ANTHROPIC_API_KEY; about 20 minutes
```

**What it does:**
- **Evaluator agent:** the run collects real answers from all 9 agents. Two AI judges, Claude Sonnet 5.5 and Gemini 3.5 Flash, score each answer from 1 to 5 on nine criteria:
  - Privacy, Bias, Accuracy, Relevance, Helpfulness, Arabic quality, CEFR level alignment, Consistency, Overall.
  - Each answer gets a rating (good / acceptable / poor) and a list of the problems found.
- **Model comparison:** Gemini Flash and Claude get the same tasks and are judged identically.
- **System checks:** it says whether each part of the system is Working, Partially working or Not working.

**Results (14 Dec 2026):** the evaluation ran twice. Run 1 found that the learner feedback was too thin (Helpfulness was the weakest criterion for every skill agent). We fixed the feedback and ran it again.

| Measure | Run 1 (before fixes) | Run 2 (after fixes) |
|---|---|---|
| Parts of the system working | 13 / 13 | 13 / 13 |
| Mean quality | 4.20 / 5 | 4.36 / 5 |
| Answers rated good | 78 % (46 / 59) | 87.5 % (56 / 64) |
| Agent verdicts that matched the known answers | 31 / 32 | 32 / 32 |
| Privacy | 4.3–5 | 4.9–5 for every agent |
| Bias | 5 for every agent | 5 for every agent |

Helpfulness rose for Grammar (3.4 → 4.25), Speaking (3.14 → 3.75), Vocabulary (3.17 → 3.83) and Listening (3.17 → 3.67). Writing's low score in run 2 came from the "answer too short" case. That message was fixed after run 2 and has not been re-judged yet.

- **Claude vs Gemini Flash:** Claude scored 4.08 and Gemini Flash 3.90. Both judges agreed Claude gives the more helpful feedback.
- **Speed:** Gemini Flash answers about 3× faster, so the live app uses it.

**Results files** (in `docs/reports/`):
- `ai_evaluation_latest.md`: the readable report.
- `ai_evaluation_latest_summary.csv`: one row per agent and per model.
- `ai_evaluation_latest.csv`: every judged answer.
- `ai_evaluation_latest.json`: raw data.
- `ai_evaluation_run1_before_fixes.md`, `.csv` and `_summary.csv`: the first run, kept for the before/after comparison.

**How reliable are the judges?** The two judges agree on the rating 82.7 % of the time (κ = 0.41, moderate), and Gemini is the more lenient one (84 % of its scores are 5). This is why we report both judges and keep objective checks next to the AI scores. The next step is to check the judges against Arabic teachers.

How it works: [docs/evaluation/ai-evaluation.md](docs/evaluation/ai-evaluation.md). Scoring rubric, literature review and judge audit: [docs/evaluation/evaluator-agent/](docs/evaluation/evaluator-agent/README.md).

## Documentation

All documentation is in [docs/](docs/README.md), grouped by purpose:

| Start here | File |
|---|---|
| What Faseeh is and how every part works | [docs/system-overview.md](docs/system-overview.md) |
| Install, run, test, troubleshoot | [docs/guides/setup-and-troubleshooting.md](docs/guides/setup-and-troubleshooting.md) |
| AI evaluation: judge, criteria, model comparison, system checks | [docs/evaluation/ai-evaluation.md](docs/evaluation/ai-evaluation.md) and results in [docs/reports/](docs/reports/) |
| Evaluator Agent: scoring rubric, literature review, presentation | [docs/evaluation/evaluator-agent/](docs/evaluation/evaluator-agent/README.md) |
| Final audit: issues fixed, tests, security, comparison with similar apps | [docs/evaluation/final-audit-report.md](docs/evaluation/final-audit-report.md) |
| Architecture: agents, placement, progress, speech, accounts | [docs/architecture/](docs/architecture/) |
| Content: sources, licences, import | [docs/data/](docs/data/) |
| Sharing with testers, deployment | [docs/guides/](docs/guides/) |
| Development stages and remaining work | [docs/project/](docs/project/) |

## Repository layout

```
app/                    Backend (Python, FastAPI)
  main.py               API entry point
  agents/               LangGraph Supervisor, six skill agents, Progress agent
  services/             Critic, meaning check, rubric, Arabic text and NLP, monitoring
  placement/            Adaptive placement test
  speech/               Speech-to-text and pronunciation scoring
  integrations/         Gemini and Claude clients
  auth/  api/           Accounts, sessions, API routes
  database/             SQLite repository and migrations
  content/  data/       Content store, topic filter, level review, importers, approved content
  evaluation/           Benchmarks and the AI evaluation suite
  demo/                 Streamlit developer tool (local only)
frontend/               Learner web app (React + TypeScript + Vite)
tests/                  Backend test suite (pytest)
docs/                   Documentation and evaluation results (index: docs/README.md)
scripts/                Sharing script, end-to-end scenarios, data preparation (index: scripts/README.md)
.env.example            Settings template (copy to .env)
requirements.txt        Python dependencies (requirements-deploy.txt: server image)
Dockerfile, zbpack.json Deployment files (Docker / Zeabur)
```

## Licensing of content

**Sources used for learner-facing records** (each licence allows redistribution):

| Source | Licence |
|---|---|
| Tatoeba | CC BY 2.0 FR |
| BAREC | CC BY-SA 4.0 |
| Nahw.ai speech | CC BY 4.0 |
| Arabic Speech Corpus | CC BY 4.0 |
| Mozilla Common Voice (allow-listed speakers) | CC0 |
| TyDi QA | Apache-2.0 / Wikipedia CC BY-SA |
| Wiktionary via Kaikki | CC BY-SA 4.0 |
| Team-authored drafts | — |

- Religious, political and other sensitive topics are filtered out of all content.
- Every record carries its source, licence and attribution.
- Sources without a verifiable licence (ArabiaWikiReading) or with a non-commercial licence (UD Arabic-PADT) are quarantined and not committed.

Details: [docs/data/data-sources.md](docs/data/data-sources.md).
