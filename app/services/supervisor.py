def choose_next_exercise(state, exercises: dict) -> dict:
    """Choose an exercise for the least-mastered skill; deterministic for the baseline."""
    skills = sorted({item["skill_id"] for item in exercises.values()})
    target = min(skills, key=lambda skill: state.mastery.get(skill, 0.2))
    return next(item for item in exercises.values() if item["skill_id"] == target)
