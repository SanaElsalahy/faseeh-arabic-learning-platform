# Capstone report pack

Everything needed to write the Faseeh report with Claude, in one Claude Project.

## Set up the Claude Project (5 minutes)

1. Go to **claude.ai → Projects → Create project**. Name it `Faseeh capstone report`.
2. Open `PROJECT_INSTRUCTIONS.md` (this folder). Copy everything below its line and paste it into the
   project's **Instructions**.
3. In **Project knowledge → Add content → Upload files**, upload these files:

   | File | Why |
   |---|---|
   | `docs/report/REPORT_FACTS.md` | All verified facts, organised by report chapter |
   | `docs/report/REFERENCES.md` | The only citations to use |
   | `FASEEH_COMPLETE_SYSTEM_DOCUMENTATION.md` | Full system description |
   | `FASEEH_FINAL_AUDIT_REPORT.md` | Comparison with other apps, issues fixed, tests, security |
   | `docs/reports/ai_evaluation_latest.md` | AI evaluation results (latest run) |
   | `docs/reports/ai_evaluation_latest_summary.csv` | Scores per agent and per model |
   | `docs/reports/ai_evaluation_latest.csv` | Every judged answer, for detailed examples |
   | `docs/ai-evaluation.md` | How the evaluation works |
   | `docs/placement-test.md` | Placement method |
   | `docs/speech-architecture.md` | Speech and pronunciation |
   | `docs/authentication.md` | Accounts and security |
   | `docs/data-sources.md` | Datasets and licences |
   | `docs/stage-1-implementation.md`, `docs/stage-2-implementation.md` | Arwa's and Ethar's stages |
   | The reference report PDF (rename it `Mosleh capstone report (reference).pdf`) | Structure and format only |

4. Start a chat in the project, for example:
   - "Write chapter 4 (System Design and Architecture) following the reference report's structure."
   - "Make the work distribution matrix from REPORT_FACTS; leave the percentages as [TO FILL]."
   - "Draft the abstract (250 words)."

## Before submitting
- Replace every `[TO FILL]` (IDs, supervisor, dates, work percentages, screenshots).
- Check every `[verify]` reference.
- Add the run 2 evaluation numbers when `ai_evaluation_latest.md` has been regenerated.
- Run the tests again and update the counts if the code changed.
