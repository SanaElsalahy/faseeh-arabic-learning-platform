"""Deterministic centralized review of specialist-agent results."""

from app.schemas.responses import Activity, AgentResult, CriticDecision, CriticReport


class Critic:
    def review(self, result: AgentResult, activity: Activity) -> CriticReport:
        if result.activity_id != activity.activity_id or result.skill != activity.skill:
            return CriticReport(decision=CriticDecision.rejected, reasons=["Result does not match activity."])
        if not result.feedback.strip() or not result.evidence.strip():
            return CriticReport(decision=CriticDecision.rejected, reasons=["Required feedback or evidence is missing."])
        approved_feedback = {activity.approved_feedback_correct, activity.approved_feedback_incorrect}
        if result.feedback not in approved_feedback:
            return CriticReport(decision=CriticDecision.rejected, reasons=["Feedback is not supported by approved activity content."])
        if result.correction is not None and result.correction != activity.expected_answer:
            return CriticReport(decision=CriticDecision.rejected, reasons=["Correction is not in the approved answer key."])
        approved_explanations = set(activity.assessment_criteria)
        if result.explanation is not None and result.explanation not in approved_explanations:
            return CriticReport(decision=CriticDecision.rejected, reasons=["Explanation is not supported by approved criteria."])
        if result.confidence < 0.7 or result.needs_external_review or result.correct is None:
            return CriticReport(decision=CriticDecision.requires_review, reasons=["Confidence or assessment conditions require human review."])
        expected_feedback = activity.approved_feedback_correct if result.correct else activity.approved_feedback_incorrect
        if result.feedback != expected_feedback:
            return CriticReport(decision=CriticDecision.rejected, reasons=["Feedback conflicts with assessment."])
        return CriticReport(decision=CriticDecision.approved, reasons=["Schema, relevance, evidence, and confidence checks passed."])
