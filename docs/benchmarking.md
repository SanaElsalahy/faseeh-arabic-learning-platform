# Benchmarking and evaluation

```powershell
python -m app.evaluation.run --offline                 # writes docs/reports/benchmark_offline.{md,json}
python -m app.evaluation.run --live                    # writes docs/reports/benchmark_live.{md,json}
python -m app.evaluation.run --offline --per-level 8   # more cases
```

Nothing is fabricated: each number is computed during the run; live sections print `skipped`
with the reason when a service is unavailable. Exit code is 1 when any case fails.

## Offline suite (deterministic, no network)

| Section | What it checks | Cases |
|---|---|---|
| Normalization | 12 hand-written answer/key pairs (diacritics, hamza, ة/ه, ى/ي, ؤ, digits, punctuation, no fuzzy matches) | 12 |
| Supervisor routing | keyword intent parser on 16 English/Arabic requests: skill, level, task | 16 |
| Keyed assessment | for every skill × level with content, N random keyed items: correct answer → correct, wrong answer → incorrect (or *held for review* for open translations/comprehension), empty → incorrect, listed alternatives → correct; Critic decision; mastery changes iff approved; latency | 4/skill/level by default |
| Answer leakage | every content activity: answer keys / transcripts absent from item-specific learner-visible text | all (~1,170) |
| CEFR coverage | records per skill × level, level basis, review status | — |
| Critic logic | approves a consistent result; rejects a flipped verdict, unapproved feedback and an ungrounded correction (with revision request); low confidence → review | 5 |
| LangGraph revision loop | a rubric result with an ungrounded correction is revised once, then approved; trace contains two `assess` nodes | 1 |

## Live suite

| Section | Method | Metric |
|---|---|---|
| Gemini rubric | 3 writing samples (on-task A1, on-task B1, off-topic A2) | agreement of pass/fail with the expected verdict, groundedness of corrections, token usage, time |
| Whisper | 10 Nahw.ai human recordings vs reference text | mean WER, mean CER, real-time factor |

## Measured results (2026-11-11/12, this machine)

Offline (full run, `--per-level 4`): normalization 12/12; routing skill/level/task accuracy 1.0;
351 keyed cases with **0 mastery-policy violations**; Critic logic 5/5; revision loop passed.
After correcting the case expectations (open translations and comprehension answers are *held for
review* by design) and the leak check (boilerplate exclusion), the CI test
`tests/test_streamlit_and_eval.py::test_offline_benchmark_runs_and_reports` requires verdict
accuracy 1.0 per skill and 0 leaks, and passes.

Live Whisper (`small`, CPU int8): 5 clips, WER 0.00 / 0.00 / 0.00 / 0.33 / 0.50, 3.3–3.7 s each.

Live Gemini: the account's `gemini-2.5-flash` returned HTTP 404 ("no longer available to new
users"); the client fell back to `gemini-3.8-flash`, which returned 503 (overloaded) on most
attempts during the test window. One run completed 3/3 calls but agreed with the expected verdict
in **1 of 3** cases: the model marked both on-task samples `task_completed: false` (overall 0.80
and 0.72). This is reported as a real weakness — see the Writing agent report.

## Loop-engineering log (what the benchmark found and what was fixed)

| Iteration | Finding | Root cause | Fix |
|---|---|---|---|
| 1 | 269 "answer leaks" in vocabulary | example sentence and lemma exposed in `details` of recall items; tracking word list (`vocabulary`) public | removed from practice items; `vocabulary` added to hidden fields; study card is an explicit "reveals answer" view |
| 1 | revision loop never converged | benchmark mock parsed the rubric lines incorrectly | parse the exact rubric block |
| 2 | reading/writing "wrong verdicts" | wrong answers to open translations are correctly held for review | expectation corrected (not the agent) |
| 2 | TyDi "leaks" | extractive comprehension: the answer is a span of the passage | excluded spans of the content |
| 3 | 7 single-word "leaks" (*meaning*, *which*) | the words occur in shared template text | check item-specific fields only |
| — | Whisper failed on every clip | PyAV 19 removed an argument faster-whisper uses | pin `av<19` |
| — | Gemini 404 | model retired for new keys | automatic fallback models |
| — | placement: B1 learner placed A2 | estimate averaged visited levels; start level A2 too low | evidence-based estimate, start at B1 |
