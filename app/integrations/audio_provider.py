"""Future audio asset provider contract. No audio generation or playback is implemented."""

from abc import ABC, abstractmethod


class AudioProvider(ABC):
    @abstractmethod
    def get_audio_reference(self, text: str, level: str) -> str:
        """Return a playable audio reference from a configured provider."""
        raise NotImplementedError


class UnconfiguredAudioProvider(AudioProvider):
    def get_audio_reference(self, text: str, level: str) -> str:
        raise NotImplementedError("Configure a recorded-audio or TTS provider first.")
