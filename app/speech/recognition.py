"""One recorded answer -> transcript (+ heard phonemes), shared by the practice graph and placement.

Speed matters here because the learner is waiting:

* For read-aloud and repeat tasks, the phoneme model (pronunciation) runs on a worker thread *at the
  same time* as Whisper instead of after it. Both libraries release the GIL while they compute, so
  the two models overlap (measured on a 17 s recording: 6.4 s one after the other, 4.8 s together).
* As soon as Whisper's text is ready it is announced to whoever is listening (``transcript_listener``),
  so the API can show the learner what was heard while grading continues.

Nothing about accuracy changes: the same models, settings and audio are used.
"""

from __future__ import annotations

import contextvars
import json
import logging
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Optional

from app.speech import pronunciation
from app.speech.pronunciation import PRONUNCIATION_TASKS
from app.speech.stt import SpeechToText, STTUnavailable, Transcription

logger = logging.getLogger(__name__)

# Called with the transcript text as soon as it is known (set per request by the streaming API).
transcript_listener: contextvars.ContextVar[Optional[Callable[[str], None]]] = contextvars.ContextVar(
    "transcript_listener", default=None)

_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="phonemes")


def _announce(text: str) -> None:
    listener = transcript_listener.get()
    if listener is None:
        return
    try:
        listener(text)
    except Exception as exc:  # noqa: BLE001 - a broken listener must never break grading
        logger.warning("Transcript listener failed: %s", type(exc).__name__)


def recognise_recording(stt: SpeechToText, data: bytes, filename: Optional[str],
                        task: Optional[str]) -> tuple[Transcription, dict[str, Any]]:
    """Transcribe ``data`` and, for pronunciation tasks, recognise its phonemes in parallel.

    Returns the transcription and a JSON-safe ``asr`` dict (no segments; ``phonemes`` when heard).
    Raises STTUnavailable / STTError exactly as ``stt.transcribe`` does.
    """
    usable, reason = stt.available()
    if not usable:
        raise STTUnavailable(f"Speech recognition is not available: {reason}")
    phonemes_job: Optional[Future] = None
    if task in PRONUNCIATION_TASKS and pronunciation.model_available()[0]:
        phonemes_job = _executor.submit(pronunciation.recognise, data)
    transcription = stt.transcribe(data, filename)
    _announce(transcription.text)
    asr = transcription.as_dict()
    asr.pop("segments", None)
    if phonemes_job is not None:
        phonemes = phonemes_job.result()  # recognise() never raises; None when the model is unusable
        if phonemes is not None:
            asr["phonemes"] = phonemes
    # Plain JSON types only: the graph checkpointer cannot serialise numpy scalars from speech models.
    asr = json.loads(json.dumps(asr, default=lambda value: value.item() if hasattr(value, "item") else str(value)))
    return transcription, asr
