"""Unified learning-content schema shared by all six skills.

One common base model plus one model per skill. Records are stored as JSONL under
``app/data/learning_content/processed/<skill>.jsonl`` and validated with these models before
they are written and again when they are loaded.

Provenance fields (``source``, ``license``, ``attribution``) are mandatory. ``level_basis`` says
where the CEFR label comes from, because most open Arabic corpora carry no CEFR annotation: a
label is never presented as official when it is an estimate.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.arabic_text import contains_arabic

CEFR = Literal["A1", "A2", "B1", "B2", "C1", "C2"]
CEFR_LEVELS: tuple[str, ...] = ("A1", "A2", "B1", "B2", "C1", "C2")
SKILLS: tuple[str, ...] = ("reading", "writing", "listening", "speaking", "vocabulary", "grammar")


class ReviewStatus(str, Enum):
    approved = "approved"        # licensed source + automated validation passed
    team_draft = "team_draft"    # written for Faseeh; awaiting review by an Arabic teacher
    quarantined = "quarantined"  # failed validation or licence check; never served


class LevelBasis(str, Enum):
    source_label = "source_label"              # the source itself provides a CEFR level
    source_readability = "source_readability"  # expert readability label mapped to a CEFR band
    estimated = "estimated"                    # Faseeh length + lexical-band estimator
    curriculum_design = "curriculum_design"    # placed by the team when designing the item


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    question: str = Field(min_length=1)
    answer: str = Field(min_length=1)
    accepted_answers: list[str] = Field(default_factory=list)
    choices: list[str] = Field(default_factory=list)
    explanation: Optional[str] = None

    @model_validator(mode="after")
    def _answer_in_choices(self) -> "Question":
        if self.choices and self.answer not in self.choices:
            raise ValueError("answer must be one of the choices")
        if self.choices and len(set(self.choices)) != len(self.choices):
            raise ValueError("choices must be unique")
        return self

    def keys(self) -> list[str]:
        return [self.answer, *[a for a in self.accepted_answers if a != self.answer]]


class VocabularyNote(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    arabic: str = Field(min_length=1)
    english: Optional[str] = None


class Example(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    arabic: str = Field(min_length=1)
    english: Optional[str] = None
    source: Optional[str] = None


class ContentRecord(BaseModel):
    """Fields every record has, whatever the skill."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(min_length=3, pattern=r"^[A-Za-z0-9_.:\-]+$")
    skill: str
    level: CEFR
    level_basis: LevelBasis
    level_note: Optional[str] = None
    language: Literal["ar"] = "ar"
    variety: Literal["MSA"] = "MSA"
    title: Optional[str] = None
    task: str = Field(min_length=1)
    content: str = ""                       # Arabic text, or "" for prompt-only items
    english_translation: Optional[str] = None
    vocabulary: list[VocabularyNote] = Field(default_factory=list)
    source: str = Field(min_length=1)       # key into manifests/sources.json
    source_id: Optional[str] = None         # identifier inside the source, when it has one
    license: str = Field(min_length=1)
    attribution: str = Field(min_length=1)
    review_status: ReviewStatus
    created_at: str = Field(min_length=10)  # ISO date of import/authoring

    @field_validator("content")
    @classmethod
    def _arabic_content(cls, value: str) -> str:
        if value and not contains_arabic(value):
            raise ValueError("content must contain Arabic script")
        return value

    @model_validator(mode="after")
    def _not_quarantined(self) -> "ContentRecord":
        if self.review_status == ReviewStatus.quarantined:
            raise ValueError("quarantined records cannot be stored as learning content")
        return self


class ReadingRecord(ContentRecord):
    skill: Literal["reading"] = "reading"
    task: Literal["word_meaning", "read_sentence", "read_passage", "comprehension"]
    content: str = Field(min_length=1)
    text_type: Literal["word", "sentence", "passage"]
    topic: Optional[str] = None
    questions: list[Question] = Field(default_factory=list)


class WritingRecord(ContentRecord):
    skill: Literal["writing"] = "writing"
    task: Literal["translate_to_arabic", "dictation", "free_writing", "sentence_construction"]
    prompt: str = Field(min_length=1)                 # English instruction shown to the learner
    objective: str = Field(min_length=1)
    reference_answers: list[str] = Field(default_factory=list)  # answer key / example responses
    rubric: list[str] = Field(default_factory=list)
    grammar_targets: list[str] = Field(default_factory=list)
    vocabulary_targets: list[str] = Field(default_factory=list)
    min_words: Optional[int] = None
    audio: Optional[str] = None                       # dictation only
    # Optional learner help shown under the prompt as "Need some ideas?": short English points
    # that suggest what to write about without giving the answer away.
    ideas: list[str] = Field(default_factory=list)
    # "feedback" for prompts where the learner gives advice or feedback to someone; the interface
    # then labels the response as feedback. Assessment is the same rubric either way.
    response_kind: Literal["answer", "feedback"] = "answer"

    @model_validator(mode="after")
    def _task_requirements(self) -> "WritingRecord":
        if self.task in ("translate_to_arabic", "dictation", "sentence_construction") \
                and not self.reference_answers:
            raise ValueError(f"{self.task} needs at least one reference answer")
        if self.task == "dictation" and not self.audio:
            raise ValueError("dictation needs an audio reference")
        if self.task == "free_writing" and not self.rubric:
            raise ValueError("free_writing needs a rubric")
        return self


class ListeningRecord(ContentRecord):
    skill: Literal["listening"] = "listening"
    task: Literal["listen_and_choose", "listen_and_answer"]
    content: str = Field(min_length=1)                # Arabic transcript (hidden until answered)
    audio: str = Field(min_length=1)
    duration_seconds: Optional[float] = None
    speaker: Optional[str] = None                     # anonymised id only
    speaker_note: Optional[str] = None                # who reads it (e.g. accent), shown to learners
    audio_kind: Literal["human_recording", "tts"] = "human_recording"
    questions: list[Question] = Field(min_length=1)


class SpeakingRecord(ContentRecord):
    skill: Literal["speaking"] = "speaking"
    task: Literal["read_aloud", "repeat_after_audio", "scenario"]
    prompt: str = Field(min_length=1)
    scenario: Optional[str] = None
    expected_elements: list[str] = Field(default_factory=list)
    rubric: list[str] = Field(default_factory=list)
    language_objectives: list[str] = Field(default_factory=list)
    reference_audio: Optional[str] = None
    ideas: list[str] = Field(default_factory=list)   # "Need some ideas?" points (scenarios)
    example: Optional[str] = None                    # model answer shown before recording (scenarios)

    @model_validator(mode="after")
    def _task_requirements(self) -> "SpeakingRecord":
        if self.task in ("read_aloud", "repeat_after_audio") and not self.content:
            raise ValueError(f"{self.task} needs the Arabic target text in content")
        if self.task == "repeat_after_audio" and not self.reference_audio:
            raise ValueError("repeat_after_audio needs reference_audio")
        if self.task == "scenario" and not (self.rubric and self.expected_elements):
            raise ValueError("scenario needs a rubric and expected_elements")
        return self


class VocabularyRecord(ContentRecord):
    skill: Literal["vocabulary"] = "vocabulary"
    task: Literal["vocabulary_entry"] = "vocabulary_entry"
    content: str = Field(min_length=1)                # the word, undiacritized
    lemma: str = Field(min_length=1)                  # dictionary form with diacritics
    english_translation: str = Field(min_length=1)    # primary gloss
    glosses: list[str] = Field(default_factory=list)
    part_of_speech: str = Field(min_length=1)
    romanization: Optional[str] = None
    example: Optional[Example] = None
    frequency: Optional[dict[str, Any]] = None        # corpus counts behind the level estimate


class GrammarRecord(ContentRecord):
    skill: Literal["grammar"] = "grammar"
    task: Literal["grammar_topic"] = "grammar_topic"
    topic: str = Field(min_length=1)
    title: str = Field(min_length=1)
    explanation_en: str = Field(min_length=20)
    explanation_ar: str = Field(min_length=10)
    rules: list[str] = Field(min_length=1)
    examples: list[Example] = Field(min_length=2)
    exceptions: list[str] = Field(default_factory=list)
    exercises: list[Question] = Field(min_length=2)
    cefr_justification: str = Field(min_length=10)
    summary: Optional[str] = None                     # the rule in one or two plain English sentences
    common_mistakes: list[str] = Field(default_factory=list)  # English, learner-facing


AnyRecord = Union[ReadingRecord, WritingRecord, ListeningRecord, SpeakingRecord,
                  VocabularyRecord, GrammarRecord]

RECORD_MODELS: dict[str, type[ContentRecord]] = {
    "reading": ReadingRecord, "writing": WritingRecord, "listening": ListeningRecord,
    "speaking": SpeakingRecord, "vocabulary": VocabularyRecord, "grammar": GrammarRecord,
}


def parse_record(raw: dict[str, Any]) -> ContentRecord:
    """Validate ``raw`` with the model for its ``skill`` (raises ``ValueError`` when invalid)."""
    skill = raw.get("skill") if isinstance(raw, dict) else None
    model = RECORD_MODELS.get(skill)  # type: ignore[arg-type]
    if model is None:
        raise ValueError(f"unknown skill {skill!r}; expected one of {', '.join(SKILLS)}")
    return model.model_validate(raw)
