"""Request-scoped context (request id, route, caller) shared with monitoring.

A small ASGI middleware puts a fresh dict into a ``ContextVar`` for each request. Dependencies fill
in the caller after authentication by mutating that dict, which works across FastAPI's thread pool
(the worker thread receives a copy of the context that still points at the same dict). Monitoring
reads it to attach ``user_id`` / ``learner_id`` / ``request_id`` to events without the agents
having to pass them around.
"""

from __future__ import annotations

import uuid
from contextvars import ContextVar
from typing import Any, Optional

_current: ContextVar[Optional[dict[str, Any]]] = ContextVar("faseeh_request_context", default=None)


def get() -> dict[str, Any]:
    return _current.get() or {}


def update(**values: Any) -> None:
    current = _current.get()
    if current is not None:
        current.update(values)


class RequestContextMiddleware:
    """Pure ASGI middleware (no response buffering) that opens a context per HTTP request."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        token = _current.set({"request_id": uuid.uuid4().hex[:16], "method": scope.get("method"),
                              "route": scope.get("path")})
        try:
            await self.app(scope, receive, send)
        finally:
            _current.reset(token)
