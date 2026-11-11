"""Common skill-agent contract.

Every specialist agent (Reading, Writing, Listening, Speaking, Vocabulary, Grammar) exposes the
same small interface to the Supervisor graph: produce an activity for a level, and assess a
learner response. Assessment is deterministic whenever an answer key exists; an LLM is used only
for free production and its output is always reviewed by the Critic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from app.schemas.responses import Activity, ActivityType, AgentResult, ProficiencyLevel, Skill
from app.services.shared_memory import LearnerState


class SkillAgent(ABC):
    skill: Skill

    @abstractmethod
    def generate_activity(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                          catalog: list[Activity]) -> Activity:
        raise NotImplementedError

    @abstractmethod
    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState,
               context: Optional[dict[str, Any]] = None) -> AgentResult:
        """Assess one response.

        ``context`` carries optional run information from the Supervisor graph: ``asr``
        (speech-recognition metadata when the transcript came from uploaded audio) and
        ``revision_note`` (the Critic's instructions when it asked for a revision).
        """
        raise NotImplementedError

    def generate_for_learner(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                             catalog: list[Activity], learner_state: LearnerState,
                             task: Optional[str] = None) -> Activity:
        """Learner-aware selection hook; agents may override it to avoid repeats."""
        return self.generate_activity(level, activity_type, catalog)

    def find_activity(self, activity_id: str) -> Activity | None:
        """Resolve an activity this agent created outside the shared catalog (e.g. from a dataset)."""
        return None

    def lesson(self, activity: Activity, *, use_llm: bool = False) -> Optional[dict[str, Any]]:
        """Optional teaching material shown before the learner answers (never contains keys)."""
        return None

    def _result(self, activity: Activity, correct: bool | None, answer: str | None,
                evidence: str, confidence: float = 0.95, *, needs_review: bool = False) -> AgentResult:
        feedback = activity.approved_feedback_correct if correct else activity.approved_feedback_incorrect
        return AgentResult(
            activity_id=activity.activity_id,
            skill=self.skill,
            level=activity.level,
            correct=correct,
            confidence=confidence,
            feedback=feedback,
            correction=None if correct or correct is None else activity.expected_answer,
            explanation=activity.assessment_criteria[0] if activity.assessment_criteria else None,
            error_tags=[] if correct else ["answer_mismatch"],
            vocabulary_difficulties=[] if correct else list(activity.vocabulary),
            evidence=evidence,
            needs_external_review=needs_review,
        )

    def _generate(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                  catalog: list[Activity]) -> Activity:
        candidates = [a for a in catalog if a.skill == self.skill and a.level == level]
        if activity_type is not None:
            candidates = [a for a in candidates if a.activity_type == activity_type]
        if not candidates:
            raise ValueError(f"No {self.skill.value} activities available for {level}.")
        return candidates[0]
