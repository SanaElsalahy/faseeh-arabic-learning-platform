"""Future speech interfaces. No recognition or pronunciation scoring is implemented."""

from abc import ABC, abstractmethod


class SpeechRecognizer(ABC):
    @abstractmethod
    def transcribe(self, audio_reference: str) -> str:
        raise NotImplementedError


class PronunciationAssessor(ABC):
    @abstractmethod
    def assess_pronunciation(self, audio_reference: str, expected_text: str) -> dict:
        raise NotImplementedError
