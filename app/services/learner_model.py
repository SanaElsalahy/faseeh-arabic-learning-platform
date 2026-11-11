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


# Upper bound of each band on the 0-1 mastery scale (prototype mapping; needs calibration).
LEVEL_BOUNDS = [(0.35, ProficiencyLevel.a1), (0.5, ProficiencyLevel.a2), (0.65, ProficiencyLevel.b1),
                (0.78, ProficiencyLevel.b2), (0.9, ProficiencyLevel.c1), (1.01, ProficiencyLevel.c2)]
# Starting mastery used when a learner chooses their own level during onboarding.
LEVEL_START = {ProficiencyLevel.a1: 0.2, ProficiencyLevel.a2: 0.42, ProficiencyLevel.b1: 0.57,
               ProficiencyLevel.b2: 0.71, ProficiencyLevel.c1: 0.84, ProficiencyLevel.c2: 0.93}


def level_for_value(value: float) -> ProficiencyLevel:
    """Band for one skill's mastery estimate (same thresholds as :func:`level_for_mastery`)."""
    for bound, level in LEVEL_BOUNDS:
        if value < bound:
            return level
    return ProficiencyLevel.c2


def mastery_for_level(level: ProficiencyLevel) -> float:
    return LEVEL_START[ProficiencyLevel(level)]
