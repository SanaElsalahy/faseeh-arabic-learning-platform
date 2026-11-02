"""Supervisor policy for deciding what may be shown to the learner."""

from app.schemas.responses import CriticDecision, CriticReport

SAFE_FALLBACK = "Your response was saved for review. Detailed feedback is not available yet."


def may_present(report: CriticReport) -> bool:
    return report.decision == CriticDecision.approved


def fallback_feedback(report: CriticReport) -> str:
    if may_present(report):
        raise ValueError("Approved feedback should be presented from the agent result.")
    return SAFE_FALLBACK
