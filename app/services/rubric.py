"""Rubric-based evaluation of free learner production (writing and transcribed speech).

Used when there is no answer key to compare with. The LLM returns a structured
:class:`RubricEvaluation`; nothing in it reaches the learner or the mastery model until the
Critic has checked it (see :mod:`app.services.critic`).
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field

from app.integrations.llm import LLMService

PASS_SCORE = 0.6

TUTOR_SYSTEM = (
    "You are فصيح (Faseeh), a precise and encouraging teacher of Modern Standard Arabic (فصحى) for "
    "non-native speakers. Assess only what the learner actually produced. Use Modern Standard "
    "Arabic only, never dialect. Quote the learner's own words exactly when you correct them and "
    "never invent text they did not write. Write explanations in clear English and Arabic "
    "examples in Arabic script. Judge against the learner's CEFR level, not native-speaker "
    "perfection. Reply with a single JSON object only."
)


class RubricScore(BaseModel):
    criterion: str = Field(min_length=1)
    score: float = Field(ge=0.0, le=1.0)
    comment: str = ""


class Correction(BaseModel):
    original: str = Field(min_length=1)    # exact words from the learner's response
    corrected: str = Field(min_length=1)
    explanation: str = ""


class RubricEvaluation(BaseModel):
    scores: list[RubricScore] = Field(min_length=1)
    overall: float = Field(ge=0.0, le=1.0)
    task_completed: bool
    corrections: list[Correction] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    feedback: str = Field(min_length=1)

    def mean_score(self) -> float:
        return sum(s.score for s in self.scores) / len(self.scores)

    def passed(self) -> bool:
        return self.task_completed and self.overall >= PASS_SCORE


class SecondOpinion(BaseModel):
    """Independent re-assessment requested by the Critic."""

    overall: float = Field(ge=0.0, le=1.0)
    task_completed: bool
    concerns: list[str] = Field(default_factory=list)


def _context_block(*, skill: str, level: str, task_prompt: str, learner_text: str,
                   reference: Optional[str], expected_elements: Optional[list[str]],
                   targets: Optional[list[str]]) -> str:
    lines = [f"Skill: {skill}", f"Learner CEFR level: {level}", f"Task given to the learner: {task_prompt}"]
    if expected_elements:
        lines.append("The response is expected to include: " + "; ".join(expected_elements))
    if targets:
        lines.append("Language targets for this task: " + "; ".join(targets))
    if reference:
        lines.append(f"Reference answer (one acceptable version, not the only one): {reference}")
    lines += ["", "Learner response (verbatim):", learner_text]
    return "\n".join(lines)


def evaluate_with_rubric(llm: LLMService, *, skill: str, level: str, task_prompt: str,
                         rubric: list[str], learner_text: str, reference: Optional[str] = None,
                         expected_elements: Optional[list[str]] = None,
                         targets: Optional[list[str]] = None,
                         revision_note: Optional[str] = None) -> RubricEvaluation:
    """Score ``learner_text`` on every rubric criterion (0-1) and give corrections and feedback."""
    prompt = "\n".join([
        "Assess the learner's response with the rubric below.",
        _context_block(skill=skill, level=level, task_prompt=task_prompt, learner_text=learner_text,
                       reference=reference, expected_elements=expected_elements, targets=targets),
        "",
        "Rubric criteria (score each from 0.0 to 1.0, using the criterion text as 'criterion'):",
        *[f"- {criterion}" for criterion in rubric],
        "",
        "Rules:",
        "- 'overall' must equal the average of the criterion scores (within 0.1).",
        f"- 'task_completed' is true only if the response does what the task asks; a response that "
        f"passes needs overall >= {PASS_SCORE}.",
        "- Each correction's 'original' must be copied exactly from the learner response.",
        "- At most 5 corrections, the most useful first. No corrections if there are no errors.",
        "- 'feedback' is 2-4 sentences of constructive English addressed to the learner.",
        *( [f"- A reviewer rejected your previous assessment: {revision_note} Fix this."]
           if revision_note else [] ),
    ])
    return llm.generate_json(prompt, RubricEvaluation, system=TUTOR_SYSTEM, temperature=0.1)


def second_opinion(llm: LLMService, *, skill: str, level: str, task_prompt: str,
                   learner_text: str, reference: Optional[str] = None,
                   expected_elements: Optional[list[str]] = None) -> SecondOpinion:
    """A fresh judgement that does not see the first evaluation (so it cannot just agree)."""
    prompt = "\n".join([
        "You are reviewing a learner response independently. Decide whether it completes the task "
        "and give one overall quality score from 0.0 to 1.0 for the learner's CEFR level "
        "(task completion, grammar, vocabulary, spelling/clarity). List any serious concerns, "
        "for example dialect use, off-topic content, or text that is not Arabic.",
        _context_block(skill=skill, level=level, task_prompt=task_prompt, learner_text=learner_text,
                       reference=reference, expected_elements=expected_elements, targets=None),
    ])
    return llm.generate_json(prompt, SecondOpinion, system=TUTOR_SYSTEM, temperature=0.0)
