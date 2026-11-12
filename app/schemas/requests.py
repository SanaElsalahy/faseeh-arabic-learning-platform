from pydantic import BaseModel, Field

from app.schemas.responses import ActivityType, ProficiencyLevel, Skill


class ActivityRequest(BaseModel):
    skill: Skill | None = None
    level: ProficiencyLevel | None = None
    activity_type: ActivityType | None = None
    task: str | None = Field(default=None, max_length=60)


class SubmissionRequest(BaseModel):
    activity_id: str
    answer: str | None = Field(default=None, max_length=10_000)
    audio_reference: str | None = Field(default=None, max_length=2_000)
    transcript: str | None = Field(default=None, max_length=10_000)
    session_id: str | None = Field(default=None, max_length=80)
    submission_id: str | None = Field(default=None, max_length=80)  # idempotency key


class LearningRequest(BaseModel):
    """Free-text request to the Supervisor, e.g. "I want to practise grammar at B1"."""

    message: str = Field(min_length=1, max_length=2_000)
    session_id: str | None = Field(default=None, max_length=80)


class LevelRequest(BaseModel):
    level: ProficiencyLevel


class PlacementAnswer(BaseModel):
    activity_id: str
    answer: str | None = Field(default=None, max_length=10_000)
    transcript: str | None = Field(default=None, max_length=10_000)
    skip: bool = False
