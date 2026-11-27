"""Reusable, lazily initialized Google Gemini client (google-genai SDK).

The API key is read from ``GEMINI_API_KEY`` (``.env`` is loaded via python-dotenv) and is never
logged or included in error messages. The model defaults to ``gemini-2.5-flash`` and can be
overridden with ``GEMINI_MODEL`` (or the existing ``DEFAULT_MODEL``) in ``.env``.
Importing this module does not require a key or network.
"""

from __future__ import annotations

import logging
import os
import time
from threading import Lock
from typing import Any, Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

GEMINI_MODEL = "gemini-2.5-flash"
# Tried in order when the configured model is retired for this key (HTTP 404) or overloaded
# (503/429). Override with GEMINI_FALLBACK_MODELS (comma-separated).
DEFAULT_FALLBACK_MODELS = ("gemini-3.5-flash", "gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.8-flash",
                           "gemini-3.5-flash-lite")
DEFAULT_TIMEOUT_SECONDS = float(os.getenv("GEMINI_REQUEST_TIMEOUT") or 10)  # per HTTP request
# Grading and lessons do not need long reasoning; "low" thinking answers several times faster.
# Models that reject the setting are retried without it. Set GEMINI_THINKING_LEVEL= to disable.
THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL", "low").strip().lower()
_no_thinking_config: set[str] = set()  # models that rejected thinking_config
_resolved_models: dict[str, str] = {}  # configured name -> model that actually answered
_retired: set[str] = set()             # models that returned 404 for this key

_client: Any = None
_client_lock = Lock()


class GeminiError(RuntimeError):
    """Base class for Gemini integration failures (message never contains the API key)."""


class GeminiUnavailableError(GeminiError):
    """No API key configured, or the SDK is not installed."""


class GeminiResponseError(GeminiError):
    """The API call failed, timed out, or returned an empty response."""


def configured_model() -> str:
    """Model name from GEMINI_MODEL / DEFAULT_MODEL, falling back to :data:`GEMINI_MODEL`."""
    load_dotenv()
    return (os.getenv("GEMINI_MODEL") or os.getenv("DEFAULT_MODEL") or GEMINI_MODEL).strip()


def fallback_models() -> list[str]:
    raw = os.getenv("GEMINI_FALLBACK_MODELS")
    if raw is None or not raw.strip():
        return list(DEFAULT_FALLBACK_MODELS)
    return [m.strip() for m in raw.split(",") if m.strip()]


def effective_model(model: Optional[str] = None) -> str:
    """The model that will actually be called: the configured one, or its recorded fallback."""
    name = model or configured_model()
    return _resolved_models.get(name, name)


def is_model_unavailable(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    text = str(exc).lower()
    return code == 404 or "not_found" in text or "no longer available" in text or "not found" in text


def get_gemini_client(*, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> Any:
    """Return a process-wide ``genai.Client``, creating it on first use."""
    global _client
    if _client is not None:
        return _client
    with _client_lock:
        if _client is not None:
            return _client
        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key or not api_key.strip():
            raise GeminiUnavailableError(
                "GEMINI_API_KEY is not set. Add it to .env to enable lesson generation; "
                "dataset loading, retrieval, and deterministic assessment work without it."
            )
        try:
            from google import genai
            from google.genai import types
        except ImportError as exc:  # pragma: no cover - dependency declared in requirements
            raise GeminiUnavailableError("google-genai is not installed (pip install google-genai).") from exc
        _client = genai.Client(
            api_key=api_key.strip(),
            http_options=types.HttpOptions(timeout=int(timeout_seconds * 1000)),
        )
        return _client


def reset_gemini_client() -> None:
    """Forget the cached client and model fallbacks (used by tests and after changing the key)."""
    global _client
    with _client_lock:
        _client = None
        _resolved_models.clear()
        _cooldown.clear()
        _retired.clear()
        _no_thinking_config.clear()
        global _busy_until
        _busy_until = 0.0


TRANSIENT_STATUS = {408, 429, 500, 502, 503, 504}
MAX_ATTEMPTS = 3
BACKOFF_SECONDS = 1.5
_sleep = time.sleep  # indirection so tests can run retries without waiting
OVERLOAD_COOLDOWN_SECONDS = int(os.getenv("GEMINI_OVERLOAD_COOLDOWN") or 600)
_cooldown: dict[str, float] = {}  # model -> monotonic time until which it is skipped
# A learner should never wait minutes for an answer: one call (all retries and fallbacks together)
# gets TIME_BUDGET seconds. When that runs out, Gemini is treated as busy for BUSY_SECONDS so the
# following calls (e.g. the Critic's second opinion) fail at once and the answer is held for review.
TIME_BUDGET_SECONDS = float(os.getenv("GEMINI_TIME_BUDGET") or 45)
BUSY_SECONDS = float(os.getenv("GEMINI_BUSY_SECONDS") or 120)
_busy_until = 0.0


def is_busy() -> bool:
    return time.monotonic() < _busy_until


def is_overloaded(exc: Exception) -> bool:
    """HTTP 503 (overloaded), 429 (rate limited), 504 (deadline) or a client timeout.

    Retrying the same model after any of these rarely helps within seconds, so the caller moves
    to the next model straight away instead of waiting out backoff on a busy one.
    """
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in (429, 503, 504):
        return True
    if "timeout" in type(exc).__name__.lower():
        return True
    text = str(exc).upper()
    return ("503" in text and "UNAVAILABLE" in text or "RESOURCE_EXHAUSTED" in text
            or "DEADLINE_EXCEEDED" in text or "TIMED OUT" in text)


def _rejects_thinking(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    return code == 400 and "thinking" in str(exc).lower()


def is_transient(exc: Exception) -> bool:
    """Rate limits, overloads, and network timeouts are worth retrying; other errors are not."""
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if isinstance(code, int) and code in TRANSIENT_STATUS:
        return True
    name = type(exc).__name__.lower()
    return any(marker in name for marker in ("timeout", "connect", "unavailable", "ratelimit",
                                             "resourceexhausted"))


def generate_text(prompt: str, *, system_instruction: str, client: Any = None,
                  model: Optional[str] = None, temperature: float = 0.4,
                  json_output: bool = True, max_attempts: Optional[int] = None,
                  usage: Optional[dict[str, Any]] = None) -> str:
    """Call ``models.generate_content`` and return non-empty response text.

    Transient failures (HTTP 408/429/5xx, timeouts, connection errors) and empty responses are
    retried with exponential backoff, at most ``max_attempts`` times (default
    :data:`MAX_ATTEMPTS`). Raises :class:`GeminiUnavailableError` without a key and
    :class:`GeminiResponseError` once the attempts are exhausted or on a permanent error.
    ``usage`` (optional dict) is filled with ``attempts`` and token counts when the API reports
    them.
    """
    global _busy_until
    if is_busy():
        raise GeminiResponseError("Gemini is busy (recent requests timed out); try again in a few minutes.")
    deadline = time.monotonic() + TIME_BUDGET_SECONDS
    client = client or get_gemini_client()
    requested = model or configured_model()
    preferred = effective_model(requested)
    ordered = list(dict.fromkeys([preferred, *fallback_models()]))
    # Never retry models that answered 404 for this key; models overloaded a moment ago go to
    # the back of the line (circuit breaker) instead of being dropped, so something is always left.
    usable = [m for m in ordered if m not in _retired] or ordered
    now = time.monotonic()
    candidates = [m for m in usable if _cooldown.get(m, 0.0) <= now] + \
        [m for m in usable if _cooldown.get(m, 0.0) > now]
    model = candidates[0]
    if model != preferred:
        logger.info("Gemini model %s is unavailable or cooling down; using %s", preferred, model)
    config: dict[str, Any] = {"system_instruction": system_instruction, "temperature": temperature}
    if json_output:
        config["response_mime_type"] = "application/json"
    attempts = max(1, max_attempts or MAX_ATTEMPTS)
    last_error: Optional[GeminiResponseError] = None
    attempt = 0
    while attempt < attempts:
        if attempt and time.monotonic() > deadline:
            _busy_until = time.monotonic() + BUSY_SECONDS
            logger.warning("Gemini time budget (%.0f s) used up; pausing calls for %.0f s",
                           TIME_BUDGET_SECONDS, BUSY_SECONDS)
            raise GeminiResponseError(f"Gemini did not answer within {TIME_BUDGET_SECONDS:.0f} s "
                                      "(service busy); the answer is kept for review.")
        attempt += 1
        if usage is not None:
            usage["attempts"] = attempt
        call_config = dict(config)
        if THINKING_LEVEL and model not in _no_thinking_config:
            call_config["thinking_config"] = {"thinking_level": THINKING_LEVEL}
        try:
            response = client.models.generate_content(model=model, contents=prompt, config=call_config)
        except GeminiError:
            raise
        except Exception as exc:  # SDK APIError, httpx timeouts, connection errors, ...
            if "thinking_config" in call_config and _rejects_thinking(exc):
                _no_thinking_config.add(model)  # this model has no such thinking level: ask without it
                attempt -= 1
                continue
            logger.warning("Gemini request failed (attempt %d/%d): %s", attempt, attempts,
                           type(exc).__name__)
            last_error = GeminiResponseError(
                f"Gemini request to {model} failed ({type(exc).__name__}): {_safe(exc)}")
            last_error.__cause__ = exc
            if is_model_unavailable(exc) and model in candidates and candidates.index(model) + 1 < len(candidates):
                # The model is retired for this key: remember that and switch to the next fallback.
                _retired.add(model)
                model = candidates[candidates.index(model) + 1]
                logger.warning("Gemini model unavailable; falling back to %s", model)
                _resolved_models[requested] = model
                continue
            if not is_transient(exc):
                raise last_error from exc
            position = candidates.index(model) if model in candidates else -1
            if is_overloaded(exc) and 0 <= position < len(candidates) - 1:
                # Overloaded (503/429): retrying the same model rarely helps within seconds.
                # Put it on cooldown and move to the next candidate straight away.
                _cooldown[model] = time.monotonic() + OVERLOAD_COOLDOWN_SECONDS
                model = candidates[position + 1]
                logger.warning("Gemini model overloaded; switching to %s for %d s", model,
                               OVERLOAD_COOLDOWN_SECONDS)
                attempts = max(attempts, attempt + 1)
                continue
            if attempt == attempts:
                position = candidates.index(model) if model in candidates else -1
                if 0 <= position < len(candidates) - 1:
                    # Still overloaded after every retry: try the next candidate model once more.
                    model = candidates[position + 1]
                    logger.warning("Gemini model still unavailable; trying %s", model)
                    attempts = attempt + max(1, max_attempts or MAX_ATTEMPTS)
                    continue
                raise last_error from exc
            _sleep(BACKOFF_SECONDS * (2 ** (attempt - 1)))
            continue
        text: Optional[str] = getattr(response, "text", None)
        if text and text.strip():
            metadata = getattr(response, "usage_metadata", None)
            if usage is not None:
                usage["model"] = model
                if metadata is not None:
                    usage["prompt_tokens"] = getattr(metadata, "prompt_token_count", None)
                    usage["output_tokens"] = getattr(metadata, "candidates_token_count", None)
            return text
        last_error = GeminiResponseError("Gemini returned an empty response.")
        if attempt < attempts:
            _sleep(BACKOFF_SECONDS * (2 ** (attempt - 1)))
    assert last_error is not None
    raise last_error


def _safe(exc: Exception) -> str:
    """Exception text with any configured API key redacted."""
    message = str(exc)[:300]
    key = os.getenv("GEMINI_API_KEY")
    return message.replace(key, "***") if key else message
