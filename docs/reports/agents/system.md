# Full multi-agent system — evaluation report

**Purpose.** Verify that the agents work together: a new learner can be placed, practise all four
skills, receive Critic-reviewed feedback, and see real progress.

## End-to-end journey (tests/test_api_v2.py::test_end_to_end_learner_journey, offline with mocks)

1. Placement over HTTP: 17 items across four skills → report with overall and per-skill levels, saved.
2. Progress shows `level_source = placement` and four skill levels.
3. One activity per primary skill served **at that skill's placed level**; answers submitted;
   each result Critic-approved with feedback; mastery updated for each skill.
4. A free-writing answer without an LLM → `requires_review`, mastery unchanged.

Passes. A real backend launch was also checked: `/health`, `/system/status` (Gemini configured,
711 records, Whisper available with cached model, CAMeL morphology loaded, DB schema 2),
placement start, CORS preflight from the Vite origin.

## Metrics (offline benchmark)

| Metric | Result |
|---|---|
| Routing accuracy (skill / level / task) | 1.0 / 1.0 / 1.0 on 16 requests |
| Keyed verdict accuracy | 1.0 per skill (CI threshold) |
| Critic agreement with independent key | 100%; 0 policy violations |
| Revision rate | revision loop exercised by test; bounded at 2 |
| Workflow completion | 100% of benchmark submissions completed (no graph errors) |
| Latency (offline, per keyed submission) | median 21–31 ms, p95 ≤ 38 ms |
| Cost | live Gemini run: 3 calls, 2,330 prompt + 886 output tokens, 30 s |

## Known failures and limitations

- Live Gemini rubric check: 3/3 agreement with gemini-3.5-flash (too few samples to claim calibration).
- Gemini availability for this key: gemini-2.5-flash retired (404), gemini-3.8-flash overloaded (503) at test time.
- Live Whisper: mean WER 0.198 on 10 clips; CPU transcription is slower than real time (RTF 1.74).
- Pronunciation is not assessed. Placement has ceiling effects for speaking (B2) and C2 listening.
