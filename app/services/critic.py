def check_feedback(feedback: str, exercise: dict) -> dict[str, bool | str]:
    """Starter policy guard: only return feedback attached to this catalog item."""
    approved_texts = {exercise["feedback_correct"], exercise["feedback_incorrect"]}
    approved = feedback in approved_texts
    return {
        "approved": approved,
        "reason": "catalog_feedback" if approved else "feedback_not_in_approved_item",
    }
