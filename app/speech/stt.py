"""Speech-to-text providers.

* :class:`FasterWhisperSTT` - local, CPU-friendly Arabic transcription (default). The model is
  loaded once per process; download failures and missing dependencies become
  :class:`STTUnavailable` instead of crashes.
* :class:`OpenAISTT` - optional hosted transcription (``OPENAI_API_KEY``), never required.
* :class:`MockSTT` - deterministic transcripts for tests and offline demos.

Audio is validated (format by magic bytes, size) before any model is touched. Whisper gives
text only: nothing here scores pronunciation.

Latency: loading the Whisper model takes several seconds, so :func:`preload_stt_in_background`
loads it when the app starts instead of on the learner's first recording. Audio is decoded from
memory (no temporary file) and CTranslate2 uses the available cores (up to eight).
"""

from __future__ import annotations

import io
import logging
import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from app.config import get_settings

logger = logging.getLogger(__name__)

LANGUAGE = "ar"
MIN_AUDIO_BYTES = 1024
SUPPORTED_FORMATS = {"wav", "mp3", "ogg", "webm", "flac", "m4a", "mp4"}


class STTError(RuntimeError):
    """Invalid audio or a transcription failure (message safe to show)."""


class STTUnavailable(STTError):
    """The provider cannot run here (missing dependency, model download failed, no key)."""


@dataclass
class Transcription:
    text: str
    provider: str
    model: str
    language: str = LANGUAGE
    language_probability: Optional[float] = None
    duration_seconds: Optional[float] = None
    avg_logprob: Optional[float] = None
    segments: list[dict[str, Any]] = field(default_factory=list)
    processing_seconds: float = 0.0
    audio_format: Optional[str] = None
    warnings: list[str] = field(default_factory=list)
    words: list[dict[str, Any]] = field(default_factory=list)  # word, probability, start, end

    def as_dict(self) -> dict[str, Any]:
        return {"text": self.text, "provider": self.provider, "model": self.model, "words": self.words,
                "language": self.language, "language_probability": self.language_probability,
                "duration_seconds": self.duration_seconds, "avg_logprob": self.avg_logprob,
                "segments": self.segments, "processing_seconds": round(self.processing_seconds, 2),
                "audio_format": self.audio_format, "warnings": self.warnings}


# ---------------------------------------------------------------------- validation

def detect_format(data: bytes, filename: Optional[str] = None) -> Optional[str]:
    head = data[:16]
    if head.startswith(b"RIFF") and data[8:12] == b"WAVE":
        return "wav"
    if head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "mp3"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"\x1aE\xdf\xa3"):
        return "webm"
    if head.startswith(b"fLaC"):
        return "flac"
    if data[4:8] == b"ftyp":
        return "m4a"
    if filename:
        suffix = Path(filename).suffix.lower().lstrip(".")
        if suffix in SUPPORTED_FORMATS:
            return suffix
    return None


def validate_audio(data: bytes, filename: Optional[str] = None, *,
                   max_bytes: Optional[int] = None) -> str:
    """Return the detected format or raise :class:`STTError` with a clear message."""
    limit = max_bytes or get_settings().max_audio_bytes
    if not data:
        raise STTError("No audio data was received.")
    if len(data) < MIN_AUDIO_BYTES:
        raise STTError("The audio file is empty or too short to contain speech.")
    if len(data) > limit:
        raise STTError(f"The audio file is larger than the {limit // (1024 * 1024)} MB limit.")
    fmt = detect_format(data, filename)
    if fmt is None:
        raise STTError("Unsupported audio format. Use WAV, MP3, OGG/Opus, WebM, FLAC or M4A.")
    return fmt


# ---------------------------------------------------------------------- providers

class SpeechToText(ABC):
    name = "abstract"

    @abstractmethod
    def available(self) -> tuple[bool, str]:
        """(usable here?, human-readable reason)."""

    @abstractmethod
    def transcribe(self, data: bytes, filename: Optional[str] = None) -> Transcription: ...


class MockSTT(SpeechToText):
    """Returns a fixed transcript (or one chosen per call) without touching the audio."""

    name = "mock"

    def __init__(self, transcript: str = "", *, responder: Any = None) -> None:
        self.transcript = transcript
        self.responder = responder
        self.calls: list[dict[str, Any]] = []

    def available(self) -> tuple[bool, str]:
        return True, "mock provider"

    def transcribe(self, data: bytes, filename: Optional[str] = None) -> Transcription:
        fmt = validate_audio(data, filename)
        self.calls.append({"bytes": len(data), "filename": filename, "format": fmt})
        text = self.responder(data) if self.responder else self.transcript
        return Transcription(text=text, provider=self.name, model="mock", audio_format=fmt,
                             duration_seconds=round(len(data) / 32000, 2))


class FasterWhisperSTT(SpeechToText):
    name = "faster_whisper"
    _lock = threading.Lock()
    _models: dict[tuple[str, str, str], Any] = {}

    def __init__(self, model_size: Optional[str] = None, device: Optional[str] = None,
                 compute_type: Optional[str] = None, beam_size: Optional[int] = None,
                 cpu_threads: Optional[int] = None) -> None:
        settings = get_settings()
        self.model_size = model_size or settings.whisper_model
        self.device = device or settings.whisper_device
        self.compute_type = compute_type or settings.whisper_compute_type
        self.beam_size = beam_size or settings.whisper_beam_size
        threads = cpu_threads if cpu_threads is not None else settings.whisper_cpu_threads
        # faster-whisper defaults to 4 threads; use the machine's cores instead (capped at 8,
        # leaving one for the web server).
        self.cpu_threads = threads or max(1, min(8, (os.cpu_count() or 4) - 1))

    def available(self) -> tuple[bool, str]:
        try:
            import faster_whisper  # noqa: F401
        except ImportError:
            return False, "faster-whisper is not installed (pip install faster-whisper)"
        return True, f"faster-whisper {self.model_size} on {self.device} ({self.compute_type})"

    @classmethod
    def is_loaded(cls) -> bool:
        return bool(cls._models)

    @classmethod
    def model_is_cached(cls, model_size: str) -> bool:
        """True when the CTranslate2 weights are already on disk (no download needed)."""
        candidates = [Path(os.getenv("HF_HOME") or Path.home() / ".cache" / "huggingface") / "hub"]
        for root in candidates:
            if any(root.glob(f"models--Systran--faster-whisper-{model_size}*")):
                return True
        return False

    def _model(self) -> Any:
        key = (self.model_size, self.device, self.compute_type)
        with self._lock:
            model = self._models.get(key)
            if model is not None:
                return model
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:
                raise STTUnavailable("faster-whisper is not installed (pip install faster-whisper).") from exc
            try:
                model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type,
                                     cpu_threads=self.cpu_threads if self.device == "cpu" else 0)
            except Exception as exc:  # download failure, unsupported compute type, ...
                raise STTUnavailable(
                    f"Could not load Whisper model '{self.model_size}' ({type(exc).__name__}). "
                    "Check the network for the first download, or set WHISPER_MODEL to a cached size."
                ) from exc
            self._models[key] = model
            return model

    def transcribe(self, data: bytes, filename: Optional[str] = None) -> Transcription:
        fmt = validate_audio(data, filename)
        model = self._model()
        started = time.perf_counter()
        try:
            # Decoded straight from memory (PyAV reads the file-like object), so no temporary
            # file is written and deleted. VAD trims silence, so less audio is decoded.
            segments_iter, info = model.transcribe(io.BytesIO(data), language=LANGUAGE,
                                                   beam_size=self.beam_size, vad_filter=True,
                                                   word_timestamps=True)
            # float(...) everywhere: faster-whisper returns numpy scalars, which the graph
            # checkpointer (msgpack) cannot serialise.
            segments = [{"start": round(float(s.start), 2), "end": round(float(s.end), 2),
                         "text": s.text.strip(), "avg_logprob": round(float(s.avg_logprob), 3),
                         # Per-word recognition probability: how sure Whisper was about each
                         # word. An intelligibility hint, NOT a pronunciation score.
                         "words": [{"word": w.word.strip(), "probability": round(float(w.probability), 3),
                                    "start": round(float(w.start), 2), "end": round(float(w.end), 2)}
                                   for w in (s.words or []) if w.word.strip()]}
                        for s in segments_iter]
        except Exception as exc:
            raise STTError(f"Transcription failed ({type(exc).__name__}): the audio could not be decoded.") from exc
        text = " ".join(s["text"] for s in segments if s["text"]).strip()
        warnings = [] if text else ["No speech was detected in the recording."]
        logprobs = [s["avg_logprob"] for s in segments]
        words = [w for s in segments for w in s.get("words", [])]
        return Transcription(
            words=words,
            text=text, provider=self.name, model=self.model_size, language=info.language,
            language_probability=round(float(info.language_probability), 3),
            duration_seconds=round(float(info.duration), 2),
            avg_logprob=round(sum(logprobs) / len(logprobs), 3) if logprobs else None,
            segments=segments, processing_seconds=time.perf_counter() - started,
            audio_format=fmt, warnings=warnings)


class OpenAISTT(SpeechToText):
    """Optional hosted transcription through OpenAI's audio endpoint (``gpt-4o-transcribe``)."""

    name = "openai"

    def __init__(self, model: Optional[str] = None) -> None:
        self.model = model or os.getenv("OPENAI_STT_MODEL") or "gpt-4o-transcribe"

    def available(self) -> tuple[bool, str]:
        if not get_settings().openai_key_present:
            return False, "OPENAI_API_KEY is not set"
        return True, f"OpenAI {self.model}"

    def transcribe(self, data: bytes, filename: Optional[str] = None) -> Transcription:
        fmt = validate_audio(data, filename)
        key = os.getenv("OPENAI_API_KEY", "").strip()
        if not key:
            raise STTUnavailable("OPENAI_API_KEY is not set.")
        import httpx
        started = time.perf_counter()
        try:
            response = httpx.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                files={"file": (filename or f"audio.{fmt}", io.BytesIO(data))},
                data={"model": self.model, "language": LANGUAGE}, timeout=120)
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:
            raise STTError(f"Hosted transcription failed ({type(exc).__name__}).") from exc
        return Transcription(text=(payload.get("text") or "").strip(), provider=self.name,
                             model=self.model, processing_seconds=time.perf_counter() - started,
                             audio_format=fmt)


_override: Optional[SpeechToText] = None


def set_stt(service: Optional[SpeechToText]) -> None:
    global _override
    _override = service


def get_stt() -> SpeechToText:
    if _override is not None:
        return _override
    provider = get_settings().stt_provider
    if provider == "mock":
        return MockSTT("")
    if provider == "openai":
        return OpenAISTT()
    return FasterWhisperSTT()


def stt_status() -> dict[str, Any]:
    service = get_stt()
    usable, reason = service.available()
    status = {"provider": service.name, "available": usable, "detail": reason}
    if isinstance(service, FasterWhisperSTT):
        status["model_cached"] = FasterWhisperSTT.model_is_cached(service.model_size)
        status["model_loaded"] = FasterWhisperSTT.is_loaded()
        status["beam_size"] = service.beam_size
        status["cpu_threads"] = service.cpu_threads
    return status


_preload_started = False
_preload_guard = threading.Lock()


def preload_stt_in_background() -> bool:
    """Load the local Whisper model on a daemon thread so the first recording is not delayed.

    Returns True when a preload was started. Does nothing for other providers, when the model is
    not on disk yet (no surprise download of several hundred MB at start-up), when it is already
    loaded, or when disabled with ``WHISPER_PRELOAD=false``.
    """
    global _preload_started
    settings = get_settings()
    service = get_stt()
    if not settings.whisper_preload or not isinstance(service, FasterWhisperSTT):
        return False
    if FasterWhisperSTT.is_loaded() or not service.available()[0] \
            or not FasterWhisperSTT.model_is_cached(service.model_size):
        return False
    with _preload_guard:
        if _preload_started:
            return False
        _preload_started = True

    def load() -> None:
        started = time.perf_counter()
        try:
            service._model()
            logger.info("Whisper model %s loaded in %.1fs", service.model_size, time.perf_counter() - started)
        except STTError as exc:  # raised again, with details, on the first real request
            logger.warning("Whisper preload failed: %s", exc)

    threading.Thread(target=load, name="whisper-preload", daemon=True).start()
    return True
