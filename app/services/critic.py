"""Critic: independent review of every agent result before it reaches the learner or mastery.

The Critic runs a fixed list of deterministic checks and, for rubric-based (LLM) assessments,
can ask for an independent second opinion. Outcomes:

* ``approved`` - every check passed; feedback may be shown and mastery updated;
* ``requires_review`` - the assessment is unverifiable (low confidence, no answer key, missing
  LLM); the attempt is stored but mastery is not changed;
* ``rejected`` - the result contradicts the activity or its own evidence; nothing is shown.

A rejected rubric assessment may carry ``revision_requested`` so the Supervisor graph can let the
agent try once more (bounded by ``CRITIC_MAX_REVISIONS``).
"""

from __future__ import annotations

from typing import Any, Optional

from app.integrations.llm import LLMError, LLMService, get_llm
from app.schemas.responses import (Activity, AgentResult, CriticCheck, CriticDecision,
                                   CriticReport)
from app.services.arabic_text import comparison_text, dialect_markers, matches_any
from app.speech import pronunciation
from app.speech.metrics import compare_transcripts
from app.speech.pronunciation import PRONUNCIATION_TASKS
from app.services.answer_judge import activity_question, answer_mode, judge_meaning
from app.services.rubric import PASS_SCORE, second_opinion

SECOND_OPINION_TOLERANCE = 0.3


class Critic:
    def __init__(self, llm: Optional[LLMService] = None, *, use_second_opinion: bool = True) -> None:
        self._llm = llm
        self.use_second_opinion = use_second_opinion

    @property
    def llm(self) -> LLMService:
        return self._llm or get_llm()

    # ------------------------------------------------------------------ entry point

    def review(self, result: AgentResult, activity: Activity, *, answer: Optional[str] = None,
               revisions_left: int = 0, context: Optional[dict[str, Any]] = None) -> CriticReport:
        checks: list[CriticCheck] = []
        reviewed_by = "deterministic"

        def fail(name: str, detail: str, decision: CriticDecision = CriticDecision.rejected,
                 *, revision: Optional[str] = None) -> CriticReport:
            checks.append(CriticCheck(name=name, passed=False, detail=detail))
            revise = revision is not None and revisions_left > 0
            return CriticReport(decision=decision, reasons=[detail], checks=checks,
                               revision_requested=revise, revision_instructions=revision if revise else None,
                               reviewed_by=reviewed_by)

        def ok(name: str, detail: str = "") -> None:
            checks.append(CriticCheck(name=name, passed=True, detail=detail))

        # 1. The result must be about this activity.
        if result.activity_id != activity.activity_id or result.skill != activity.skill:
            return fail("relevance", "Result does not match activity.")
        ok("relevance")

        # 2. Required fields.
        if not result.feedback.strip() or not result.evidence.strip():
            return fail("completeness", "Required feedback or evidence is missing.")
        ok("completeness")

        # 3. Learner-facing text must come from approved content.
        approved_feedback = {activity.approved_feedback_correct, activity.approved_feedback_incorrect}
        if result.feedback not in approved_feedback:
            return fail("approved_feedback", "Feedback is not supported by approved activity content.")
        ok("approved_feedback")
        accepted = [activity.expected_answer, *activity.accepted_answers]
        if result.correction is not None and result.correction not in accepted:
            return fail("approved_correction", "Correction is not in the approved answer key.")
        ok("approved_correction")
        approved_explanations = set(activity.assessment_criteria)
        if result.explanation is not None and result.explanation not in approved_explanations:
            return fail("approved_explanation", "Explanation is not supported by approved criteria.")
        ok("approved_explanation")

        # 4. Keyed assessments must agree with the answer key (recomputed independently).
        keyed = bool(activity.expected_answer) and not result.rubric_scores
        if keyed and answer is not None and result.correct is not None and activity.task in PRONUNCIATION_TASKS:
            # Read-aloud: recompute word accuracy and (when sounds were recorded) pronunciation.
            words_ok = compare_transcripts(activity.expected_answer, answer, lenient=True).wer <= 0.25
            heard = str(result.metrics.get("phonemes_heard") or "").split()
            sounds_ok = (pronunciation.assess(activity.expected_answer, heard).score >= pronunciation.PASS_SCORE
                         if heard else True)
            if (words_ok and sounds_ok) != bool(result.correct):
                return fail("assessment_consistency",
                            "The verdict contradicts an independent word and pronunciation comparison.")
            ok("assessment_consistency", "independent word and pronunciation comparison agrees")
        elif keyed and answer is not None and result.correct is not None:
            independent = matches_any(answer, accepted) is not None
            if not independent and result.correct and not activity.choices:
                # Not the key's wording: correct only if the AI meaning check confirms the meaning
                # (the verdict is cached, so this re-check is free and cannot drift from the agent's).
                verdict = judge_meaning(activity_question(activity), accepted, answer,
                                        mode=answer_mode(accepted), llm=self._llm)
                independent = bool(verdict and verdict.same_meaning)
            if independent != bool(result.correct):
                return fail("assessment_consistency",
                            "The verdict contradicts an independent answer-key comparison.")
            ok("assessment_consistency", "independent answer-key comparison agrees")

        # 5. Rubric (LLM) assessments: internal consistency and hallucination checks.
        if result.rubric_scores:
            report = self._check_rubric(result, activity, answer, checks, fail, ok, revisions_left)
            if report is not None:
                return report
            if self.use_second_opinion and self.llm.available() and answer:
                reviewed_by = f"deterministic+{self.llm.name}"
                report = self._second_opinion(result, activity, answer, checks, fail, ok, revisions_left)
                if report is not None:
                    report.reviewed_by = reviewed_by
                    return report

        # 6. Confidence and review flags.
        if result.confidence < 0.7 or result.needs_external_review or result.correct is None:
            return fail("confidence", "Confidence or assessment conditions require human review.",
                        CriticDecision.requires_review)
        ok("confidence")

        # 7. Shown feedback must match the verdict.
        expected_feedback = activity.approved_feedback_correct if result.correct else activity.approved_feedback_incorrect
        if result.feedback != expected_feedback:
            return fail("feedback_matches_verdict", "Feedback conflicts with assessment.")
        ok("feedback_matches_verdict")

        # 8. CEFR alignment of the record itself.
        if activity.level.value != result.level.value:
            return fail("cefr_alignment", "Result level differs from the activity level.")
        ok("cefr_alignment")

        return CriticReport(decision=CriticDecision.approved,
                            reasons=["Schema, relevance, evidence, consistency and confidence checks passed."],
                            checks=checks, reviewed_by=reviewed_by)

    # ------------------------------------------------------------------ rubric checks

    def _check_rubric(self, result: AgentResult, activity: Activity, answer: Optional[str],
                      checks: list[CriticCheck], fail, ok, revisions_left: int) -> Optional[CriticReport]:
        scores = result.rubric_scores
        if activity.rubric and set(scores) != set(activity.rubric):
            return fail("rubric_criteria", "Rubric scores do not cover exactly the activity's criteria.",
                        revision="Score every rubric criterion using its exact wording.")
        ok("rubric_criteria")
        mean = sum(scores.values()) / len(scores)
        if result.score is None or abs(result.score - mean) > 0.15:
            return fail("rubric_consistency", "Overall score is inconsistent with the criterion scores.",
                        revision="Make 'overall' the average of the criterion scores.")
        ok("rubric_consistency")
        task_completed = bool(result.metrics.get("task_completed"))
        expected_pass = task_completed and result.score >= PASS_SCORE
        if bool(result.correct) != expected_pass:
            return fail("rubric_verdict", "Pass/fail verdict does not follow from the scores.")
        ok("rubric_verdict")
        if not result.tutor_feedback or not result.tutor_feedback.strip():
            return fail("tutor_feedback", "Rubric assessment has no feedback for the learner.",
                        revision="Write 2-4 sentences of constructive feedback.")
        markers = dialect_markers(result.tutor_feedback)
        if markers:
            return fail("msa_only", f"Feedback contains dialect words: {' '.join(markers)}.",
                        revision="Use Modern Standard Arabic only in Arabic examples.")
        ok("msa_only")
        # Hallucination check: every quoted 'original' must be in the learner's text.
        corrections = result.reveal.get("corrections", []) if isinstance(result.reveal, dict) else []
        if answer:
            learner_text = comparison_text(answer)
            for correction in corrections:
                original = comparison_text(correction.get("original", ""))
                if original and original not in learner_text:
                    return fail("grounded_corrections",
                                f"A correction quotes text the learner did not write: "
                                f"{correction.get('original', '')[:60]!r}.",
                                revision="Only correct words that appear verbatim in the learner's response.")
        ok("grounded_corrections", f"{len(corrections)} correction(s) grounded in the response")
        return None

    def _second_opinion(self, result: AgentResult, activity: Activity, answer: str,
                        checks: list[CriticCheck], fail, ok, revisions_left: int) -> Optional[CriticReport]:
        details = activity.details or {}
        try:
            opinion = second_opinion(
                self.llm, skill=activity.skill.value, level=activity.level.value,
                task_prompt=f"{details.get('scenario') or ''} {activity.prompt}".strip(),
                learner_text=answer, reference=activity.expected_answer or None,
                expected_elements=details.get("expected_elements"))
        except LLMError as exc:
            checks.append(CriticCheck(name="second_opinion", passed=False,
                                      detail=f"unavailable: {str(exc)[:120]}"))
            return None  # the deterministic checks decide
        gap = abs(opinion.overall - float(result.score or 0.0))
        completion_disagrees = opinion.task_completed != bool(result.metrics.get("task_completed"))
        if gap > SECOND_OPINION_TOLERANCE or completion_disagrees:
            detail = (f"Independent review disagrees (overall {opinion.overall:.2f} vs "
                      f"{float(result.score or 0):.2f}; task completed: {opinion.task_completed})"
                      + (f"; concerns: {'; '.join(opinion.concerns[:3])}" if opinion.concerns else "") + ".")
            revision = ("An independent reviewer scored this response differently. Re-assess "
                        "strictly against the rubric and the task requirements.")
            return fail("second_opinion", detail,
                        CriticDecision.requires_review if revisions_left == 0 else CriticDecision.rejected,
                        revision=revision)
        ok("second_opinion", f"agrees within {SECOND_OPINION_TOLERANCE} (gap {gap:.2f})")
        return None
