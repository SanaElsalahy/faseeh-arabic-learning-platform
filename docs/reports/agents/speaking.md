# Speaking Agent — evaluation report

**Purpose.** Speaking scenarios, microphone recordings, Arabic transcription, task completion, grammar and vocabulary evaluation, feedback — distinguishing transcript-based language assessment from pronunciation.

## Implemented functionality
- read_aloud (90 BAREC sentences, expert readability level), repeat_after_audio (26 Nahw.ai clips), scenario (12 team scenarios with expected elements)
- Recording in the browser (MediaRecorder) or Streamlit (`st.audio_input`), uploaded to `/submit-audio`, transcribed by local faster-whisper
- Read-aloud: WER/CER vs target, pass ≤ 0.25, missing words named in feedback
- Scenario: rubric on the transcript (task completion, grammar, vocabulary, fluency approximation via words per minute when duration is known)
- Every result lists `not_measured: pronunciation (requires phonetic analysis)`

## Data used
BAREC (90), Nahw.ai (26), team scenarios (12).

## CEFR coverage (approved records)
| A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|
| 23 | 27 | 27 | 17 | 17 | 17 |

## Test cases
- tests/test_agents.py::TestSpeaking (WER pass/fail, ASR metadata, no speech, scenario fluency only with timing)
- tests/test_critic_graph.py::test_stt_in_graph_uses_mock_provider
- tests/test_api_v2.py::test_speech_transcribe_and_submit_audio

## Results and metrics
Offline tests pass. Live Whisper (small, CPU int8) on 10 human Nahw.ai clips: mean WER 0.198, mean CER 0.055, real-time factor 1.74, 0 errors.

## Known failures
None open in code. Whisper occasionally merges or alters a word (e.g. «الصباحي»), which can fail a correct read-aloud on very short sentences.

## Limitations
- **Pronunciation is not assessed**
- WER on 1–3 word sentences is coarse (one error = 33–50%)
- Scenario scoring needs Gemini
- CPU transcription ~1× real time with `small`

## Recommendations
- Prefer read-aloud sentences of ≥ 5 words, or relax the pass threshold for short targets
- Evaluate `medium` / a fine-tuned Arabic Whisper on a larger MSA test set
- Investigate a phoneme-level pronunciation model before claiming pronunciation feedback
