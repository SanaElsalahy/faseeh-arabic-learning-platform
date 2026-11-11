"""Understanding a learner's free-text request ("I want to practise B1 grammar").

Deterministic keyword parsing first (English and Arabic), an LLM only when the skill cannot be
determined and a provider is available. The result is always validated :class:`Intent`.
"""

from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from app.integrations.llm import LLMError, LLMService
from app.schemas.responses import ActivityType, ProficiencyLevel, Skill

SKILL_KEYWORDS: dict[Skill, tuple[str, ...]] = {
    Skill.reading: ("read", "reading", "passage", "comprehension", "text", "قراءة", "اقرأ", "نص"),
    Skill.writing: ("write", "writing", "essay", "paragraph", "translate into arabic", "dictation",
                    "كتابة", "اكتب", "إملاء", "املاء"),
    Skill.listening: ("listen", "listening", "audio", "hear", "استماع", "استمع", "صوت"),
    Skill.speaking: ("speak", "speaking", "pronounce", "pronunciation", "say", "talk", "record",
                     "محادثة", "تحدث", "تحدّث", "نطق", "كلام"),
    Skill.vocabulary: ("vocab", "vocabulary", "word", "words", "meaning", "flashcard", "مفردات",
                       "كلمة", "كلمات", "معنى"),
    Skill.grammar: ("grammar", "grammatical", "conjugat", "tense", "idafa", "nominal", "نحو", "قواعد",
                    "إعراب", "اعراب", "صرف"),
}
TASK_KEYWORDS: dict[str, tuple[str, ...]] = {
    "dictation": ("dictation", "إملاء", "املاء"),
    "translate_to_arabic": ("translate", "translation", "ترجم"),
    "free_writing": ("essay", "paragraph", "email", "letter", "مقال", "فقرة"),
    "comprehension": ("comprehension", "passage", "فهم"),
    "word_meaning": ("meaning", "معنى"),
    "scenario": ("scenario", "role play", "roleplay", "conversation", "محادثة"),
    "read_aloud": ("read aloud", "aloud", "اقرأ بصوت"),
    "listen_and_choose": ("listen", "استمع"),
}
_LEVEL = re.compile(r"\b([ABC][12])\b", re.I)
_LEVEL_WORDS = {"beginner": "A1", "elementary": "A2", "intermediate": "B1",
                "upper intermediate": "B2", "upper-intermediate": "B2", "advanced": "C1",
                "proficient": "C2", "مبتدئ": "A1", "متوسط": "B1", "متقدم": "C1", "متقدّم": "C1"}


class Intent(BaseModel):
    skill: Optional[Skill] = None
    level: Optional[ProficiencyLevel] = None
    task: Optional[str] = None
    activity_type: Optional[ActivityType] = None
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    method: str = "keywords"
    note: str = ""


def parse_intent(message: str) -> Intent:
    text = message.strip()
    lowered = text.lower()
    level = None
    match = _LEVEL.search(text)
    if match:
        level = ProficiencyLevel(match.group(1).upper())
    else:
        for word, value in _LEVEL_WORDS.items():
            if word in lowered:
                level = ProficiencyLevel(value)
                break
    scores = {skill: sum(1 for kw in keywords if kw in lowered)
              for skill, keywords in SKILL_KEYWORDS.items()}
    best = max(scores.values()) if scores else 0
    skill = None
    if best:
        candidates = [s for s, n in scores.items() if n == best]
        # Prefer the skill whose keyword appears first in the message.
        skill = min(candidates, key=lambda s: min(lowered.find(kw) for kw in SKILL_KEYWORDS[s]
                                                  if kw in lowered))
    task = next((t for t, kws in TASK_KEYWORDS.items() if any(k in lowered for k in kws)), None)
    if task == "listen_and_choose" and skill != Skill.listening:
        task = None
    if task == "word_meaning" and skill == Skill.vocabulary:
        task = None
    if task == "translate_to_arabic" and skill not in (None, Skill.writing):
        task = None
    if task and skill is None:
        skill = {"dictation": Skill.writing, "translate_to_arabic": Skill.writing,
                 "free_writing": Skill.writing, "comprehension": Skill.reading,
                 "word_meaning": Skill.reading, "scenario": Skill.speaking,
                 "read_aloud": Skill.speaking, "listen_and_choose": Skill.listening}[task]
    confidence = 0.9 if skill and best >= 1 else (0.3 if skill is None else 0.6)
    return Intent(skill=skill, level=level, task=task, confidence=confidence,
                  note="" if skill else "No skill keyword found.")


def understand(message: str, llm: Optional[LLMService] = None) -> Intent:
    """Keyword parse; if no skill was found and an LLM is available, ask it (validated)."""
    intent = parse_intent(message)
    if intent.skill is not None or llm is None or not llm.available():
        return intent
    prompt = (
        "A learner of Modern Standard Arabic sent this request to a tutoring system:\n"
        f"\"{message.strip()}\"\n\n"
        "Identify which skill they want to practise (reading, writing, listening, speaking, "
        "vocabulary, grammar), the CEFR level if they mention one (A1-C2) and nothing else. "
        "If the request is not about practising Arabic, leave skill null."
    )
    try:
        parsed = llm.generate_json(prompt, Intent, system="You classify learner requests. JSON only.",
                                   temperature=0.0)
    except LLMError as exc:
        return intent.model_copy(update={"note": f"LLM classification failed: {str(exc)[:100]}"})
    return parsed.model_copy(update={"method": f"llm:{llm.name}",
                                     "level": parsed.level or intent.level,
                                     "confidence": min(parsed.confidence, 0.8)})
