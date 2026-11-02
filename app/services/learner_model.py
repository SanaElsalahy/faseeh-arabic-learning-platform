from dataclasses import dataclass, field


@dataclass
class LearnerState:
    mastery: dict[str, float] = field(default_factory=dict)


def update_mastery(prior: float, correct: bool, *, guess: float = 0.2, slip: float = 0.1, learn: float = 0.1) -> float:
    """One BKT update with transparent starter parameters; calibrate on labeled data later."""
    prior = min(max(prior, 0.0), 1.0)
    likelihood_correct = prior * (1 - slip) + (1 - prior) * guess
    if correct:
        posterior = prior * (1 - slip) / likelihood_correct
    else:
        likelihood_wrong = prior * slip + (1 - prior) * (1 - guess)
        posterior = prior * slip / likelihood_wrong
    return posterior + (1 - posterior) * learn
