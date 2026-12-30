# Evaluator Agent: scoring rubric

Written by Remaz Sabbagh (23 Dec 2026). This is documentation only: it does not change the
Evaluator Agent, its prompt, criteria, models or results. It describes the committed run 2
(14 Dec 2026, [docs/results/ai_evaluation_latest.md](../../results/ai_evaluation_latest.md)).

| File | What it is | Open it for |
|---|---|---|
| [Faseeh_Evaluation_Rubric.xlsx](Faseeh_Evaluation_Rubric.xlsx) | Excel workbook, 14 sheets. It makes the nine implemented judge criteria measurable: a descriptor for each score from 5 to 1, decision questions between adjacent scores, when "not applicable" is allowed, real examples from run 2, a scoring sheet for human raters, and traceability to the code | What each score means; the **Judge Audit** sheet (how far the two judges agree) |

**Main findings from the Judge Audit (run 2):**
- The two judges agree on the rating 82.7 % of the time. Corrected for chance, that is κ = 0.41 (moderate).
- Gemini is a lenient judge: 84 % of its scores are 5, against 43 % for Claude.
- The judges agree least on Helpfulness and most on Privacy and Bias.

**Recommended next step (not implemented):** two Arabic teachers score the 33 cases on the scoring sheet, so that the judges can be checked against humans.

**File locations:** the workbook names a few files by the paths they had before the repository was reorganised.

| Old path | Now |
|---|---|
| `docs/ai-evaluation.md` | [docs/evaluation/ai-evaluation.md](../ai-evaluation.md) |
| `docs/reports/ai_evaluation_latest.*` | [docs/results/](../../results/) (same files; the folder was renamed) |
| `docs/reports/agents/*.md` | removed; per-agent results are in [ai_evaluation_latest.md](../../results/ai_evaluation_latest.md) |
| `docs/report/REPORT_FACTS.md` | not in the repository (it was report-writing notes); the facts are in the README and [system-overview.md](../../system-overview.md) |
