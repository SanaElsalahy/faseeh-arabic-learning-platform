# Faseeh (فصيح) frontend prototype

React + TypeScript + Vite client for the FastAPI Arabic learning platform. The browser only displays backend state, requests activities, submits learner answers, and presents the result returned by the backend. Activity selection, answer evaluation, Critic decisions, and mastery updates remain in FastAPI.

## Prerequisites

- Node.js 20.19+ or 22.12+ (Vite 6 requires a supported modern Node release).
- Python 3.11+ for the backend.

## Configure and start

From the repository root, create the frontend environment file:

```bash
cp frontend/.env.example frontend/.env
```

Edit `frontend/.env` only if the API uses another address. `VITE_API_BASE_URL` defaults in the example to `http://127.0.0.1:8000`; `VITE_DEMO_LEARNER_ID` defaults to `demo_student`. These values are local configuration, not secrets.

Start the backend in Terminal 1 from the repository root:

```bash
source .venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Install and start the frontend in Terminal 2:

```bash
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173>. Vite reads the `VITE_API_BASE_URL` setting and the frontend service module makes requests to the existing FastAPI endpoints. FastAPI allows the local Vite origins `http://127.0.0.1:5173` and `http://localhost:5173` through CORS.

## Production build

```bash
cd frontend
npm run build
```

## Connected behavior and limitations

The branded Faseeh (فصيح) Dashboard, Progress, and Profile pages read real profile/progress data. The dashboard and progress page show the backend estimated CEFR band and a six-level journey. Earlier bands are not marked complete: the backend stores no curriculum completion milestones, formal promotion requirements, or level-transition history. The backend assigns one shared estimated band from the average of the four BKT mastery values; the journey describes the next band as a target, not a guaranteed promotion. Per-skill approved activity counts and mastery come from the progress endpoint. After an approved or review-pending submission, learner state is fetched again from the backend. The Supervisor rotates through unattempted activities for the selected skill and current level, then reuses the least recently attempted activity when the small catalog is exhausted. The Learning page requests an activity from `/learners/{id}/next-task?skill=...` and submits answers to `/learners/{id}/submit`. Reading multiple-choice and Writing text activities use the current deterministic answer checks. Speaking is limited to typed transcript comparison and clearly does not assess audio or pronunciation. Listening is shown as unavailable because there is no playable audio provider/reference in the current backend. There is no login; the learner ID is a configurable demo value saved in local browser storage. Backend data is in memory and resets when FastAPI restarts.
