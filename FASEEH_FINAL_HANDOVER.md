# Faseeh — final handover

Written for the Faseeh project team (developers continuing the work). Date: 2026-11-12.
Branch: `feature/reading-agent` on <https://github.com/arwakb/arabic-ai-learning-platform>.

## 1. Executive summary

Faseeh (فصيح) is a web platform for learning **Modern Standard Arabic** with English guidance.
A learner takes an adaptive **placement test**, gets a separate CEFR estimate for Reading,
Writing, Listening and Speaking, and practises those four skills (plus Vocabulary and Grammar)
with activities drawn from **812 licensed, validated Arabic records**. A **LangGraph Supervisor**
routes every request to one of six specialist agents; a **Critic** checks every assessment; only
approved results change the learner's mastery, which is stored in **SQLite** and survives restarts.

**Genuinely working today (verified):**

- Backend API, LangGraph Supervisor, six skill agents, Critic, Progress agent — 332 automated tests pass offline.
- Placement test end to end (API, React page, Streamlit page), results saved and used for activity selection.
- All four primary skills serve approved content at every CEFR level A1–C2, assess answers, update progress.
- Listening plays real human recordings (A1–B2) or browser Arabic TTS (B2–C2).
- Speaking records from the microphone, transcribes locally with **faster-whisper** (measured mean WER 0.198 on 10 human MSA clips), scores word accuracy.
- Writing: dictation and translation keys deterministic; free writing scored by Gemini with a rubric, Critic-checked.
- CAMeL Tools morphology (lemma, POS) for vocabulary assistance and lexical evidence; falls back cleanly when absent.
- React frontend type-checks and builds; Streamlit dashboard starts and renders its pages (automated AppTest).
- Offline benchmark: 351 assessment cases, verdict accuracy 1.0 for every skill and level, 0 answer leaks.

**Not done / weak (honest):**

- **Pronunciation is not scored.** Speaking measures word accuracy against the target and, since
  2026-11-14, shows Whisper's per-word confidence as a *clarity hint*, clearly labelled as not a
  pronunciation grade. A real pronunciation score needs a phonetic model.
- **Gemini latency and availability vary by model.** On 2026-11-14 `gemini-2.5-flash`/`2.5-flash-lite`
  returned 404 for this key, `3.7`/`3.8-flash` were overloaded (503), `3.5-flash` and `3.6-flash` took
  about 20 s, `3.5-flash-lite` about 1 s. Retired models are now skipped for good and overloaded ones
  for 10 minutes, so failover is automatic. Rubric scoring has still not been compared with teacher scores.
- Placement is validated only with simulated learners (now placed exactly at every level A1–C2 in
  reading, listening and speaking); not yet piloted with real learners.
- Content: 812 records; grammar 18 topics, C2 writing 6 prompts. Listening is human recordings only
  (Nahw.ai A1–B1, FLEURS B1–C2, Egyptian accent noted); A1 listening has only 6 items. Team-authored
  items are drafts awaiting teacher review; C2 vocabulary is still thin (10).
- The Streamlit app is the main demo interface and was checked in a real (headless) browser in light
  and dark themes. The React frontend is kept but was not re-verified visually.
- Not deployed. Docker/Zeabur configuration prepared but not built (no Docker on this machine).
- `main` has **no branch protection** (needs the repository owner; your account has write access only).

## 2. Architecture

```
React app (frontend/) ─┐                         ┌─ Streamlit dev dashboard (app/demo/)
                       ▼                         ▼
                FastAPI (app/main.py) ──► Supervisor facade ──► LangGraph graph (app/agents/graph.py)
                                               │
   select: load_learner → understand_request → choose_skill → select_activity → recommend
   submit: load_learner → resolve_activity → transcribe → assess → critic ⇄ (revise ≤2) → finalize
           → update_progress → recommend
                                               │
     Reading · Writing · Listening · Speaking · Vocabulary · Grammar agents (ContentSkillAgent base)
          │              │                │                 │
   ContentStore     LLM service       Whisper STT      Arabic text + CAMeL NLP
   (812 approved    (Gemini/mock)     (faster-whisper)
    records)             │
                      Critic ── Progress agent ── SharedMemory ── SQLite repository
                                       │
                            PlacementEngine (app/placement/)
```

| Component | What it does | Code |
|---|---|---|
| Frontend | 14 screens + placement; RTL Arabic, LTR English; talks only to the API | `frontend/src/` |
| Backend/API | REST + multipart audio; CORS for local Vite + `CORS_ORIGINS` | `app/main.py` |
| Supervisor | intent parsing, skill/level choice, routing, Critic revision loop, checkpoints, trace | `app/agents/graph.py`, `supervisor.py`, `intent.py` |
| Reading | words (Wiktionary), sentences (Tatoeba), passages (TyDi QA, team) + lessons, glossary | `app/agents/reading_agent.py` |
| Writing | translation, dictation, free writing with rubric and grounded corrections | `writing_agent.py` |
| Listening | human recordings or browser TTS, transcript after answering | `listening_agent.py` |
| Speaking | read aloud, repeat, scenarios; Whisper transcript; WER; rubric | `speaking_agent.py` |
| Vocabulary / Grammar | support skills: practice forms, spaced repetition, 12 grammar topics | `vocabulary_agent.py`, `grammar_agent.py` |
| Critic | deterministic + rubric checks + LLM second opinion; approve / review / reject | `app/services/critic.py` |
| Progress | only writer of mastery; spaced repetition; recommendations; placement init | `app/agents/progress_agent.py` |
| Placement | adaptive staircase per skill, report with confidence | `app/placement/engine.py` |
| Database | SQLite with migrations (learners, sessions, attempts, mastery, reviews, placements) | `app/database/repository.py` |
| Data processing | licence-gated importers → `app/data/learning_content/processed/*.jsonl` | `app/data/importers/` |
| Gemini | official google-genai SDK, retries, model fallback, schema validation | `app/integrations/` |
| CAMeL Tools | morphology DB `calima-msa-r13`, lexicon fallback | `app/services/arabic_nlp.py` |
| Whisper | faster-whisper `small`, CPU, int8 | `app/speech/stt.py` |
| TTS | browser Web Speech API (server returns synthesis request) | `app/speech/tts.py`, `frontend/src/components/Media.tsx` |

Information flow for one spoken answer: browser records → `POST /learners/{id}/submit-audio` →
graph `transcribe` (Whisper) → Speaking agent compares with the target → Critic → if approved the
Progress agent updates speaking mastery and stores the attempt (no audio) → recommendations → JSON
response with transcript, feedback, Critic checks and the full trace. Details: `docs/architecture.md`.

## 3. How to run Faseeh locally (Windows, VS Code)

Requirements: **Python 3.12** (3.11+ works), **Node.js 22.12+** (or 20.19+) with npm, Git. About
2 GB disk for Python packages (camel-tools pulls PyTorch) plus ~480 MB for the Whisper model,
downloaded automatically the first time someone records speech.

```powershell
git clone https://github.com/arwakb/arabic-ai-learning-platform.git
cd arabic-ai-learning-platform
git checkout feature/reading-agent
code .

py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
camel_data -i morphology-db-msa-r13   # optional, enables CAMeL morphology

Copy-Item .env.example .env           # open .env and set GEMINI_API_KEY=... (optional)
```

The database needs no manual step: `var\faseeh_learners.sqlite3` is created and migrated when the
backend first starts.

| Terminal | Purpose | Commands | Open |
|---|---|---|---|
| 1 | Backend | `.\.venv\Scripts\Activate.ps1` then `uvicorn app.main:app --reload --host 127.0.0.1 --port 8000` | <http://127.0.0.1:8000/docs> |
| 2 | Frontend | `cd frontend`, `Copy-Item .env.example .env`, `npm install`, `npm run dev` | <http://127.0.0.1:5173> |
| 3 | Dev dashboard (optional) | `.\.venv\Scripts\Activate.ps1` then `streamlit run app/demo/streamlit_app.py` | <http://localhost:8501> |

Verified on this machine: backend start + `/health` + `/system/status` + placement start + CORS;
`npm ci` + `npm run build`; Streamlit via automated AppTest. Not verified here: `npm run dev` in a
browser, the Streamlit UI in a real browser.

## 4. How to test Faseeh

```powershell
python -m pytest -q                        # 332 tests, offline, ~2 min; no keys needed
python -m app.evaluation.run --offline     # benchmark report -> docs/reports/benchmark_offline.md
python -m app.evaluation.run --live        # needs GEMINI_API_KEY; Whisper model download
python -m app.data.importers.cli validate  # content integrity
cd frontend; npm run build                 # TypeScript + production build
```

| Area | How | Expected | Needs |
|---|---|---|---|
| Placement | Frontend → Placement test; or `pytest tests/test_placement.py` | per-skill levels, saved; dashboard shows them | — (writing/scenario estimates need Gemini) |
| Reading | Reading page → Get an exercise → answer | Critic `approved`, translation revealed | — |
| Writing | Writing → task Free writing → write 3 sentences | rubric bars + corrections | Gemini; else "saved for review" |
| Speaking | Speaking → Read aloud → Record | "We heard …", word accuracy, "pronunciation not measured" | microphone; Whisper model |
| Listening | Listening → play → choose | transcript revealed after answering | FLEURS clips have an Egyptian accent (labelled) |
| Supervisor routing | Learning guide: "reading comprehension passage B2" | routed to reading at B2, trace shown | — |
| Critic | `pytest tests/test_critic_graph.py` | rejects contradictions, ungrounded corrections; bounded revisions | — |
| Learner progress | Practise, then Progress page | mastery changes only for approved results | — |
| Database persistence | restart the backend, reopen Progress | same mastery and history | — |
| CAMeL | `GET /nlp/analyze?text=ذهب الأولاد إلى المدارس` | lemmas ولد، مدرسة… backend `camel` | morphology DB |
| Speech recognition | `POST /speech/transcribe` with a WAV/WebM file | Arabic text + metadata | Whisper model |
| Gemini | `python -m app.evaluation.run --live` | live_llm section with agreement and usage | key + model available to the key |

More detail: `docs/agent-testing-guide.md`, `docs/benchmarking.md`.

## 5. GitHub team instructions

Access: the repository is **private**, owned by **arwakb**. Verified collaborators with **write**
permission: `etharbalubaid`, `remazsabbagh1394-code`, `SanaElsalahy` (admin: `arwakb`). Write
permission is enough to clone, create branches, push and open pull requests.

```powershell
git clone https://github.com/arwakb/arabic-ai-learning-platform.git     # sign in when prompted
cd arabic-ai-learning-platform
git fetch origin
git checkout feature/reading-agent           # the integrated work, until it is merged to main
git pull                                     # get teammates' updates
git checkout -b feature/<your-name>-<topic>  # your own branch
# edit, then:
python -m pytest -q
git add <changed files>
git commit -m "Describe the change"
git push -u origin feature/<your-name>-<topic>
```

Open a pull request on GitHub into `main` (or into `feature/reading-agent` while it is unmerged),
ask a teammate to review, merge only when tests pass. To avoid overwriting each other: one branch
per person and task, pull before you start, never force-push, never commit to `main` directly,
resolve conflicts in VS Code and re-run tests. Full guide: `CONTRIBUTING.md`.

**Actions for the repository owner (arwakb):**
1. Protect `main` (Settings → Branches → Add rule for `main`: require a pull request with 1
   approval; block force pushes and deletions). Currently `main` is unprotected.
2. Review and merge `feature/reading-agent` into `main` through a pull request when the team agrees.
3. Invite any further teammates via Settings → Collaborators → Add people, role **Write**.

## 6. What remains (prioritised backlog)

### P0 — before the demonstration

| Task | Why | Files | Approach | Needs |
|---|---|---|---|---|
| Set `DEFAULT_MODEL=gemini-3.5-flash` in each `.env` | `gemini-2.5-flash` is retired for new keys; fallback works but costs a failed call first | `.env` | the fallback order already starts with `gemini-3.5-flash`; confirm with `python -m app.evaluation.run --live` | each member's key |
| Spot-check free-writing scoring on 10 real responses | live check agreed 3/3, too few to trust | `app/services/rubric.py` (prompt, `PASS_SCORE`), `writing_agent.py` | collect ~10 responses per level, compare with a teacher, adjust wording / threshold | teacher input, Gemini |
| Visual check of the frontend in a browser (desktop + phone width) | only build-verified here | `frontend/src/` | run backend + `npm run dev`, walk the 25-step journey in `docs/agent-testing-guide.md` | — |
| Download the Whisper model before the demo | first recording otherwise waits for a 480 MB download | — | record one item once, or `python -c "from faster_whisper import WhisperModel; WhisperModel('small')"` | network |

### P1 — before final submission

| Task | Why | Files | Approach | Needs |
|---|---|---|---|---|
| Teacher review of team drafts (12 grammar topics, 18 prompts, 12 scenarios, 6 passages) | currently `team_draft` | `app/data/learning_content/raw/team/*.json` | review, correct, set to `approved` in the team importer | Arabic teacher |
| Fill thin cells: C2 writing (3), A1 listening (6), C2 vocabulary (10), grammar (2 topics/level) | uneven practice and placement ceilings | raw team JSON, importers | more prompts/topics; more Nahw.ai clips (`PER_LEVEL` in `nahwai_importer.py`) | team time |
| Licensed CEFR word list (KELLY / AVP) | levels are corpus estimates today | `kaikki_importer.py`, `sources.json` | obtain file + licence, use as `source_label` | licence |
| Placement validation with real learners; raise speaking ceiling | algorithm tested only on simulated learners | `app/placement/engine.py` | pilot with 10+ learners; add a C-level scenario; consider 5 speaking items | learners, Gemini |
| Persist LangGraph checkpoints | sessions replay only within one process | `app/agents/graph.py` | `langgraph-checkpoint-sqlite` | — |
| Protect `main`, merge via PR | collaboration safety | GitHub settings | see §5 | owner |
| Build and run the Docker images; deploy to Zeabur if approved | deployment untested | `Dockerfile`, `frontend/Dockerfile`, `docs/deployment.md` | follow docs; set `CORS_ORIGINS`, volume `/data` | Zeabur account, billing |

### P2 — future improvements

| Task | Why | Approach |
|---|---|---|
| Pronunciation assessment | not implemented | phoneme-level alignment model (MSA), evaluated against teacher ratings |
| Dialogue-style listening and listen-and-answer questions | only "choose the sentence heard" | licensed MSA dialogues + comprehension items |
| Different model for the Critic's second opinion | same model family judges itself | configurable reviewer model |
| BKT calibration, mastery trends | parameters are defaults | fit on stored attempts; chart history |
| Better AI lessons for all skills | only reading/grammar lessons | extend `lesson()` per agent with redaction checks |
| PostgreSQL repository | scale beyond one instance | implement `LearnerRepository` for PostgreSQL |
| Authentication | learner id is a free-text name | add accounts before any public deployment |

## 7. Final GitHub status

Filled in after the push: see the bottom of this file ("GitHub delivery record").

## 8. Final testing results

| Component | Status | Evidence | Remaining issues |
|---|---|---|---|
| Backend | ✅ working | 332 tests pass; live start, `/health`, `/system/status`, placement, CORS checked | none known |
| Frontend | ⚠️ builds, not visually verified | `npm ci` + `tsc -b && vite build` succeed (218 kB JS) | browser walkthrough pending (P0) |
| Placement test | ✅ working (estimate) | `tests/test_placement.py` 12 tests; HTTP journey test; simulated learners A1–C2 | speaking ceiling B2; not validated with real learners |
| Reading | ✅ | `tests/test_agents.py`, 96 `test_reading_agent.py` tests; benchmark 1.0 | thin C2 |
| Writing | ✅ keyed tasks; ⚠️ free writing depends on Gemini | offline tests with mock LLM; live gemini-3.5-flash 3/3 agreement | teacher calibration (P0/P1) |
| Speaking | ✅ transcript-based | Whisper live mean WER 0.198 / CER 0.055 on 10 clips; mocked graph tests | no pronunciation scoring; RTF 1.74 on CPU |
| Listening | ✅ | audio served, transcript hidden, benchmark 1.0 | single task type; A1 thin |
| Supervisor | ✅ | routing 1.0 on 16 requests; revision loop bounded | keyword intent parser |
| Critic | ✅ | 9 Critic tests; benchmark 5/5; 0 policy violations | second opinion uses same model family |
| Learner database | ✅ | persistence across restart, duplicates, migrations tested | in-memory graph checkpoints |
| Dataset integration | ✅ | 812 records validated; licence gate; quarantine | team drafts unreviewed; thin cells |
| CAMeL Tools | ✅ integrated (optional) | `calima-msa-r13` loaded; lemma/POS tested; fallback tested | not in the slim deploy image |
| Gemini | ✅ integrated; ⚠️ availability varies by model | client tests (mocked); live: 404 on 2.5-flash, 503s on 3.8-flash, gemini-3.5-flash answered 3/3 | set `DEFAULT_MODEL` (P0) |
| Whisper | ✅ | faster-whisper small CPU int8, live transcription | first-use 480 MB download |
| GitHub collaboration | ✅ access verified; ⚠️ no branch protection | collaborators API: 3 write + admin | protect `main` (owner) |
| Deployment readiness | ⚠️ prepared, not built or deployed | Dockerfiles, `zbpack.json`, `docs/deployment.md` | Docker build + Zeabur account |

## GitHub delivery record

| Item | Value |
|---|---|
| Repository | https://github.com/arwakb/arabic-ai-learning-platform (private, owner `arwakb`) |
| Branch | `feature/reading-agent` (new remote branch; `main` already merged in, nothing overwritten) |
| Branch URL | https://github.com/arwakb/arabic-ai-learning-platform/tree/feature/reading-agent |
| Open a pull request | https://github.com/arwakb/arabic-ai-learning-platform/pull/new/feature/reading-agent |
| Delivered commits | `5076269` checkpoint of the in-progress reading-agent work · `51deb30` merge of `origin/main` (frontend) · `388bfe3` multi-agent core, content pipeline, DB, speech · `d0e5096` placement, frontend modules, Streamlit, evaluation, docs · `ee2237d` reports, live results, handover (this record is added in the next commit) |
| Push status | succeeded; verified with `git ls-remote` that the remote branch points to `ee2237d` |
| Collaborator access (verified via GitHub API, 2026-11-12) | `arwakb` admin; `etharbalubaid`, `remazsabbagh1394-code`, `SanaElsalahy` write |
| Branch protection on `main` | none (API returned 404 "Branch not protected") — owner action recommended |
| Not merged | nothing was merged into `main`; no pull request was created |

Files deliberately not committed: `.env` (secrets), `.vscode/settings.json` (personal editor
settings, left modified locally), `.venv/`, `var/` (learner database), `frontend/node_modules`,
`frontend/dist`, `docs/faseeh_pipeline/faseeh/data/` (1.6 GB raw corpora, pipeline outputs and
downloaded audio, including unlicensed WikiReading and non-commercial PADT data), root `data/`
(local samples incl. WikiReading), Hugging Face and Whisper model caches.
