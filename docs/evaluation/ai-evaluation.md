# AI evaluation suite

Evaluates Faseeh's agents and language models with an AI judge, compares models, and checks that
the system works. It runs outside the learning graph: learners never see it and nothing in the app
changes when it runs.

## Run it

```powershell
# keys in .env: GEMINI_API_KEY and/or ANTHROPIC_API_KEY (never commit them)
python -m app.evaluation.ai_eval                                  # Gemini vs Claude, judged by both
python -m app.evaluation.ai_eval --models gemini --judges claude  # one model, independent judge
python -m app.evaluation.ai_eval --models gemini:gemini-2.5-flash,claude:claude-haiku-5-5
python -m app.evaluation.ai_eval --no-compare                     # agents and system only
python -m app.evaluation.ai_eval --list                           # saved runs
```

Results: `var/evaluations/ai_evaluation_<time>.json|.md|.csv|_summary.csv` (every run) and
`docs/reports/ai_evaluation_latest.json|.md|.csv` plus `ai_evaluation_latest_summary.csv` (the
latest). The `.csv` file has one row per judged answer (agent, task, level, model, judge, the nine
scores, problems found, response time); `_summary.csv` has one row per agent and per compared model.
The CSVs are UTF-8 with a BOM so Excel shows the Arabic correctly. API keys are scrubbed from every
file. The run prints whether `GEMINI_API_KEY` and `ANTHROPIC_API_KEY` were found, and for this
offline run only it gives Gemini longer limits (90 s per request) than the live app does.

## What it evaluates

| Part | Where | How |
|---|---|---|
| Evaluator Agent (AI judge) | `app/evaluation/judge.py` | Scores one agent response 1–5 on nine criteria, each with a short explanation; rating good / acceptable / poor (from the overall score); problems typed as incorrect, incomplete, irrelevant, misleading, privacy or bias |
| Criteria | `CRITERIA` in `judge.py` | Privacy, Bias, Accuracy, Relevance, Helpfulness, Arabic language quality, CEFR level alignment, Consistency, Overall |
| Agent quality | `app/evaluation/collect.py`, `ai_eval.agent_quality` | Real responses from Reading, Writing, Listening, Speaking, Vocabulary, Grammar, Critic, Progress and Supervisor, judged against each agent's role; strengths (≥ 4.5), weaknesses (≤ 3.5), what to improve, objective checks |
| Model comparison | `ai_eval.compare_models` | The same cases go to every model through the real agents (rubric feedback, meaning checks, request understanding, AI grammar lessons); identical judging; winner with reasons; cross-judging flags a judge rating its own provider |
| System functionality | `app/evaluation/system_check.py` | Working / Partially Working / Not Working for each skill agent, agent communication (graph and Critic loop), Supervisor routing, Critic, progress tracking, error handling, and each model |

## Design notes

- **No invented scores.** Without a judge model the report says so and shows only objective checks.
- **Objective checks next to AI scores.** Each case also records facts the judge cannot argue with
  (verdict matches the answer key, Critic decision matches the expected one, mastery moved the right
  way), so a lenient judge cannot hide a wrong answer.
- **Judge bias.** A judge may favour its own provider. Use two judges (default) and compare the
  per-judge scores in the JSON before drawing conclusions.
- **Prompt injection.** Learner text reaches the judge inside a data block with an instruction to
  treat it as data.
- **Rubric and judge audit.** [evaluator-agent/](evaluator-agent/README.md) has a scoring rubric
  that makes each criterion measurable, a literature review on LLM-as-a-judge reliability, and an
  audit of how far the two judges agree (documentation only; nothing here changes the suite).
- **Claude** is called through Anthropic's Messages API with `httpx` (no new dependency); the key is
  sent only in the request header.
