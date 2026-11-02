# Team workflow (GitHub + VS Code)

## First setup

- Create one private GitHub repository owned by the project team, add all four teammates as collaborators, then push this starter repository.
- Install Python 3.11+ and VS Code with the Python extension.
- Clone the repository in VS Code and follow the Run locally section in the README.

## Every change

- Pull the latest `main`, make a branch named `feature/...`, `fix/...`, or `docs/...`.
- Keep the pull request small and describe the behavior, data changes, and how it was checked.
- Ask one teammate to review before merging. Keep `main` runnable.
- Assign an owner to each module (supervisor, learner model, evaluator/critic, tutor/data, UI/integration) and rotate review so all four can work across the project.

## Data and privacy

Do not upload identifiable volunteer responses or raw data without consent and an approved handling plan. Use synthetic examples in development. Keep dataset license, source, version, and transformations in `docs/data-sources.md` before adding data.
