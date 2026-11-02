from pydantic import BaseModel, Field

from app.schemas.responses import ActivityType, ProficiencyLevel, Skill


class ActivityRequest(BaseModel):
    skill: Skill | None = None
    level: ProficiencyLevel | None = None
    activity_type: ActivityType | None = None


class SubmissionRequest(BaseModel):
    activity_id: str
    answer: str | None = Field(default=None, max_length=10_000)
    audio_reference: str | None = Field(default=None, max_length=2_000)
    transcript: str | None = Field(default=None, max_length=10_000)
