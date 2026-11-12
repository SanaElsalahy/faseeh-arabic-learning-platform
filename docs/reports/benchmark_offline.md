# Faseeh benchmark report (offline)

Generated: 2026-11-12T01:38:25+00:00
Content: 711 approved records ({"reading": 217, "writing": 94, "listening": 50, "speaking": 128, "vocabulary": 210, "grammar": 12})

## Normalization
- 12/12 cases (accuracy 1.0)

## Supervisor routing (deterministic intent parser)
- skill accuracy 1.0 on 16 requests; level accuracy 1.0; task accuracy 1.0

## Keyed assessment (all skills, all levels with content)
- 351 cases; Critic decisions {"approved": 332, "requires_review": 19}; mastery-policy violations 0

| skill | cases | verdict accuracy | critic approval | median ms | p95 ms |
|---|---|---|---|---|---|
| reading | 59 | 1.0 | 0.9153 | 30.7 | 38.1 |
| listening | 54 | 1.0 | 1.0 | 27.8 | 31.5 |
| speaking | 54 | 1.0 | 1.0 | 20.9 | 29.5 |
| writing | 45 | 1.0 | 0.6889 | 21.7 | 26.7 |
| vocabulary | 78 | 1.0 | 1.0 | 21.4 | 25.4 |
| grammar | 61 | 1.0 | 1.0 | 22.3 | 26.9 |

| level | cases | verdict accuracy |
|---|---|---|
| A1 | 59 | 1.0 |
| A2 | 60 | 1.0 |
| B1 | 59 | 1.0 |
| B2 | 60 | 1.0 |
| C1 | 62 | 1.0 |
| C2 | 51 | 1.0 |

## Answer-key leakage
- 1167 activities checked, 0 leak(s)

## Critic logic
- 5/5 checks: rejects_wrong_verdict=ok, rejects_unapproved_feedback=ok, rejects_ungrounded_correction=ok, requires_review_low_confidence=ok, approves_consistent_result=ok

## LangGraph revision loop
- revisions 1, LLM calls 2, final decision approved, passed=True
- nodes: load_learner -> resolve_activity -> transcribe -> assess -> critic -> assess -> critic -> finalize -> update_progress -> recommend

## CEFR coverage (approved records)
| skill | A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|---|
| reading | 34 | 34 | 34 | 45 | 45 | 25 |
| writing | 19 | 23 | 23 | 13 | 13 | 3 |
| listening | 6 | 10 | 10 | 8 | 8 | 8 |
| speaking | 23 | 27 | 27 | 17 | 17 | 17 |
| vocabulary | 40 | 40 | 40 | 40 | 40 | 10 |
| grammar | 2 | 2 | 2 | 2 | 2 | 2 |
- gaps: none

## Failures

None.
