"""Text-to-speech providers (separate from speech recognition).

The initial provider is the browser's Web Speech API: the server returns a *synthesis request*
(text, language, rate) and the client speaks it with an Arabic voice when one is installed,
falling back to a visible notice otherwise. The interface leaves room for a server-side provider
that returns audio bytes.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from app.config import get_settings
from app.services.arabic_text import contains_arabic, display_text

MIN_RATE, MAX_RATE, DEFAULT_RATE = 0.5, 1.5, 0.9
MAX_TTS_CHARS = 1200


class TTSError(ValueError):
    """Invalid synthesis request (message safe to show)."""


@dataclass
class SynthesisRequest:
    text: str
    language: str = "ar"
    rate: float = DEFAULT_RATE
    provider: str = "browser"
    mode: str = "client"            # "client": the browser synthesises; "server": audio_url is set
    audio_url: Optional[str] = None
    fallback_notice: str = ("If no Arabic voice is installed on this device, the text is shown "
                            "instead of being spoken.")
    voice_hints: list[str] = field(default_factory=lambda: ["ar-SA", "ar-EG", "ar"])

    def as_dict(self) -> dict[str, Any]:
        return {"text": self.text, "language": self.language, "rate": self.rate,
                "provider": self.provider, "mode": self.mode, "audio_url": self.audio_url,
                "fallback_notice": self.fallback_notice, "voice_hints": self.voice_hints}


class TextToSpeech(ABC):
    name = "abstract"

    @abstractmethod
    def synthesize(self, text: str, *, rate: float = DEFAULT_RATE) -> SynthesisRequest: ...

    def available(self) -> tuple[bool, str]:
        return True, self.name


class BrowserTTS(TextToSpeech):
    name = "browser"

    def synthesize(self, text: str, *, rate: float = DEFAULT_RATE) -> SynthesisRequest:
        clean = display_text(text)
        if not clean:
            raise TTSError("Nothing to speak: the text is empty.")
        if len(clean) > MAX_TTS_CHARS:
            raise TTSError(f"Text is longer than {MAX_TTS_CHARS} characters.")
        if not contains_arabic(clean):
            raise TTSError("Text-to-speech is configured for Arabic text only.")
        rate = min(MAX_RATE, max(MIN_RATE, float(rate)))
        return SynthesisRequest(text=clean, rate=rate, provider=self.name)

    def available(self) -> tuple[bool, str]:
        return True, "browser Web Speech API (synthesis happens on the learner's device)"


_override: Optional[TextToSpeech] = None


def set_tts(service: Optional[TextToSpeech]) -> None:
    global _override
    _override = service


def get_tts() -> TextToSpeech:
    if _override is not None:
        return _override
    provider = get_settings().tts_provider
    if provider != "browser":
        raise TTSError(f"Unknown TEXT_TO_SPEECH_PROVIDER '{provider}'. Supported: browser.")
    return BrowserTTS()


def tts_status() -> dict[str, Any]:
    try:
        service = get_tts()
    except TTSError as exc:
        return {"provider": get_settings().tts_provider, "available": False, "detail": str(exc)}
    usable, reason = service.available()
    return {"provider": service.name, "available": usable, "detail": reason}
