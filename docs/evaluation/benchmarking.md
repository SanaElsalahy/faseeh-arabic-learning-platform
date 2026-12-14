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

Live Whisper (`small`, CPU int8, 2026-11-12): 10 Nahw.ai clips, **mean WER 0.198, mean CER 0.055**,
real-time factor 1.74 (transcription slower than the audio), 0 errors. Typical errors: a merged
or extended word («الصباحي» for «الصباح»), «ألا» transcribed «أن لا».

Live Gemini, run 1 (2026-11-11): `gemini-2.5-flash` returned HTTP 404 ("no longer available to
new users") for this key; the client fell back to `gemini-3.8-flash`, mostly 503 (overloaded),
7 minutes in total. 1 of 3 verdicts agreed — but that run had a test-design flaw: all three
samples were scored against the A1 "introduce yourself" prompt, so the B1 and off-topic texts
were genuinely off-task; the A1 on-task text was still marked incomplete.
Live Gemini, run 2 (2026-11-12, samples scored against their own level-matched prompts,
`gemini-3.5-flash`): **3 of 3 verdicts agreed** (on-task A1 1.00, on-task B1 1.00, off-topic A2
0.64 with `task_completed: false`), 30 s, 2,330 prompt + 886 output tokens. Three samples are far
too few to call the rubric calibrated.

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
