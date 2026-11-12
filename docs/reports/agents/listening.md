# Listening Agent — evaluation report

**Purpose.** Approved Arabic audio, comprehension questions, answer evaluation, transcripts only after answering, multiple difficulty levels.

## Implemented functionality
- Human recordings (Nahw.ai, CC BY 4.0, 26 WAV clips, 3–8 s) for A1–B2, served from `/audio/` with path-traversal protection
- B2–C2: approved BAREC sentences voiced by the browser's Arabic TTS (`audio_kind = tts`), labelled as such
- listen_and_choose with three choices; transcript and translation hidden until answered; replay allowed
- FLEURS Egyptian recordings excluded from the curriculum

## Data used
Nahw.ai (26), BAREC via TTS (24).

## CEFR coverage (approved records)
| A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|
| 6 | 10 | 10 | 8 | 8 | 8 |

## Test cases
- tests/test_agents.py::TestListening (transcript hidden, audio files exist, TTS items labelled)
- tests/test_api_v2.py (audio served, traversal blocked, TTS request)

## Results and metrics
All pass. Benchmark verdict accuracy 1.0.

## Known failures
None open.

## Limitations
- Only one task type (choose the sentence heard); no conversation or instruction comprehension
- A1 has 6 items; B2–C2 depend on the device having an Arabic voice
- Short single sentences only

## Recommendations
- License or record dialogue-style MSA audio with comprehension questions (B1–C2)
- Add listen_and_answer items (question about content, not recognition)
