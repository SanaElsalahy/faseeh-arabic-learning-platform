"""Faseeh FastAPI backend: learner endpoints, content, speech and system status."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.agents.graph import graph_definition
from app.api.auth_routes import router as auth_router
from app.api.dev_routes import router as dev_router
from app.agents.supervisor import Supervisor, SupervisorError
from app.config import get_settings, public_status
from app.content.store import get_content_store
from app.database.repository import SqliteLearnerRepository
from app.schemas.requests import (ActivityRequest, LearningRequest, LevelRequest, PlacementAnswer,
                                  SubmissionRequest)
from app.schemas.responses import (HIDDEN_ACTIVITY_FIELDS, Activity, LearnerProfile, ProgressResponse,
                                   Skill)
from app.services import arabic_nlp
from app.services.arabic_input import requires_arabic_answer, validate_arabic_answer
from app.speech.stt import STTError, STTUnavailable, get_stt, preload_stt_in_background, stt_status
from app.speech.tts import TTSError, get_tts, tts_status

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Load the Whisper model in the background so the first spoken answer is not delayed by it.
    preload_stt_in_background()
    yield


app = FastAPI(title="Faseeh Arabic Learning Platform API", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    # Local Vite dev/preview origins plus any comma-separated origins in CORS_ORIGINS
    # (e.g. the deployed frontend URL).
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173",
                   "http://127.0.0.1:4173", "http://localhost:4173",
                   *[o.strip() for o in os.getenv("CORS_ORIGINS", "").split(",") if o.strip()]],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)


def build_supervisor() -> Supervisor:
    settings = get_settings()
    try:
        repository = SqliteLearnerRepository(settings.database_path)
    except Exception as exc:  # noqa: BLE001 - fall back to memory rather than refuse to start
        logger.warning("Learner database unavailable (%s); using in-memory state.", type(exc).__name__)
        repository = None
    return Supervisor(repository=repository)


supervisor = build_supervisor()
# Stage 1: these answer honestly that accounts and the developer data API are not available yet.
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


# ---------------------------------------------------------------------- system

@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/system/status")
def system_status() -> dict[str, Any]:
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
def profile(learner_id: str) -> dict:
    state = supervisor.get_state(learner_id)
    return {"learner_id": learner_id, "level": state.level, "mastery": state.mastery,
            "vocabulary": state.vocabulary, "recurring_weaknesses": state.recurring_weaknesses(),
            "level_source": state.level_source, "grammar": state.grammar}


@app.put("/learners/{learner_id}/level")
def set_level(learner_id: str, request: LevelRequest) -> dict:
    state = supervisor.set_level(learner_id, request.level)
    return {"learner_id": learner_id, "level": state.level, "level_source": state.level_source,
            "mastery": state.mastery}


@app.get("/learners/{learner_id}/progress", response_model=ProgressResponse)
def progress(learner_id: str) -> dict:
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
def recommendations(learner_id: str) -> dict:
    return {"learner_id": learner_id, "recommendations": supervisor.recommendations(learner_id)}


@app.get("/learners/{learner_id}/vocabulary")
def learner_vocabulary(learner_id: str) -> dict:
    state = supervisor.get_state(learner_id)
    agent = supervisor.agents[Skill.vocabulary]
    report = agent.mastery_report(state) if hasattr(agent, "mastery_report") else {}
    return {"learner_id": learner_id, "items": state.vocabulary, **report}


@app.get("/learners/{learner_id}/next-task")
def next_task(learner_id: str, skill: Skill | None = None, session_id: Optional[str] = None) -> dict:
    output = _run(supervisor.run_select, learner_id, skill=skill, session_id=session_id)
    return {"learner_id": learner_id, "activity": public_activity(output["activity"]),
            "trace": output.get("trace", []), "recommendations": output.get("recommendations", [])}


@app.post("/learners/{learner_id}/activities")
def create_activity(learner_id: str, request: ActivityRequest, session_id: Optional[str] = None) -> dict:
    output = _run(supervisor.run_select, learner_id, skill=request.skill, level=request.level,
                  activity_type=request.activity_type, task=request.task, session_id=session_id)
    return {"learner_id": learner_id, "activity": public_activity(output["activity"]),
            "trace": output.get("trace", [])}


@app.post("/learners/{learner_id}/request")
def learning_request(learner_id: str, request: LearningRequest) -> dict:
    output = _run(supervisor.handle_request, learner_id, request.message, request.session_id)
    activity = output.get("activity")
    return {**output, "activity": public_activity(activity) if activity else None}


@app.post("/learners/{learner_id}/submit")
def submit(learner_id: str, request: SubmissionRequest) -> dict:
    answer = checked_answer(request.activity_id, request.answer)
    transcript = checked_answer(request.activity_id, request.transcript)
    return _run(supervisor.submit, learner_id, request.activity_id, answer,
                request.audio_reference, transcript, session_id=request.session_id,
                submission_id=request.submission_id)


@app.post("/learners/{learner_id}/submit-audio")
async def submit_audio(learner_id: str, activity_id: str = Form(...), file: UploadFile = File(...),
                       session_id: Optional[str] = Form(None),
                       submission_id: Optional[str] = Form(None)) -> dict:
    data = await file.read()
    return _run(supervisor.submit, learner_id, activity_id, None, None, None, audio_bytes=data,
                audio_filename=file.filename, session_id=session_id, submission_id=submission_id)


# ---------------------------------------------------------------------- placement test

@app.post("/learners/{learner_id}/placement/start")
def placement_start(learner_id: str) -> dict:
    return _run(supervisor.placement.start, learner_id)


@app.get("/learners/{learner_id}/placement/latest")
def placement_latest(learner_id: str) -> dict:
    report = supervisor.placement.latest_report(learner_id)
    return {"learner_id": learner_id, "report": report.model_dump(mode="json") if report else None}


@app.get("/placement/{session_id}")
def placement_status(session_id: str) -> dict:
    try:
        return supervisor.placement.status(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/placement/{session_id}/answer")
def placement_answer(session_id: str, request: PlacementAnswer) -> dict:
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
                                 file: UploadFile = File(...)) -> dict:
    data = await file.read()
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


@app.post("/placement/{session_id}/finish")
def placement_finish(session_id: str) -> dict:
    try:
        return supervisor.placement.finish(session_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------------- content

@app.get("/activities/{activity_id}/lesson")
def lesson(activity_id: str, use_llm: bool = False) -> dict:
    content = _run(supervisor.lesson, activity_id, use_llm=use_llm)
    return {"activity_id": activity_id, "lesson": content}


@app.get("/content/stats")
def content_stats() -> dict:
    return get_content_store().stats()


@app.get("/nlp/analyze")
def nlp_analyze(text: str = Query(min_length=1, max_length=2000)) -> dict:
    """Word-by-word lemma / part-of-speech analysis (CAMeL Tools when installed)."""
    return {"backend": arabic_nlp.status()["backend"], "tokens": [a.as_dict() for a in arabic_nlp.analyze_text(text)],
            "stats": arabic_nlp.lexical_stats(text)}


@app.get("/vocabulary/search")
def vocabulary_search(q: str = Query(min_length=1, max_length=80), limit: int = 20) -> dict:
    agent = supervisor.agents[Skill.vocabulary]
    return {"query": q, "results": agent.search(q, limit=min(max(limit, 1), 50))}


@app.get("/grammar/topics")
def grammar_topics(level: Optional[str] = None) -> dict:
    agent = supervisor.agents[Skill.grammar]
    return {"topics": agent.topics(level)}


@app.get("/audio/{path:path}")
def audio(path: str) -> FileResponse:
    root = get_settings().audio_dir.resolve()
    target = (root / path).resolve()
    if root not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="Audio not found")
    return FileResponse(target)


# ---------------------------------------------------------------------- speech

@app.post("/speech/transcribe")
async def transcribe(file: UploadFile = File(...)) -> dict:
    data = await file.read()
    stt = get_stt()
    usable, reason = stt.available()
    if not usable:
        raise HTTPException(status_code=503, detail=f"Speech recognition is not available: {reason}")
    try:
        return stt.transcribe(data, file.filename).as_dict()
    except STTUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except STTError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/speech/tts")
def tts(text: str = Query(min_length=1, max_length=1500), rate: float = 0.9) -> dict:
    try:
        return get_tts().synthesize(text, rate=rate).as_dict()
    except TTSError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
