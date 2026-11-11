"""Provider-neutral LLM service used by the agents and the Critic.

Agents never talk to Gemini directly for structured tasks: they ask this service for a response
validated against a Pydantic model. That keeps the multi-agent graph testable without a network
(:class:`MockLLM`) and makes "no LLM available" an ordinary, handled state (:class:`NullLLM`).

Provider selection (``LLM_PROVIDER``): ``gemini`` (default; needs ``GEMINI_API_KEY``),
``mock`` (deterministic canned answers) or ``off``.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.integrations import gemini_client
from app.integrations.gemini_client import GeminiError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """The LLM call failed or returned output that does not match the requested schema."""


class LLMUnavailable(LLMError):
    """No LLM is configured (missing key, provider off)."""


@dataclass
class LLMUsage:
    calls: int = 0
    failures: int = 0
    retries: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {"calls": self.calls, "failures": self.failures, "retries": self.retries,
                "prompt_tokens": self.prompt_tokens, "output_tokens": self.output_tokens,
                "seconds": round(self.seconds, 2)}


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse model output as a JSON object, tolerating Markdown code fences."""
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip())
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


class LLMService:
    """Interface. ``name`` is recorded in results so reports show what produced a judgement."""

    name = "none"
    usage: LLMUsage

    def available(self) -> bool:
        return False

    def generate_json(self, prompt: str, schema: type[T], *, system: str,
                      temperature: float = 0.2) -> T:
        raise LLMUnavailable("No LLM provider is configured.")


class NullLLM(LLMService):
    def __init__(self, reason: str = "LLM provider is off") -> None:
        self.reason = reason
        self.usage = LLMUsage()

    def generate_json(self, prompt: str, schema: type[T], *, system: str,
                      temperature: float = 0.2) -> T:
        raise LLMUnavailable(self.reason)


class GeminiLLM(LLMService):
    """Gemini through the official google-genai SDK, with validation and bounded retries."""

    def __init__(self, client: Any = None, model: Optional[str] = None,
                 max_attempts: Optional[int] = None) -> None:
        self._client = client
        self._model = model
        self._max_attempts = max_attempts or get_settings().llm_max_retries
        self.usage = LLMUsage()

    @property
    def name(self) -> str:  # type: ignore[override]
        return self._model or gemini_client.configured_model()

    def available(self) -> bool:
        return self._client is not None or get_settings().gemini_key_present

    def generate_json(self, prompt: str, schema: type[T], *, system: str,
                      temperature: float = 0.2) -> T:
        shape = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        full_prompt = (f"{prompt}\n\nReturn ONE JSON object that validates against this JSON "
                       f"Schema. No prose, no code fences.\n{shape}")
        started = time.perf_counter()
        self.usage.calls += 1
        stats: dict[str, Any] = {}
        try:
            # One extra round trip is allowed when the text is not valid for the schema.
            last: Optional[Exception] = None
            for _ in range(2):
                text = gemini_client.generate_text(
                    full_prompt, system_instruction=system, client=self._client,
                    model=self._model, temperature=temperature,
                    max_attempts=self._max_attempts, usage=stats)
                self.usage.retries += max(0, int(stats.get("attempts", 1)) - 1)
                self.usage.prompt_tokens += int(stats.get("prompt_tokens") or 0)
                self.usage.output_tokens += int(stats.get("output_tokens") or 0)
                try:
                    return schema.model_validate(parse_json_object(text))
                except (ValueError, ValidationError) as exc:
                    last = exc
                    self.usage.retries += 1
            raise LLMError(f"Gemini output did not match {schema.__name__}: {str(last)[:200]}")
        except gemini_client.GeminiUnavailableError as exc:
            self.usage.failures += 1
            raise LLMUnavailable(str(exc)) from exc
        except GeminiError as exc:
            self.usage.failures += 1
            raise LLMError(str(exc)) from exc
        except LLMError:
            self.usage.failures += 1
            raise
        finally:
            self.usage.seconds += time.perf_counter() - started


class MockLLM(LLMService):
    """Deterministic stand-in for tests and offline demos.

    ``responders`` maps a schema class name to either a dict (returned as-is) or a callable
    ``(prompt) -> dict``. Unknown schemas raise :class:`LLMError`, so a test can never pass by
    accident on an answer it did not define.
    """

    name = "mock-llm"

    def __init__(self, responders: Optional[dict[str, Any]] = None) -> None:
        self.responders: dict[str, Any] = dict(responders or {})
        self.calls: list[dict[str, Any]] = []
        self.usage = LLMUsage()

    def available(self) -> bool:
        return True

    def generate_json(self, prompt: str, schema: type[T], *, system: str,
                      temperature: float = 0.2) -> T:
        self.usage.calls += 1
        self.calls.append({"schema": schema.__name__, "prompt": prompt, "system": system})
        responder = self.responders.get(schema.__name__)
        if responder is None:
            self.usage.failures += 1
            raise LLMError(f"MockLLM has no response defined for {schema.__name__}")
        payload = responder(prompt) if callable(responder) else responder
        if isinstance(payload, Exception):
            self.usage.failures += 1
            raise payload
        try:
            return schema.model_validate(payload)
        except ValidationError as exc:
            self.usage.failures += 1
            raise LLMError(f"mock output did not match {schema.__name__}: {exc}") from exc


_override: Optional[LLMService] = None
_shared: dict[str, LLMService] = {}


def set_llm(service: Optional[LLMService]) -> None:
    """Install (or clear, with ``None``) a process-wide LLM, e.g. a :class:`MockLLM` in tests."""
    global _override
    _override = service


def get_llm() -> LLMService:
    if _override is not None:
        return _override
    settings = get_settings()
    if settings.llm_provider == "off":
        return NullLLM("LLM_PROVIDER=off")
    if settings.llm_provider == "mock":
        return _shared.setdefault("mock", MockLLM())
    if not settings.gemini_key_present:
        return NullLLM("GEMINI_API_KEY is not set")
    return _shared.setdefault("gemini", GeminiLLM())
