# Faseeh benchmark report (live)

Generated: 2026-11-12T01:39:06+00:00
Content: 711 approved records ({"reading": 217, "writing": 94, "listening": 50, "speaking": 128, "vocabulary": 210, "grammar": 12})

## Normalization
- 12/12 cases (accuracy 1.0)

## Supervisor routing (deterministic intent parser)
- skill accuracy 1.0 on 16 requests; level accuracy 1.0; task accuracy 1.0

## Keyed assessment (all skills, all levels with content)
- 114 cases; Critic decisions {"approved": 109, "requires_review": 5}; mastery-policy violations 0

| skill | cases | verdict accuracy | critic approval | median ms | p95 ms |
|---|---|---|---|---|---|
| reading | 19 | 1.0 | 0.8947 | 18.4 | 21.7 |
| listening | 18 | 1.0 | 1.0 | 18.7 | 21.4 |
| speaking | 18 | 1.0 | 1.0 | 18.9 | 24.5 |
| writing | 15 | 1.0 | 0.8 | 20.6 | 23.0 |
| vocabulary | 24 | 1.0 | 1.0 | 25.4 | 40.1 |
| grammar | 20 | 1.0 | 1.0 | 30.7 | 34.5 |

| level | cases | verdict accuracy |
|---|---|---|
| A1 | 19 | 1.0 |
| A2 | 20 | 1.0 |
| B1 | 19 | 1.0 |
| B2 | 19 | 1.0 |
| C1 | 20 | 1.0 |
| C2 | 17 | 1.0 |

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

## Live Gemini rubric evaluation
- model gemini-3.5-flash; agreement with expected pass/fail 1.0; usage {"calls": 3, "failures": 0, "retries": 1, "prompt_tokens": 2330, "output_tokens": 886, "seconds": 29.65}; 29.7s
  - {'case': 'A1-on-task', 'overall': 1.0, 'task_completed': True, 'expected_pass': True, 'agrees': True, 'corrections': 0, 'feedback': 'Excellent work! You have written three well-formed, accurate sentences that perfectly accomplish the task of introducing yourself in Modern Standard Arabic. Your spelling, grammar, and gender agreemen', 'corrections_grounded': True}
  - {'case': 'B1-on-task', 'overall': 1.0, 'task_completed': True, 'expected_pass': True, 'agrees': True, 'corrections': 0, 'feedback': 'You have produced an outstanding piece of writing that fully addresses the prompt with flawless Modern Standard Arabic. Your grammar, orthography, and sentence structure are all exceptionally accurate', 'corrections_grounded': True}
  - {'case': 'A2-off-topic', 'overall': 0.64, 'task_completed': False, 'expected_pass': False, 'agrees': True, 'corrections': 0, 'feedback': 'You produced grammatically correct Arabic sentences with clear spelling. However, your response describes cats rather than detailing your personal daily routine as requested by the prompt. Next time, ', 'corrections_grounded': True}

## Live Whisper (faster-whisper) WER
- model small (cpu): 10 clips, mean WER 0.198, mean CER 0.055, real-time factor 1.74, errors 0
  - [A1] WER 0.0: ref «وهي تقول له:» hyp «وهي تقول له»
  - [A1] WER 0.0: ref «أنا سأرشدك إلى البيت» hyp «أنا سأرشدك إلى البيت»
  - [A1] WER 0.5: ref «في الصباح» hyp «في الصباحي»
  - [A1] WER 0.333: ref «في مدينة صغيرة» hyp «في مدينة إنصغيرة»
  - [A1] WER 0.0: ref «أنا فعلا مريض جدا» hyp «أنا فعلا مريض جدا»
  - [A1] WER 0.5: ref «قال العصفور:» hyp «قال العصور»
  - [A2] WER 0.0: ref «حتى يراهم الفيل» hyp «حتى يراهم الفيل»
  - [A2] WER 0.0: ref «لقد أحببتك» hyp «لقد أحببتك»
  - [A2] WER 0.4: ref «يجب ألا يسجنه في قفص» hyp «يجب أن لا يسجنه في قفص»
  - [A2] WER 0.25: ref «عندما فتح «المربع» الهدية» hyp «عندما فتح المربع الحديثة»

## Failures

None.
