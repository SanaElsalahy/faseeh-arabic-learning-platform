# End-to-end learner scenarios (final audit)

`e2e_scenarios.py` (A beginner, D listening, F returning learner, G failure handling, H placement
retake) talks HTTP to a backend that uses a **throwaway database**, so no real accounts are created:

```powershell
$env:LEARNER_DB_PATH="$env:TEMP\faseeh_scenarios.sqlite3"; uvicorn app.main:app --port 8010
python scripts/audit/e2e_scenarios.py results.json      # in a second terminal
```

`e2e_live.py` (B uneven skills, C writing with live Gemini, E speaking) runs in-process with an
in-memory database and needs `GEMINI_API_KEY` for C. Results are printed as pass / FAIL / not run.
