"""Recorded-answer speed: parallel phoneme recognition, early transcript, no repeated model loads."""

import threading
import time

import pytest

from app.speech import pronunciation
from app.speech.recognition import recognise_recording, transcript_listener
from app.speech.stt import MockSTT, STTError, STTUnavailable

WAV = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x00" * 4000


class SlowSTT(MockSTT):
    def __init__(self, text: str, delay: float) -> None:
        super().__init__(text)
        self.delay = delay

    def transcribe(self, data, filename=None):
        time.sleep(self.delay)
        return super().transcribe(data, filename)


def _phonemes_on(monkeypatch, recognise):
    monkeypatch.setattr(pronunciation, "model_available", lambda: (True, "test"))
    monkeypatch.setattr(pronunciation, "recognise", recognise)


def test_phonemes_run_in_parallel_with_whisper(monkeypatch):
    def slow_phonemes(data):
        time.sleep(0.4)
        return ["k", "a"]

    _phonemes_on(monkeypatch, slow_phonemes)
    started = time.perf_counter()
    transcription, asr = recognise_recording(SlowSTT("كتاب", 0.4), WAV, "a.wav", "read_aloud")
    elapsed = time.perf_counter() - started
    assert transcription.text == "كتاب" and asr["phonemes"] == ["k", "a"] and "segments" not in asr
    assert elapsed < 0.7, f"models ran one after the other ({elapsed:.2f}s)"


def test_phonemes_only_for_pronunciation_tasks(monkeypatch):
    called = []
    _phonemes_on(monkeypatch, lambda data: called.append(1) or ["x"])
    _, asr = recognise_recording(MockSTT("مرحبا"), WAV, "a.wav", "scenario")
    assert called == [] and "phonemes" not in asr


def test_phonemes_skipped_when_model_unusable(monkeypatch):
    monkeypatch.setattr(pronunciation, "model_available", lambda: (False, "off"))
    _, asr = recognise_recording(MockSTT("مرحبا"), WAV, "a.wav", "read_aloud")
    assert "phonemes" not in asr


def test_transcript_is_announced_before_grading(monkeypatch):
    heard = []
    token = transcript_listener.set(heard.append)
    try:
        recognise_recording(MockSTT("صباح الخير"), WAV, "a.wav", "read_aloud")
    finally:
        transcript_listener.reset(token)
    assert heard == ["صباح الخير"]


def test_a_broken_listener_never_breaks_recognition():
    def broken(text):
        raise RuntimeError("client went away")

    token = transcript_listener.set(broken)
    try:
        transcription, _ = recognise_recording(MockSTT("نعم"), WAV, "a.wav", None)
    finally:
        transcript_listener.reset(token)
    assert transcription.text == "نعم"


def test_recognition_errors_are_raised_unchanged():
    class Off(MockSTT):
        def available(self):
            return False, "switched off"

    with pytest.raises(STTUnavailable):
        recognise_recording(Off(""), WAV, "a.wav", None)
    with pytest.raises(STTError):
        recognise_recording(MockSTT("x"), b"x" * 3000, "a.txt", None)


def test_failed_phoneme_model_load_is_not_retried_on_every_answer(monkeypatch):
    attempts = []

    def failing_init(self):
        attempts.append(1)
        raise OSError("weights missing")

    monkeypatch.setattr(pronunciation.PhonemeRecognizer, "__init__", failing_init)
    monkeypatch.setattr(pronunciation.PhonemeRecognizer, "_instance", None)
    monkeypatch.setattr(pronunciation.PhonemeRecognizer, "_failed_until", 0.0)
    monkeypatch.setattr(pronunciation, "model_available", lambda: (True, "test"))
    assert pronunciation.recognise(WAV) is None
    assert pronunciation.recognise(WAV) is None
    assert pronunciation.recognise(WAV) is None
    assert attempts == [1], "each answer retried the slow model load"


def test_phoneme_model_leaves_cores_for_whisper(monkeypatch):
    monkeypatch.delenv("PRONUNCIATION_CPU_THREADS", raising=False)
    monkeypatch.delenv("WHISPER_CPU_THREADS", raising=False)
    monkeypatch.setattr(pronunciation.os, "cpu_count", lambda: 20)
    assert pronunciation.cpu_threads() == 10  # 20 cores - 8 for Whisper - 2 for the server
    monkeypatch.setattr(pronunciation.os, "cpu_count", lambda: 4)
    assert pronunciation.cpu_threads() == 2  # never fewer than 2
    monkeypatch.setenv("PRONUNCIATION_CPU_THREADS", "6")
    assert pronunciation.cpu_threads() == 6


def test_phoneme_preload_respects_switches(monkeypatch):
    monkeypatch.setenv("PRONUNCIATION_PRELOAD", "false")
    assert pronunciation.preload_in_background() is None
    monkeypatch.setenv("PRONUNCIATION_PRELOAD", "true")
    monkeypatch.setenv("PRONUNCIATION_ENABLED", "false")  # also the test default
    assert pronunciation.preload_in_background() is None


def test_phoneme_preload_never_downloads(monkeypatch):
    monkeypatch.setenv("PRONUNCIATION_PRELOAD", "true")
    monkeypatch.setattr(pronunciation, "model_available", lambda: (True, "test"))
    monkeypatch.setattr(pronunciation, "model_is_cached", lambda: False)
    monkeypatch.setattr(pronunciation.PhonemeRecognizer, "_instance", None)
    assert pronunciation.preload_in_background() is None


def test_phoneme_preload_loads_on_a_background_thread(monkeypatch):
    loaded = threading.Event()
    monkeypatch.setenv("PRONUNCIATION_PRELOAD", "true")
    monkeypatch.setattr(pronunciation, "model_available", lambda: (True, "test"))
    monkeypatch.setattr(pronunciation, "model_is_cached", lambda: True)
    monkeypatch.setattr(pronunciation.PhonemeRecognizer, "_instance", None)
    monkeypatch.setattr(pronunciation.PhonemeRecognizer, "get", classmethod(lambda cls: loaded.set()))
    thread = pronunciation.preload_in_background()
    assert thread is not None and thread.daemon
    thread.join(2)
    assert loaded.is_set()
