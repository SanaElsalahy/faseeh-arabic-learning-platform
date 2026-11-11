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
