from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Skill(str, Enum):
    reading = "reading"
    listening = "listening"
    speaking = "speaking"
    writing = "writing"
    vocabulary = "vocabulary"
    grammar = "grammar"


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
    # --- unified-content extensions (all optional so the synthetic catalog keeps working) ---
    accepted_answers: list[str] = Field(default_factory=list)  # hidden: explicit alternatives
    english: str | None = None          # hidden until answered: translation of the content
    transcript: str | None = None       # hidden until answered: listening transcript
    rubric: list[str] = Field(default_factory=list)
    audio_kind: str | None = None       # "human_recording" | "tts"
    tts_text: str | None = None         # text the client voices when audio_kind == "tts"
    review_status: str = "approved"     # "approved" | "team_draft"
    level_basis: str | None = None
    level_note: str | None = None
    license: str | None = None
    attribution: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)  # learner-visible extras per skill


# Never sent to a learner before they answer. ``vocabulary`` is the progress-tracking word list
# (for a word-recall item it is the answer itself).
HIDDEN_ACTIVITY_FIELDS = {"expected_answer", "accepted_answers", "approved_feedback_correct",
                          "approved_feedback_incorrect", "english", "transcript", "vocabulary"}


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
    # --- extensions ---
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    rubric_scores: dict[str, float] = Field(default_factory=dict)  # criterion -> 0..1
    metrics: dict[str, Any] = Field(default_factory=dict)          # e.g. wer, word_accuracy
    tutor_feedback: str | None = None      # richer explanation; shown only if the Critic passes it
    generated_by: str = "deterministic"    # "deterministic" or the LLM model name
    measured: list[str] = Field(default_factory=list)      # dimensions actually assessed
    not_measured: list[str] = Field(default_factory=list)  # dimensions NOT assessed (and why)
    reveal: dict[str, Any] = Field(default_factory=dict)   # shown after answering (keys, translation)
    weakness_tags: list[str] = Field(default_factory=list)  # e.g. grammar topics to revisit


class CriticCheck(BaseModel):
    name: str
    passed: bool
    detail: str = ""


class CriticReport(BaseModel):
    decision: CriticDecision
    reasons: list[str] = Field(default_factory=list)
    checks: list[CriticCheck] = Field(default_factory=list)
    revision_requested: bool = False     # the agent may retry (bounded by the Supervisor graph)
    revision_instructions: str | None = None
    reviewed_by: str = "deterministic"   # "deterministic" or "deterministic+<model>"


class SubmissionResponse(BaseModel):
    learner_id: str
    result: AgentResult | None
    critic: CriticReport
    presented_feedback: str
    mastery: dict[Skill, float]
    state_updated: bool
    fallback: bool
    message: str
    trace: list[dict[str, Any]] = Field(default_factory=list)   # Supervisor graph steps
    revisions: int = 0
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    duplicate: bool = False


class LearnerProfile(BaseModel):
    learner_id: str
    level: ProficiencyLevel
    mastery: dict[Skill, float]
    vocabulary: dict[str, dict[str, Any]]
    recurring_weaknesses: list[str]
    level_source: str = "estimated"
    grammar: dict[str, dict[str, Any]] = Field(default_factory=dict)


class ProgressResponse(BaseModel):
    learner_id: str
    level: ProficiencyLevel
    mastery: dict[Skill, float]
    activities_completed: int
    activities_completed_by_skill: dict[Skill, int] = Field(default_factory=dict)
    recent_history: list[dict[str, Any]]
    due_vocabulary_reviews: list[str]
    recurring_weaknesses: list[str]
    skill_levels: dict[Skill, ProficiencyLevel] = Field(default_factory=dict)
    accuracy_by_skill: dict[Skill, float | None] = Field(default_factory=dict)
    grammar_weaknesses: list[str] = Field(default_factory=list)
    pending_review: int = 0
    vocabulary_summary: dict[str, Any] = Field(default_factory=dict)
    level_source: str = "estimated"
