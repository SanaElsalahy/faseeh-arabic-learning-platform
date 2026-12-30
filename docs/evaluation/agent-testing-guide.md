# Agent testing guide

Two ways to exercise the agents: the **React app** and the **API / pytest**. Services needing
credentials: Gemini (`GEMINI_API_KEY`) for free-writing and speaking-scenario rubric scoring, AI
lessons and the Critic's second opinion. Whisper needs the model downloaded once (≈480 MB,
automatic on first use). Everything else works offline.

## React app

Start the backend and the frontend as in the README, open <http://127.0.0.1:5173> and create a
test account (for example `tester1`).

| Where | Try | Expected |
|---|---|---|
| Placement test | Start → answer the items → finish | a separate starting level per skill, with a confidence |
| Reading | A2 → answer a question | right/wrong feedback with the reason (**Why**) and the translation after answering |
| Writing | A2 free writing: write 2–3 Arabic sentences | with a Gemini key: rubric scores and corrections that quote your words; without a key: held for teacher review, mastery unchanged |
| Writing | dictation: play the clip, type it | missing or misspelled words listed |
| Listening | A2 → play the recording → choose | a human recording with the speaker named under the player; transcript shown only after answering |
| Speaking | read aloud → record with the microphone | recognised words and a pronunciation score with word-level findings |
| Vocabulary and grammar | inside Reading and Writing | new and due words; grammar explanation after a wrong answer |
| Progress | after a few attempts | mastery per skill and recommendations |
| Developer dashboard | sign in as a developer (`DEVELOPERS=name:key` in `.env`) | read-only tables: learners, progress, attempts, placement results, graph executions, agent activity, Supervisor routing, Critic decisions, logs and errors |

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
python -m pytest -q tests/test_speech_nlp.py          # Whisper services (mocked), CAMeL
python -m pytest -q tests/test_benchmark.py           # offline benchmark and its cases
```

`tests/conftest.py` removes API keys, sets `SPEECH_TO_TEXT_PROVIDER=mock` and resets the LLM for
every test, so no test can reach Gemini or OpenAI. Rubric behaviour is tested with
`make_rubric_mock(...)`.

## Live checks

```powershell
python -m app.evaluation.run --live      # Gemini rubric agreement + Whisper WER on 10 clips
python -m app.agents.reading_agent --level A1 --task read_sentence   # Gemini reading lesson (pipeline data)
```
