# Faseeh benchmark report (offline)

Generated: 2026-12-14T12:29:14+00:00

Content: 885 approved records ({"reading": 232, "writing": 153, "listening": 151, "speaking": 143, "vocabulary": 182, "grammar": 24})

## Normalization
- 12/12 cases (accuracy 1.0)

## Supervisor routing (deterministic intent parser)
- skill accuracy 1.0 on 16 requests; level accuracy 1.0; task accuracy 1.0

## Keyed assessment (all skills, all levels with content)
- 353 cases; Critic decisions {"approved": 340, "requires_review": 13}; mastery-policy violations 0

| skill | cases | verdict accuracy | critic approval | median ms | p95 ms |
|---|---|---|---|---|---|
| reading | 59 | 1.0 | 0.9661 | 20.5 | 34.3 |
| listening | 54 | 1.0 | 1.0 | 20.9 | 29.5 |
| speaking | 54 | 1.0 | 1.0 | 29.1 | 50.1 |
| writing | 52 | 1.0 | 0.7885 | 23.0 | 35.7 |
| vocabulary | 78 | 1.0 | 1.0 | 21.2 | 32.7 |
| grammar | 56 | 1.0 | 1.0 | 20.9 | 29.0 |

| level | cases | verdict accuracy |
|---|---|---|
| A1 | 61 | 1.0 |
| A2 | 61 | 1.0 |
| B1 | 59 | 1.0 |
| B2 | 59 | 1.0 |
| C1 | 60 | 1.0 |
| C2 | 53 | 1.0 |

## Answer-key leakage
- 1375 activities checked, 0 leak(s)

## Critic logic
- 5/5 checks: rejects_wrong_verdict=ok, rejects_unapproved_feedback=ok, rejects_ungrounded_correction=ok, requires_review_low_confidence=ok, approves_consistent_result=ok

## LangGraph revision loop
- revisions 1, LLM calls 2, final decision approved, passed=True
- nodes: load_learner -> resolve_activity -> transcribe -> assess -> critic -> assess -> critic -> finalize -> update_progress -> recommend

## CEFR coverage (approved records)
| skill | A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|---|
| reading | 37 | 46 | 56 | 49 | 35 | 9 |
| writing | 23 | 42 | 52 | 20 | 9 | 7 |
| listening | 18 | 30 | 48 | 19 | 16 | 20 |
| speaking | 20 | 41 | 40 | 12 | 18 | 12 |
| vocabulary | 38 | 36 | 35 | 34 | 31 | 8 |
| grammar | 4 | 4 | 4 | 4 | 4 | 4 |
- gaps: none

## Failures

None.
