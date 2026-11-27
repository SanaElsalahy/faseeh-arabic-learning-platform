"""LangGraph orchestration of the Faseeh multi-agent system.

One compiled graph serves two entry modes that share the learner-loading node:

``select``  START -> load_learner -> understand -> choose_skill -> select_activity -> recommend -> END
``submit``  START -> load_learner -> resolve_activity -> transcribe -> assess -> critic
                      -> [revise -> assess]* (bounded) -> finalize -> update_progress -> recommend -> END

Every node reads and writes the typed :class:`GraphState`; agents never call each other
directly. Each node is wrapped so an exception becomes ``state["error"]`` and the graph routes to
END instead of crashing. A checkpointer keyed by session id persists graph state per session.
"""

from __future__ import annotations

import json
import operator
import threading
import time
import uuid
from typing import Annotated, Any, Optional, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph

from app.speech import pronunciation
from app.speech.pronunciation import PRONUNCIATION_TASKS

from app.agents.content_agent import NoContentError
from app.agents.intent import understand
from app.data.exercises import ACTIVITIES_BY_ID, ACTIVITY_CATALOG
from app.schemas.responses import (Activity, ActivityType, AgentResult, CriticDecision, CriticReport,
                                   ProficiencyLevel, Skill)
from app.services.policy_guard import fallback_feedback, may_present
from app.speech.stt import STTError, STTUnavailable


class GraphState(TypedDict, total=False):
    mode: str                               # "select" | "submit"
    learner_id: str
    session_id: Optional[str]
    request: dict[str, Any]                 # select: skill/level/activity_type/task/message
    intent: dict[str, Any]
    learner: dict[str, Any]                 # snapshot used by routing (level, mastery, ...)
    skill: Optional[str]
    level: Optional[str]
    activity_id: Optional[str]
    activity: Optional[Activity]
    answer: Optional[str]
    audio_reference: Optional[str]
    audio_bytes: Optional[bytes]
    audio_filename: Optional[str]
    transcript: Optional[str]
    asr: dict[str, Any]
    revision_note: Optional[str]
    revisions: int
    result: Optional[AgentResult]
    critic: Optional[CriticReport]
    approved: bool
    presented_feedback: str
    progress: dict[str, Any]
    recommendations: list[dict[str, Any]]
    error: Optional[str]
    error_kind: Optional[str]               # not_found | invalid_input | unavailable | internal
    trace: Annotated[list[dict[str, Any]], operator.add]


def _step(node: str, started: float, **detail: Any) -> list[dict[str, Any]]:
    return [{"node": node, "ms": round((time.perf_counter() - started) * 1000, 1), **detail}]


LAST_EXCEPTION = threading.local()  # original exception of the current run (same thread)


def build_graph(supervisor: Any, *, checkpointer: Any = None):
    """Compile the graph. ``supervisor`` provides agents, critic, progress agent, memory, stt."""

    def guarded(name: str, fn):
        def node(state: GraphState) -> dict[str, Any]:
            if state.get("error"):
                return {}
            started = time.perf_counter()
            try:
                update = fn(state) or {}
            except (NoContentError, LookupError) as exc:
                LAST_EXCEPTION.value = exc
                return {"error": str(exc), "error_kind": "not_found",
                        "trace": _step(name, started, error=str(exc))}
            except STTUnavailable as exc:
                LAST_EXCEPTION.value = exc
                return {"error": str(exc), "error_kind": "unavailable",
                        "trace": _step(name, started, error=str(exc))}
            except (STTError, ValueError) as exc:
                LAST_EXCEPTION.value = exc
                return {"error": str(exc), "error_kind": "invalid_input",
                        "trace": _step(name, started, error=str(exc))}
            except Exception as exc:  # noqa: BLE001 - surfaced as a graph error, never a crash
                LAST_EXCEPTION.value = exc
                return {"error": f"{type(exc).__name__}: {exc}", "error_kind": "internal",
                        "trace": _step(name, started, error=f"{type(exc).__name__}: {exc}")}
            update.setdefault("trace", _step(name, started))
            return update
        node.__name__ = name
        return node

    # ------------------------------------------------------------------ shared

    def load_learner(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        learner = supervisor.get_state(state["learner_id"])
        if state.get("session_id") and learner.repository is not None:
            learner.repository.touch_session(state["session_id"], state["learner_id"])
        snapshot = {"level": learner.level.value,
                    "mastery": {s.value: round(v, 3) for s, v in learner.mastery.items()},
                    "weaknesses": learner.recurring_weaknesses(),
                    "grammar_weaknesses": learner.grammar_weaknesses(),
                    "due_vocabulary": learner.due_vocabulary()[:10]}
        return {"learner": snapshot, "revisions": state.get("revisions", 0),
                "trace": _step("load_learner", started, level=snapshot["level"])}

    # ------------------------------------------------------------------ select mode

    def understand_request(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        request = state.get("request", {})
        intent: dict[str, Any] = {}
        if request.get("message"):
            parsed = understand(request["message"], supervisor.llm_or_none())
            intent = parsed.model_dump(mode="json")
        skill = request.get("skill") or intent.get("skill")
        level = request.get("level") or intent.get("level")
        return {"intent": intent, "skill": skill, "level": level,
                "request": {**request, "task": request.get("task") or intent.get("task"),
                            "activity_type": request.get("activity_type") or intent.get("activity_type")},
                "trace": _step("understand_request", started, skill=skill, level=level,
                               method=intent.get("method"))}

    def choose_skill(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        learner = supervisor.get_state(state["learner_id"])
        skill = state.get("skill") or supervisor.progress.next_skill(learner).value
        level = state.get("level") or supervisor.progress.skill_level(learner, Skill(skill)).value
        reason = "requested" if state.get("skill") else "least mastered / weakness recovery"
        return {"skill": skill, "level": level,
                "trace": _step("choose_skill", started, skill=skill, level=level, reason=reason)}

    def select_activity(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        learner = supervisor.get_state(state["learner_id"])
        skill, level = Skill(state["skill"]), ProficiencyLevel(state["level"])
        request = state.get("request", {})
        activity_type = request.get("activity_type")
        activity_type = ActivityType(activity_type) if activity_type else None
        agent = supervisor.agents[skill]
        candidates = [a for a in ACTIVITY_CATALOG if a.skill == skill and a.level == level
                      and (activity_type is None or a.activity_type == activity_type)]
        last_attempt = {entry.get("activity_id"): index for index, entry in enumerate(learner.history)}
        candidates.sort(key=lambda a: last_attempt.get(a.activity_id, -1))
        activity = agent.generate_for_learner(level, activity_type, candidates, learner,
                                              task=request.get("task"))
        return {"activity": activity, "activity_id": activity.activity_id,
                "trace": _step("select_activity", started, agent=skill.value,
                               activity_id=activity.activity_id, task=activity.task,
                               source=activity.source)}

    # ------------------------------------------------------------------ submit mode

    def resolve_activity(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        activity_id = state["activity_id"]
        activity = ACTIVITIES_BY_ID.get(activity_id) or supervisor.find_activity(activity_id)
        if activity is None:
            raise LookupError(f"Unknown activity '{activity_id}'.")
        return {"activity": activity, "skill": activity.skill.value, "level": activity.level.value,
                "trace": _step("resolve_activity", started, agent=activity.skill.value,
                               task=activity.task)}

    def transcribe(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        data = state.get("audio_bytes")
        if not data:
            return {"trace": _step("transcribe", started, skipped="no audio uploaded")}
        stt = supervisor.stt_service()
        usable, reason = stt.available()
        if not usable:
            raise STTUnavailable(f"Speech recognition is not available: {reason}")
        transcription = stt.transcribe(data, state.get("audio_filename"))
        asr = transcription.as_dict()
        asr.pop("segments", None)
        activity = state.get("activity")
        if activity is not None and activity.task in PRONUNCIATION_TASKS:
            # Sounds heard by the phoneme model (no language model), for pronunciation feedback.
            phonemes = pronunciation.recognise(data)
            if phonemes is not None:
                asr["phonemes"] = phonemes
        # Plain JSON types only: the checkpointer cannot serialise numpy scalars from speech models.
        asr = json.loads(json.dumps(asr, default=lambda value: value.item() if hasattr(value, "item") else str(value)))
        return {"transcript": transcription.text, "asr": asr, "audio_bytes": None,
                "audio_reference": state.get("audio_reference") or f"upload:{uuid.uuid4().hex[:8]}",
                "trace": _step("transcribe", started, provider=transcription.provider,
                               model=transcription.model, words=len(transcription.text.split()),
                               seconds=round(transcription.processing_seconds, 2))}

    def assess(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        activity: Activity = state["activity"]
        learner = supervisor.get_state(state["learner_id"])
        agent = supervisor.agents[activity.skill]
        context = {"asr": state.get("asr") or {}, "revision_note": state.get("revision_note"),
                   "revision": state.get("revisions", 0)}
        result = agent.assess(activity, state.get("answer"), state.get("audio_reference"),
                              state.get("transcript"), learner, context)
        return {"result": result,
                "trace": _step("assess", started, agent=activity.skill.value, correct=result.correct,
                               score=result.score, generated_by=result.generated_by,
                               revision=state.get("revisions", 0))}

    def critic(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        activity: Activity = state["activity"]
        result: AgentResult = state["result"]
        answer = state.get("answer") if state.get("answer") else state.get("transcript")
        revisions_left = supervisor.max_revisions - state.get("revisions", 0)
        report = supervisor.critic.review(result, activity, answer=answer,
                                          revisions_left=revisions_left)
        update: dict[str, Any] = {"critic": report,
                                  "trace": _step("critic", started, decision=report.decision.value,
                                                 revision_requested=report.revision_requested,
                                                 checks=[c.name for c in report.checks if not c.passed]
                                                 or "all passed", reviewed_by=report.reviewed_by)}
        if report.revision_requested:
            update["revisions"] = state.get("revisions", 0) + 1
            update["revision_note"] = report.revision_instructions
        return update

    def finalize(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        report: CriticReport = state["critic"]
        result: AgentResult = state["result"]
        approved = may_present(report)
        if approved:
            presented = result.feedback
            if result.rubric_scores and result.tutor_feedback:
                # Open writing/speaking has no single right answer: present the rubric feedback
                # itself, not a "Correct"/"Not quite" verdict line in front of it.
                presented = result.tutor_feedback
            elif result.tutor_feedback:
                presented = f"{result.feedback} {result.tutor_feedback}".strip()
        else:
            presented = fallback_feedback(report)
        return {"approved": approved, "presented_feedback": presented,
                "trace": _step("finalize", started, approved=approved)}

    def update_progress(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        activity: Activity = state["activity"]
        result: AgentResult = state["result"]
        report: CriticReport = state["critic"]
        learner = supervisor.get_state(state["learner_id"])
        approved = state.get("approved", False)
        progress = supervisor.progress.apply(learner, activity, result, approved=approved)
        answer = state.get("answer") or state.get("transcript")
        # An attempt with no answer (or no speech heard) is kept in the history but not counted.
        counted = approved and progress.get("reason") != "no answer given"
        learner.record_attempt({"activity_id": activity.activity_id, "skill": activity.skill.value,
                                "answer": answer, "approved": counted,
                                "correct": result.correct if approved else None,
                                "critic": report.decision.value, "score": result.score})
        if learner.repository is not None:
            learner.repository.record_attempt({
                "attempt_key": state.get("attempt_key") or uuid.uuid4().hex,
                "learner_id": learner.learner_id, "session_id": state.get("session_id"),
                "skill": activity.skill.value, "activity_id": activity.activity_id,
                "task": activity.task, "level": activity.level.value, "answer": answer,
                "correct": result.correct if approved else None, "score": result.score,
                "critic_decision": report.decision.value, "critic_approved": approved,
                "state_updated": progress.get("mastery_updated", False),
                "revisions": state.get("revisions", 0), "error_tags": result.error_tags,
                "metrics": result.metrics})
        return {"progress": progress,
                "trace": _step("update_progress", started, mastery_updated=progress.get("mastery_updated"),
                               level=learner.level.value)}

    def recommend(state: GraphState) -> dict[str, Any]:
        started = time.perf_counter()
        learner = supervisor.get_state(state["learner_id"])
        items = supervisor.progress.recommend(learner)
        return {"recommendations": items, "trace": _step("recommend", started, count=len(items))}

    # ------------------------------------------------------------------ routing

    def route_mode(state: GraphState) -> str:
        if state.get("error"):
            return END
        return "understand_request" if state.get("mode") == "select" else "resolve_activity"

    def after_critic(state: GraphState) -> str:
        if state.get("error"):
            return END
        report: CriticReport = state["critic"]
        if report.revision_requested and state.get("revisions", 0) <= supervisor.max_revisions:
            return "assess"
        return "finalize"

    def continue_or_end(next_node: str):
        def router(state: GraphState) -> str:
            return END if state.get("error") else next_node
        return router

    graph = StateGraph(GraphState)
    graph.add_node("load_learner", guarded("load_learner", load_learner))
    graph.add_node("understand_request", guarded("understand_request", understand_request))
    graph.add_node("choose_skill", guarded("choose_skill", choose_skill))
    graph.add_node("select_activity", guarded("select_activity", select_activity))
    graph.add_node("resolve_activity", guarded("resolve_activity", resolve_activity))
    graph.add_node("transcribe", guarded("transcribe", transcribe))
    graph.add_node("assess", guarded("assess", assess))
    graph.add_node("critic", guarded("critic", critic))
    graph.add_node("finalize", guarded("finalize", finalize))
    graph.add_node("update_progress", guarded("update_progress", update_progress))
    graph.add_node("recommend", guarded("recommend", recommend))

    graph.add_edge(START, "load_learner")
    graph.add_conditional_edges("load_learner", route_mode,
                                {"understand_request": "understand_request",
                                 "resolve_activity": "resolve_activity", END: END})
    graph.add_conditional_edges("understand_request", continue_or_end("choose_skill"),
                                {"choose_skill": "choose_skill", END: END})
    graph.add_conditional_edges("choose_skill", continue_or_end("select_activity"),
                                {"select_activity": "select_activity", END: END})
    graph.add_conditional_edges("select_activity", continue_or_end("recommend"),
                                {"recommend": "recommend", END: END})
    graph.add_conditional_edges("resolve_activity", continue_or_end("transcribe"),
                                {"transcribe": "transcribe", END: END})
    graph.add_conditional_edges("transcribe", continue_or_end("assess"), {"assess": "assess", END: END})
    graph.add_conditional_edges("assess", continue_or_end("critic"), {"critic": "critic", END: END})
    graph.add_conditional_edges("critic", after_critic, {"assess": "assess", "finalize": "finalize", END: END})
    graph.add_conditional_edges("finalize", continue_or_end("update_progress"),
                                {"update_progress": "update_progress", END: END})
    graph.add_conditional_edges("update_progress", continue_or_end("recommend"),
                                {"recommend": "recommend", END: END})
    graph.add_edge("recommend", END)
    return graph.compile(checkpointer=checkpointer or InMemorySaver())


def graph_definition() -> dict[str, Any]:
    """Static description of the graph for documentation and the dashboard."""
    return {
        "nodes": ["load_learner", "understand_request", "choose_skill", "select_activity",
                  "resolve_activity", "transcribe", "assess", "critic", "finalize",
                  "update_progress", "recommend"],
        "select_flow": ["load_learner", "understand_request", "choose_skill", "select_activity",
                        "recommend"],
        "submit_flow": ["load_learner", "resolve_activity", "transcribe", "assess", "critic",
                        "(revise -> assess)*", "finalize", "update_progress", "recommend"],
        "agents": {s.value: f"{s.value.capitalize()}Agent" for s in Skill},
        "critic_decisions": [d.value for d in CriticDecision],
    }
