# Writing Agent — evaluation report

**Purpose.** Sentence construction, translation, guided paragraph writing, grammar and vocabulary feedback, rubric assessment with constructive explanations.

## Implemented functionality
- translate_to_arabic: reference match is deterministic; a different wording is scored by the LLM rubric (meaning, grammar, vocabulary, spelling) with the reference as one acceptable version
- dictation: Nahw.ai recordings; word-level edit distance, missing / unexpected words, word accuracy
- free_writing: 18 team prompts (3 per level) with objectives, grammar and vocabulary targets, minimum words, example responses; deterministic pre-check (empty / not Arabic / too short) then Gemini rubric (5 criteria) with corrections quoting the learner's words
- CAMeL lexical evidence (distinct lemmas, lexical diversity, targets used) attached to rubric results
- Without an LLM, free production is held for teacher review and never changes mastery

## Data used
Tatoeba (50 translations), Nahw.ai (26 dictations), team prompts (18).

## CEFR coverage (approved records)
| A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|
| 19 | 23 | 23 | 13 | 13 | 3 |

## Test cases
- tests/test_agents.py::TestWriting (dictation missing words, deterministic translation vs rubric hold, pre-checks, rubric with mock LLM pass/fail)
- tests/test_critic_graph.py::TestCriticRubric (ungrounded correction, dialect feedback, second-opinion disagreement, inconsistent scores)

## Results and metrics
Offline tests pass. Live Gemini: 1 of 3 sample verdicts agreed with expectation — the model set `task_completed: false` for two on-task paragraphs (scores 0.80, 0.72).

## Known failures
**Live rubric calibration**: Gemini is stricter than the pass rule on `task_completed`; on-task A1/B1 samples would be shown as not passed. Gemini availability was poor during testing (404 on gemini-2.5-flash for this key, 503 on the fallback).

## Limitations
- C2 has only 3 items; B2/C1 13 each
- Rubric scoring depends on Gemini; quality not validated against teacher scores
- Grammar correction is LLM-based; CAMeL is evidence only

## Recommendations
- Calibrate the rubric prompt and pass rule on 30–50 teacher-scored responses per level
- Add explicit task-completion criteria per prompt (expected elements, like speaking scenarios)
- Pin a model the key can use (`DEFAULT_MODEL=gemini-3.5-flash` or `gemini-2.5-flash-lite`)
