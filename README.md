# Faseeh (فصيح) — multi-agent Arabic learning platform

Faseeh teaches **Modern Standard Arabic** to English speakers through four skills — **Reading,
Writing, Listening and Speaking** — with **Vocabulary** and **Grammar** as support skills, at CEFR
levels **A1–C2**. A LangGraph **Supervisor** routes every request to a specialist agent; a
**Critic** reviews every assessment before it is shown or allowed to change the learner's
mastery; a **Progress agent** owns mastery, spaced repetition and recommendations. An adaptive
**placement test** gives each learner a separate starting level per skill.

> Status (2026-11-12): working prototype. See [FASEEH_FINAL_HANDOVER.md](FASEEH_FINAL_HANDOVER.md)
> for what works today, what does not, and the prioritised backlog.

## What is in the box

| Part | Where | Notes |
|---|---|---|
| FastAPI backend | `app/main.py` | learner, placement, content, speech, system endpoints |
| LangGraph Supervisor | `app/agents/graph.py`, `app/agents/supervisor.py` | select / submit flows, bounded Critic revision loop, per-session checkpoints |
| Six skill agents | `app/agents/*_agent.py` | Reading, Writing, Listening, Speaking, Vocabulary, Grammar |
| Critic, Progress agent | `app/services/critic.py`, `app/agents/progress_agent.py` | |
| Placement test | `app/placement/engine.py` | adaptive staircase, per-skill estimates with confidence |
| Approved content (812 records) | `app/data/learning_content/` | unified schema, licence-gated importers, manifests, quarantine |
| Learner database | `app/database/repository.py` | SQLite with migrations; PostgreSQL-ready contract |
| Gemini | `app/integrations/gemini_client.py`, `app/integrations/llm.py` | retries, model fallback, schema-validated output, mock for tests |
| Speech | `app/speech/` | local faster-whisper STT, browser TTS, WER/CER |
| Arabic text & NLP | `app/services/arabic_text.py`, `app/services/arabic_nlp.py` | normalization profiles; CAMeL Tools morphology with fallback |
| React frontend | `frontend/` | 14 screens + placement test, RTL/LTR, connected to the API |
| Streamlit app (main demo) | `app/demo/streamlit_app.py`, `app/demo/app_pages/`, `app/demo/ui.py` | learner pages (placement, four skills, vocabulary & grammar, progress) and developer pages (multi-agent testing, datasets, benchmarks, health); light and dark themes in `.streamlit/config.toml` |
| Evaluation | `app/evaluation/` | offline + live benchmarks, reports in `docs/reports/` |

## Quick start (Windows PowerShell, Python 3.12, Node 20.19+ or 22.12+)

```powershell
git clone https://github.com/arwakb/arabic-ai-learning-platform.git
cd arabic-ai-learning-platform
git checkout feature/reading-agent
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
camel_data -i morphology-db-msa-r13          # optional: CAMeL MSA morphology (~40 MB)
Copy-Item .env.example .env                   # then put your GEMINI_API_KEY in .env
```

Terminal 1 — backend (creates `var\faseeh_learners.sqlite3` on first start):

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Terminal 2 — frontend:

```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev                                   # http://127.0.0.1:5173
```

Terminal 3 — developer dashboard (optional):

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app/demo/streamlit_app.py      # http://localhost:8501
```

API docs: <http://127.0.0.1:8000/docs>. Without a Gemini key everything runs except rubric
scoring of free writing / speaking scenarios, which is then held for teacher review.

## Tests and benchmarks

```powershell
python -m pytest -q                           # full offline suite (no keys, no network)
python -m app.evaluation.run --offline        # deterministic benchmark -> docs/reports/
python -m app.evaluation.run --live           # adds Gemini rubric + Whisper WER checks
python -m app.data.importers.cli validate     # content schema / licence / audio integrity
cd frontend; npm run build                    # TypeScript check + production build
```

## Documentation

| Topic | File |
|---|---|
| Handover: status, how to run/test, backlog | [FASEEH_FINAL_HANDOVER.md](FASEEH_FINAL_HANDOVER.md) |
| Final implementation report | [FASEEH_FINAL_IMPLEMENTATION_REPORT.md](FASEEH_FINAL_IMPLEMENTATION_REPORT.md) |
| Team workflow, branches, commits | [CONTRIBUTING.md](CONTRIBUTING.md) |
| Architecture | [docs/architecture.md](docs/architecture.md) |
| MSA listening/writing data review (Nov 2026, awaiting approval) | [docs/data-review/README.md](docs/data-review/README.md) |
| Data architecture, sources, import guide | [docs/data-architecture.md](docs/data-architecture.md), [docs/data-sources.md](docs/data-sources.md), [docs/data-import-guide.md](docs/data-import-guide.md) |
| Learner progress & placement | [docs/learner-progress.md](docs/learner-progress.md), [docs/placement-test.md](docs/placement-test.md) |
| Speech | [docs/speech-architecture.md](docs/speech-architecture.md) |
| Testing agents, benchmarks | [docs/agent-testing-guide.md](docs/agent-testing-guide.md), [docs/benchmarking.md](docs/benchmarking.md) |
| Agent reports | [docs/reports/agents/](docs/reports/agents/) |
| Deployment (Docker / Zeabur) | [docs/deployment.md](docs/deployment.md) |
| Design artifacts (hi-fi wireframes, design system) | [docs/design/](docs/design/) |

## Licensing of content

Learner-facing records come only from sources whose licence allows redistribution (Tatoeba
CC BY 2.0 FR, BAREC CC BY-SA 4.0, Nahw.ai speech CC BY 4.0, TyDi QA Apache-2.0 / Wikipedia CC BY-SA,
Wiktionary via Kaikki CC BY-SA 4.0) plus team-authored drafts. Every record carries its source,
licence and attribution. Sources without a verifiable licence (ArabiaWikiReading) or with a
non-commercial licence (UD Arabic-PADT) are quarantined and not committed. Details:
[docs/data-sources.md](docs/data-sources.md).
