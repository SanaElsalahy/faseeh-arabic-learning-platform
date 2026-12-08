# Faseeh AI evaluation report

Generated: 2026-12-08T20:11:29+00:00

Models: gemini, claude · Judges: none available

## Overall
- System: {'Working': 11, 'Partially Working': 0, 'Not Working': 2}
- Agent responses evaluated: 29 (judged 0)
- Mean overall score: None · ratings {} · good share None
- Objective checks passed: 28/28
- Strongest agent: None · weakest: None
- Model winner: —

## System functionality
| Area | Status | Detail |
|---|---|---|
| agent:grammar | Working | 31 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:listening | Working | 30 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:reading | Working | 33 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 0.9697 |
| agent:speaking | Working | 30 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:vocabulary | Working | 42 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 1.0 |
| agent:writing | Working | 29 answers graded, verdict accuracy 1.0, 0 errors, Critic approval 0.7241 |
| agent_communication | Working | graph passed through 7/7 required nodes; Critic revision loop worked (1 revision, final approved) |
| supervisor_routing | Working | skill accuracy 1.0 on 16 requests (level 1.0, task 1.0) |
| critic_evaluation | Working | 5/5 Critic behaviours correct |
| progress_tracking | Working | 5/5 progress rules held (mastery 0.200 → 0.576 → 0.231 → 0.231; policy violations 0) |
| error_handling | Working | 4/4 failure cases handled safely |
| model:gemini | Not Working | GEMINI_API_KEY is not set |
| model:claude | Not Working | ANTHROPIC_API_KEY is not set |

## Agent quality
Responses produced with: no model (LLM-scored tasks skipped)

> no judge model available: only objective checks were computed

| Agent | Cases | Privacy | Bias | Accuracy | Relevance | Helpfulness | Arabic language quality | CEFR level alignment | Consistency | Overall response quality | Objective |
|---|---|---|---|---|---|---|---|---|---|---|---|
| reading | 3 | — | — | — | — | — | — | — | — | — | 3/3 |
| writing | 3 | — | — | — | — | — | — | — | — | — | 3/3 |
| listening | 3 | — | — | — | — | — | — | — | — | — | 3/3 |
| speaking | 3 | — | — | — | — | — | — | — | — | — | 3/3 |
| vocabulary | 3 | — | — | — | — | — | — | — | — | — | 3/3 |
| grammar | 4 | — | — | — | — | — | — | — | — | — | 3/3 |
| critic | 3 | — | — | — | — | — | — | — | — | — | 3/3 |
| progress | 2 | — | — | — | — | — | — | — | — | — | 2/2 |
| supervisor | 5 | — | — | — | — | — | — | — | — | — | 5/5 |

### reading
- Strengths: —
- Weaknesses: —

### writing
- Strengths: —
- Weaknesses: —

### listening
- Strengths: —
- Weaknesses: —

### speaking
- Strengths: —
- Weaknesses: —

### vocabulary
- Strengths: —
- Weaknesses: —

### grammar
- Strengths: —
- Weaknesses: —

### critic
- Strengths: —
- Weaknesses: —

### progress
- Strengths: —
- Weaknesses: —

### supervisor
- Strengths: —
- Weaknesses: —

## Model comparison
- skipped: no judge model available

## Detected problems

- **high** model:gemini (system): GEMINI_API_KEY is not set
- **high** model:claude (system): ANTHROPIC_API_KEY is not set
