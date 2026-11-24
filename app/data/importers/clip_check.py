"""Check that a recording says exactly its transcript (no partial transcripts, no garbled readings).

Whisper transcribes the clip and the result is compared with the transcript using the speaking
comparison (:func:`app.speech.metrics.compare_transcripts` with ``lenient=True``, which ignores
spelling-only differences). A clip passes when

* the word error rate is at most :data:`MAX_WER` (wrong or unclear pronunciation fails), and
* the recording does not contain clearly more or fewer words than the transcript
  (:data:`LENGTH_RATIO`), which catches transcripts that cover only part of the speech.

Results are stored in ``manifests/clip_review.json`` (committed), keyed by record id, so the
check runs once per clip and later imports reproduce the same decisions without Whisper.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Optional

from app.config import CONTENT_ROOT
from app.speech.metrics import compare_transcripts

REVIEW_FILE = CONTENT_ROOT / "manifests" / "clip_review.json"
MAX_WER = 0.25
LENGTH_RATIO = (0.8, 1.25)
MIN_CLARITY = 0.55

_lock = threading.Lock()
_model = None
_reviews: Optional[dict[str, Any]] = None


def _load() -> dict[str, Any]:
    global _reviews
    if _reviews is None:
        _reviews = json.loads(REVIEW_FILE.read_text(encoding="utf-8"))["clips"] if REVIEW_FILE.is_file() else {}
    return _reviews


def save() -> None:
    if _reviews is None:
        return
    payload = {"method": "faster-whisper small (beam 5) vs transcript, speaking comparison (spelling-tolerant)",
               "thresholds": {"max_wer": MAX_WER, "length_ratio": list(LENGTH_RATIO), "min_clarity": MIN_CLARITY},
               "clips": dict(sorted(_reviews.items()))}
    REVIEW_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")


def _whisper():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel
        _model = WhisperModel("small", device="cpu", compute_type="int8")
    return _model


def check(record_id: str, mp3: Path, transcript: str, *, allow_compute: bool = True) -> Optional[dict[str, Any]]:
    """Review entry for a clip (cached). ``None`` when not reviewed yet and computing is not allowed."""
    reviews = _load()
    if record_id in reviews:
        return reviews[record_id]
    if not allow_compute:
        return None
    try:
        model = _whisper()
    except Exception:  # Whisper not installed: cannot check, do not block the import
        return None
    with _lock:
        segments, _ = model.transcribe(str(mp3), language="ar", beam_size=5, word_timestamps=True, vad_filter=False)
        words = [w for seg in segments for w in (seg.words or [])]
    heard = " ".join(w.word.strip() for w in words).strip()
    comparison = compare_transcripts(transcript, heard, lenient=True)
    ratio = comparison.hypothesis_words / max(1, comparison.reference_words)
    clarity = round(float(sum(float(w.probability) for w in words) / len(words)), 3) if words else 0.0
    ok = (comparison.wer <= MAX_WER and LENGTH_RATIO[0] <= ratio <= LENGTH_RATIO[1] and clarity >= MIN_CLARITY)
    entry = {"ok": bool(ok), "wer": round(float(comparison.wer), 3), "length_ratio": round(float(ratio), 2),
             "clarity": clarity, "heard": heard[:400]}
    reviews[record_id] = entry
    if len(reviews) % 10 == 0:
        save()  # keep progress if the import stops part-way
    return entry
