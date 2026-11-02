# Team workflow (GitHub + VS Code)

## Setup

1. Clone the shared GitHub repository and open the folder in VS Code.
2. Install Python 3.11+ and the recommended VS Code Python/Pylance extensions.
3. Follow the README setup and test commands. The `.vscode` folder includes interpreter, launch, and extension suggestions.
4. Run the API locally and explore its OpenAPI page at `/docs`.

## Changes

- Pull the latest `main`, then create a focused branch such as `feature/reading-agent` or `fix/critic-policy`.
- Keep the central architecture intact: `agents/supervisor.py` is the sole coordinator, `services/shared_memory.py` is the single learner state, each specialist implements the common interface, and `services/critic.py` is the centralized review step.
- Add or update tests for behavior and endpoint changes. Run `pytest -q` before opening a pull request.
- Open a pull request with a concise description and evidence of the checks run. Ask a teammate to review before merging.
- Divide implementation by module (learner model/memory, each skill agent/content, critic/policy, API/integration), while reviewing across module boundaries so the shared contracts stay consistent.

## Privacy and repository hygiene

Use synthetic learner examples during development. Do not commit personally identifiable learner responses, API keys, or datasets until consent, handling, and license terms are verified. Keep secrets in local environment variables and do not add `.env` files to Git.
