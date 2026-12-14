"""Shared behaviour of the agents that serve the unified, approved learning content.

Handles: turning content records into activities, learner-aware selection (unseen first, then
least recently attempted, balanced across task types), resolving an activity id back to its
record, deterministic answer-key assessment, and LLM rubric assessment for free production.
"""

from __future__ import annotations

import logging
from collections import Counter
from typing import Any, Optional

from app.agents.base import SkillAgent
from app.content.models import ContentRecord
from app.content.store import ContentStore, get_content_store
from app.integrations.llm import LLMError, LLMService, get_llm
from app.schemas.responses import Activity, ActivityType, AgentResult, ProficiencyLevel
from app.services.answer_judge import activity_question, answer_mode, judge_meaning
from app.services.arabic_text import arabic_ratio, contains_arabic, matches_any, tokenize
from app.services.rubric import PASS_SCORE, RubricEvaluation, evaluate_with_rubric
from app.services.shared_memory import LearnerState

logger = logging.getLogger(__name__)

FEEDBACK_CORRECT = "Correct. Well done!"
FEEDBACK_INCORRECT = "Not quite."
CRITERION_KEYED = ("Compared with the answer key after normalizing whitespace, punctuation, letter "
                   "case, Arabic diacritics, tatweel, and hamza-on-alef spelling. No fuzzy matching.")
CRITERION_RUBRIC = "Assessed against the task rubric; the Critic reviews the assessment before it counts."
SYNTHETIC_SOURCE = "synthetic demonstration catalog (no approved content for this level/type)"


def _q(text: Any) -> str:
    return f"“{str(text).strip()}”"


def keyed_tutor_feedback(activity: Activity, answer: Optional[str], correct: Optional[bool], *,
                         by_meaning: bool = False, reveal: Optional[dict[str, Any]] = None) -> Optional[str]:
    """Learner-facing reason for an answer-key verdict, built only from approved item data.

    Says what was wrong with *this* answer (not one of the options, a different word, nothing
    given), the meaning of an Arabic answer when the item has one, and the item's own approved
    explanation (grammar rules). Never describes the grading mechanism, never invents facts.
    """
    reveal = reveal or {}
    key, given = activity.expected_answer, (answer or "").strip()
    parts: list[str] = []
    if correct:
        if by_meaning:
            parts.append(f"Your wording is different from {_q(key)}, but it means the same, so it counts.")
    elif correct is False:
        if not given:
            parts.append(f"No answer was given. The answer is {_q(key)}.")
        elif activity.choices and matches_any(given, list(activity.choices)) is None:
            parts.append(f"{_q(given)} is not one of the options. Pick one of the answers shown; "
                         f"the right one is {_q(key)}.")
        elif activity.choices:
            parts.append(f"You chose {_q(given)}, but the right answer is {_q(key)}.")
        else:
            parts.append(f"You wrote {_q(given)}; the expected answer is {_q(key)}.")
    meaning = reveal.get("meaning")
    if correct is not None and meaning and contains_arabic(key) and not contains_arabic(str(meaning)):
        parts.append(f"{_q(key)} means {_q(meaning)}.")
    explanation = reveal.get("explanation")
    if correct is not None and isinstance(explanation, str) and explanation.strip():
        parts.append(explanation.strip())
    return " ".join(parts) or None


def align_criterion(name: str, rubric: list[str]) -> str:
    """Map a criterion name returned by the LLM to the rubric's exact wording.

    Models often shorten "Task completion: does what the prompt asks" to "Task completion".
    Only an exact match or the label before the colon counts; anything else is returned
    unchanged so the Critic's coverage check still rejects it.
    """
    wanted = name.strip().casefold()
    for criterion in rubric:
        label = criterion.split(":", 1)[0].strip().casefold()
        if wanted in (criterion.strip().casefold(), label):
            return criterion
    return name


class NoContentError(LookupError):
    """No approved content matches the request."""


class ContentSkillAgent(SkillAgent):
    """Base class; subclasses define ``content_skill``, ``TYPE_TASKS`` and ``build_activities``."""

    content_skill: str = ""
    # Which tasks an API ``activity_type`` filter maps to (missing type -> synthetic fallback).
    TYPE_TASKS: dict[ActivityType, tuple[str, ...]] = {}

    def __init__(self, *, store: Optional[ContentStore] = None, llm: Optional[LLMService] = None,
                 allow_synthetic_fallback: bool = True) -> None:
        self._store = store
        self._llm = llm
        self.allow_synthetic_fallback = allow_synthetic_fallback
        self._activity_cache: dict[str, list[Activity]] = {}

    # ------------------------------------------------------------------ services

    @property
    def store(self) -> ContentStore:
        return self._store or get_content_store()

    @property
    def llm(self) -> LLMService:
        return self._llm or get_llm()

    # ------------------------------------------------------------------ content -> activities

    def build_activities(self, record: ContentRecord) -> list[Activity]:
        """One record may yield several activities (e.g. each exercise of a grammar topic)."""
        raise NotImplementedError

    def activities_for(self, record: ContentRecord) -> list[Activity]:
        cached = self._activity_cache.get(record.id)
        if cached is None:
            cached = self.build_activities(record)
            self._activity_cache[record.id] = cached
        return cached

    def common_fields(self, record: ContentRecord) -> dict[str, Any]:
        return {"skill": self.skill, "level": ProficiencyLevel(record.level), "task": record.task,
                "source": record.source, "review_status": record.review_status.value,
                "level_basis": record.level_basis.value, "level_note": record.level_note,
                "license": record.license, "attribution": record.attribution,
                "approved_feedback_correct": FEEDBACK_CORRECT,
                "approved_feedback_incorrect": FEEDBACK_INCORRECT}

    def pool(self, level: str, activity_type: ActivityType | None = None,
             task: Optional[str] = None) -> list[Activity]:
        tasks = self.TYPE_TASKS.get(activity_type) if activity_type is not None else None
        if activity_type is not None and tasks is None:
            return []
        activities: list[Activity] = []
        for record in self.store.query(self.content_skill, level):
            for activity in self.activities_for(record):
                if tasks is not None and activity.task not in tasks:
                    continue
                if task is not None and activity.task != task:
                    continue
                activities.append(activity)
        return activities

    def content_record_for(self, activity_id: str) -> Optional[ContentRecord]:
        return self.store.get(activity_id.split("#", 1)[0])

    def record_for_activity(self, activity_id: str) -> Any:
        """Record behind an activity (subclasses may return a differently shaped record)."""
        return self.content_record_for(activity_id)

    def find_activity(self, activity_id: str) -> Activity | None:
        record = self.content_record_for(activity_id)
        if record is None or record.skill != self.content_skill:
            return None
        return next((a for a in self.activities_for(record) if a.activity_id == activity_id), None)

    # ------------------------------------------------------------------ selection

    def generate_activity(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                          catalog: list[Activity]) -> Activity:
        return self._select(level, activity_type, catalog, history=[], task=None, priority=None)

    def generate_for_learner(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                             catalog: list[Activity], learner_state: LearnerState,
                             task: Optional[str] = None) -> Activity:
        return self._select(level, activity_type, catalog, history=learner_state.history, task=task,
                            priority=self.priority(learner_state))

    def priority(self, learner_state: LearnerState) -> Optional[set[str]]:
        """Activity ids that should come first for this learner (e.g. items due for review)."""
        return None

    def _select(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                catalog: list[Activity], *, history: list[dict], task: Optional[str],
                priority: Optional[set[str]]) -> Activity:
        lvl = ProficiencyLevel(level).value
        pool = self.pool(lvl, activity_type, task)
        if not pool:
            return self._fallback(lvl, activity_type, task, catalog)
        last_attempt = {entry.get("activity_id"): index for index, entry in enumerate(history)}
        if priority:
            due = [a for a in pool if a.activity_id in priority]
            if due:
                return min(due, key=lambda a: last_attempt.get(a.activity_id, -1))
        unseen = [a for a in pool if a.activity_id not in last_attempt]
        if unseen:
            if task is None:
                attempted_tasks = Counter(a.task for a in pool if a.activity_id in last_attempt)
                order = {a.activity_id: i for i, a in enumerate(pool)}
                unseen.sort(key=lambda a: (attempted_tasks[a.task], order[a.activity_id]))
            return unseen[0]
        return min(pool, key=lambda a: last_attempt[a.activity_id])

    def _fallback(self, level: str, activity_type: ActivityType | None, task: Optional[str],
                  catalog: list[Activity]) -> Activity:
        requested = activity_type.value if activity_type is not None else "any"
        if self.allow_synthetic_fallback and task is None:
            try:
                fallback = self._generate(ProficiencyLevel(level), activity_type, catalog)
            except ValueError:
                fallback = None
            if fallback is not None:
                logger.info("No approved %s content for %s/%s; using synthetic item %s",
                            self.skill.value, level, requested, fallback.activity_id)
                return fallback.model_copy(update={"source": SYNTHETIC_SOURCE})
        available = self.store.tasks(self.content_skill, level)
        raise NoContentError(
            f"No {self.skill.value} content for level {level} with activity type '{requested}'"
            + (f" and task '{task}'" if task else "")
            + f". Available tasks at {level}: {', '.join(available) or 'none'}.")

    # ------------------------------------------------------------------ assessment helpers

    def is_content_activity(self, activity: Activity) -> bool:
        return self.content_record_for(activity.activity_id) is not None

    def legacy_exact(self, activity: Activity, answer: str | None, evidence: str) -> AgentResult:
        """Synthetic catalog items keep their original exact (case-insensitive) check."""
        correct = bool(answer and answer.strip().casefold() == activity.expected_answer.casefold())
        return self._result(activity, correct, answer, evidence)

    def keyed_result(self, activity: Activity, answer: str | None, *, source_note: str,
                     reveal: Optional[dict[str, Any]] = None,
                     tags_when_wrong: Optional[list[str]] = None) -> AgentResult:
        """Deterministic answer-key check: exact, then normalized; explicit alternatives only."""
        keys = [activity.expected_answer, *activity.accepted_answers]
        match = matches_any(answer, keys)
        if match:
            result = self._result(activity, True, answer,
                                  f"{match.capitalize()} match with the answer key. {source_note}",
                                  0.95 if match == "exact" else 0.9)
        elif not answer or not answer.strip():
            result = self._result(activity, False, answer, f"No answer was given. {source_note}", 0.95)
            result.error_tags = ["no_answer"]
        else:
            verdict = None
            if not activity.choices and activity.task != "dictation":
                # Free text: the answer may be right in other words or with a typo ("alot" = "many").
                verdict = judge_meaning(activity_question(activity), keys, answer, mode=answer_mode(keys),
                                        llm=self._llm)
            if verdict is not None and verdict.same_meaning:
                result = self._result(activity, True, answer,
                                      f"Same meaning as the answer key (AI meaning check: {verdict.reason}). "
                                      f"{source_note}", 0.9)
            else:
                detail = (f" AI meaning check: {verdict.reason}" if verdict is not None else "")
                result = self._result(activity, False, answer,
                                      f"The answer does not equal any accepted answer.{detail} {source_note}", 0.95)
                if tags_when_wrong:
                    result.error_tags = list(tags_when_wrong)
            if verdict is not None:
                result.metrics = {**result.metrics, "meaning_check": verdict.same_meaning}
        result.score = 1.0 if result.correct else 0.0
        result.measured = ["answer-key match"] + (["meaning (AI check)"] if "meaning_check" in result.metrics else [])
        result.reveal = {"reference_answer": activity.expected_answer, **(reveal or {})}
        result.tutor_feedback = keyed_tutor_feedback(
            activity, answer, result.correct, reveal=result.reveal,
            by_meaning=bool(result.correct and not match and result.metrics.get("meaning_check")))
        return result

    def production_precheck(self, activity: Activity, text: str | None, *, min_words: int,
                            source_note: str, asked_words: Optional[int] = None) -> Optional[AgentResult]:
        """Deterministic gate before any rubric scoring: there must be enough Arabic to assess.

        ``min_words`` is the scoring gate (often lower than the task asks, so near-misses still get a
        rubric); ``asked_words`` is the length the task itself asks for, which is what the learner is
        told, so the message never contradicts the task prompt.
        """
        asked = max(asked_words or 0, min_words)
        words = len(tokenize(text))
        if not text or not text.strip():
            result = self._result(activity, False, text, f"No response was given. {source_note}", 0.95)
            result.error_tags = ["no_answer"]
        elif arabic_ratio(text) < 0.6:
            result = self._result(activity, False, text,
                                  f"The response is not written in Arabic script. {source_note}", 0.95)
            result.error_tags = ["not_arabic"]
        elif words < min_words:
            result = self._result(activity, False, text,
                                  f"The response has {words} word(s); the task needs at least "
                                  f"{min_words}. {source_note}", 0.95)
            result.error_tags = ["too_short"]
        else:
            return None
        result.tutor_feedback = {
            "no_answer": "Nothing was submitted yet. Write your answer, then submit it.",
            "not_arabic": "Please write your answer in Arabic letters, then submit it again.",
            "too_short": (f"Your answer has {words} word{'s' if words != 1 else ''}; this task asks for at least "
                          f"{asked}. Reread the task and answer every point it asks about, then submit again."),
        }[result.error_tags[0]]
        result.correction = None
        result.score = 0.0
        result.metrics = {"words": words, "min_words": asked, "scoring_min_words": min_words}
        result.measured = ["task completion (length and script check)"]
        return result

    def rubric_result(self, activity: Activity, text: str, *, task_prompt: str,
                      rubric: list[str], source_note: str, reference: Optional[str] = None,
                      expected_elements: Optional[list[str]] = None,
                      targets: Optional[list[str]] = None,
                      context: Optional[dict[str, Any]] = None,
                      extra_metrics: Optional[dict[str, Any]] = None) -> AgentResult:
        """LLM rubric assessment. Without an LLM the response is held for human review."""
        metrics = {"words": len(tokenize(text)), **(extra_metrics or {})}
        try:  # lexical evidence (CAMeL Tools when installed); never a verdict by itself
            from app.services import arabic_nlp
            stats = arabic_nlp.lexical_stats(text)
            metrics.update({"distinct_lemmas": stats["distinct_lemmas"],
                            "lexical_diversity": stats["lexical_diversity"], "nlp_backend": stats["backend"]})
            if targets:
                metrics["targets_used"] = arabic_nlp.targets_used(text, targets)
        except Exception:  # noqa: BLE001 - NLP is optional evidence
            pass
        llm = self.llm
        if not llm.available():
            result = self._result(activity, None, text,
                                  f"No LLM is configured, so this free response cannot be scored "
                                  f"automatically; it is saved for teacher review. {source_note}",
                                  0.0, needs_review=True)
            result.error_tags = ["review_needed"]
            result.vocabulary_difficulties = []
            result.metrics = metrics
            result.not_measured = ["grammar, vocabulary and task completion (no LLM configured)"]
            return result
        try:
            evaluation: RubricEvaluation = evaluate_with_rubric(
                llm, skill=self.skill.value, level=activity.level.value, task_prompt=task_prompt,
                rubric=rubric, learner_text=text, reference=reference,
                expected_elements=expected_elements, targets=targets,
                revision_note=(context or {}).get("revision_note"))
        except LLMError as exc:
            result = self._result(activity, None, text,
                                  f"Automatic scoring failed ({str(exc)[:160]}); the response is "
                                  f"saved for teacher review. {source_note}", 0.0, needs_review=True)
            result.error_tags = ["review_needed", "llm_error"]
            result.vocabulary_difficulties = []
            result.metrics = metrics
            return result
        passed = evaluation.passed()
        result = self._result(activity, passed, text,
                              f"Rubric assessment by {llm.name}: overall {evaluation.overall:.2f} "
                              f"(pass mark {PASS_SCORE}). {source_note}", 0.8)
        result.correction = None  # free production has no single correct answer
        result.score = round(evaluation.overall, 3)
        names = {s.criterion: align_criterion(s.criterion, rubric) for s in evaluation.scores}
        result.rubric_scores = {names[s.criterion]: round(s.score, 3) for s in evaluation.scores}
        result.tutor_feedback = evaluation.feedback
        result.generated_by = llm.name
        result.error_tags = [] if passed else ["rubric_below_pass_mark"]
        result.vocabulary_difficulties = []
        result.metrics = {**metrics, "task_completed": evaluation.task_completed}
        result.measured = list(result.rubric_scores)
        result.reveal = {
            "corrections": [c.model_dump() for c in evaluation.corrections],
            "strengths": evaluation.strengths,
            "criterion_comments": {names[s.criterion]: s.comment for s in evaluation.scores if s.comment},
            **({"example_response": reference} if reference else {}),
        }
        return result
