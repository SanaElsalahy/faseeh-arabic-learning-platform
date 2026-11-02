from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.services.critic import check_feedback
from app.services.learner_model import LearnerState, update_mastery
from app.services.supervisor import choose_next_exercise
from app.data.exercises import EXERCISES

app = FastAPI(title="Arabic Learning Platform API", version="0.1.0")
learners: dict[str, LearnerState] = {}


class Submission(BaseModel):
    exercise_id: str
    answer: str = Field(min_length=1, max_length=2000)


def learner(learner_id: str) -> LearnerState:
    return learners.setdefault(learner_id, LearnerState())


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/learners/{learner_id}/next-task")
def next_task(learner_id: str) -> dict:
    state = learner(learner_id)
    exercise = choose_next_exercise(state, EXERCISES)
    return {"learner_id": learner_id, "task": exercise}


@app.post("/learners/{learner_id}/submit")
def submit(learner_id: str, submission: Submission) -> dict:
    exercise = EXERCISES.get(submission.exercise_id)
    if exercise is None:
        raise HTTPException(status_code=404, detail="Unknown exercise")

    correct = submission.answer.strip() == exercise["answer"]
    state = learner(learner_id)
    prior = state.mastery.get(exercise["skill_id"], 0.2)
    posterior = update_mastery(prior, correct)
    state.mastery[exercise["skill_id"]] = posterior

    feedback = exercise["feedback_correct"] if correct else exercise["feedback_incorrect"]
    review = check_feedback(feedback, exercise)
    if not review["approved"]:
        feedback = "Your answer was recorded. A tutor review is needed before showing detailed feedback."

    return {
        "learner_id": learner_id,
        "exercise_id": submission.exercise_id,
        "correct": correct,
        "feedback": feedback,
        "feedback_review": review,
        "skill_mastery": round(posterior, 4),
        "note": "Demo grading and in-memory state only; not a validated evaluator.",
    }


@app.get("/learners/{learner_id}/progress")
def progress(learner_id: str) -> dict:
    state = learner(learner_id)
    return {"learner_id": learner_id, "mastery_by_skill": state.mastery}
