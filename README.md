# AI Platform for Teaching Arabic to Non-Arabic Speakers

A beginner-friendly Python/FastAPI prototype following the team's **hierarchical multi-agent architecture** for Modern Standard Arabic. English is used for instructions; Arabic is the target language. The demo supports Beginner (A1–A2), Intermediate (B1–B2), and Advanced (C1–C2) activity levels across Reading, Listening, Speaking, and Writing.

## What works in this version

- One shared learner state with separate BKT mastery per skill, activity history, mistakes, vocabulary status, and spaced review dates.
- One central Supervisor for routing, adaptive selection, Critic invocation, policy guard, and state updates.
- Four consistent skill agents and a synthetic catalog with word, sentence, and passage examples for every skill and level.
- A centralized deterministic Critic with approved/rejected/requires-review decisions and safe fallback feedback.
- FastAPI profile, progress, activity selection, and submission endpoints.
- A separate React + TypeScript Faseeh (فصيح) frontend for the learner dashboard, activity practice, CEFR estimate journey, progress, and profile.
- No paid APIs, keys, external models, or downloaded datasets.

The backend estimates one CEFR band from average BKT mastery across all four skills using fixed deterministic ranges. This is not a recorded curriculum completion milestone: no formal promotion requirements or level-transition history are stored. Approved activity counts are exposed by skill; the Supervisor rotates through unattempted current-level activities for the selected skill and cycles back to the least recently attempted activity after exhausting the small catalog.

This is a deterministic prototype, not an LLM-based system or validated Arabic curriculum. Reading/writing use exact synthetic answer-key checks. Listening activities cannot be completed until a playable audio provider is added. Speaking supports typed transcript comparison only; recorded speech and pronunciation are not evaluated. The current catalog is demonstration content only.

## Backend setup and run

Python 3.11 or newer is required.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000/docs> for interactive API documentation. State is in memory and resets when the server stops.

## Run backend tests

```bash
source .venv/bin/activate
python -m pytest -q
```

## Frontend setup and run

The React app lives separately in [`frontend/`](frontend/). See [`frontend/README.md`](frontend/README.md) for prerequisites and setup. In short, start the backend above in Terminal 1, then in Terminal 2:

```bash
cp frontend/.env.example frontend/.env
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173>. The frontend calls the existing FastAPI API using `VITE_API_BASE_URL`; CORS is configured for the local Vite development origins. The learner ID defaults to `demo_student` and is saved in local browser storage when changed. There is no authentication.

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

## Repository map

- `app/`: FastAPI API, shared learner state, Supervisor, skill agents, Critic, and synthetic content.
- `frontend/`: Vite + React + TypeScript learner UI and API client.
- `tests/`: backend unit and endpoint tests.
- `docs/`: architecture, team workflow, and dataset/license notes.

See [docs/architecture.md](docs/architecture.md) for the backend architecture, [docs/team-workflow.md](docs/team-workflow.md) for GitHub collaboration, and [docs/data-sources.md](docs/data-sources.md) for licensing notes.
