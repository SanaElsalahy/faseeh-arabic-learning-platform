# AI Platform for Teaching Arabic to Non-Arabic Speakers

A beginner-friendly Python/FastAPI prototype following the team's **hierarchical multi-agent architecture** for Modern Standard Arabic. English is used for instructions; Arabic is the target language. The demo supports Beginner (A1–A2), Intermediate (B1–B2), and Advanced (C1–C2) activity levels across Reading, Listening, Speaking, and Writing.

## What works in this version

- One shared learner state with separate BKT mastery per skill, activity history, mistakes, vocabulary status, and spaced review dates.
- One central Supervisor for routing, adaptive selection, critic invocation, policy guard, and state updates.
- Four consistent skill agents and a synthetic catalog with word, sentence, and passage examples for every skill and level.
- A centralized deterministic Critic with approved/rejected/requires-review decisions and safe fallback feedback.
- FastAPI profile, progress, activity selection, and submission endpoints.
- No paid APIs, keys, external models, or downloaded datasets.

This is a deterministic prototype, not an LLM-based system or validated Arabic curriculum. Reading/writing use exact synthetic answer-key checks. Listening accepts an audio reference but no audio player/provider is included. Speaking can compare submitted transcript text, but recorded audio is held for review; speech recognition and pronunciation assessment are not implemented. The current catalog is demonstration content only.

## Setup and run

Python 3.11 or newer is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open <http://127.0.0.1:8000/docs> for interactive API documentation. State is in memory and resets when the server stops.

## Run tests

```bash
source .venv/bin/activate
python -m pytest -q
```

## Example API calls

Get a recommended activity:

```bash
curl http://127.0.0.1:8000/learners/demo/next-task
```

Request a specific skill, level, and activity type:

```bash
curl -X POST http://127.0.0.1:8000/learners/demo/activities \\
  -H 'Content-Type: application/json' \\
  -d '{"skill":"writing","level":"A1","activity_type":"word"}'
```

Submit an answer using the returned `activity_id`:

```bash
curl -X POST http://127.0.0.1:8000/learners/demo/submit \\
  -H 'Content-Type: application/json' \\
  -d '{"activity_id":"writing_a1_word","answer":"كتاب"}'
```

Listening submissions may include `audio_reference`; speaking submissions may include `audio_reference` and/or `transcript`. Audio and transcript values are accepted as integration inputs; the prototype does not process audio.

## Repository map

See [docs/architecture.md](docs/architecture.md) for the architecture and request workflow, [docs/team-workflow.md](docs/team-workflow.md) for GitHub collaboration, and [docs/data-sources.md](docs/data-sources.md) for licensing notes.
