"""Reading skill agent backed by the processed Faseeh reading dataset and Gemini lessons.

Responsibilities are kept separate:

* dataset access and validation live in :mod:`app.data.reading_dataset`;
* lesson generation (Gemini, with an offline template) is :meth:`ReadingAgent.generate_lesson`;
* assessment is deterministic against the source answer key (:func:`evaluate_answer`). Optional
  Gemini grading only adds evidence for human review and never approves an answer by itself, so
  learner mastery still changes only through the Supervisor after Critic approval.

Run ``python -m app.agents.reading_agent --help`` for the manual pipeline-dataset / Gemini check.
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, ValidationError

from app.services.answer_judge import activity_question, answer_mode, judge_meaning
from app.agents.content_agent import ContentSkillAgent, keyed_tutor_feedback
from app.content.models import ContentRecord, Question
from app.content.models import ReadingRecord as ContentReadingRecord
from app.data.reading_dataset import (
    CEFR_LEVELS,
    READING_TASKS,
    NoMatchingRecordsError,
    ReadingDatasetError,
    ReadingRecord,
    default_dataset_path,
    get_reading_dataset,
    get_reading_exercise,
    load_reading_records,
    reading_dataset_stats,
)
from app.integrations.gemini_client import (GeminiError, GeminiResponseError, configured_model,
                                             generate_text)
from app.schemas.responses import Activity, ActivityType, AgentResult, ProficiencyLevel, Skill
from app.services.arabic_text import normalize_answer, same_base_text
from app.services.shared_memory import LearnerState

__all__ = [
    "ReadingAgent", "ReadingLesson", "ReadingRecord", "AnswerEvaluation", "evaluate_answer",
    "load_reading_records", "get_reading_exercise", "reading_dataset_stats",
]

logger = logging.getLogger(__name__)

SYSTEM_IDENTITY = ("You are فصيح (Faseeh), an encouraging and expert Modern Standard Arabic reading "
                   "tutor for non-native Arabic speakers.")
TUTOR_RULES = """\
- Explain in clear English; write Arabic in correct Arabic script.
- Use Modern Standard Arabic (فصحى) only; never introduce dialectal Arabic.
- Keep the original Arabic text exactly as given. Never change its meaning or wording.
- Add diacritics (تشكيل) only where requested and only as vowel marks on the given letters.
- Adapt explanations and question difficulty to the learner's CEFR level.
- Encourage independent comprehension: never reveal the answer to any question you ask, and never
  give a full English translation of the text the learner is being tested on.
- Do not invent facts that are not in the text.
- Reply with a single JSON object only."""

LEVEL_GUIDANCE: dict[str, str] = {
    "A1": "Beginner: common words, basic sentences, familiar everyday topics, simple comprehension.",
    "A2": "Elementary: short paragraphs, everyday situations, basic descriptions, simple information retrieval.",
    "B1": "Intermediate: connected texts, familiar topics, main ideas, supporting details, contextual vocabulary.",
    "B2": "Upper intermediate: longer texts, arguments, opinions, implied meanings, more complex vocabulary.",
    "C1": "Advanced: complex texts, detailed comprehension, nuanced meaning, tone, and inference.",
    "C2": "Proficient: sophisticated texts, subtle meanings, rhetorical features, complex interpretation.",
}
# Diacritize fully for beginners; above B1 only on request (ambiguous words), never for long passages.
FULL_DIACRITICS_LEVELS = {"A1", "A2", "B1"}
MAX_DIACRITIZE_CHARS = 400

TASK_PEDAGOGY: dict[str, str] = {
    "word_meaning": ("Present the Arabic word. Ask the learner to identify its English meaning. Give "
                     "2-3 short MSA contextual example sentences that do not translate the word. "
                     "Test vocabulary recognition; do not list the target word in the vocabulary."),
    "read_sentence": ("Present the Arabic sentence. Help the learner understand its structure "
                      "(word order, key particles, verb/subject, agreement) at the learner's level. "
                      "Ask a comprehension or translation question about the sentence."),
    "read_passage": ("Present the complete passage. Identify its important vocabulary. Ask questions "
                     "about the main idea and about specific details."),
    "comprehension": ("Present the supplied reading context. Generate comprehension questions that "
                      "test understanding (main idea, details, inference appropriate to the level) "
                      "rather than memorization. The source question is assessed separately; your "
                      "questions are practice questions."),
}
TASK_INSTRUCTIONS: dict[str, str] = {
    "word_meaning": "Read the Arabic word and give its English meaning.",
    "read_sentence": "Read the Arabic sentence carefully, then answer the question.",
    "read_passage": "Read the whole Arabic passage, then answer the questions.",
    "comprehension": "Read the Arabic text and answer the question in Arabic using information from the text.",
}
TASK_TO_ACTIVITY_TYPE: dict[str, ActivityType] = {
    "word_meaning": ActivityType.word,
    "read_sentence": ActivityType.sentence,
    "read_passage": ActivityType.passage,
    "comprehension": ActivityType.passage,
}
ACTIVITY_TYPE_TO_TASKS: dict[ActivityType, tuple[str, ...]] = {
    ActivityType.word: ("word_meaning",),
    ActivityType.sentence: ("read_sentence",),
    ActivityType.passage: ("read_passage", "comprehension"),
}
# Preferred task order when the caller does not request an activity type (pipeline mode).
LEVEL_TASK_PREFERENCE: dict[str, tuple[str, ...]] = {
    "A1": ("word_meaning", "read_sentence", "read_passage", "comprehension"),
    "A2": ("read_sentence", "word_meaning", "read_passage", "comprehension"),
    "B1": ("read_passage", "read_sentence", "comprehension", "word_meaning"),
    "B2": ("read_passage", "comprehension", "read_sentence", "word_meaning"),
    "C1": ("comprehension", "read_passage", "read_sentence", "word_meaning"),
    "C2": ("comprehension", "read_passage", "read_sentence", "word_meaning"),
}

ACTIVITY_ID_PREFIX = "reading:"
FEEDBACK_CORRECT = "Correct. Well done!"
FEEDBACK_INCORRECT = "Not quite. Reread the text and try again."
CRITERION_KEYED = ("Compared with the source dataset answer key after normalizing whitespace, punctuation, "
                   "letter case, Arabic diacritics, tatweel, and hamza-on-alef spelling.")
CRITERION_UNKEYED = ("The source dataset provides no answer key for this item; responses are saved for "
                     "teacher review.")
OFFLINE_GENERATOR = "offline-template"
SYNTHETIC_SOURCE = "synthetic demonstration catalog (no dataset record for this level/type)"


# --------------------------------------------------------------------------- lesson models

class VocabularyItem(BaseModel):
    arabic: str
    english: str
    note: Optional[str] = None


class LessonQuestion(BaseModel):
    question: str
    focus: str = "comprehension"  # e.g. meaning, structure, main_idea, detail, inference, translation
    assessed: bool = False  # True only for the dataset question that has a source answer key


class GeneratedLessonContent(BaseModel):
    """Shape Gemini must return (validated before use)."""

    diacritized_arabic: Optional[str] = None
    vocabulary: list[VocabularyItem] = Field(default_factory=list)
    explanation: str = Field(min_length=1)
    structure_notes: Optional[str] = None
    contextual_examples: list[str] = Field(default_factory=list)
    questions: list[LessonQuestion] = Field(min_length=1)
    encouragement: str = ""


class ReadingLesson(BaseModel):
    """Student-facing reading lesson. Never contains the answer key."""

    record_id: str
    level: str
    task: str
    source: Optional[str] = None
    topic: Optional[str] = None
    level_focus: str
    instructions: str
    arabic_text: str  # original dataset text, unchanged
    diacritized_arabic: Optional[str] = None  # generated; verified to add vowel marks only
    source_translation_withheld: bool = False  # dataset English exists; revealed only after answering
    vocabulary: list[VocabularyItem] = Field(default_factory=list)
    explanation: str
    structure_notes: Optional[str] = None
    contextual_examples: list[str] = Field(default_factory=list)
    questions: list[LessonQuestion]
    encouragement: str
    answer_withheld: bool = True
    generated_by: str  # the Gemini model name, or OFFLINE_GENERATOR
    notice: str
    warnings: list[str] = Field(default_factory=list)


# --------------------------------------------------------------------------- assessment

@dataclass(frozen=True)
class AnswerEvaluation:
    """Deterministic comparison of a learner answer with source answer keys."""

    status: Literal["correct", "incorrect", "partial", "review", "no_answer_key"]
    match: Optional[Literal["exact", "normalized"]] = None
    detail: str = ""


def answer_keys_for(record: ReadingRecord) -> list[str]:
    """Source answer keys: ``answer``/``accepted_answers``, plus the English for word/sentence tasks."""
    keys = record.answer_keys()
    if record.task in ("word_meaning", "read_sentence") and record.english and record.english not in keys:
        keys = [record.english, *keys]
    return keys


def evaluate_answer(record: ReadingRecord, answer: Optional[str]) -> AnswerEvaluation:
    """Exact, then normalized matching. No fuzzy matching ever marks an answer correct."""
    keys = answer_keys_for(record)
    if not keys:
        return AnswerEvaluation("no_answer_key", detail="The dataset has no answer key for this record.")
    if not answer or not answer.strip():
        return AnswerEvaluation("incorrect", detail="No answer was given.")
    if any(answer.strip() == key.strip() for key in keys):
        return AnswerEvaluation("correct", "exact", "Exact match with the source answer key.")
    given = normalize_answer(answer)
    normalized_keys = [normalize_answer(key) for key in keys]
    if given and given in normalized_keys:
        return AnswerEvaluation("correct", "normalized", "Match after orthographic normalization.")
    padded = f" {given} "
    if given and any(f" {key} " in padded or padded in f" {key} " for key in normalized_keys if key):
        return AnswerEvaluation("partial", detail="Answer overlaps the answer key but is not equivalent.")
    return AnswerEvaluation("review", detail="Answer differs from the answer key; semantic review needed.")


class LLMVerdict(BaseModel):
    verdict: Literal["correct", "partially_correct", "incorrect"]
    rationale: str = ""


# --------------------------------------------------------------------------- agent

class ReadingAgent(ContentSkillAgent):
    """Reading specialist used by the Supervisor.

    Two content modes:

    * **content mode** (default): serves the approved, licence-checked records in
      ``app/data/learning_content/processed/reading.jsonl`` through the shared content store;
    * **pipeline mode** (``dataset_path`` given): serves a raw ``reading.jsonl`` produced by the
      team pipeline (``scripts/data_pipeline``), kept for local experiments and the manual CLI.

    Lessons, answer evaluation and the Critic contract are identical in both modes.
    """

    skill = Skill.reading
    content_skill = "reading"
    TYPE_TASKS = {ActivityType.word: ("word_meaning",), ActivityType.sentence: ("read_sentence",),
                  ActivityType.passage: ("read_passage", "comprehension")}

    def __init__(self, *, client: Any = None, dataset_path: Optional[Path | str] = None,
                 randomize: bool = False, seed: Optional[int] = None,
                 allow_synthetic_fallback: bool = True, llm_assessment: bool = False,
                 store: Any = None, llm: Any = None) -> None:
        """
        Args:
            client: Optional pre-built ``genai.Client`` (tests inject mocks); otherwise the shared
                lazily created client is used when a lesson is generated.
            dataset_path: Path to a pipeline ``reading.jsonl``; switches the agent to pipeline mode.
            randomize/seed: Random rather than first-unseen record selection (pipeline mode).
            allow_synthetic_fallback: When no record exists for a requested level/type, return
                the legacy synthetic catalog item (labelled via ``Activity.source``).
            llm_assessment: Ask Gemini for a grounded verdict on non-matching answers. The verdict
                is evidence for review only; it never approves an answer.
            store/llm: Content store and LLM service overrides (content mode; tests).
        """
        super().__init__(store=store, llm=llm, allow_synthetic_fallback=allow_synthetic_fallback)
        self._client = client
        self.dataset_path = dataset_path
        self.randomize = randomize
        self.seed = seed
        self.llm_assessment = llm_assessment
        # Records handed out that are not in the dataset index (e.g. injected); dataset records
        # are resolved through the index so this does not grow with normal use.
        self._issued: dict[str, ReadingRecord] = {}
        # Content mode: activity id -> legacy-shaped record used by lessons and evaluation.
        self._legacy: dict[str, ReadingRecord] = {}

    @property
    def pipeline_mode(self) -> bool:
        return self.dataset_path is not None

    # ----------------------------------------------------------------- content mode

    def build_activities(self, record: ContentRecord) -> list[Activity]:
        assert isinstance(record, ContentReadingRecord)
        questions: list[Optional[Question]] = list(record.questions) or [None]
        activities = []
        for number, question in enumerate(questions, start=1):
            suffix = f"#q{number}" if len(questions) > 1 else ""
            activity_id = f"{record.id}{suffix}"
            legacy = legacy_record_from_content(record, question, activity_id)
            self._legacy[activity_id] = legacy
            keys = answer_keys_for(legacy)
            choices = list(question.choices) if question else []
            if record.task == "word_meaning":
                prompt = "What does this Arabic word mean in English?"
            elif record.task == "read_sentence":
                prompt = (question.question if question and choices else
                          "Translate the Arabic sentence into English." if keys else
                          "Read the sentence aloud, then explain its meaning in English.")
            else:
                prompt = (question.question if question else
                          "Read the passage and summarize its main idea in English.")
            activities.append(Activity(
                **{**self.common_fields(record),
                   "approved_feedback_correct": FEEDBACK_CORRECT,
                   "approved_feedback_incorrect": FEEDBACK_INCORRECT},
                activity_id=activity_id, activity_type=TASK_TO_ACTIVITY_TYPE[record.task],
                prompt=prompt,
                instructions=f"{TASK_INSTRUCTIONS[record.task]} Level focus: {LEVEL_GUIDANCE[record.level]}",
                content=record.content, choices=choices,
                expected_answer=keys[0] if keys else "", accepted_answers=keys[1:],
                english=record.english_translation,
                assessment_criteria=[CRITERION_KEYED if keys else CRITERION_UNKEYED],
                vocabulary=[record.content] if record.task == "word_meaning" else [],
                details={"title": record.title, "topic": record.topic,
                         "text_type": record.text_type, "question_number": number,
                         "question_count": len(questions),
                         "english_available": bool(record.english_translation)}))
        return activities

    # ----------------------------------------------------------------- activity selection

    def generate_activity(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                          catalog: list[Activity]) -> Activity:
        if self.pipeline_mode:
            return self._select_pipeline(level, activity_type, catalog, exclude_ids=())
        return super().generate_activity(level, activity_type, catalog)

    def generate_for_learner(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                             catalog: list[Activity], learner_state: LearnerState,
                             task: Optional[str] = None) -> Activity:
        if self.pipeline_mode:
            seen = {entry.get("activity_id") for entry in learner_state.history}
            seen_records = {aid[len(ACTIVITY_ID_PREFIX):].split("@L", 1)[0]
                            for aid in seen if isinstance(aid, str) and aid.startswith(ACTIVITY_ID_PREFIX)}
            return self._select_pipeline(level, activity_type, catalog, exclude_ids=seen_records)
        return super().generate_for_learner(level, activity_type, catalog, learner_state, task)

    def _select_pipeline(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                         catalog: list[Activity], exclude_ids: set[str] | tuple) -> Activity:
        lvl = ProficiencyLevel(level).value
        dataset = get_reading_dataset(self.dataset_path)
        wanted = (ACTIVITY_TYPE_TO_TASKS[activity_type] if activity_type is not None
                  else LEVEL_TASK_PREFERENCE[lvl])
        for task in wanted:
            if dataset.filter(level=lvl, task=task):
                record = get_reading_exercise(lvl, task, exclude_ids=exclude_ids,
                                              randomize=self.randomize, seed=self.seed,
                                              path=self.dataset_path)
                return self.record_to_activity(record)
        requested = activity_type.value if activity_type is not None else "any"
        if self.allow_synthetic_fallback:
            try:
                fallback = self._generate(ProficiencyLevel(lvl), activity_type, catalog)
            except ValueError:
                fallback = None
            if fallback is not None:
                logger.warning("No dataset reading record for %s/%s; using synthetic catalog item %s",
                               lvl, requested, fallback.activity_id)
                return fallback.model_copy(update={"source": SYNTHETIC_SOURCE})
        available = dataset.available_tasks(lvl)
        raise NoMatchingRecordsError(
            f"No reading records for level {lvl} with activity type '{requested}'. "
            f"Available tasks at {lvl}: {', '.join(available) or 'none'}."
        )

    def activity_id_for(self, record: ReadingRecord) -> str:
        """``reading:<source id>``; duplicated source ids get ``@L<line>`` to stay unique."""
        if self.pipeline_mode:
            try:
                duplicate = get_reading_dataset(self.dataset_path).is_duplicate(record.id)
            except ReadingDatasetError:
                duplicate = False
        else:
            duplicate = False
        suffix = f"@L{record.line_number}" if duplicate and record.line_number else ""
        return f"{ACTIVITY_ID_PREFIX}{record.id}{suffix}"

    def record_for_activity(self, activity_id: str) -> Optional[ReadingRecord]:
        """Legacy-shaped record behind an activity id (lessons and evaluation use this shape)."""
        if activity_id in self._issued:
            return self._issued[activity_id]
        if not activity_id.startswith(ACTIVITY_ID_PREFIX):
            return None
        if not self.pipeline_mode:
            if activity_id not in self._legacy:
                content = self.content_record_for(activity_id)
                if content is not None and content.skill == "reading":
                    self.activities_for(content)  # fills self._legacy
            return self._legacy.get(activity_id)
        record_id, _, line = activity_id[len(ACTIVITY_ID_PREFIX):].partition("@L")
        try:
            dataset = get_reading_dataset(self.dataset_path)
        except ReadingDatasetError:
            return None
        return dataset.get(record_id, int(line) if line.isdigit() else None)

    def find_activity(self, activity_id: str) -> Activity | None:
        if not self.pipeline_mode and activity_id not in self._issued:
            found = super().find_activity(activity_id)
            if found is not None:
                return found
        record = self.record_for_activity(activity_id)
        return self.record_to_activity(record) if record else None

    def record_to_activity(self, record: ReadingRecord) -> Activity:
        """Convert a pipeline record to the shared Activity schema (answer kept server-side)."""
        keys = answer_keys_for(record)
        activity_id = self.activity_id_for(record)
        if self.record_for_activity(activity_id) != record:  # not resolvable from an index
            self._issued[activity_id] = record
        if record.task == "word_meaning":
            prompt = "What does this Arabic word mean in English?"
        elif record.task == "read_sentence":
            prompt = ("Translate the Arabic sentence into English." if keys else
                      "Read the sentence aloud, then explain its meaning in English.")
        else:
            prompt = (display_question(record) if record.question else
                      "Read the passage and summarize its main idea in English.")
        return Activity(
            activity_id=activity_id,
            skill=Skill.reading,
            level=ProficiencyLevel(record.level),
            activity_type=TASK_TO_ACTIVITY_TYPE[record.task],
            prompt=prompt,
            instructions=f"{TASK_INSTRUCTIONS[record.task]} Level focus: {LEVEL_GUIDANCE[record.level]}",
            content=record.arabic,
            choices=[],
            expected_answer=keys[0] if keys else "",
            accepted_answers=keys[1:],
            english=record.english,
            assessment_criteria=[CRITERION_KEYED if keys else CRITERION_UNKEYED],
            vocabulary=[record.arabic] if record.task == "word_meaning" else [],
            approved_feedback_correct=FEEDBACK_CORRECT,
            approved_feedback_incorrect=FEEDBACK_INCORRECT,
            task=record.task,
            source=record.source,
            level_basis="estimated" if record.source else None,
        )

    # ----------------------------------------------------------------- teaching

    def lesson(self, activity: Activity, *, use_llm: bool = False) -> Optional[dict[str, Any]]:
        record = self.record_for_activity(activity.activity_id)
        if record is None:
            return None
        lesson = self.generate_lesson(record, use_llm=use_llm)
        return {**lesson.model_dump(), "review_status": activity.review_status}

    # ----------------------------------------------------------------- assessment

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState,
               context: Optional[dict[str, Any]] = None) -> AgentResult:
        record = self.record_for_activity(activity.activity_id)
        if record is None:  # legacy synthetic catalog item
            correct = bool(answer and answer.strip().casefold() == activity.expected_answer.casefold())
            return self._result(activity, correct, answer,
                                "Exact match against the synthetic activity answer key.")
        response = answer if answer and answer.strip() else transcript
        reveal = {"reference_answer": activity.expected_answer}
        if record.english and record.english != activity.expected_answer:
            reveal["english_translation"] = record.english
        if activity.choices:  # multiple choice: a wrong choice is simply incorrect
            result = self.keyed_result(activity, response,
                                       source_note=f"Record {record.id} ({record.source}).",
                                       reveal=reveal, tags_when_wrong=["reading_comprehension"])
            return result
        outcome = evaluate_answer(record, response)
        if outcome.status == "correct":
            confidence = 0.95 if outcome.match == "exact" else 0.9
            result = self._result(activity, True, response,
                                  f"{outcome.detail} Record {record.id} ({record.source}).", confidence)
            result.score, result.reveal = 1.0, reveal
            result.measured = ["answer-key match"]
            result.tutor_feedback = keyed_tutor_feedback(activity, response, True, reveal=reveal)
            return result
        if outcome.status == "incorrect":
            result = self._result(activity, False, response,
                                  f"{outcome.detail} Record {record.id} ({record.source}).", 0.95)
            result.score, result.reveal = 0.0, reveal
            result.error_tags = ["no_answer"] if not response else ["reading_comprehension"]
            result.measured = ["answer-key match"]
            result.tutor_feedback = keyed_tutor_feedback(activity, response, False, reveal=reveal)
            return result
        tags = {"no_answer_key": ["no_answer_key"], "partial": ["partial_answer"],
                "review": ["review_needed"]}[outcome.status]
        evidence = f"{outcome.detail} Record {record.id} ({record.source})."
        if outcome.status in ("partial", "review") and response:
            # Different wording: the AI meaning check decides (same keys and question as the Critic).
            keys = [activity.expected_answer, *activity.accepted_answers]
            verdict = judge_meaning(activity_question(activity), keys, response, mode=answer_mode(keys),
                                    llm=self._llm)
            if verdict is not None:
                result = self._result(activity, verdict.same_meaning, response,
                                      f"{evidence} AI meaning check: {verdict.reason}", 0.9)
                result.score, result.reveal = (1.0 if verdict.same_meaning else 0.0), reveal
                result.metrics = {**result.metrics, "meaning_check": verdict.same_meaning}
                result.measured = ["answer-key match", "meaning (AI check)"]
                result.tutor_feedback = keyed_tutor_feedback(activity, response, verdict.same_meaning,
                                                             by_meaning=verdict.same_meaning, reveal=reveal)
                if not verdict.same_meaning:
                    result.error_tags = ["reading_comprehension"]
                return result
        if self.llm_assessment and outcome.status in ("partial", "review"):
            try:
                verdict = self.llm_verdict(record, response or "")
                tags.append(f"llm_verdict:{verdict.verdict}")
                evidence += (f" Gemini verdict (advisory, not applied): {verdict.verdict} - "
                             f"{verdict.rationale[:300]}")
            except GeminiError as exc:
                evidence += f" Gemini review unavailable: {exc}"
        result = self._result(activity, None, response, evidence, 0.5, needs_review=True)
        result = result.model_copy(update={"error_tags": tags, "vocabulary_difficulties": []})
        result.not_measured = ["semantic equivalence of a free answer (held for teacher review)"]
        return result

    def llm_verdict(self, record: ReadingRecord, answer: str) -> LLMVerdict:
        """Grounded semantic grading for review. Never used to approve answers automatically."""
        keys = answer_keys_for(record)
        prompt = textwrap.dedent(f"""\
            Grade a learner's answer to an Arabic reading question. Use ONLY the text, question,
            and reference answer below; do not use outside knowledge or invent facts.
            Return JSON: {{"verdict": "correct" | "partially_correct" | "incorrect", "rationale": "<one sentence in English>"}}

            Task: {record.task}  Level: {record.level}
            Text (Arabic): {record.arabic}
            Question: {display_question(record) if record.question else record.task}
            Reference answer(s): {json.dumps(keys, ensure_ascii=False)}
            Learner answer: {answer}""")
        text = generate_text(prompt, system_instruction=SYSTEM_IDENTITY, client=self._client,
                             temperature=0.0)
        try:
            return LLMVerdict.model_validate(_parse_json(text))
        except (ValueError, ValidationError) as exc:
            raise GeminiResponseError(f"Malformed grading response: {exc}") from exc

    # ----------------------------------------------------------------- lessons

    def build_lesson_prompt(self, record: ReadingRecord) -> str:
        """User prompt for lesson generation, built from ``student_view`` without answer keys.

        Source English translations are also left out: for word/sentence tasks they are the answer
        key, and for passages a full translation would give away the comprehension questions.
        """
        view = record.student_view()
        diacritize = (record.level in FULL_DIACRITICS_LEVELS
                      and len(record.arabic) <= MAX_DIACRITIZE_CHARS)
        lines = [
            f"Learner CEFR level: {record.level} - {LEVEL_GUIDANCE[record.level]}",
            f"Task type: {record.task}",
            f"Pedagogy for this task: {TASK_PEDAGOGY[record.task]}",
            "",
            "Original Arabic text (dataset, do not alter):",
            view["arabic"],
        ]
        if view.get("topic"):
            lines += ["", f"Topic (dataset): {view['topic']}"]
        if view.get("question"):
            lines += ["", f"Source question (assessed separately, do not answer it): {display_question(record)}"]
        lines += [
            "",
            "Diacritics: " + ("provide the fully diacritized text in diacritized_arabic, adding only "
                              "vowel marks to the exact same letters." if diacritize else
                              "set diacritized_arabic to null (not appropriate for this level/length)."),
            "Match vocabulary choice and question difficulty to the learner level: do not simplify "
            "advanced material into beginner content, and do not make beginner material harder.",
            "",
            "Return JSON with exactly these keys:",
            '{"diacritized_arabic": string|null, '
            '"vocabulary": [{"arabic": string, "english": string, "note": string|null}], '
            '"explanation": string (English), "structure_notes": string|null, '
            '"contextual_examples": [string], '
            '"questions": [{"question": string, "focus": string}] (1-4 questions, unanswered), '
            '"encouragement": string}',
        ]
        return "\n".join(lines)

    def system_instruction(self) -> str:
        return f"{SYSTEM_IDENTITY}\n\n{TUTOR_RULES}"

    def generate_lesson(self, record: ReadingRecord, *, use_llm: bool = True,
                        on_error: Literal["offline", "raise"] = "offline") -> ReadingLesson:
        """Build a structured lesson for ``record``.

        With ``use_llm`` Gemini adds vocabulary, explanations, diacritics, and practice questions.
        If Gemini is unavailable or returns malformed output, an offline template lesson is
        returned with the failure recorded in ``warnings`` (or the error is raised when
        ``on_error="raise"``).
        """
        if not use_llm:
            return self.offline_lesson(record)
        try:
            text = generate_text(self.build_lesson_prompt(record),
                                 system_instruction=self.system_instruction(), client=self._client)
            try:
                content = GeneratedLessonContent.model_validate(_parse_json(text))
            except (ValueError, ValidationError) as exc:
                raise GeminiResponseError(f"Malformed lesson response from Gemini: {exc}") from exc
        except GeminiError as exc:
            if on_error == "raise":
                raise
            lesson = self.offline_lesson(record)
            lesson.warnings.append(f"Gemini lesson generation failed; offline lesson shown. {exc}")
            return lesson
        return self._assemble_lesson(record, content)

    def offline_lesson(self, record: ReadingRecord) -> ReadingLesson:
        """Deterministic lesson from dataset fields only (no generated vocabulary or translation)."""
        questions = [LessonQuestion(question=q, focus=f) for q, f in _template_questions(record)]
        return self._lesson_shell(
            record,
            explanation=f"{TASK_INSTRUCTIONS[record.task]} Take your time and read the text twice.",
            questions=questions,
            encouragement="You can do this - try answering before checking anything else.",
            generated_by=OFFLINE_GENERATOR,
        )

    def _assemble_lesson(self, record: ReadingRecord, content: GeneratedLessonContent) -> ReadingLesson:
        warnings: list[str] = []
        diacritized = content.diacritized_arabic
        if diacritized and not same_base_text(record.arabic, diacritized):
            warnings.append("Generated diacritized text altered the letters of the original; discarded.")
            diacritized = None
        questions = [LessonQuestion(question=q.question, focus=q.focus) for q in content.questions]
        if record.question:
            questions.insert(0, LessonQuestion(question=display_question(record), focus="source_question"))
        lesson = self._lesson_shell(
            record,
            explanation=content.explanation,
            questions=questions,
            encouragement=content.encouragement or "Give it a try before checking the answer!",
            generated_by=configured_model(),
            diacritized_arabic=diacritized,
            vocabulary=content.vocabulary,
            structure_notes=content.structure_notes,
            contextual_examples=content.contextual_examples,
            warnings=warnings,
        )
        return _redact_answer_leaks(lesson, record)

    def _lesson_shell(self, record: ReadingRecord, **fields: Any) -> ReadingLesson:
        keys = answer_keys_for(record)
        for question in fields.get("questions", []):
            question.assessed = question.focus == "source_question" and bool(keys)
        return ReadingLesson(
            record_id=record.id,
            level=record.level,
            task=record.task,
            source=record.source,
            topic=record.topic,
            level_focus=LEVEL_GUIDANCE[record.level],
            instructions=TASK_INSTRUCTIONS[record.task],
            arabic_text=record.arabic,
            source_translation_withheld=bool(record.english),
            notice=("Arabic text and source_* fields come from the dataset. Vocabulary glosses, "
                    "explanations, diacritics, and practice questions are AI-generated assistance."
                    if fields.get("generated_by") != OFFLINE_GENERATOR else
                    "Offline lesson built only from dataset fields."),
            **fields,
        )


def legacy_record_from_content(record: "ContentReadingRecord", question: Optional[Question],
                               activity_id: str) -> ReadingRecord:
    """Shape an approved content record like a pipeline record (lessons/evaluation reuse it)."""
    data: dict[str, Any] = {
        "id": activity_id[len(ACTIVITY_ID_PREFIX):] if activity_id.startswith(ACTIVITY_ID_PREFIX)
        else activity_id,
        "level": record.level, "task": record.task, "arabic": record.content,
        "english": record.english_translation, "source": record.source,
        "type": record.text_type, "topic": record.topic,
    }
    if question is not None:
        data["answer"] = question.answer
        data["accepted_answers"] = list(question.accepted_answers)
        if record.task in ("comprehension", "read_passage"):
            data["question"] = question.question
    return ReadingRecord.from_source(data)


# --------------------------------------------------------------------------- helpers

def display_question(record: ReadingRecord) -> str:
    """Learner-facing question. WikiReading questions are property labels about a topic."""
    question = (record.question or "").strip()
    if record.topic and not question.endswith(("?", "؟")):
        return f"{question} — {record.topic}؟ (Answer in Arabic from the text.)"
    return f"{question} (Answer in Arabic from the text.)"


def _template_questions(record: ReadingRecord) -> list[tuple[str, str]]:
    if record.task == "word_meaning":
        return [("What is the English meaning of this word?", "meaning")]
    if record.task == "read_sentence":
        if answer_keys_for(record):
            return [("Translate this sentence into English.", "translation")]
        return [("What is this sentence about? Explain its meaning in English.", "meaning")]
    questions = [(display_question(record), "source_question")] if record.question else []
    if record.task == "read_passage" or not questions:
        questions.append(("What is the main idea of the passage?", "main_idea"))
    return questions


def _parse_json(text: str) -> Any:
    """Parse model JSON, tolerating Markdown code fences."""
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip())
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def _redact_answer_leaks(lesson: ReadingLesson, record: ReadingRecord) -> ReadingLesson:
    """Drop generated content that reveals an answer key (unless the key is in the text itself)."""
    original = f" {normalize_answer(record.arabic)} "
    keys = [k for k in (normalize_answer(key) for key in answer_keys_for(record))
            if k and f" {k} " not in original]
    if not keys:
        return lesson

    def leaks(text: Optional[str]) -> bool:
        padded = f" {normalize_answer(text)} "
        return any(f" {key} " in padded for key in keys)

    removed = 0
    vocabulary = [v for v in lesson.vocabulary if not (leaks(v.english) or leaks(v.note))]
    examples = [e for e in lesson.contextual_examples if not leaks(e)]
    questions = [q for q in lesson.questions if not leaks(q.question)]
    removed += (len(lesson.vocabulary) - len(vocabulary) + len(lesson.contextual_examples)
                - len(examples) + len(lesson.questions) - len(questions))
    update: dict[str, Any] = {"vocabulary": vocabulary, "contextual_examples": examples,
                              "questions": questions or [LessonQuestion(question=q, focus=f)
                                                         for q, f in _template_questions(record)]}
    for name in ("explanation", "structure_notes", "encouragement"):
        if leaks(getattr(lesson, name)):
            update[name] = TASK_INSTRUCTIONS[record.task] if name == "explanation" else None
            removed += 1
    if update.get("encouragement", "") is None:
        update["encouragement"] = "Give it a try before checking the answer!"
    if removed:
        update["warnings"] = lesson.warnings + [f"Removed {removed} generated item(s) that revealed the answer."]
    return lesson.model_copy(update=update)


# --------------------------------------------------------------------------- manual check (CLI)

def _print_stats(stats: dict[str, Any]) -> None:
    print(f"Dataset: {stats['path']}")
    print(f"Valid records: {stats['total_valid']}   Invalid records: {stats['total_invalid']}")
    header = f"{'Level':<6}{'Total':>8}" + "".join(f"{t:>15}" for t in READING_TASKS) + f"{'English':>9}{'Q&A':>8}"
    print(header)
    for lvl in CEFR_LEVELS:
        row = stats["by_level_task"][lvl]
        print(f"{lvl:<6}{stats['per_level'][lvl]:>8}" + "".join(f"{row[t]:>15}" for t in READING_TASKS)
              + f"{stats['with_english_per_level'][lvl]:>9}{stats['with_question_answer_per_level'][lvl]:>8}")
    print(f"Sources: {stats['per_source']}")
    print(f"Available levels: {[l for l in CEFR_LEVELS if stats['per_level'][l]] or 'none'}")
    print(f"Available tasks: {[t for t in READING_TASKS if stats['per_task'][t]] or 'none'}")
    if stats["unavailable_levels"]:
        print(f"UNAVAILABLE levels: {stats['unavailable_levels']}")
    if stats["unavailable_tasks"]:
        print(f"UNAVAILABLE tasks: {stats['unavailable_tasks']}")
    if stats["duplicate_ids"]:
        print(f"Duplicated ids (kept, disambiguated by line): {stats['duplicate_ids']}")
    for example in stats["invalid_examples"]:
        print(f"  invalid: {example}")


def _print_lesson(lesson: ReadingLesson) -> None:
    print(f"  generated_by: {lesson.generated_by}")
    print(f"  instructions: {lesson.instructions}")
    print(f"  arabic: {lesson.arabic_text[:500]}")
    if lesson.diacritized_arabic:
        print(f"  diacritized: {lesson.diacritized_arabic[:500]}")
    if lesson.source_translation_withheld:
        print("  (source English translation withheld until the learner answers)")
    for item in lesson.vocabulary:
        print(f"  vocab: {item.arabic} = {item.english}" + (f" ({item.note})" if item.note else ""))
    print(f"  explanation: {lesson.explanation}")
    if lesson.structure_notes:
        print(f"  structure: {lesson.structure_notes}")
    for example in lesson.contextual_examples:
        print(f"  example: {example}")
    for i, question in enumerate(lesson.questions, 1):
        print(f"  Q{i} [{question.focus}{', assessed' if question.assessed else ''}]: {question.question}")
    print(f"  encouragement: {lesson.encouragement}")
    for warning in lesson.warnings:
        print(f"  WARNING: {warning}")


def interactive_session(*, level: str = "A1", task: str = "auto", use_llm: bool = True,
                        dataset_path: Optional[Path | str] = None, learner_id: str = "learner",
                        llm_grading: bool = False, randomize: bool = False,
                        seed: Optional[int] = None, input_fn: Any = None) -> int:
    """Learner-style session: lesson -> typed answer -> Supervisor/Critic result -> next exercise.

    Answers go through ``Supervisor.submit`` exactly like the API, so the Critic decides whether
    feedback is shown and whether mastery changes. Answer keys are revealed only after answering.
    """
    from app.agents.supervisor import Supervisor  # local import: supervisor imports this module

    supervisor = Supervisor()
    agent = ReadingAgent(dataset_path=dataset_path or default_dataset_path(), randomize=randomize,
                         seed=seed, allow_synthetic_fallback=False, llm_assessment=llm_grading)
    supervisor.agents[Skill.reading] = agent
    state = supervisor.get_state(learner_id)
    activity_type = TASK_TO_ACTIVITY_TYPE[task] if task in READING_TASKS else None
    current = level
    counts = {"correct": 0, "incorrect": 0, "review": 0, "skipped": 0}

    def ask(prompt: str) -> str:
        try:
            return str((input_fn or input)(prompt)).strip()
        except (EOFError, KeyboardInterrupt):
            return "q"

    print("=" * 78 + "\nFaseeh reading practice - type your answer, 's' to skip, 'q' to quit\n" + "=" * 78)
    while True:
        try:
            activity = supervisor.select_activity(learner_id, Skill.reading, ProficiencyLevel(current),
                                                  activity_type)
        except NoMatchingRecordsError as exc:
            print(f"\n{exc}")
            choice = ask("Choose another level (A1-C2) or q to quit: ").upper()
            if choice in CEFR_LEVELS:
                current = choice
                continue
            break
        record = agent.record_for_activity(activity.activity_id)
        if record is None:  # pragma: no cover - activities here always come from the dataset
            print("Could not resolve the selected activity.")
            break
        print("\n" + "-" * 78 + f"\nLevel {record.level} | {record.task} | source: {record.source} | "
              f"id: {record.id}\n" + "-" * 78)
        if use_llm:
            print("Preparing your lesson...")
        _print_lesson(agent.generate_lesson(record, use_llm=use_llm))
        print(f"\nTASK: {activity.prompt}")
        answer = ask("Your answer: ")
        if answer.lower() == "q":
            break
        if answer.lower() == "s":
            counts["skipped"] += 1
            state.record_attempt({"activity_id": activity.activity_id, "skill": Skill.reading.value,
                                  "answer": None, "approved": False, "correct": None, "skipped": True})
            continue

        before = state.mastery[Skill.reading]
        response = supervisor.submit(learner_id, activity.activity_id, answer)
        result, critic = response["result"], response["critic"]
        if response["state_updated"]:
            outcome = "CORRECT" if result.correct else "INCORRECT"
            counts["correct" if result.correct else "incorrect"] += 1
        else:
            outcome = "SAVED FOR TEACHER REVIEW"
            counts["review"] += 1
        print(f"\n>>> {outcome}")
        print(f"Feedback shown to learner: {response['presented_feedback']}")
        print(f"Agent evidence: {result.evidence}")
        print(f"Critic: {critic.decision.value} - {'; '.join(critic.reasons)}")
        print(f"Reading mastery: {before:.3f} -> {state.mastery[Skill.reading]:.3f}"
              f"{'' if response['state_updated'] else ' (unchanged: not Critic-approved)'}")
        keys = answer_keys_for(record)
        print(f"Reference answer: {' | '.join(keys)}" if keys else
              "Reference answer: none in the dataset for this item.")
        if record.english and record.english not in keys:
            print(f"Source translation: {record.english}")

        nxt = ask("\nEnter = next exercise, l = change level, q = quit: ").lower()
        if nxt == "q":
            break
        if nxt == "l":
            choice = ask("New level (A1-C2): ").upper()
            if choice in CEFR_LEVELS:
                current = choice
            else:
                print(f"Unknown level {choice!r}; staying at {current}.")

    print("\n" + "=" * 78)
    print(f"Session summary: {counts['correct']} correct, {counts['incorrect']} incorrect, "
          f"{counts['review']} awaiting review, {counts['skipped']} skipped. "
          f"Reading mastery {state.mastery[Skill.reading]:.3f}")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    """Manual check: dataset stats, per-level retrieval, and (unless --offline) Gemini lessons."""
    parser = argparse.ArgumentParser(description="Faseeh Reading Agent manual dataset/Gemini check.")
    parser.add_argument("--level", default="all", help="A1..C2 or 'all' (default).")
    parser.add_argument("--task", default="auto",
                        help=f"{', '.join(READING_TASKS)}, 'auto' (one preferred task per level) or 'all'.")
    parser.add_argument("--offline", action="store_true", help="Skip Gemini; dataset + retrieval only.")
    parser.add_argument("--random", action="store_true", help="Random record selection.")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--dataset", default=None, help="Path to reading.jsonl (overrides env).")
    parser.add_argument("--interactive", "-i", action="store_true",
                        help="Practise as a learner: lesson, type an answer, see Critic-reviewed result.")
    parser.add_argument("--llm-grading", action="store_true",
                        help="Interactive: show Gemini's advisory verdict on answers needing review.")
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")

    levels = list(CEFR_LEVELS) if args.level.lower() == "all" else [args.level.strip().upper()]
    if any(lvl not in CEFR_LEVELS for lvl in levels):
        parser.error(f"--level must be one of {', '.join(CEFR_LEVELS)} or 'all'")
    task_arg = args.task.strip().lower()
    if task_arg not in (*READING_TASKS, "auto", "all"):
        parser.error(f"--task must be one of {', '.join(READING_TASKS)}, 'auto' or 'all'")

    if args.interactive:
        try:
            get_reading_dataset(args.dataset)
        except ReadingDatasetError as exc:
            print(f"ERROR: {exc}")
            return 2
        return interactive_session(level=levels[0] if len(levels) == 1 else "A1", task=task_arg,
                                   use_llm=not args.offline, dataset_path=args.dataset,
                                   llm_grading=args.llm_grading, randomize=args.random,
                                   seed=args.seed)

    try:
        dataset = get_reading_dataset(args.dataset)
    except ReadingDatasetError as exc:
        print(f"ERROR: {exc}")
        return 2
    print("=" * 78 + "\nREADING DATASET STATISTICS\n" + "=" * 78)
    _print_stats(dataset.stats())

    agent = ReadingAgent(dataset_path=args.dataset or default_dataset_path(), randomize=args.random,
                         seed=args.seed)
    generated = failures = 0
    for lvl in levels:
        print("\n" + "=" * 78 + f"\nLEVEL {lvl}: {len(dataset.filter(level=lvl))} record(s)\n" + "=" * 78)
        available = dataset.available_tasks(lvl)
        if not available:
            print(f"  Level {lvl} is UNAVAILABLE in the dataset - skipped (no API call).")
            continue
        if task_arg == "all":
            tasks = list(READING_TASKS)
        elif task_arg == "auto":
            tasks = [next(t for t in LEVEL_TASK_PREFERENCE[lvl] if t in available)]
        else:
            tasks = [task_arg]
        for task in tasks:
            try:
                record = get_reading_exercise(lvl, task, randomize=args.random, seed=args.seed,
                                              path=args.dataset)
            except NoMatchingRecordsError as exc:
                print(f"\n  [{task}] UNAVAILABLE: {exc} (no API call)")
                continue
            print(f"\n  [{task}] id={record.id} level={record.level} task={record.task} "
                  f"source={record.source} answer_key={'yes' if answer_keys_for(record) else 'no'}")
            lesson = agent.generate_lesson(record, use_llm=not args.offline)
            if not args.offline:
                if lesson.generated_by != OFFLINE_GENERATOR:
                    generated += 1
                else:
                    failures += 1
            _print_lesson(lesson)
    if not args.offline:
        print(f"\nGemini lessons generated: {generated}; failed (offline fallback shown): {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
