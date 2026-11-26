"""Supervisor: the single central controller, implemented on top of the LangGraph graph.

It owns the shared learner memory, the six skill agents, the Critic, the Progress agent and the
speech-to-text service, and exposes a small API used by FastAPI, the Streamlit dashboard, the
CLI and the tests: :meth:`select_activity`, :meth:`handle_request`, :meth:`submit`,
:meth:`lesson`, :meth:`recommendations`, :meth:`set_level`.
"""

from __future__ import annotations

import hashlib
import uuid
from typing import Any, Optional

from app.agents.graph import LAST_EXCEPTION, build_graph
from app.agents.grammar_agent import GrammarAgent
from app.agents.listening_agent import ListeningAgent
from app.agents.progress_agent import ProgressAgent
from app.agents.reading_agent import ReadingAgent
from app.agents.speaking_agent import SpeakingAgent
from app.agents.vocabulary_agent import VocabularyAgent
from app.agents.writing_agent import WritingAgent
from app.config import get_settings
from app.content.store import ContentStore
from app.integrations.llm import LLMService, get_llm
from app.placement.engine import PlacementEngine
from app.schemas.responses import Activity, ActivityType, ProficiencyLevel, Skill
from app.services import monitoring
from app.services.critic import Critic
from app.services.shared_memory import LearnerState, SharedMemory
from app.speech.stt import STTError, SpeechToText, get_stt


class SupervisorError(Exception):
    def __init__(self, message: str, kind: str = "internal") -> None:
        super().__init__(message)
        self.kind = kind


class Supervisor:
    def __init__(self, memory: SharedMemory | None = None, critic: Critic | None = None, *,
                 repository: Any = None, store: Optional[ContentStore] = None,
                 llm: Optional[LLMService] = None, stt: Optional[SpeechToText] = None,
                 max_revisions: Optional[int] = None, checkpointer: Any = None) -> None:
        self.memory = memory or SharedMemory(repository)
        self._llm = llm
        self._stt = stt
        self.critic = critic or Critic(llm=llm)
        self.progress = ProgressAgent(store)
        self.agents = {
            Skill.reading: ReadingAgent(store=store, llm=llm),
            Skill.listening: ListeningAgent(store=store, llm=llm),
            Skill.speaking: SpeakingAgent(store=store, llm=llm),
            Skill.writing: WritingAgent(store=store, llm=llm),
            Skill.vocabulary: VocabularyAgent(store=store, llm=llm),
            Skill.grammar: GrammarAgent(store=store, llm=llm),
        }
        self.max_revisions = max_revisions if max_revisions is not None else get_settings().max_revisions
        self.graph = build_graph(self, checkpointer=checkpointer)
        self.placement = PlacementEngine(self)

    # ------------------------------------------------------------------ services

    def llm_or_none(self) -> Optional[LLMService]:
        llm = self._llm or get_llm()
        return llm if llm.available() else None

    def stt_service(self) -> SpeechToText:
        return self._stt or get_stt()

    # ------------------------------------------------------------------ learner state

    def get_state(self, learner_id: str) -> LearnerState:
        state = self.memory.get(learner_id)
        self.progress.refresh_level(state)
        return state

    def set_level(self, learner_id: str, level: ProficiencyLevel) -> LearnerState:
        state = self.memory.get(learner_id)
        self.progress.set_level(state, level)
        return state

    def find_activity(self, activity_id: str) -> Activity | None:
        for agent in self.agents.values():
            activity = agent.find_activity(activity_id)
            if activity is not None:
                return activity
        return None

    def _find_agent_activity(self, activity_id: str) -> Activity | None:  # backward compatibility
        return self.find_activity(activity_id)

    def _next_skill(self, state: LearnerState) -> Skill:  # backward compatibility
        return self.progress.next_skill(state)

    # ------------------------------------------------------------------ graph runs

    def _run(self, state: dict[str, Any], session_id: Optional[str]) -> dict[str, Any]:
        thread = session_id or f"{state['learner_id']}:{uuid.uuid4().hex}"
        config = {"configurable": {"thread_id": thread}}
        # Each run starts from a clean per-run state; the checkpointer keeps the run history.
        base = {"request": {}, "intent": {}, "learner": {}, "skill": None, "level": None,
                "activity_id": None, "activity": None, "answer": None, "audio_reference": None,
                "audio_bytes": None, "audio_filename": None, "transcript": None, "asr": {},
                "revision_note": None, "revisions": 0, "result": None, "critic": None,
                "approved": False, "presented_feedback": "", "progress": {}, "recommendations": [],
                "error": None, "error_kind": None, "session_id": session_id}
        LAST_EXCEPTION.value = None
        flow = "request" if (state.get("request") or {}).get("message") else state.get("mode", "select")
        # Monitoring only observes the run (trace -> agent_events); it never changes the outcome
        # and its own failures are swallowed (app/services/monitoring.py).
        with monitoring.graph_run(self.memory.repository, flow, state.get("learner_id")) as run:
            output = self.graph.invoke({**base, **state, "trace": []}, config=config)
            run.output = output
        if output.get("error"):
            original = getattr(LAST_EXCEPTION, "value", None)
            LAST_EXCEPTION.value = None
            kind = output.get("error_kind") or "internal"
            if isinstance(original, (LookupError, STTError)):
                raise original  # callers rely on the original type (e.g. NoMatchingRecordsError)
            raise SupervisorError(output["error"], kind) from original
        return output

    def select_activity(self, learner_id: str, skill: Skill | None = None,
                        level: ProficiencyLevel | None = None,
                        activity_type: ActivityType | None = None, task: Optional[str] = None,
                        session_id: Optional[str] = None) -> Activity:
        output = self.run_select(learner_id, skill=skill, level=level, activity_type=activity_type,
                                 task=task, session_id=session_id)
        return output["activity"]

    def run_select(self, learner_id: str, *, skill: Skill | None = None,
                   level: ProficiencyLevel | None = None, activity_type: ActivityType | None = None,
                   task: Optional[str] = None, message: Optional[str] = None,
                   session_id: Optional[str] = None) -> dict[str, Any]:
        request = {"skill": skill.value if skill else None, "level": level.value if level else None,
                   "activity_type": activity_type.value if activity_type else None,
                   "task": task, "message": message}
        return self._run({"mode": "select", "learner_id": learner_id, "request": request}, session_id)

    def handle_request(self, learner_id: str, message: str,
                       session_id: Optional[str] = None) -> dict[str, Any]:
        """Free-text request -> intent -> routed activity (or a clarification)."""
        from app.agents.intent import understand
        intent = understand(message, self.llm_or_none())
        if intent.skill is None:
            return {"learner_id": learner_id, "intent": intent.model_dump(mode="json"),
                    "activity": None, "trace": [],
                    "message": "Tell me which skill you want to practise: reading, writing, "
                               "listening, speaking, vocabulary or grammar (and a level A1-C2 if you like)."}
        output = self.run_select(learner_id, message=message, session_id=session_id)
        activity = output["activity"]
        return {"learner_id": learner_id, "intent": output.get("intent") or intent.model_dump(mode="json"),
                "activity": activity, "trace": output.get("trace", []),
                "recommendations": output.get("recommendations", []),
                "message": f"Routed to the {activity.skill.value} agent at level {activity.level.value}."}

    def submit(self, learner_id: str, activity_id: str, answer: str | None,
               audio_reference: str | None = None, transcript: str | None = None, *,
               audio_bytes: Optional[bytes] = None, audio_filename: Optional[str] = None,
               session_id: Optional[str] = None, submission_id: Optional[str] = None) -> dict[str, Any]:
        state = self.memory.get(learner_id)
        attempt_key = None
        if submission_id:
            attempt_key = hashlib.sha1(f"{learner_id}|{activity_id}|{submission_id}".encode()).hexdigest()
            previous = state.attempt_keys.get(attempt_key)
            if previous is not None:
                return {**previous, "duplicate": True,
                        "message": "Duplicate submission ignored; the original result is returned."}
        try:
            output = self._run({"mode": "submit", "learner_id": learner_id, "activity_id": activity_id,
                                "answer": answer, "audio_reference": audio_reference,
                                "transcript": transcript, "audio_bytes": audio_bytes,
                                "audio_filename": audio_filename, "attempt_key": attempt_key},
                               session_id)
        except LookupError as exc:
            raise KeyError(str(exc)) from exc
        result, report = output["result"], output["critic"]
        approved = output["approved"]
        state = self.get_state(learner_id)
        reveal = dict(result.reveal)
        if not approved:
            for key in ("corrections", "strengths", "criterion_comments"):
                reveal.pop(key, None)
        response = {
            "learner_id": learner_id, "result": result, "critic": report,
            "presented_feedback": output["presented_feedback"], "mastery": state.mastery,
            "state_updated": bool(output.get("progress", {}).get("mastery_updated")),
            "fallback": not approved,
            "message": ("Approved feedback returned; shared learner state updated." if approved else
                        "Attempt saved; mastery was not updated because feedback needs review."),
            "trace": output.get("trace", []), "revisions": output.get("revisions", 0),
            "recommendations": output.get("recommendations", []), "duplicate": False,
            "progress": output.get("progress", {}), "reveal": reveal,
            "transcript": output.get("transcript"), "asr": output.get("asr") or {},
        }
        if attempt_key:
            state.attempt_keys[attempt_key] = response
        return response

    # ------------------------------------------------------------------ other services

    def lesson(self, activity_id: str, *, use_llm: bool = False) -> Optional[dict[str, Any]]:
        activity = self.find_activity(activity_id)
        if activity is None:
            raise KeyError(activity_id)
        return self.agents[activity.skill].lesson(activity, use_llm=use_llm)

    def recommendations(self, learner_id: str) -> list[dict[str, Any]]:
        return self.progress.recommend(self.get_state(learner_id))

    def summary(self, learner_id: str) -> dict[str, Any]:
        return self.progress.summary(self.get_state(learner_id))
