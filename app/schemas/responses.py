from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Skill(str, Enum):
    reading = "reading"
    listening = "listening"
    speaking = "speaking"
    writing = "writing"


class ProficiencyLevel(str, Enum):
    a1 = "A1"
    a2 = "A2"
    b1 = "B1"
    b2 = "B2"
    c1 = "C1"
    c2 = "C2"


class ActivityType(str, Enum):
    word = "word"
    sentence = "sentence"
    passage = "passage"


class CriticDecision(str, Enum):
    approved = "approved"
    rejected = "rejected"
    requires_review = "requires_review"


class Activity(BaseModel):
    activity_id: str
    skill: Skill
    level: ProficiencyLevel
    activity_type: ActivityType
    prompt: str
    instructions: str
    content: str
    choices: list[str] = Field(default_factory=list)
    expected_answer: str
    audio_reference: str | None = None
    assessment_criteria: list[str] = Field(default_factory=list)
    vocabulary: list[str] = Field(default_factory=list)
    approved_feedback_correct: str
    approved_feedback_incorrect: str
    task: str | None = None  # dataset task type, e.g. "read_sentence" or "comprehension"
    source: str | None = None  # dataset/source provenance shown to the learner


class AgentResult(BaseModel):
    activity_id: str
    skill: Skill
    level: ProficiencyLevel
    correct: bool | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    feedback: str
    correction: str | None = None
    explanation: str | None = None
    error_tags: list[str] = Field(default_factory=list)
    vocabulary_difficulties: list[str] = Field(default_factory=list)
    evidence: str
    needs_external_review: bool = False


class CriticReport(BaseModel):
    decision: CriticDecision
    reasons: list[str] = Field(default_factory=list)


class SubmissionResponse(BaseModel):
    learner_id: str
    result: AgentResult | None
    critic: CriticReport
    presented_feedback: str
    mastery: dict[Skill, float]
    state_updated: bool
    fallback: bool
    message: str


class LearnerProfile(BaseModel):
    learner_id: str
    level: ProficiencyLevel
    mastery: dict[Skill, float]
    vocabulary: dict[str, dict[str, Any]]
    recurring_weaknesses: list[str]


class ProgressResponse(BaseModel):
    learner_id: str
    level: ProficiencyLevel
    mastery: dict[Skill, float]
    activities_completed: int
    activities_completed_by_skill: dict[Skill, int] = Field(default_factory=dict)
    recent_history: list[dict[str, Any]]
    due_vocabulary_reviews: list[str]
    recurring_weaknesses: list[str]
