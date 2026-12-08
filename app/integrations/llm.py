"""Provider-neutral LLM service used by the agents and the Critic.

Agents never talk to Gemini directly for structured tasks: they ask this service for a response
validated against a Pydantic model. That keeps the multi-agent graph testable without a network
(:class:`MockLLM`) and makes "no LLM available" an ordinary, handled state (:class:`NullLLM`).

Provider selection (``LLM_PROVIDER``): ``gemini`` (default; needs ``GEMINI_API_KEY``),
``claude`` (needs ``ANTHROPIC_API_KEY``), ``mock`` (deterministic canned answers) or ``off``.
:func:`build_llm` builds any provider by name for the evaluation suite's model comparison.
"""

from __future__ import annotations

import json
import os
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
        return gemini_client.effective_model(self._model)

    def available(self) -> bool:
        return self._client is not None or get_settings().gemini_key_present

    def generate_json(self, prompt: str, schema: type[T], *, system: str,
                      temperature: float = 0.2) -> T:
        full_prompt = schema_prompt(prompt, schema)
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


ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2023-06-01"
DEFAULT_CLAUDE_MODEL = "claude-sonnet-5-5"


def schema_prompt(prompt: str, schema: type[BaseModel]) -> str:
    """The prompt plus the JSON Schema the answer must validate against (same text for every provider)."""
    shape = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    return (f"{prompt}\n\nReturn ONE JSON object that validates against this JSON "
            f"Schema. No prose, no code fences.\n{shape}")


class ClaudeLLM(LLMService):
    """Claude through Anthropic's Messages API (plain HTTPS with httpx; no extra dependency).

    Used by the evaluation suite to compare models and as an independent judge. The key comes
    from ``ANTHROPIC_API_KEY`` and is sent only in the request header: it is never logged,
    stored or included in error messages.
    """

    RETRY_STATUS = {408, 429, 500, 502, 503, 504, 529}

    def __init__(self, model: Optional[str] = None, *, client: Any = None, max_attempts: int = 3,
                 timeout: float = 60.0, max_tokens: int = 2048) -> None:
        get_settings()  # loads .env
        self.model = model or os.getenv("CLAUDE_MODEL") or DEFAULT_CLAUDE_MODEL
        self._client = client          # an httpx.Client in tests (MockTransport)
        self._max_attempts = max(1, max_attempts)
        self._timeout = timeout
        self._max_tokens = max_tokens
        self.usage = LLMUsage()

    @property
    def name(self) -> str:  # type: ignore[override]
        return self.model

    @staticmethod
    def _key() -> str:
        return (os.getenv("ANTHROPIC_API_KEY") or "").strip()

    def available(self) -> bool:
        return self._client is not None or bool(self._key())

    def _post(self, body: dict[str, Any]) -> Any:
        import httpx
        headers = {"x-api-key": self._key(), "anthropic-version": ANTHROPIC_VERSION,
                   "content-type": "application/json"}
        if self._client is not None:
            return self._client.post(ANTHROPIC_URL, headers=headers, json=body, timeout=self._timeout)
        return httpx.post(ANTHROPIC_URL, headers=headers, json=body, timeout=self._timeout)

    def _complete(self, prompt: str, system: str, temperature: Optional[float]) -> str:
        body: dict[str, Any] = {"model": self.model, "max_tokens": self._max_tokens, "system": system,
                                "messages": [{"role": "user", "content": prompt}]}
        if temperature is not None:
            body["temperature"] = temperature
        last = ""
        for attempt in range(1, self._max_attempts + 1):
            try:
                response = self._post(body)
            except Exception as exc:  # network error, timeout
                last = type(exc).__name__
                if attempt < self._max_attempts:
                    self.usage.retries += 1
                    time.sleep(min(8.0, 1.5 * attempt))
                    continue
                raise LLMError(f"Claude request failed ({last}).") from None
            status = response.status_code
            if status == 200:
                data = response.json()
                usage = data.get("usage") or {}
                self.usage.prompt_tokens += int(usage.get("input_tokens") or 0)
                self.usage.output_tokens += int(usage.get("output_tokens") or 0)
                text = "".join(part.get("text", "") for part in data.get("content", [])
                               if part.get("type") == "text")
                if not text.strip():
                    raise LLMError("Claude returned an empty response.")
                return text
            detail = ""
            try:
                detail = str((response.json().get("error") or {}).get("message") or "")[:200]
            except Exception:  # noqa: BLE001 - body is not JSON
                pass
            if status == 400 and "temperature" in detail.lower() and "temperature" in body:
                body.pop("temperature")  # some models fix the sampling settings
                continue
            if status in (401, 403):
                raise LLMUnavailable(f"Claude rejected the API key (HTTP {status}).")
            if status in self.RETRY_STATUS and attempt < self._max_attempts:
                self.usage.retries += 1
                time.sleep(min(8.0, 1.5 * attempt))
                last = f"HTTP {status}"
                continue
            raise LLMError(f"Claude request failed (HTTP {status}): {detail}")
        raise LLMError(f"Claude request failed ({last}).")

    def generate_json(self, prompt: str, schema: type[T], *, system: str,
                      temperature: float = 0.2) -> T:
        if not self.available():
            raise LLMUnavailable("ANTHROPIC_API_KEY is not set")
        started = time.perf_counter()
        self.usage.calls += 1
        try:
            last: Optional[Exception] = None
            for _ in range(2):  # one extra round trip when the text does not fit the schema
                text = self._complete(schema_prompt(prompt, schema), system, temperature)
                try:
                    return schema.model_validate(parse_json_object(text))
                except (ValueError, ValidationError) as exc:
                    last = exc
                    self.usage.retries += 1
            raise LLMError(f"Claude output did not match {schema.__name__}: {str(last)[:200]}")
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
    if settings.llm_provider == "claude":
        claude = _shared.setdefault("claude", ClaudeLLM())
        return claude if claude.available() else NullLLM("ANTHROPIC_API_KEY is not set")
    if not settings.gemini_key_present:
        return NullLLM("GEMINI_API_KEY is not set")
    return _shared.setdefault("gemini", GeminiLLM())


def build_llm(spec: str) -> LLMService:
    """An LLM from a short spec, for evaluation runs that compare models side by side.

    ``gemini`` / ``gemini:<model>`` (default model from settings), ``claude`` / ``claude:<model>``
    (default ``CLAUDE_MODEL`` or :data:`DEFAULT_CLAUDE_MODEL`), ``mock``, ``off``. A provider without
    its API key gives a :class:`NullLLM` whose reason says which key is missing.
    """
    provider, _, model = spec.strip().partition(":")
    provider = provider.lower()
    if provider == "gemini":
        if not get_settings().gemini_key_present:
            return NullLLM("GEMINI_API_KEY is not set")
        return GeminiLLM(model=model or None)
    if provider == "claude":
        claude = ClaudeLLM(model=model or None)
        return claude if claude.available() else NullLLM("ANTHROPIC_API_KEY is not set")
    if provider == "mock":
        return MockLLM()
    if provider == "off":
        return NullLLM("LLM switched off")
    raise ValueError(f"Unknown LLM spec '{spec}' (use gemini, gemini:<model>, claude, claude:<model>)")
