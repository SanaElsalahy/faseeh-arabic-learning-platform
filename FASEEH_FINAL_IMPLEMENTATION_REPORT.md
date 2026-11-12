# Faseeh — final implementation report

Written for the Faseeh project team and supervisors. Date: 2026-11-12. Repository:
<https://github.com/arwakb/arabic-ai-learning-platform>, branch `feature/reading-agent`.
Companion documents: [FASEEH_FINAL_HANDOVER.md](FASEEH_FINAL_HANDOVER.md) (status, how to run,
backlog) and `docs/`.

## 1. Executive summary

The deterministic four-skill prototype was turned into an integrated multi-agent system:

- **LangGraph Supervisor** with typed state, conditional routing, error routing, a bounded Critic
  revision loop, per-session checkpoints and a visible trace.
- **Nine responsibilities**: Supervisor, Reading, Writing, Listening, Speaking, Vocabulary,
  Grammar, Critic, Progress — the last two as dedicated components.
- **Approved content**: 711 validated records across six skills and A1–C2, from five licensed
  datasets plus team-authored drafts, with a licence-gated, reproducible import pipeline.
- **Adaptive placement test** giving per-skill CEFR estimates with confidence.
- **Persistent learner database** (SQLite, migrations), mastery updated only on Critic approval.
- **Gemini** (google-genai) with retries, model fallback and schema validation; **faster-whisper**
  local STT; browser TTS; **CAMeL Tools** morphology.
- **React frontend** with 14 screens + placement, connected to the API; **Streamlit** dev dashboard.
- **Evaluation**: 332 automated tests (all passing offline), offline and live benchmarks, ten
  agent reports, hi-fi wireframes and design system.

Not achieved: pronunciation assessment, validation with real learners, deployment, and a visual
browser test of the frontend on this machine (it type-checks and builds).

## 2. Architecture

See `docs/architecture.md` (diagram, node list, request walkthrough). In short: FastAPI →
Supervisor facade → LangGraph graph (`select` and `submit` flows) → skill agents on a shared
`ContentSkillAgent` base → Critic → Progress agent → `SharedMemory` → `SqliteLearnerRepository`.
Agents communicate only through graph state. Every node's exception is captured into the state
and routed to `END`; the facade re-raises the original type so the API maps it to 400/404/503.

**Path differences found and adapted** (the prompt's expected layout vs the repository):

| Expected | Actual / decision |
|---|---|
| `app/database/` | did not exist → created |
| `frontend/` | not on the local branch; existed on `origin/main` → merged into the feature branch (conflicts in `.gitignore` and `supervisor.py` resolved by combining both sides) |
| Critic as an agent | existed as `app/services/critic.py` → extended in place |
| Shared learner state | `app/services/shared_memory.py` → extended (persistence write-through) |
| Datasets | team pipeline under `docs/faseeh_pipeline/faseeh/` (1.6 GB local data, git-ignored) + HF cache; `data/processed/` at the root (untracked samples, kept local and ignored) |
| `docs/architecture.md`, `data-sources.md`, `team-workflow.md` | deleted in the working tree by the user; architecture restored via the merge and rewritten; data-sources rewritten; team workflow replaced by `CONTRIBUTING.md` |
| `app/data/learning_content/` | existed as an empty placeholder → implemented |

## 3. Agent-by-agent report

Full reports with tests, metrics, limitations and recommendations: `docs/reports/agents/*.md`.

| Agent | What it does now | Evidence | Needs attention |
|---|---|---|---|
| Supervisor | intent (EN/AR keywords, LLM fallback), per-skill level choice, routing, revision loop ≤ 2, checkpoints, trace | routing 1.0 on 16 requests; graph tests | keyword parser coverage |
| Reading | words, sentences (MC translation), passages (TyDi, team), lessons (offline/Gemini with leak redaction), glossary via CAMeL | 96 + 9 tests; verdict accuracy 1.0 | C2 depth; question quality of TyDi |
| Writing | translation (key or rubric), dictation (word diffs), free writing (pre-check + Gemini rubric, grounded corrections) | mock-LLM tests; live 3/3 agreement (gemini-3.5-flash) | teacher calibration; C2 content |
| Listening | human recordings A1–B2, browser TTS B2–C2, transcript after answer | tests; verdict accuracy 1.0 | one task type; A1 thin |
| Speaking | microphone → Whisper → WER; scenarios by rubric; explicit not-measured pronunciation | live mean WER 0.198; graph STT test | pronunciation; CPU speed |
| Vocabulary | 210 verified entries, 3 practice forms, spaced repetition, search, study cards | tests; 0 leaks after fix | no licensed CEFR list |
| Grammar | 12 topics A1–C2, rules/examples/exercises/explanations, weakness tracking | tests | team drafts; few topics |
| Critic | deterministic + rubric + second-opinion checks; approve/review/reject; revision requests | 9 tests; benchmark 5/5; 0 policy violations | reviewer model diversity |
| Progress | sole mastery writer; BKT; spaced repetition; recommendations; placement init | DB and placement tests | BKT calibration |

## 4. Dataset report

Full table with URLs, licences and evidence: `docs/data-sources.md`; manifest:
`app/data/learning_content/manifests/import_manifest.json`.

| Dataset | Licence | Used for | Modifications | Records read | Imported |
|---|---|---|---|---|---|
| Tatoeba EN-AR | CC BY 2.0 FR | reading MC translation, writing translation, vocabulary examples | dialect/name/length filters; level estimated | 30,852 | 150 |
| BAREC (CAMeL Lab) | CC BY-SA 4.0 | read-aloud, TTS listening, lexicon (27,789 words) | learner-suitable sources only; readability → band by convention | 54,845 | 114 |
| Nahw.ai Tashkeel Speech | CC BY 4.0 | listening, dictation, repeat-after-audio | 26 clips copied; duration checks | 1,093 | 78 |
| TyDi QA (Arabic) | Apache-2.0 / Wikipedia CC BY-SA | comprehension B2–C2 | span-in-passage, length, Latin-ratio filters | 9,544 | 45 |
| Kaikki / Wiktionary | CC BY-SA 4.0 / GFDL | vocabulary, word meaning | single-lemma words with BAREC evidence and a gloss verified in Tatoeba | 233,417 Arabic lines | 270 |
| Faseeh team | CC BY-SA 4.0 | grammar, prompts, scenarios, passages | `team_draft` | 54 | 54 |
| FLEURS ar_eg | CC BY 4.0 | experimental metadata only | not MSA curriculum, no audio | 500 | 30 (experimental) |
| ArabiaWikiReading | none stated | — | quarantined | 42,716 | 0 |
| UD Arabic-PADT | CC BY-NC-SA 3.0 | — | quarantined | 6,075 | 0 |
| KELLY, AVP, Common Voice, Arabic MSA 25K, ArabicText-Large/ANQ | unverified / not obtained | — | — | — | 0 |

## 5. CEFR coverage (approved records)

| skill | A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|---|
| reading | 34 | 34 | 34 | 45 | 45 | 25 |
| writing | 19 | 23 | 23 | 13 | 13 | 3 |
| listening | 6 | 10 | 10 | 8 | 8 | 8 |
| speaking | 23 | 27 | 27 | 17 | 17 | 17 |
| vocabulary | 40 | 40 | 40 | 40 | 40 | 10 |
| grammar | 2 | 2 | 2 | 2 | 2 | 2 |

Level basis: `source_readability` 114 (BAREC), `curriculum_design` 54 (team), `estimated` 543.
No record claims an official CEFR label.

## 6. Speech report

Whisper: faster-whisper `small`, CPU, int8, `language="ar"`, VAD; model loaded once per process;
audio validated by magic bytes and size; never stored. Live on 10 human clips: mean WER 0.198,
CER 0.055, RTF 1.74. A PyAV 19 incompatibility in faster-whisper 1.2.1 was found and fixed by
pinning `av<19`. Optional OpenAI hosted STT behind the same interface. TTS: browser Web Speech API
with Arabic voice selection, rate, play/stop and a no-voice fallback. Speaking measures transcript
accuracy, task completion, grammar and vocabulary (rubric), fluency approximately; **pronunciation
is not measured** and every result says so. Details: `docs/speech-architecture.md`.

## 7. Learner database

SQLite (`var/faseeh_learners.sqlite3`), two migrations: learners, sessions, attempts (idempotent
keys, Critic decision, approved flag), skill/vocabulary/grammar mastery, review schedule,
mistakes, recommendations, placement sessions and results. Write-through from the in-memory state,
hydration on restart. Tested: migrations idempotent, duplicates ignored, answers truncated, no
audio stored, persistence across restarts, rejected/held results never change mastery.
Details: `docs/learner-progress.md`.

## 8. UI report

- **Design artifacts** (`docs/design/`): information architecture, user journeys, user flows
  (Mermaid, incl. the agent sequence), design system (tokens, Arabic typography, contrast), component
  specifications, and **hi-fi wireframes** for all 14 screens + placement (desktop and mobile) in
  `docs/design/wireframes/faseeh-hifi-wireframes.html`.
- **Frontend** (`frontend/`): the existing Faseeh design was kept and extended — onboarding/level
  selection, placement test, four skill modules (audio player, browser TTS, microphone recording,
  rubric scores, corrections, Critic pill, agent trace), vocabulary, grammar, progress,
  recommendations, learning guide (agent interaction), profile, settings (configurable API URL).
  Content badges distinguish approved dataset content, team drafts and demonstration items.
  Verified: `npm ci` and `npm run build` (TypeScript strict) succeed. **Not verified in a browser.**
- **Streamlit** (`app/demo/streamlit_app.py`): 11 pages (system overview, placement, six agents,
  multi-agent request, learner progress, benchmark with export). Verified by an automated
  Streamlit AppTest (start-up, navigation, fetching an activity).

## 9. Benchmark report

Method and results: `docs/benchmarking.md`; raw: `docs/reports/benchmark_offline.{md,json}`,
`docs/reports/benchmark_live.{md,json}`.

| Measure | Result |
|---|---|
| Normalization | 12/12 |
| Routing (skill / level / task) | 1.0 / 1.0 / 1.0 (16 requests) |
| Keyed assessment, all skills × levels | 351 cases, verdict accuracy 1.0 per skill and level |
| Critic decisions | 332 approved, 19 held for review (open answers), 0 policy violations |
| Answer leakage | 0 in 1,167 activities |
| Critic logic | 5/5 |
| Revision loop | 1 revision then approved; bounded at 2 |
| Latency (offline, per submission) | median 21–31 ms, p95 ≤ 38 ms |
| Live Gemini rubric (gemini-3.5-flash) | 3/3 agreement, 30 s, 3.2k tokens |
| Live Whisper (small, CPU) | WER 0.198, CER 0.055, RTF 1.74 (10 clips) |
| Placement (simulated learners) | exact for A1–B2 on reading/listening/speaking; ceilings documented |

Loop engineering found and fixed: 269 vocabulary answer leaks, a mis-parsed benchmark mock, false
leak positives, the PyAV/Whisper incompatibility, the retired Gemini model, a placement estimator
that under-placed learners, grammar priority blocking rotation, and real backoff sleeps slowing the
test suite. The benchmark expectations, not the agents, were corrected where open answers are
correctly held for review.

## 10. Test report

| Suite | Tests | Result |
|---|---|---|
| `test_reading_agent.py` (existing, kept) | 96 | pass |
| `test_architecture.py`, `test_api.py` (existing, updated for six skills) | 73 | pass |
| `test_agents.py` | 64 | pass |
| `test_critic_graph.py` | 26 | pass |
| `test_content.py` | 18 | pass |
| `test_placement.py` | 12 | pass |
| `test_arabic_text.py` | 11 | pass |
| `test_speech_nlp.py` | 13 | pass |
| `test_api_v2.py` (incl. end-to-end journey) | 8 | pass |
| `test_database.py` | 7 | pass |
| `test_streamlit_and_eval.py` | 4 | pass |
| **Total** | **332** | **332 passed, 0 failed, 0 skipped** (offline, ~2 min) |

Also executed: `python -m app.data.importers.cli validate` (OK), offline benchmark (0 failures),
live benchmark (Gemini 3/3, Whisper 10 clips), frontend `npm run build` (OK), backend launch probe
(health, status, placement, CORS), `git diff --check`, secret scan of staged changes.
Not executed: frontend unit tests (none exist), visual browser test, Docker build (no Docker).
Mocked vs live: all pytest tests are offline (Gemini/OpenAI keys removed, STT mocked); live
integration is covered only by `python -m app.evaluation.run --live`.

## 11. Remaining limitations

- Pronunciation not assessed; speaking feedback is transcript-based.
- CEFR levels of content are estimates (or team design), not official labels; no licensed CEFR word list.
- Placement validated only against simulated learners; speaking ceiling B2; C2 listening reads C1.
- Team-authored grammar, prompts, scenarios and passages await teacher review.
- Thin content: C2 writing (3), C2 vocabulary (10), A1 listening (6), grammar 2 topics per level.
- Gemini availability depends on the model for each key; rubric scoring not calibrated against teachers.
- Whisper on CPU is slower than real time; the first recording downloads ~480 MB.
- Graph checkpoints are in memory; learner state is persistent.
- No authentication: a learner id is a free-text name.
- Frontend not visually tested on this machine; no frontend unit tests.
- Not deployed; container images not built here.

## 12. How to run Faseeh (Windows, VS Code, Python 3.12)

```powershell
git clone https://github.com/arwakb/arabic-ai-learning-platform.git
cd arabic-ai-learning-platform; git checkout feature/reading-agent
py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
camel_data -i morphology-db-msa-r13
Copy-Item .env.example .env      # set GEMINI_API_KEY and DEFAULT_MODEL=gemini-3.5-flash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000          # terminal 1
cd frontend; Copy-Item .env.example .env; npm install; npm run dev   # terminal 2 -> http://127.0.0.1:5173
streamlit run app/demo/streamlit_app.py                              # terminal 3 -> http://localhost:8501
```

## 13. How to test each agent

Streamlit: select the agent page, pick a level and task, *Get activity*, answer, *Submit*; the
result shows the Critic decision, revealed answer, metrics and the graph trace. Examples and
expected outcomes per agent: `docs/agent-testing-guide.md`. Automated:
`python -m pytest -q tests/test_agents.py -k <Reading|Writing|Listening|Speaking|Vocabulary>`.

## 14. GitHub report

See "GitHub delivery record" at the end of `FASEEH_FINAL_HANDOVER.md` (branch, commits, push
status, verified collaborator permissions).

## 15. Next steps

The prioritised P0/P1/P2 backlog with files, approach and required inputs is in
`FASEEH_FINAL_HANDOVER.md` §6. The three most important: (1) walk the full learner journey in a
browser and fix any UI issues, with `DEFAULT_MODEL=gemini-3.5-flash`; (2) teacher review of the
team-authored content and a teacher-scored check of the writing rubric; (3) fill the thin content
cells (C2 writing/vocabulary, A1 listening, more grammar topics) and pilot the placement test with
real learners.
