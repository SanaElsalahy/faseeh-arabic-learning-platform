"""Meaning check for short free-text answers (LLM), used after the answer-key match fails.

Exact and normalised matching stay the fast path. When they fail, the LLM decides whether the
learner's answer means the same as one of the accepted answers, so "alot" for كثير ("many, much")
or "pretty" for جميل ("beautiful") count as correct, while a different meaning does not.

Verdicts are cached per (question, keys, answer), so the Critic's independent re-check of the
same answer returns the stored verdict instead of making a second call. ``None`` means the LLM
could not be asked (no key, busy, malformed reply): callers then keep the answer-key result.
"""

from __future__ import annotations

import logging
import re
from threading import Lock
from typing import Literal, Optional

from pydantic import BaseModel

from app.integrations.llm import LLMError, LLMService, get_llm

logger = logging.getLogger(__name__)

JUDGE_SYSTEM = ("You check short answers in an Arabic course. Be fair to learners: accept "
                "synonyms, spelling mistakes and missing articles when the meaning is clearly right. "
                "Reject answers with a different or much vaguer meaning. Reply with JSON only.")

Mode = Literal["meaning", "arabic"]


class MeaningVerdict(BaseModel):
    same_meaning: bool
    reason: str = ""


_cache: dict[tuple[str, tuple[str, ...], str, str], MeaningVerdict] = {}
_lock = Lock()


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().casefold())


def cached_verdict(question: str, keys: list[str], answer: str, mode: Mode = "meaning") -> Optional[MeaningVerdict]:
    """The verdict already given for this answer, without calling the LLM."""
    return _cache.get((_norm(question), tuple(_norm(k) for k in keys), _norm(answer), mode))


def judge_meaning(question: str, keys: list[str], answer: str, *, mode: Mode = "meaning",
                  llm: Optional[LLMService] = None) -> Optional[MeaningVerdict]:
    """Does ``answer`` mean the same as one of ``keys``? ``None`` when the LLM is unavailable.

    ``mode="arabic"`` is for answers written in Arabic (e.g. "write the Arabic word for ..."):
    another correct Arabic word with the same meaning counts, and small spelling slips (hamza,
    taa marbuta, alif maqsura, missing diacritics) are accepted; a different word is not.
    """
    if not answer or not answer.strip() or not keys:
        return None
    key = (_norm(question), tuple(_norm(k) for k in keys), _norm(answer), mode)
    with _lock:
        if key in _cache:
            return _cache[key]
    service = llm or get_llm()
    if not service.available():
        return None
    rule = ("The answer must be Arabic. Accept another Arabic word or phrase with the same meaning and "
            "small spelling slips (hamza, taa marbuta, alif maqsura, no diacritics). Reject English, "
            "transliteration, or a word with a different meaning."
            if mode == "arabic" else
            "Accept any wording with the same meaning, including synonyms, informal spellings "
            "(e.g. 'alot' = 'a lot' = 'many'), typos and missing articles. Reject a different meaning.")
    prompt = (f"Question: {question}\nAccepted answers: {' | '.join(keys)}\nLearner answer: {answer}\n"
              f"{rule}\nReturn JSON: {{\"same_meaning\": true or false, \"reason\": \"<short English reason>\"}}")
    try:
        verdict = service.generate_json(prompt, MeaningVerdict, system=JUDGE_SYSTEM, temperature=0.0)
    except LLMError as exc:
        logger.info("Meaning check unavailable: %s", exc)
        return None
    with _lock:
        _cache[key] = verdict
        if len(_cache) > 5000:  # bounded: drop the oldest entries
            for old in list(_cache)[:1000]:
                _cache.pop(old, None)
    return verdict


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def activity_question(activity) -> str:
    """The question text the judge sees for an activity (the same text for agent and Critic)."""
    content = (getattr(activity, "content", "") or "").strip()
    return f"{activity.prompt} {content}".strip()


def answer_mode(keys: list[str]) -> Mode:
    """Arabic answers are judged as Arabic words; anything else by meaning."""
    text = " ".join(keys)
    arabic = sum(1 for ch in text if "\u0600" <= ch <= "\u06ff")
    letters = sum(1 for ch in text if ch.isalpha())
    return "arabic" if letters and arabic / letters > 0.5 else "meaning"
