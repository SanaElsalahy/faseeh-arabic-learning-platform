# Listening Agent — evaluation report

**Purpose.** Approved Arabic audio, comprehension questions, answer evaluation, transcripts only after answering, multiple difficulty levels.

## Implemented functionality
- Human recordings only, served from `/audio/` with path-traversal protection:
  Nahw.ai (CC BY 4.0, native speakers, fully vowelled MSA, WAV) for A1–B1 and FLEURS (CC BY 4.0,
  MSA sentences read by native Egyptian speakers, 48 kbps MP3, 4–25 s) for B1–C2
- Each item names its speaker type (`speaker_note`), shown under the player
- listen_and_choose with three choices; transcript and translation hidden until answered; replay allowed
- Browser text-to-speech is no longer used for listening (it sounded synthetic)

## Data used
Nahw.ai (45), FLEURS (56).

## CEFR coverage (approved records)
| A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|
| 6 | 20 | 33 | 14 | 14 | 14 |

## Test cases
- tests/test_agents.py::TestListening (transcript hidden, every item a human recording on disk, FLEURS covers B1–C2 and names the accent)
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
