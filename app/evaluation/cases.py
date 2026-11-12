"""Reproducible evaluation cases.

Offline cases are derived deterministically from the approved content (every skill, every CEFR
level that has content) plus hand-written routing and normalization cases. They test whether the
agents do their educational job (right verdict for right/wrong answers, no key leakage, Critic
agreement), not merely whether code runs. Live cases (Gemini, Whisper) are separate and are
reported as skipped when the service is unavailable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from app.content.models import CEFR_LEVELS
from app.content.store import ContentStore, get_content_store
from app.data.importers.base import stable_shuffle
from app.schemas.responses import Skill

PER_LEVEL = 4  # activities per skill and level in the offline benchmark


@dataclass
class AssessmentCase:
    skill: str
    level: str
    activity_id: str
    task: str
    answer: str
    expected_correct: Optional[bool]       # None = should be held for review
    kind: str                              # correct | wrong | empty | alternative
    source: str = ""


@dataclass
class RoutingCase:
    message: str
    skill: Optional[str]
    level: Optional[str] = None
    task: Optional[str] = None


@dataclass
class NormalizationCase:
    answer: str
    key: str
    should_match: bool
    note: str = ""


ROUTING_CASES: list[RoutingCase] = [
    RoutingCase("I want to practise reading at B1", "reading", "B1"),
    RoutingCase("Can we do some grammar?", "grammar"),
    RoutingCase("help me with vocabulary, I'm a beginner", "vocabulary", "A1"),
    RoutingCase("I'd like a listening exercise", "listening"),
    RoutingCase("let me record myself speaking", "speaking"),
    RoutingCase("I want to write a paragraph (A2)", "writing", "A2", "free_writing"),
    RoutingCase("dictation please", "writing", None, "dictation"),
    RoutingCase("Translate this into Arabic for practice", "writing", None, "translate_to_arabic"),
    RoutingCase("أريد تمارين نحو", "grammar"),
    RoutingCase("أريد أن أتعلم كلمات جديدة", "vocabulary"),
    RoutingCase("تمرين استماع من فضلك", "listening"),
    RoutingCase("أريد قراءة نص C1", "reading", "C1"),
    RoutingCase("conversation practice, advanced", "speaking", "C1", "scenario"),
    RoutingCase("reading comprehension passage B2", "reading", "B2", "comprehension"),
    RoutingCase("what is the meaning of this word", "vocabulary"),
    RoutingCase("hello there", None),
]

NORMALIZATION_CASES: list[NormalizationCase] = [
    NormalizationCase("كِتَابٌ", "كتاب", True, "diacritics ignored"),
    NormalizationCase("احمد", "أحمد", True, "hamza on alef folded"),
    NormalizationCase("مدرسه", "مدرسة", False, "ة/ه distinguishes words"),
    NormalizationCase("علي", "على", False, "ى/ي distinguishes words"),
    NormalizationCase("سؤال", "سوال", False, "ؤ kept"),
    NormalizationCase("كـــتاب", "كتاب", True, "tatweel removed"),
    NormalizationCase("  الكتاب ، الجديد  ", "الكتاب الجديد", True, "punctuation/whitespace"),
    NormalizationCase("٢٠١٤", "2014", True, "Arabic-Indic digits"),
    NormalizationCase("The Book", "the book.", True, "Latin case and punctuation"),
    NormalizationCase("كتاب كبير", "كتاب", False, "extra word is not a match"),
    NormalizationCase("ktab", "كتاب", False, "transliteration never matches"),
    NormalizationCase("", "كتاب", False, "empty"),
]

WRONG_ANSWERS = {"reading": "إجابة خاطئة تمامًا", "listening": "جملة أخرى مختلفة", "vocabulary": "zzz wrong",
                 "grammar": "خطأ", "writing": "نص مختلف تمامًا", "speaking": "كلام آخر"}


def build_assessment_cases(store: Optional[ContentStore] = None, per_level: int = PER_LEVEL
                           ) -> list[AssessmentCase]:
    """Deterministic correct / wrong / empty / alternative cases from approved content."""
    from app.agents.supervisor import Supervisor  # local: avoids import cycles at module load
    supervisor = Supervisor(store=store or get_content_store())
    cases: list[AssessmentCase] = []
    for skill in Skill:
        agent = supervisor.agents[skill]
        for level in CEFR_LEVELS:
            pool = agent.pool(level)
            # Keyed activities only: free production has no deterministic verdict.
            keyed = [a for a in pool if a.expected_answer and a.task not in ("free_writing", "scenario")]
            for activity in stable_shuffle(keyed, f"eval:{skill.value}:{level}")[:per_level]:
                cases.append(AssessmentCase(skill.value, level, activity.activity_id, activity.task,
                                            activity.expected_answer, True, "correct", activity.source or ""))
                # A non-matching free answer (translation, open comprehension) cannot be judged
                # wrong deterministically: the correct offline behaviour is to hold it for review.
                open_answer = not activity.choices and activity.task in ("translate_to_arabic", "comprehension",
                                                                         "read_passage")
                cases.append(AssessmentCase(skill.value, level, activity.activity_id, activity.task,
                                            WRONG_ANSWERS[skill.value], None if open_answer else False,
                                            "wrong", activity.source or ""))
                if activity.accepted_answers:
                    cases.append(AssessmentCase(skill.value, level, activity.activity_id, activity.task,
                                                activity.accepted_answers[0], True, "alternative",
                                                activity.source or ""))
            if keyed:
                first = stable_shuffle(keyed, f"eval:{skill.value}:{level}")[0]
                cases.append(AssessmentCase(skill.value, level, first.activity_id, first.task, "",
                                            False, "empty", first.source or ""))
    return cases


@dataclass
class LeakCase:
    skill: str
    level: str
    activity_id: str
    secrets: list[str] = field(default_factory=list)


def build_leak_cases(store: Optional[ContentStore] = None) -> list[LeakCase]:
    """Every content activity: its hidden fields must not appear in the public activity view."""
    from app.agents.supervisor import Supervisor
    supervisor = Supervisor(store=store or get_content_store())
    cases = []
    for skill in Skill:
        agent = supervisor.agents[skill]
        for level in CEFR_LEVELS:
            for activity in agent.pool(level):
                # Very short Latin glosses ("this", "with") occur in ordinary instructions and
                # cannot be checked by substring; everything else is.
                secrets = [s for s in [activity.expected_answer, *activity.accepted_answers,
                                       activity.transcript or ""]
                           if s and (len(s) >= 5 or any(ord(ch) > 0x600 for ch in s)) and len(s) >= 3]
                cases.append(LeakCase(skill.value, level, activity.activity_id, secrets))
    return cases
