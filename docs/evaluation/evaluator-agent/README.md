# Evaluator Agent: rubric, literature review and presentation

Written by Remaz Sabbagh (23 Dec 2026). These are documentation and research only: they do not
change the Evaluator Agent, its prompt, criteria, models or results. They describe the committed
run 2 (14 Dec 2026, [docs/reports/ai_evaluation_latest.md](../../reports/ai_evaluation_latest.md)).

| File | What it is | Open it for |
|---|---|---|
| [Faseeh_Evaluation_Rubric.xlsx](Faseeh_Evaluation_Rubric.xlsx) | Excel workbook, 14 sheets. It makes the nine implemented judge criteria measurable: a descriptor for each score from 5 to 1, decision questions between adjacent scores, when "not applicable" is allowed, real examples from run 2, a scoring sheet for human raters, and traceability to the code | What each score means; the **Judge Audit** sheet (how far the two judges agree) |
| [Faseeh_Literature_Review_Evaluation_Agent.docx](Faseeh_Literature_Review_Evaluation_Agent.docx) | Literature review of 29 sources (25 peer-reviewed, 4 labelled preprints) on how reliable LLM judges are: agreement with humans, biases, rubrics, multiple judges, education, Arabic. Each source is mapped to Faseeh | The research behind the evaluation design, and the recommended next steps |
| [Faseeh_Evaluation_Presentation.pptx](Faseeh_Evaluation_Presentation.pptx) | 5-slide summary of the two documents | Presenting the work |

**Main findings from the Judge Audit (run 2):**
- The two judges agree on the rating 82.7 % of the time. Corrected for chance, that is κ = 0.41 (moderate).
- Gemini is a lenient judge: 84 % of its scores are 5, against 43 % for Claude.
- The judges agree least on Helpfulness and most on Privacy and Bias.

**Recommended next step (not implemented):** two Arabic teachers score the 33 cases on the scoring sheet, so that the judges can be checked against humans.

**File locations:** the documents name a few files by the paths they had before the repository was reorganised.

| Old path | Now |
|---|---|
| `docs/ai-evaluation.md` | [docs/evaluation/ai-evaluation.md](../ai-evaluation.md) |
| `docs/report/REPORT_FACTS.md` | not in the repository (it was report-writing notes); the facts are in the README and [system-overview.md](../../system-overview.md) |
| `docs/reports/agents/*.md` | removed; per-agent results are in [ai_evaluation_latest.md](../../reports/ai_evaluation_latest.md) |
