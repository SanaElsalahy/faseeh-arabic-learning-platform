# Agent testing guide

Three ways to exercise the agents: the **Streamlit dashboard** (no code), the **React app**, and
the **API / pytest**. Services needing credentials: Gemini (`GEMINI_API_KEY`) for free-writing and
speaking-scenario rubric scoring, AI lessons and the Critic's second opinion. Whisper needs the
model downloaded once (≈480 MB, automatic on first use). Everything else works offline.

## Streamlit app

Run from the repository root (so `.streamlit/config.toml` and its theme are used):

```powershell
.\.venv\Scripts\Activate.ps1
streamlit run app/demo/streamlit_app.py
```

The sidebar has two groups. **Learn**: Overview, Placement test, Reading, Writing, Listening,
Speaking, Vocabulary & grammar, My progress. **Developer**: Multi-agent testing (Supervisor request,
agent inspector with answer keys, graph), Datasets (coverage, licences, validation), Benchmark &
evaluation, System health. Light/dark: the app follows your system setting; switch it in the top-right
menu → Settings → Appearance. Set the learner name in the sidebar (e.g. `tester1`).

The table below describes the earlier dashboard pages; the same checks map onto the new pages
(agent pages → the skill pages and *Multi-agent testing → Agent inspector*):

| Page | Try | Expected |
|---|---|---|
| System overview | open | config with keys shown as configured/missing, 812 records coverage table, STT/TTS/NLP status, DB row counts |
| Placement test | Start → answer items → finish | progress bar per skill, levels move up/down, final report with per-skill levels, confidence, explanation |
| Reading | Level A2, task comprehension → Get activity → choose an answer → Submit | badges (team draft / approved, source), Critic `approved`, translation revealed, trace table |
| Writing | Level A2, task free_writing, write 2–3 Arabic sentences | with key: rubric table, corrections quoting your words, Critic `approved` or `requires_review`; without key: `requires_review`, mastery unchanged |
| Writing | task dictation, play the clip, type it | missing/misspelled words listed |
| Listening | Level A2 → play the recording → choose | human recording (Nahw.ai or FLEURS) with the speaker named under the player; transcript revealed after answering |
| Speaking | read_aloud → record with the microphone (or type a transcript) | “Recognised speech”, WER, “Not measured: pronunciation…” |
| Vocabulary | search `مدرسة`; practise | search hits; due words come back first after an error |
| Grammar | show topics; get an exercise; answer wrongly | explanation revealed, topic tracked as a weakness after 2 errors |
| Multi-agent request | “I want to practise B1 grammar”, “أريد تمرين استماع” | intent, trace `load_learner → … → select_activity`, routed activity |
| Learner progress | after a few attempts | mastery per skill, attempts table, vocabulary/grammar state, recommendations, DB rows |
| Benchmark & evaluation | offline, run | Markdown report with per-skill accuracy, leaks, Critic and revision-loop checks; export buttons |

## API examples (PowerShell)

```powershell
$base = "http://127.0.0.1:8000"
Invoke-RestMethod "$base/system/status"
$a = Invoke-RestMethod -Method Post "$base/learners/demo/activities" -ContentType "application/json" -Body '{"skill":"grammar","level":"A1"}'
$a.activity.prompt
Invoke-RestMethod -Method Post "$base/learners/demo/submit" -ContentType "application/json" -Body (@{activity_id=$a.activity.activity_id; answer="الكتاب"} | ConvertTo-Json)
Invoke-RestMethod -Method Post "$base/learners/demo/request" -ContentType "application/json" -Body '{"message":"reading comprehension passage B2"}'
Invoke-RestMethod -Method Post "$base/learners/demo/placement/start"
```

## Automated tests

```powershell
python -m pytest -q                                   # everything, offline
python -m pytest -q tests/test_agents.py              # each agent at every level
python -m pytest -q tests/test_critic_graph.py        # Critic decisions, revision loop, routing
python -m pytest -q tests/test_placement.py           # placement with mock learners
python -m pytest -q tests/test_api_v2.py -k journey   # end-to-end learner journey over HTTP
python -m pytest -q tests/test_database.py            # persistence across restarts
python -m pytest -q tests/test_speech_nlp.py          # Whisper/TTS services (mocked), CAMeL
python -m pytest -q tests/test_streamlit_and_eval.py  # Streamlit AppTest + benchmark
```

`tests/conftest.py` removes API keys, sets `SPEECH_TO_TEXT_PROVIDER=mock` and resets the LLM for
every test, so no test can reach Gemini or OpenAI. Rubric behaviour is tested with
`make_rubric_mock(...)`.

## Live checks

```powershell
python -m app.evaluation.run --live      # Gemini rubric agreement + Whisper WER on 10 clips
python -m app.agents.reading_agent --level A1 --task read_sentence   # Gemini reading lesson (pipeline data)
```
