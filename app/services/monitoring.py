"""Persistent AI and application monitoring (``agent_events`` and ``app_logs``).

Three entry points, all of which swallow their own failures so monitoring can never break a
learning session or a request:

- :func:`graph_run`: context manager used by the Supervisor around every LangGraph run. It writes a
  ``graph_start`` event, then turns the run's trace into ``routing`` / ``agent`` / ``critic``
  events and a ``graph_end`` summary (or an ``error`` event). Agent logic and routing are untouched:
  this only reads the trace the graph already produces.
- :class:`DatabaseLogHandler`: a ``logging.Handler`` that stores WARNING and above in ``app_logs``.
- :func:`record_api_event`: used by the API middleware for 5xx responses, unhandled exceptions and
  security-relevant refusals (403 / 429).

Everything stored passes :func:`redact`: secret-looking keys are replaced, API keys / bearer tokens
inside text are masked, and long text is truncated. Learner answers are not copied into events.
Retention (``MONITORING_RETENTION_DAYS`` and row caps) only ever deletes monitoring rows.
"""

from __future__ import annotations

import logging
import re
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterator, Optional

from app.auth import context
from app.config import get_monitoring_settings

logger = logging.getLogger(__name__)

MAX_TEXT = 500
SECRET_KEY = re.compile(r"pass(word)?|secret|token|api[_-]?key|developer[_-]?key|authori[sz]ation|cookie|"
                        r"credential|hash|^key$", re.IGNORECASE)
SECRET_TEXT = [
    (re.compile(r"AIza[0-9A-Za-z_\-]{20,}"), "[redacted-api-key]"),          # Google / Gemini keys
    (re.compile(r"sk-[0-9A-Za-z_\-]{16,}"), "[redacted-api-key]"),           # OpenAI-style keys
    (re.compile(r"(?i)bearer\s+[0-9A-Za-z._\-]+"), "Bearer [redacted]"),
    (re.compile(r"(?i)(faseeh_(?:dev_)?session=)[^;\s]+"), r"\1[redacted]"),
    (re.compile(r"\$argon2[a-z]*\$[^\s\"']+"), "[redacted-hash]"),
    (re.compile(r"(?i)((?:password|developer_key|api_key|token)\s*[=:]\s*)[^\s,;&]+"), r"\1[redacted]"),
]
# Trace fields that may hold learner text or bulky objects; never stored.
DROP_KEYS = {"answer", "transcript", "audio_bytes", "feedback", "presented_feedback", "text", "prompt"}

_write_count = 0
_count_lock = threading.Lock()
PURGE_EVERY = 200


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def redact_text(text: str) -> str:
    for pattern, replacement in SECRET_TEXT:
        text = pattern.sub(replacement, text)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "…"


def redact(value: Any, depth: int = 0) -> Any:
    """JSON-safe copy of ``value`` with secrets removed and text truncated."""
    if depth > 6:
        return "…"
    if isinstance(value, dict):
        out = {}
        for key, item in list(value.items())[:50]:
            name = str(key)
            if name in DROP_KEYS:
                continue
            out[name] = "[redacted]" if SECRET_KEY.search(name) else redact(item, depth + 1)
        return out
    if isinstance(value, (list, tuple, set)):
        return [redact(item, depth + 1) for item in list(value)[:50]]
    if isinstance(value, str):
        return redact_text(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if hasattr(value, "value") and isinstance(getattr(value, "value"), str):  # enums
        return value.value
    return redact_text(str(value))


def _enabled(repo: Any) -> bool:
    return repo is not None and hasattr(repo, "record_agent_events") and get_monitoring_settings().enabled


def maybe_purge(repo: Any, *, force: bool = False) -> Optional[dict[str, int]]:
    """Apply retention every ``PURGE_EVERY`` writes (or now, with ``force``)."""
    global _write_count
    with _count_lock:
        _write_count += 1
        due = force or _write_count % PURGE_EVERY == 0
    if not due or not _enabled(repo):
        return None
    settings = get_monitoring_settings()
    try:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=settings.retention_days)).isoformat()
        return repo.purge_monitoring(older_than=cutoff, max_agent_events=settings.max_agent_events,
                                     max_app_logs=settings.max_app_logs)
    except Exception:  # noqa: BLE001 - retention must never break the caller
        logger.debug("monitoring retention failed", exc_info=True)
        return None


# ---------------------------------------------------------------------- agent events

ROUTING_NODES = {"understand_request", "choose_skill"}
SKILL_NODES = {"select_activity", "resolve_activity", "assess"}
NODE_AGENT = {"transcribe": "speech", "update_progress": "progress", "recommend": "progress",
              "load_learner": "supervisor", "finalize": "supervisor"}


def _base(run: dict[str, Any]) -> dict[str, Any]:
    return {"run_id": run["run_id"], "flow": run["flow"], "learner_id": run.get("learner_id"),
            "user_id": run.get("user_id"), "created_at": _now()}


def events_from_trace(run: dict[str, Any], trace: list[dict[str, Any]], output: Optional[dict[str, Any]],
                      error: Optional[BaseException]) -> list[dict[str, Any]]:
    """Turn one run's trace into stored events (pure function; tested directly)."""
    events: list[dict[str, Any]] = []
    started = run["started"]
    clock = started
    routed_to: Optional[str] = None
    critic_decision: Optional[str] = None
    failed_node: Optional[str] = None
    activity = (output or {}).get("activity")
    activity_id = getattr(activity, "activity_id", None) or (output or {}).get("activity_id")
    for step in trace or []:
        node = str(step.get("node", "unknown"))
        ms = float(step.get("ms") or 0.0)
        step_start = clock
        clock = clock + timedelta(milliseconds=ms)
        detail = redact({k: v for k, v in step.items() if k not in {"node", "ms"}})
        status = "error" if step.get("error") else "ok"
        if status == "error":
            failed_node = failed_node or node
        event = {**_base(run), "node": node, "status": status, "started_at": step_start.isoformat(),
                 "ended_at": clock.isoformat(), "duration_ms": ms, "detail": detail,
                 "error": redact_text(str(step["error"])) if step.get("error") else None}
        if node in ROUTING_NODES:
            if step.get("skill"):
                routed_to = str(step.get("skill"))
            event.update(event_type="routing", agent="supervisor", routed_to=step.get("skill"))
        elif node == "critic":
            critic_decision = str(step.get("decision")) if step.get("decision") else critic_decision
            event.update(event_type="critic", agent="critic", critic_decision=step.get("decision"),
                         revisions=(output or {}).get("revisions"),
                         detail={**detail, "activity_id": activity_id,
                                 "failed_checks": detail.get("checks"),
                                 "reviewed_by": detail.get("reviewed_by")})
        else:
            agent = step.get("agent") if node in SKILL_NODES else NODE_AGENT.get(node, "supervisor")
            if node in SKILL_NODES and step.get("agent"):
                routed_to = routed_to or str(step.get("agent"))
            event.update(event_type="agent", agent=agent)
        events.append(event)
    ended = datetime.now(timezone.utc)
    duration = round((time.perf_counter() - run["perf"]) * 1000, 1)
    if error is not None or (output or {}).get("error"):
        message = redact_text(f"{type(error).__name__}: {error}" if error is not None else str(output.get("error")))
        events.append({**_base(run), "event_type": "error", "node": failed_node, "agent": None,
                       "status": "error", "started_at": started.isoformat(), "ended_at": ended.isoformat(),
                       "duration_ms": duration, "error": message,
                       "detail": {"error_kind": (output or {}).get("error_kind")}})
    events.append({**_base(run), "event_type": "graph_end", "node": None, "agent": "supervisor",
                   "routed_to": routed_to, "status": "error" if error is not None or (output or {}).get("error") else "ok",
                   "started_at": started.isoformat(), "ended_at": ended.isoformat(), "duration_ms": duration,
                   "critic_decision": critic_decision, "revisions": (output or {}).get("revisions"),
                   "detail": {"steps": len(trace or []), "activity_id": activity_id,
                              "approved": (output or {}).get("approved")},
                   "error": redact_text(f"{type(error).__name__}: {error}") if error is not None else None})
    return events


class _Run:
    def __init__(self) -> None:
        self.output: Optional[dict[str, Any]] = None


@contextmanager
def graph_run(repo: Any, flow: str, learner_id: Optional[str]) -> Iterator[_Run]:
    """Record one Supervisor graph run. Use ``handle.output = output`` after ``graph.invoke``."""
    handle = _Run()
    if not _enabled(repo):
        yield handle
        return
    ctx = context.get()
    run = {"run_id": uuid.uuid4().hex, "flow": flow, "learner_id": learner_id, "user_id": ctx.get("user_id"),
           "started": datetime.now(timezone.utc), "perf": time.perf_counter()}
    try:
        repo.record_agent_events([{**_base(run), "event_type": "graph_start", "agent": "supervisor",
                                   "status": "started", "started_at": run["started"].isoformat(),
                                   "detail": {"request_id": ctx.get("request_id")}}])
    except Exception:  # noqa: BLE001
        logger.debug("monitoring: graph_start not stored", exc_info=True)
    error: Optional[BaseException] = None
    try:
        yield handle
    except BaseException as exc:
        error = exc
        raise
    finally:
        try:
            output = handle.output or {}
            repo.record_agent_events(events_from_trace(run, output.get("trace", []), output, error))
            maybe_purge(repo)
        except Exception:  # noqa: BLE001 - monitoring failures never reach the learner
            logger.debug("monitoring: run events not stored", exc_info=True)


# ---------------------------------------------------------------------- application logs

_guard = threading.local()


class DatabaseLogHandler(logging.Handler):
    """Stores WARNING+ records in ``app_logs``. Never logs (no loops) and never raises."""

    IGNORED_PREFIXES = ("app.services.monitoring", "sqlite3")

    def __init__(self, repo_provider: Callable[[], Any]) -> None:
        super().__init__(level=logging.WARNING)
        self.repo_provider = repo_provider

    def emit(self, record: logging.LogRecord) -> None:
        if getattr(_guard, "active", False) or record.name.startswith(self.IGNORED_PREFIXES):
            return
        _guard.active = True
        try:
            repo = self.repo_provider()
            if not _enabled(repo):
                return
            ctx = context.get()
            error = None
            if record.exc_info and record.exc_info[1] is not None:
                error = redact_text(f"{type(record.exc_info[1]).__name__}: {record.exc_info[1]}")
            repo.record_app_log({
                "created_at": _now(), "level": record.levelname, "logger": record.name[:120],
                "event_type": "agent" if record.name.startswith("app.agents") else "backend",
                "method": ctx.get("method"), "route": ctx.get("route"), "request_id": ctx.get("request_id"),
                "learner_id": ctx.get("learner_id"), "message": redact_text(record.getMessage()), "error": error,
                "metadata": {"module": record.module, "line": record.lineno}})
            maybe_purge(repo)
        except Exception:  # noqa: BLE001 - a failing log store must not break logging
            pass
        finally:
            _guard.active = False


def install_log_handler(repo_provider: Callable[[], Any]) -> DatabaseLogHandler:
    """Attach the handler to the root logger once (idempotent)."""
    root = logging.getLogger()
    for handler in root.handlers:
        if isinstance(handler, DatabaseLogHandler):
            handler.repo_provider = repo_provider
            return handler
    handler = DatabaseLogHandler(repo_provider)
    root.addHandler(handler)
    return handler


def record_api_event(repo: Any, *, level: str, event_type: str, method: str, route: str, status: Optional[int],
                     message: str, error: Optional[str] = None, metadata: Optional[dict[str, Any]] = None) -> None:
    if getattr(_guard, "active", False) or not _enabled(repo):
        return
    _guard.active = True
    try:
        ctx = context.get()
        repo.record_app_log({"created_at": _now(), "level": level, "logger": "api", "event_type": event_type,
                             "method": method, "route": route[:300], "status": status,
                             "request_id": ctx.get("request_id"), "learner_id": ctx.get("learner_id"),
                             "message": redact_text(message), "error": redact_text(error) if error else None,
                             "metadata": redact(metadata or {})})
        maybe_purge(repo)
    except Exception:  # noqa: BLE001
        pass
    finally:
        _guard.active = False
