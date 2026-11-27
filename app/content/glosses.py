"""Explicit accepted-answer alternatives derived from an English dictionary gloss."""

from __future__ import annotations

import re

_PAREN = re.compile(r"\s*\([^)]*\)")


def gloss_alternatives(gloss: str) -> list[str]:
    """'to write' -> 'write'; 'house, home' -> 'house', 'home'; '(concrete) activity' -> 'activity'.

    These are listed alternatives, not similarity matching: an answer is accepted only if it
    equals one of them after orthographic normalization.
    """
    alternatives: list[str] = []
    bare = _PAREN.sub("", gloss).strip()
    for part in [bare, *re.split(r"[;,]", bare)]:
        part = part.strip()
        for candidate in (part, re.sub(r"^(to|a|an|the)\s+", "", part)):
            if candidate and candidate != gloss and candidate not in alternatives:
                alternatives.append(candidate)
    return alternatives


_STOP = {"to", "a", "an", "the", "of", "in", "on", "at", "for", "and", "or", "be", "one", "oneself", "something", "someone"}


def _content_words(gloss: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", _PAREN.sub("", gloss).lower()) if w not in _STOP and len(w) > 1}


def clearly_different(candidate: str, answers: list[str]) -> bool:
    """A wrong option must not share a meaning word with the right answer.

    "interval, a while, a period of time" is not a fair wrong option when the answer is "while".
    """
    words = _content_words(candidate)
    return bool(words) and not any(words & _content_words(answer) for answer in answers)
