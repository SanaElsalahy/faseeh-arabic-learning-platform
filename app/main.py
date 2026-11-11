from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from app.agents.supervisor import Supervisor
from app.schemas.requests import ActivityRequest, SubmissionRequest
from app.schemas.responses import Activity, LearnerProfile, ProgressResponse, Skill

app = FastAPI(title="Arabic Learning Platform API", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)
supervisor = Supervisor()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/learners/{learner_id}/profile", response_model=LearnerProfile)
def profile(learner_id: str) -> dict:
    state = supervisor.get_state(learner_id)
    return {"learner_id": learner_id, "level": state.level, "mastery": state.mastery,
            "vocabulary": state.vocabulary, "recurring_weaknesses": state.recurring_weaknesses()}


@app.get("/learners/{learner_id}/progress", response_model=ProgressResponse)
def progress(learner_id: str) -> dict:
    state = supervisor.get_state(learner_id)
    approved_attempts = [entry for entry in state.history if entry.get("approved")]
    completed_by_skill = {skill: sum(1 for entry in approved_attempts if entry.get("skill") == skill.value)
                          for skill in Skill}
    return {"learner_id": learner_id, "level": state.level, "mastery": state.mastery,
            "activities_completed": len(approved_attempts),
            "activities_completed_by_skill": completed_by_skill,
            "recent_history": state.history[-20:], "due_vocabulary_reviews": state.due_vocabulary(),
            "recurring_weaknesses": state.recurring_weaknesses()}


def public_activity(activity: Activity) -> dict:
    return activity.model_dump(exclude={"expected_answer", "approved_feedback_correct", "approved_feedback_incorrect"})


@app.get("/learners/{learner_id}/next-task")
def next_task(learner_id: str, skill: Skill | None = None) -> dict:
    try:
        activity = supervisor.select_activity(learner_id, skill=skill)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"learner_id": learner_id, "activity": public_activity(activity)}


@app.post("/learners/{learner_id}/activities")
def create_activity(learner_id: str, request: ActivityRequest) -> dict:
    try:
        activity = supervisor.select_activity(learner_id, request.skill, request.level,
                                              request.activity_type)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"learner_id": learner_id, "activity": public_activity(activity)}


@app.post("/learners/{learner_id}/submit")
def submit(learner_id: str, request: SubmissionRequest) -> dict:
    try:
        result = supervisor.submit(learner_id, request.activity_id, request.answer,
                                  request.audio_reference, request.transcript)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown activity") from exc
    return result
