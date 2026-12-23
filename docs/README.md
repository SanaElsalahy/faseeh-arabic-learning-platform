# Faseeh documentation

Start with **[system-overview.md](system-overview.md)**: what Faseeh does, how it is built, and the
status of every part.

| Folder | Read it for | Files |
|---|---|---|
| [guides/](guides/) | Installing, running, testing, sharing and deploying | [setup-and-troubleshooting.md](guides/setup-and-troubleshooting.md) · [pilot-testing.md](guides/pilot-testing.md) · [deployment.md](guides/deployment.md) |
| [architecture/](architecture/) | How the system works inside | [overview.md](architecture/overview.md) (agents, LangGraph, Critic) · [placement-test.md](architecture/placement-test.md) · [learner-progress.md](architecture/learner-progress.md) · [speech.md](architecture/speech.md) · [authentication.md](architecture/authentication.md) |
| [data/](data/) | Where the content comes from and how it is imported | [data-sources.md](data/data-sources.md) (licences) · [data-architecture.md](data/data-architecture.md) · [data-import-guide.md](data/data-import-guide.md) · [audio-source-review.md](data/audio-source-review.md) |
| [evaluation/](evaluation/) | How the system was tested and evaluated | [ai-evaluation.md](evaluation/ai-evaluation.md) (AI judge, criteria, model comparison) · [final-audit-report.md](evaluation/final-audit-report.md) · [benchmarking.md](evaluation/benchmarking.md) · [agent-testing-guide.md](evaluation/agent-testing-guide.md) · [evaluator-agent/](evaluation/evaluator-agent/README.md) (scoring rubric, literature review, presentation) |
| [reports/](reports/) | Generated results | `ai_evaluation_latest.md` (readable) · `ai_evaluation_latest_summary.csv` (per agent / model) · `ai_evaluation_latest.csv` (every judged answer) · `ai_evaluation_run1_before_fixes.*` (first run, for before/after) · `benchmark_offline.md` |
| [project/](project/) | What each development stage changed, and what is left | [stage-1-interface.md](project/stage-1-interface.md) · [stage-2-accounts-security.md](project/stage-2-accounts-security.md) · [remaining-work.md](project/remaining-work.md) |

Reports that carry a date (the final audit, the stage documents) describe the system on that date;
later changes are in the newer documents and the AI evaluation results.
