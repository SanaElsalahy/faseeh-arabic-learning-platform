# User journeys

## Journey 1 — New learner (first session, ~25 minutes)

```mermaid
journey
    title New learner: from welcome to first feedback
    section Arrive
      Open Faseeh, read what it is: 4: Learner
      Enter a learner name: 4: Learner
    section Place
      Start the placement test: 3: Learner
      Reading items get harder after each correct answer: 3: Learner, Supervisor
      Record a read-aloud sentence with the microphone: 3: Learner, Whisper
      See per-skill levels and an explanation: 5: Learner, Progress agent
    section Practise
      Open the dashboard, four skill cards show the placement levels: 5: Learner
      Start Reading at the placed level: 4: Learner, Reading agent
      Submit an answer, read feedback with the Critic decision: 4: Learner, Critic
    section Continue
      Follow a recommendation (due review or weak topic): 4: Learner, Progress agent
```

Pain points addressed: the test is adaptive (short), results are explained in plain language,
and nothing on the dashboard is fabricated before the learner has done anything.

## Journey 2 — Returning learner (10 minutes)

1. Dashboard shows the overall estimate, per-skill levels and *Next steps* (vocabulary due for
   review first).
2. Learner taps **Continue learning** → the Supervisor picks the recommended skill.
3. Writes a free paragraph → Gemini scores the rubric → the Critic checks grounding and a second
   opinion → corrections are shown with the learner's own words quoted.
4. Progress page shows the new attempt and the mastery change; the grammar topic from a
   correction appears under *Grammar topics to revisit*.

## Journey 3 — Teacher / reviewer (Streamlit dashboard)

1. Opens the Streamlit dashboard, checks *System overview* (content coverage, LLM/STT status).
2. Uses *Learner progress* to see attempts whose Critic decision is `requires_review`.
3. Runs *Benchmark & evaluation* before a demo and exports the Markdown report.

## Journey 4 — Developer

1. `python -m pytest -q` for the offline suite; `python -m app.evaluation.run --live` with keys.
2. Adds content: edits `raw/team/*.json`, runs `python -m app.data.importers.cli import`,
   validation refuses unlicensed or non-Arabic records.
