"""A stalled Gemini must never keep a learner waiting: one call has a time budget, then calls pause."""

import time

import pytest

from app.integrations import gemini_client


class _Busy503(Exception):
    code = 503


class _SlowFailingClient:
    def __init__(self):
        self.calls = 0
        self.models = self

    def generate_content(self, **kwargs):
        self.calls += 1
        time.sleep(0.05)
        raise _Busy503("503 UNAVAILABLE")


def test_time_budget_then_immediate_failure(monkeypatch):
    gemini_client.reset_gemini_client()
    monkeypatch.setattr(gemini_client, "TIME_BUDGET_SECONDS", 0.1)
    monkeypatch.setattr(gemini_client, "BUSY_SECONDS", 60)
    client = _SlowFailingClient()
    started = time.monotonic()
    with pytest.raises(gemini_client.GeminiResponseError):
        gemini_client.generate_text("hi", system_instruction="x", client=client, model="m1", max_attempts=50)
    assert time.monotonic() - started < 2, "the budget did not stop the retries"
    assert gemini_client.is_busy()
    calls = client.calls
    with pytest.raises(gemini_client.GeminiResponseError, match="busy"):
        gemini_client.generate_text("hi", system_instruction="x", client=client, model="m1")
    assert client.calls == calls, "a busy Gemini must not be called again"
    gemini_client.reset_gemini_client()
    assert not gemini_client.is_busy()
