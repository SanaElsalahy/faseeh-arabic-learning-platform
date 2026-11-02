"""Bayesian Knowledge Tracing update and level conversion helpers."""

from app.schemas.responses import ProficiencyLevel


def update_mastery(
    prior: float,
    correct: bool,
    *,
    guess: float = 0.2,
    slip: float = 0.1,
    learn: float = 0.1,
) -> float:
    """Apply one transparent BKT update; parameters need calibration on labeled data."""
    prior = min(max(prior, 0.0), 1.0)
    likelihood_correct = prior * (1 - slip) + (1 - prior) * guess
    if correct:
        posterior = prior * (1 - slip) / likelihood_correct
    else:
        likelihood_wrong = prior * slip + (1 - prior) * (1 - guess)
        posterior = prior * slip / likelihood_wrong
    return posterior + (1 - posterior) * learn


def level_for_mastery(mastery: dict) -> ProficiencyLevel:
    """Map average skill estimate to a project-level band for demo personalization."""
    values = list(mastery.values())
    average = sum(values) / len(values) if values else 0.2
    if average < 0.35:
        return ProficiencyLevel.a1
    if average < 0.5:
        return ProficiencyLevel.a2
    if average < 0.65:
        return ProficiencyLevel.b1
    if average < 0.78:
        return ProficiencyLevel.b2
    if average < 0.9:
        return ProficiencyLevel.c1
    return ProficiencyLevel.c2
