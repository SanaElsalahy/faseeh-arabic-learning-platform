# Speech architecture

Speech recognition (STT) and speech generation (TTS) are separate services. Azure is not used.

## Speech-to-text (`app/speech/stt.py`)

| Setting | Default | Notes |
|---|---|---|
| `SPEECH_TO_TEXT_PROVIDER` | `faster_whisper` | also `openai` (optional, needs `OPENAI_API_KEY`, model `gpt-4o-transcribe`) or `mock` |
| `WHISPER_MODEL` | `small` | downloaded once from Hugging Face (`Systran/faster-whisper-small`, ~480 MB) |
| `WHISPER_DEVICE` | `cpu` | CUDA not required |
| `WHISPER_COMPUTE_TYPE` | `int8` | |
| `MAX_AUDIO_BYTES` | 15 MB | |

Pipeline: validate (non-empty, ≥ 1 KB, ≤ limit, format by magic bytes: WAV, MP3, OGG/Opus, WebM,
FLAC, M4A) → write a temp file → `model.transcribe(language="ar", beam_size=5, vad_filter=True)` →
delete the temp file → `Transcription` (text, language probability, duration, segment log-probs,
processing time). The model is loaded once per process (thread-safe cache). Missing dependency or
a failed model download raises `STTUnavailable` (HTTP 503); undecodable audio raises `STTError`
(HTTP 400). Raw audio is never stored.

**Dependency note.** faster-whisper 1.2.1 calls `av.open(..., metadata_errors=...)`, which PyAV 19
removed. `requirements.txt` pins `av>=15,<19` (PyAV 18.1.0 verified). Browser recordings (WebM/Opus)
are decoded by PyAV's bundled FFmpeg.

### Measured (live, CPU, `small`, int8)

Five Nahw.ai clips (human MSA speech, 3–5 s): processing 3.3–3.7 s per clip; WER 0.00, 0.00, 0.00,
0.33, 0.50 against the undiacritized reference (errors: «الصباحي» for «الصباح», «إنصغيرة» for
«صغيرة»). `python -m app.evaluation.run --live` repeats this on 10 clips and writes the numbers to
`docs/reports/benchmark_live.md`.

## Speaking assessment (`app/agents/speaking_agent.py`)

| Dimension | Status | How |
|---|---|---|
| Transcript accuracy vs target (read aloud / repeat) | implemented | WER/CER on the speech profile; pass ≤ 0.25; missing and extra words reported |
| Task completion (scenario) | implemented with LLM | rubric, expected elements; Critic-checked |
| Grammar, vocabulary (scenario) | implemented with LLM | rubric on the transcript; CAMeL lexical stats as evidence |
| Fluency | approximate | words per minute when audio duration is known; otherwise reported as not measured |
| **Pronunciation** | **not implemented** | requires phonetic/acoustic analysis; every speaking result lists it under `not_measured` |

A recognised word list says whether Whisper understood the learner — evidence of intelligibility,
not a pronunciation score.

## Text-to-speech (`app/speech/tts.py`)

`TEXT_TO_SPEECH_PROVIDER=browser`: `GET /speech/tts?text=…&rate=…` validates Arabic text (≤ 1200
chars), clamps rate to 0.5–1.5 and returns a synthesis request. The client (`frontend/src/components/Media.tsx`,
Streamlit `tts_button`) picks an `ar-SA` / `ar-EG` / `ar` voice, speaks with play/stop, and shows a
fallback notice when the device has no Arabic voice. The `TextToSpeech` interface allows a
server-side provider returning `audio_url` later.

## Listening

Listening plays approved audio: human recordings (`/audio/nahwai/*.wav`, served with path-traversal
protection) or browser TTS of approved BAREC text (`audio_kind = tts`). Whisper is not used. The
transcript and translation are hidden from the activity and returned only after the answer.
