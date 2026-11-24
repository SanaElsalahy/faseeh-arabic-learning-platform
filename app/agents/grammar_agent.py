"""Grammar agent: explains MSA grammar topics by level, serves exercises, tracks weaknesses.

Exercises come from reviewed grammar topics (deterministic answer keys with explanations).
The optional LLM lesson expands the stored explanation; it never changes the rules or the keys.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field

from app.agents.content_agent import CRITERION_KEYED, ContentSkillAgent
from app.content.models import ContentRecord, GrammarRecord
from app.integrations.llm import LLMError
from app.schemas.responses import Activity, ActivityType, AgentResult, Skill
from app.services.rubric import TUTOR_SYSTEM
from app.services.shared_memory import LearnerState


class GrammarLesson(BaseModel):
    summary: str = Field(min_length=1)
    extra_examples: list[dict[str, str]] = Field(default_factory=list)  # {"arabic", "english"}
    common_mistakes: list[str] = Field(default_factory=list)
    tip: str = ""


class GrammarAgent(ContentSkillAgent):
    skill = Skill.grammar
    content_skill = "grammar"
    TYPE_TASKS = {ActivityType.sentence: ("grammar_topic",)}

    def build_activities(self, record: ContentRecord) -> list[Activity]:
        assert isinstance(record, GrammarRecord)
        activities = []
        for number, exercise in enumerate(record.exercises, start=1):
            activities.append(Activity(
                **self.common_fields(record), activity_id=f"{record.id}#ex{number}",
                activity_type=ActivityType.sentence, prompt=exercise.question,
                instructions=f"Grammar topic: {record.title}. Answer the exercise.",
                # The explanation belongs to the lesson, not to every exercise screen.
                content="", choices=list(exercise.choices),
                expected_answer=exercise.answer, accepted_answers=exercise.accepted_answers,
                assessment_criteria=[CRITERION_KEYED],
                details={"topic": record.topic, "title": record.title, "summary": record.summary,
                         "explanation_en": record.explanation_en, "rules": record.rules,
                         "examples": [e.model_dump() for e in record.examples],
                         "exceptions": record.exceptions,
                         "cefr_justification": record.cefr_justification,
                         "exercise_number": number, "exercise_count": len(record.exercises)}))
        return activities

    def topics(self, level: Optional[str] = None) -> list[dict[str, Any]]:
        return [{"id": r.id, "topic": r.topic, "title": r.title, "level": r.level,
                 "exercises": len(r.exercises), "review_status": r.review_status.value}
                for r in self.store.query("grammar", level)]

    def priority(self, learner_state: LearnerState) -> Optional[set[str]]:
        """Topics whose spaced review is due now (weak topics are revisited when due, not at once)."""
        wanted = {e["item_id"] for e in learner_state.due_reviews() if e["item_type"] == "grammar"}
        if not wanted:
            return None
        ids = set()
        for record in self.store.records.get("grammar", []):
            if getattr(record, "topic", None) in wanted:
                ids.update(a.activity_id for a in self.activities_for(record))
        return ids or None

    def lesson(self, activity: Activity, *, use_llm: bool = False) -> Optional[dict[str, Any]]:
        record = self.record_for_activity(activity.activity_id)
        if not isinstance(record, GrammarRecord):
            return None
        lesson: dict[str, Any] = {
            "topic": record.topic, "title": record.title, "level": record.level,
            "explanation_en": record.explanation_en, "explanation_ar": record.explanation_ar,
            "rules": record.rules, "examples": [e.model_dump() for e in record.examples],
            "exceptions": record.exceptions, "cefr_justification": record.cefr_justification,
            "summary": record.summary, "common_mistakes": record.common_mistakes,
            "exercise_count": len(record.exercises),
            "review_status": record.review_status.value, "generated_by": "content",
        }
        if use_llm and self.llm.available():
            prompt = "\n".join([
                f"Learner CEFR level: {record.level}. Grammar topic: {record.title}.",
                "Stored explanation (authoritative; do not contradict it):", record.explanation_en,
                "Rules: " + " | ".join(record.rules),
                "Write a short friendly summary for the learner (3-5 sentences, English), two "
                "additional MSA example sentences with English translations that illustrate the "
                "rules, up to three common learner mistakes for this topic, and one study tip. "
                "Do not include exercises or answers.",
            ])
            try:
                extra = self.llm.generate_json(prompt, GrammarLesson, system=TUTOR_SYSTEM, temperature=0.3)
                lesson.update({"llm_summary": extra.summary, "llm_examples": extra.extra_examples,
                               "llm_common_mistakes": extra.common_mistakes, "llm_tip": extra.tip,
                               "generated_by": self.llm.name})
            except LLMError as exc:
                lesson["llm_error"] = str(exc)[:200]
        return lesson

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState,
               context: Optional[dict[str, Any]] = None) -> AgentResult:
        record = self.record_for_activity(activity.activity_id)
        if not isinstance(record, GrammarRecord):
            return self.legacy_exact(activity, answer, "Exact match against the synthetic answer key.")
        number = int(activity.activity_id.rsplit("#ex", 1)[1])
        exercise = record.exercises[number - 1]
        result = self.keyed_result(
            activity, answer, source_note=f"Topic {record.topic} exercise {number} ({record.source}).",
            reveal={"explanation": exercise.explanation, "rules": record.rules},
            tags_when_wrong=[f"grammar:{record.topic}"])
        result.weakness_tags = [] if result.correct else [record.topic]
        result.tutor_feedback = exercise.explanation
        result.metrics = {"topic": record.topic}
        return result
