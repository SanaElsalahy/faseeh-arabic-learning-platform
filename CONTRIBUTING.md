# Contributing to Faseeh

Repository: <https://github.com/arwakb/arabic-ai-learning-platform> (private, owner `arwakb`).
Collaborators with **write** access (verified 2026-11-12): `etharbalubaid`, `remazsabbagh1394-code`,
`SanaElsalahy`; `arwakb` is admin. Write access lets you push branches and open pull requests.

## Repository structure

```
app/                 backend: agents/, content/, data/ (importers + learning_content), database/,
                     evaluation/, integrations/ (Gemini, LLM), placement/, schemas/, services/,
                     speech/, demo/ (Streamlit), main.py (FastAPI)
frontend/            React + TypeScript + Vite learner app
tests/               pytest suite (offline)
docs/                architecture, data, speech, testing, deployment, design/, reports/
docs/faseeh_pipeline team data-pipeline scripts (data/ inside is git-ignored)
```

## One-time setup (Windows PowerShell, VS Code)

```powershell
git clone https://github.com/arwakb/arabic-ai-learning-platform.git
cd arabic-ai-learning-platform
code .
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env        # add your own GEMINI_API_KEY; never commit .env
cd frontend; npm install; cd ..
```

In VS Code choose the interpreter `.venv\Scripts\python.exe` (Ctrl+Shift+P → *Python: Select Interpreter*).

## Daily workflow

```powershell
git checkout main
git pull origin main                          # get teammates' merged work
git checkout -b feature/<your-name>-<topic>   # e.g. feature/remaz-listening-c2
# ... make changes ...
python -m pytest -q                           # must pass
cd frontend; npm run build; cd ..             # if you touched the frontend
git status                                    # check what you are about to commit
git add <files>                               # add files explicitly, not "git add ."
git commit -m "Add C2 listening items from <source>"
git push -u origin feature/<your-name>-<topic>
```

Then open a pull request on GitHub (base `main`), describe what changed and how you tested it,
and ask one teammate to review. Merge only after review and green tests.

## Branch names

`feature/<name>-<topic>`, `fix/<name>-<bug>`, `docs/<name>-<topic>`, `data/<name>-<source>`.

## Commit messages

Imperative mood, ≤ 72 characters in the first line, body explaining *why* when useful:
`Add dictation rubric`, `Fix hamza normalization in vocabulary search`.

## Keeping up to date and resolving conflicts

```powershell
git fetch origin
git merge origin/main               # while on your feature branch
# If Git reports conflicts: open the files in VS Code, choose "Accept Current/Incoming/Both",
# remove the <<<<<<< ======= >>>>>>> markers, then:
git add <resolved files>
git commit
python -m pytest -q
git push
```

Never use `git push --force` on shared branches, never commit directly to `main`, and never
delete someone else's branch. If you are unsure, ask in the team chat before merging.

## Rules for data and secrets

- Never commit `.env`, API keys, `var/` (learner database), `.venv/`, or raw datasets.
- New learning content must come from a source with a verified licence recorded in
  `app/data/learning_content/manifests/sources.json`; run `python -m app.data.importers.cli validate`.
- Do not invent CEFR labels; record the basis (`level_basis`, `level_note`).

## Running and testing

See [README.md](README.md) and [docs/agent-testing-guide.md](docs/agent-testing-guide.md).
