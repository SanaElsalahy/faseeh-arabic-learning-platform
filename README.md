# AI Platform for Teaching Arabic to Non-Arabic Speakers

Capstone prototype for adult learners of Modern Standard Arabic (MSA), with English as the instruction language. This repository starts with a small, runnable API and a modular design that the team can extend together in VS Code.

## Current scope

The proposal defines this phase: placement, vocabulary and grammar practice, adaptive exercise selection, written-answer evaluation and feedback, tutor explanations grounded in curated learning material, and progress tracking. Speech and pronunciation assessment are out of scope. The slide's speaking agent is therefore deferred; listening/speaking work should only be added if the team formally changes the proposal.

The current prototype implements an initial BKT learner state, a supervisor policy, a small exercise catalog, answer submission, and a deterministic critic check. It does not yet call an LLM or provide retrieval-augmented generation (RAG). No dataset has been copied into the repository: licenses need to be checked and attribution recorded first.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API. Use the example learner `demo-learner` and skill IDs `vocab_a1` or `grammar_a1`. The in-memory learner state resets when the server restarts.

## Team workflow

1. Clone the shared GitHub repository and open its folder in VS Code.
2. Create a branch for each task, such as `feature/placement-endpoint`.
3. Keep changes focused and open a pull request for teammate review before merging.
4. Never commit API keys, private learner data, or restricted datasets. Store secrets in `.env` locally and commit only `.env.example` if needed.

See [docs/architecture.md](docs/architecture.md), [docs/team-workflow.md](docs/team-workflow.md), and [docs/data-sources.md](docs/data-sources.md).
