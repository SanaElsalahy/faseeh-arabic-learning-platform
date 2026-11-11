"""Reusable, lazily initialized Google Gemini client (google-genai SDK).

The API key is read from ``GEMINI_API_KEY`` (``.env`` is loaded via python-dotenv) and is never
logged or included in error messages. The model defaults to ``gemini-2.5-flash`` and can be
overridden with ``GEMINI_MODEL`` (or the existing ``DEFAULT_MODEL``) in ``.env``.
Importing this module does not require a key or network.
"""

from __future__ import annotations

import logging
import os
from threading import Lock
from typing import Any, Optional

from dotenv import load_dotenv

logger = logging.getLogger(__name__)

GEMINI_MODEL = "gemini-2.5-flash"
DEFAULT_TIMEOUT_SECONDS = 60.0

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
    """Forget the cached client (used by tests and after changing the key)."""
    global _client
    with _client_lock:
        _client = None


def generate_text(prompt: str, *, system_instruction: str, client: Any = None,
                  model: Optional[str] = None, temperature: float = 0.4,
                  json_output: bool = True) -> str:
    """Call ``models.generate_content`` and return non-empty response text.

    Raises :class:`GeminiUnavailableError` without a key and :class:`GeminiResponseError` for API
    errors, timeouts, or empty output.
    """
    client = client or get_gemini_client()
    model = model or configured_model()
    config: dict[str, Any] = {"system_instruction": system_instruction, "temperature": temperature}
    if json_output:
        config["response_mime_type"] = "application/json"
    try:
        response = client.models.generate_content(model=model, contents=prompt, config=config)
    except GeminiError:
        raise
    except Exception as exc:  # SDK APIError, httpx timeouts, connection errors, ...
        logger.warning("Gemini request failed: %s", type(exc).__name__)
        raise GeminiResponseError(
            f"Gemini request to {model} failed ({type(exc).__name__}): {_safe(exc)}") from exc
    text: Optional[str] = getattr(response, "text", None)
    if not text or not text.strip():
        raise GeminiResponseError("Gemini returned an empty response.")
    return text


def _safe(exc: Exception) -> str:
    """Exception text with any configured API key redacted."""
    message = str(exc)[:300]
    key = os.getenv("GEMINI_API_KEY")
    return message.replace(key, "***") if key else message
