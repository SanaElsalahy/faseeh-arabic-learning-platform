"""Faseeh FastAPI backend: learner endpoints, content, speech and system status.

Access control (Stage 2): every learner route requires a signed-in session and checks that the
``{learner_id}`` in the path is the caller's own record (``learner_access``); placement routes check
that the placement session belongs to the caller (``placement_access``); content and speech routes
require any signed-in session; ``/system/status`` and ``/dev/*`` require a verified developer
session. ``/health`` stays public. Every state-changing request must carry ``X-Faseeh-Request: 1``
from an allowed origin (``csrf_guard``). See docs/architecture/authentication.md.
"""

from __future__ import annotations

import asyncio
import contextvars
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.agents.graph import graph_definition
from app.api.auth_routes import router as auth_router
from app.api.dev_routes import router as dev_router
from app.agents.supervisor import Supervisor, SupervisorError
from app.auth.context import RequestContextMiddleware
from app.auth.bootstrap import ensure_developers_from_env
from app.auth.deps import Principal, learner_access, placement_access, require_developer, require_user
from app.auth.security import CSRF_HEADER, enforce_csrf
from app.config import get_auth_settings, get_settings, public_status
from app.content.store import get_content_store
from app.database.repository import SqliteLearnerRepository
from app.schemas.requests import (ActivityRequest, LearningRequest, LevelRequest, PlacementAnswer,
                                  SubmissionRequest)
from app.schemas.responses import (HIDDEN_ACTIVITY_FIELDS, Activity, LearnerProfile, ProgressResponse,
                                   Skill)
from app.services import arabic_nlp, monitoring
from app.services.arabic_input import requires_arabic_answer, validate_arabic_answer
from app.speech import pronunciation
from app.speech.recognition import transcript_listener
from app.speech.stt import STTError, STTUnavailable, get_stt, preload_stt_in_background, stt_status
from app.speech.tts import TTSError, get_tts, tts_status

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the Whisper and phoneme models in the background so the first spoken answer is not
    # delayed by them (the phoneme model alone takes about 10 s to load on CPU).
    preload_stt_in_background()
    pronunciation.preload_in_background()
    # Apply monitoring retention once at start-up (it also runs every few hundred writes).
    monitoring.maybe_purge(current_repository(), force=True)
    # Developer accounts from .env (DEVELOPERS=name:key,...), if configured.
    try:
        if current_repository() is not None:
            ensure_developers_from_env(current_repository())
    except Exception as exc:  # noqa: BLE001 - never block start-up on this convenience
        logger.warning("Developer account from .env not set up: %s", type(exc).__name__)
    yield


def csrf_guard(request: Request) -> None:
    """Global dependency: state-changing requests need the custom header and an allowed origin."""
    enforce_csrf(request)


app = FastAPI(title="Faseeh Arabic Learning Platform API", version="0.4.0", lifespan=lifespan,
              dependencies=[Depends(csrf_guard)])


def build_supervisor() -> Supervisor:
    settings = get_settings()
    try:
        repository = SqliteLearnerRepository(settings.database_path)
    except Exception as exc:  # noqa: BLE001 - keep serving rather than refuse to start
        # In-memory SQLite keeps accounts and isolation working, but nothing survives a restart.
        logger.error("Learner database unavailable (%s: %s); using a temporary in-memory database.",
                     type(exc).__name__, exc)
        repository = SqliteLearnerRepository(":memory:")
    return Supervisor(repository=repository)


supervisor = build_supervisor()


def current_repository():
    """The running Supervisor's repository (read at call time, so tests can swap the Supervisor)."""
    return getattr(getattr(supervisor, "memory", None), "repository", None)


monitoring.install_log_handler(current_repository)


class ApiMonitorMiddleware:
    """Stores 5xx responses, unhandled exceptions and security refusals (403/429) in app_logs.

    Records the method, the path (never the query string, which can carry learner text) and the
    status only: no bodies, headers or cookies.
    """

    def __init__(self, app_: Any) -> None:
        self.app = app_

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        status: dict[str, int] = {}

        async def send_wrapper(message: dict) -> None:
            if message.get("type") == "http.response.start":
                status["code"] = int(message.get("status", 0))
            await send(message)

        method, path = scope.get("method", ""), scope.get("path", "")
        try:
            await self.app(scope, receive, send_wrapper)
        except Exception as exc:
            monitoring.record_api_event(current_repository(), level="ERROR", event_type="api", method=method,
                                        route=path, status=500, message="Unhandled exception",
                                        error=f"{type(exc).__name__}: {exc}")
            raise
        code = status.get("code", 0)
        if code >= 500:
            monitoring.record_api_event(current_repository(), level="ERROR", event_type="api", method=method,
                                        route=path, status=code, message=f"API error {code}")
        elif code in (403, 429):
            monitoring.record_api_event(current_repository(), level="WARNING", event_type="security",
                                        method=method, route=path, status=code,
                                        message="Request refused" if code == 403 else "Rate limited")


# Starlette runs the last-added middleware first: CORS (outermost) -> request context -> monitor.
app.add_middleware(ApiMonitorMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    # Credentialed requests need an explicit list: local Vite dev/preview origins plus CORS_ORIGINS /
    # ALLOWED_ORIGINS. In production the frontend calls /api on its own origin, so CORS is not used.
    allow_origins=list(get_auth_settings().allowed_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", CSRF_HEADER],
)
app.include_router(auth_router)
app.include_router(dev_router)


def public_activity(activity: Activity) -> dict:
    return activity.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS)


def checked_answer(activity_id: str, text: Optional[str]) -> Optional[str]:
    """Arabic-only gate before grading, for answers that must be written in Arabic.

    Returns the text with answer-box formatting markers removed (grading sees plain Arabic), or
    raises 422 with a stable ``arabic_only_*`` code. Empty answers and unknown activities pass
    through unchanged so the existing "no answer" feedback and 404 handling still apply.
    """
    if text is None or not text.strip():
        return text
    activity = supervisor.find_activity(activity_id)
    if activity is None or not requires_arabic_answer(activity):
        return text
    check = validate_arabic_answer(text)
    if not check.ok:
        raise HTTPException(status_code=422, detail=check.as_detail())
    return check.plain_text


def _run(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown activity") from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except STTUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except STTError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SupervisorError as exc:
        status = {"not_found": 404, "invalid_input": 400, "unavailable": 503}.get(exc.kind, 500)
        raise HTTPException(status_code=status, detail=str(exc)) from exc


def _ndjson(event: dict) -> bytes:
    return (json.dumps(event, ensure_ascii=False) + "\n").encode("utf-8")


def _stream_recording_job(job) -> StreamingResponse:
    """Run a recorded-answer job on a worker thread and stream its progress as NDJSON lines.

    Events, one JSON object per line:
      {"event": "received"}                   - the upload arrived; recognition is starting
      {"event": "transcript", "text": "..."}  - what was heard, as soon as Whisper finishes
      {"event": "result", "data": {...}}      - the same body the non-streaming route returns
      {"event": "error", "status": 4xx/5xx, "detail": ...}
    The learner sees what they said a few seconds before grading (and any AI scoring) finishes.
    """
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event: Optional[dict]) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    def work() -> None:
        token = transcript_listener.set(lambda text: emit({"event": "transcript", "text": text}))
        try:
            emit({"event": "result", "data": jsonable_encoder(job())})
        except HTTPException as exc:
            emit({"event": "error", "status": exc.status_code, "detail": jsonable_encoder(exc.detail)})
        except Exception as exc:  # noqa: BLE001 - reported to the client instead of a broken stream
            logger.error("Recorded answer failed: %s: %s", type(exc).__name__, exc)
            emit({"event": "error", "status": 500,
                  "detail": "Something went wrong while processing your recording."})
        finally:
            transcript_listener.reset(token)
            emit(None)

    async def body():
        yield _ndjson({"event": "received"})
        # copy_context keeps the request context (request id, route) for logs written by the job.
        task = loop.run_in_executor(None, contextvars.copy_context().run, work)
        while (event := await queue.get()) is not None:
            yield _ndjson(event)
        await task

    # X-Accel-Buffering: nginx must pass each line on immediately instead of buffering the response.
    return StreamingResponse(body(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------------- system

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/system/status")
def system_status(_: Principal = Depends(require_developer)) -> dict[str, Any]:
    store = get_content_store()
    stats = store.stats()
    repo = supervisor.memory.repository
    return {
        "config": public_status(),
        "agents": {skill.value: type(agent).__name__ for skill, agent in supervisor.agents.items()},
        "graph": graph_definition(),
        "content": {"total_records": stats["total_records"], "per_skill": stats["per_skill"],
                    "coverage": stats["coverage"], "coverage_gaps": stats["coverage_gaps"],
                    "load_issues": stats["load_issues"][:10]},
        "database": repo.summary() if repo is not None else {"backend": "memory"},
        "speech": {"stt": stt_status(), "tts": tts_status()},
        "nlp": arabic_nlp.status(),
    }


# ---------------------------------------------------------------------- learners

@app.get("/learners/{learner_id}/profile", response_model=LearnerProfile)
def profile(learner_id: str, _: Principal = Depends(learner_access)) -> dict:
    state = supervisor.get_state(learner_id)
    return {"learner_id": learner_id, "level": state.level, "mastery": state.mastery,
            "vocabulary": state.vocabulary, "recurring_weaknesses": state.recurring_weaknesses(),
            "level_source": state.level_source, "grammar": state.grammar}


@app.put("/learners/{learner_id}/level")
def set_level(learner_id: str, request: LevelRequest, _: Principal = Depends(learner_access)) -> dict:
    state = supervisor.set_level(learner_id, request.level)
    return {"learner_id": learner_id, "level": state.level, "level_source": state.level_source,
            "mastery": state.mastery}


@app.get("/learners/{learner_id}/progress", response_model=ProgressResponse)
def progress(learner_id: str, _: Principal = Depends(learner_access)) -> dict:
    state = supervisor.get_state(learner_id)
    approved_attempts = [entry for entry in state.history if entry.get("approved")]
    completed_by_skill = {skill: sum(1 for entry in approved_attempts if entry.get("skill") == skill.value)
                          for skill in Skill}
    summary = supervisor.summary(learner_id)
    return {"learner_id": learner_id, "level": state.level, "mastery": state.mastery,
            "activities_completed": len(approved_attempts),
            "activities_completed_by_skill": completed_by_skill,
            "recent_history": state.history[-20:], "due_vocabulary_reviews": state.due_vocabulary(),
            "recurring_weaknesses": state.recurring_weaknesses(),
            "skill_levels": summary["skill_levels"], "accuracy_by_skill": summary["accuracy_by_skill"],
            "grammar_weaknesses": summary["grammar_weaknesses"], "pending_review": summary["pending_review"],
            "vocabulary_summary": summary["vocabulary"], "level_source": state.level_source}


@app.get("/learners/{learner_id}/recommendations")
def recommendations(learner_id: str, _: Principal = Depends(learner_access)) -> dict:
    return {"learner_id": learner_id, "recommendations": supervisor.recommendations(learner_id)}


@app.get("/learners/{learner_id}/vocabulary")
def learner_vocabulary(learner_id: str, _: Principal = Depends(learner_access)) -> dict:
    state = supervisor.get_state(learner_id)
    agent = supervisor.agents[Skill.vocabulary]
    report = agent.mastery_report(state) if hasattr(agent, "mastery_report") else {}
    return {"learner_id": learner_id, "items": state.vocabulary, **report}


@app.get("/learners/{learner_id}/next-task")
def next_task(learner_id: str, skill: Skill | None = None, session_id: Optional[str] = None,
              _: Principal = Depends(learner_access)) -> dict:
    output = _run(supervisor.run_select, learner_id, skill=skill, session_id=session_id)
    return {"learner_id": learner_id, "activity": public_activity(output["activity"]),
            "trace": output.get("trace", []), "recommendations": output.get("recommendations", [])}


@app.post("/learners/{learner_id}/activities")
def create_activity(learner_id: str, request: ActivityRequest, session_id: Optional[str] = None,
                    _: Principal = Depends(learner_access)) -> dict:
    output = _run(supervisor.run_select, learner_id, skill=request.skill, level=request.level,
                  activity_type=request.activity_type, task=request.task, session_id=session_id)
    return {"learner_id": learner_id, "activity": public_activity(output["activity"]),
            "trace": output.get("trace", [])}


@app.post("/learners/{learner_id}/request")
def learning_request(learner_id: str, request: LearningRequest, _: Principal = Depends(learner_access)) -> dict:
    output = _run(supervisor.handle_request, learner_id, request.message, request.session_id)
    activity = output.get("activity")
    return {**output, "activity": public_activity(activity) if activity else None}


@app.post("/learners/{learner_id}/submit")
def submit(learner_id: str, request: SubmissionRequest, _: Principal = Depends(learner_access)) -> dict:
    if not ((request.answer or "").strip() or (request.transcript or "").strip() or request.audio_reference):
        # An empty submission is not evidence of anything: refuse it instead of counting a wrong answer.
        raise HTTPException(status_code=422, detail={"code": "empty_answer", "message": "Write or record an answer first."})
    answer = checked_answer(request.activity_id, request.answer)
    transcript = checked_answer(request.activity_id, request.transcript)
    return _run(supervisor.submit, learner_id, request.activity_id, answer,
                request.audio_reference, transcript, session_id=request.session_id,
                submission_id=request.submission_id)


@app.post("/learners/{learner_id}/submit-audio")
async def submit_audio(learner_id: str, activity_id: str = Form(...), file: UploadFile = File(...),
                       session_id: Optional[str] = Form(None),
                       submission_id: Optional[str] = Form(None),
                       stream: bool = Query(False),
                       _: Principal = Depends(learner_access)) -> Any:
    """Grade a recorded answer. ``?stream=true`` streams progress (see ``_stream_recording_job``)."""
    data = await file.read()

    def job() -> dict:
        return _run(supervisor.submit, learner_id, activity_id, None, None, None, audio_bytes=data,
                    audio_filename=file.filename, session_id=session_id, submission_id=submission_id)

    if stream:
        return _stream_recording_job(job)
    # Whisper, the phoneme model and Gemini block for seconds: keep them off the event loop so
    # other requests (and other learners) are not stalled meanwhile.
    return await run_in_threadpool(job)


# ---------------------------------------------------------------------- placement test

@app.post("/learners/{learner_id}/placement/start")
def placement_start(learner_id: str, _: Principal = Depends(learner_access)) -> dict:
    return _run(supervisor.placement.start, learner_id)


@app.get("/learners/{learner_id}/placement/latest")
def placement_latest(learner_id: str, _: Principal = Depends(learner_access)) -> dict:
    report = supervisor.placement.latest_report(learner_id)
    return {"learner_id": learner_id, "report": report.model_dump(mode="json") if report else None}


@app.get("/placement/{session_id}")
def placement_status(session_id: str, item: Optional[str] = None,
                     _: Principal = Depends(placement_access)) -> dict:
    """The current item; with ``?item=<activity_id>`` an earlier item to look at again and re-answer."""
    try:
        return supervisor.placement.status(session_id, item)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/placement/{session_id}/answer")
def placement_answer(session_id: str, request: PlacementAnswer, _: Principal = Depends(placement_access)) -> dict:
    answer, transcript = request.answer, request.transcript
    if not request.skip:
        answer = checked_answer(request.activity_id, answer)
        transcript = checked_answer(request.activity_id, transcript)
    try:
        return supervisor.placement.answer(session_id, request.activity_id, answer,
                                           transcript, skip=request.skip)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/placement/{session_id}/answer-audio")
async def placement_answer_audio(session_id: str, activity_id: str = Form(...),
                                 file: UploadFile = File(...),
                                 stream: bool = Query(False),
                                 _: Principal = Depends(placement_access)) -> Any:
    data = await file.read()

    def job() -> dict:
        try:
            return supervisor.placement.answer(session_id, activity_id, None, None, audio_bytes=data,
                                               audio_filename=file.filename)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except STTUnavailable as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except STTError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    if stream:
        return _stream_recording_job(job)
    return await run_in_threadpool(job)


@app.post("/placement/{session_id}/finish")
def placement_finish(session_id: str, _: Principal = Depends(placement_access)) -> dict:
    try:
        return supervisor.placement.finish(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------- content

@app.get("/activities/{activity_id}/lesson")
def lesson(activity_id: str, use_llm: bool = False, _: Principal = Depends(require_user)) -> dict:
    content = _run(supervisor.lesson, activity_id, use_llm=use_llm)
    return {"activity_id": activity_id, "lesson": content}


@app.get("/content/stats")
def content_stats(_: Principal = Depends(require_user)) -> dict:
    return get_content_store().stats()


@app.get("/nlp/analyze")
def nlp_analyze(text: str = Query(min_length=1, max_length=2000), _: Principal = Depends(require_user)) -> dict:
    """Word-by-word lemma / part-of-speech analysis (CAMeL Tools when installed)."""
    return {"backend": arabic_nlp.status()["backend"], "tokens": [a.as_dict() for a in arabic_nlp.analyze_text(text)],
            "stats": arabic_nlp.lexical_stats(text)}


@app.get("/vocabulary/search")
def vocabulary_search(q: str = Query(min_length=1, max_length=80), limit: int = 20,
                      _: Principal = Depends(require_user)) -> dict:
    agent = supervisor.agents[Skill.vocabulary]
    return {"query": q, "results": agent.search(q, limit=min(max(limit, 1), 50))}


@app.get("/grammar/topics")
def grammar_topics(level: Optional[str] = None, _: Principal = Depends(require_user)) -> dict:
    agent = supervisor.agents[Skill.grammar]
    return {"topics": agent.topics(level)}


@app.get("/audio/{path:path}")
def audio(path: str, _: Principal = Depends(require_user)) -> FileResponse:
    root = get_settings().audio_dir.resolve()
    target = (root / path).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(target)


# ---------------------------------------------------------------------- speech

@app.post("/speech/transcribe")
async def transcribe(file: UploadFile = File(...), _: Principal = Depends(require_user)) -> dict:
    data = await file.read()
    stt = get_stt()
    usable, reason = stt.available()
    if not usable:
        raise HTTPException(status_code=503, detail=f"Speech recognition is not available: {reason}")
    try:
        # Off the event loop: transcription takes seconds and would stall every other request.
        transcription = await run_in_threadpool(stt.transcribe, data, file.filename)
        return transcription.as_dict()
    except STTUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except STTError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/speech/tts")
def tts(text: str = Query(min_length=1, max_length=1500), rate: float = 0.9,
        _: Principal = Depends(require_user)) -> dict:
    try:
        return get_tts().synthesize(text, rate=rate).as_dict()
    except TTSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
