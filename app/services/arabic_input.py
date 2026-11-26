"""Arabic-only answer validation and formatting-marker removal.

Used before grading for answers that must be written in Arabic (writing exercises,
translate-to-Arabic, dictation, placement writing items, and typed speaking transcripts).

The rules mirror ``frontend/src/lib/arabicInput.ts``; both are checked against the shared cases in
``tests/fixtures/arabic_input_cases.json`` so the browser and the server always agree. The browser
check is a convenience for the learner: this module is the check that counts.

Allowed: Arabic letters and diacritics (all Arabic Unicode blocks), Arabic and Western digits,
Arabic and common Latin punctuation, whitespace and line breaks, directional/joiner marks, and the
answer-box formatting markers (``**bold**``, ``- `` / ``• `` bullets, ``1. `` numbered lines).
Rejected: Latin letters, any other script, emoji and symbols.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

# Arabic (0600-06FF), Arabic Supplement (0750-077F), Arabic Extended-A (08A0-08FF),
# Presentation Forms-A (FB50-FDFF) and -B (FE70-FEFC; FEFF is a byte-order mark, not Arabic).
_ARABIC_BLOCKS = "\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFC"
# Whitespace, joiners and direction marks (ZWNJ, ZWJ, LRM, RLM), Western digits and punctuation.
_EXTRA = " \n\r\t\u00A0\u200C\u200D\u200E\u200F0-9.,!?:;()\\[\\]\"'\\-\u2013\u2014\u00AB\u00BB\u2026/%*\u2022"
_ALLOWED_CHAR = re.compile(f"[{_ARABIC_BLOCKS}{_EXTRA}]")
_ARABIC_LETTER = re.compile(
    "[\u0621-\u064A\u066E-\u066F\u0671-\u06D3\u06D5\u06EE-\u06EF\u06FA-\u06FC\u06FF"
    "\u0750-\u077F\u08A0-\u08C9\uFB50-\uFDFF\uFE70-\uFEFC]")

# Tasks whose expected answer is English (meaning / translation into English).
ENGLISH_ANSWER_TASKS = frozenset({"ar_to_en", "word_meaning", "read_sentence", "recognise"})
# Tasks whose answer is always written in Arabic, whatever the skill.
ARABIC_ANSWER_TASKS = frozenset({"translate_to_arabic", "dictation", "free_writing", "en_to_ar"})

_BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_LIST_MARKER = re.compile(r"^[ \t]*(?:[-•*]|[0-9\u0660-\u0669\u06F0-\u06F9]+[.)])[ \t]+", re.MULTILINE)


@dataclass
class ArabicValidation:
    ok: bool
    reason: Optional[str] = None            # "empty" | "no_arabic" | "disallowed"
    invalid_characters: list[str] = field(default_factory=list)
    plain_text: str = ""                    # the answer with formatting markers removed

    def as_detail(self) -> dict[str, Any]:
        """HTTP error body (``detail``) for a rejected answer. Codes are stable; the UI translates them."""
        messages = {
            "empty": "Write your answer first.",
            "no_arabic": "Your answer needs to be written in Arabic.",
            "disallowed": "Only Arabic is accepted in this answer. Remove the non-Arabic characters and try again.",
        }
        return {"code": f"arabic_only_{self.reason}", "message": messages.get(self.reason or "", "Invalid answer."),
                "invalid_characters": self.invalid_characters[:20]}


def is_allowed_char(char: str) -> bool:
    return bool(_ALLOWED_CHAR.fullmatch(char))


def find_disallowed(text: str) -> list[str]:
    """Distinct characters that are not allowed, in order of first appearance."""
    seen: list[str] = []
    for char in text or "":
        if not is_allowed_char(char) and char not in seen:
            seen.append(char)
    return seen


def strip_formatting(text: str) -> str:
    """Remove answer-box formatting markers so grading sees only the learner's Arabic text.

    ``**bold**`` becomes ``bold``; list markers at the start of a line (``- ``, ``• ``, ``* ``,
    ``1. ``, ``١. ``, ``2) ``) are removed. Line breaks are kept; trailing spaces are trimmed.
    """
    if not text:
        return ""
    plain = _BOLD.sub(r"\1", text)
    plain = _LIST_MARKER.sub("", plain)
    plain = plain.replace("**", "")
    return "\n".join(line.rstrip() for line in plain.splitlines()).strip()


def validate_arabic_answer(text: Optional[str]) -> ArabicValidation:
    """Check one answer. Formatting markers are allowed; the Arabic check runs on the plain text."""
    raw = text or ""
    invalid = find_disallowed(raw)
    plain = strip_formatting(raw)
    if invalid:
        return ArabicValidation(False, "disallowed", invalid, plain)
    if not plain.strip():
        return ArabicValidation(False, "empty", [], plain)
    if not _ARABIC_LETTER.search(plain):
        return ArabicValidation(False, "no_arabic", [], plain)
    return ArabicValidation(True, None, [], plain)


def requires_arabic_answer(activity: Any) -> bool:
    """True when a typed answer to ``activity`` must be Arabic-only.

    Multiple-choice items are never restricted (the learner picks an option). Speaking transcripts
    are always Arabic. Writing answers are Arabic unless the task asks for English; a writing item
    whose answer key is English is not restricted.
    """
    if getattr(activity, "choices", None):
        return False
    task = getattr(activity, "task", None) or ""
    if task in ENGLISH_ANSWER_TASKS:
        return False
    skill = getattr(getattr(activity, "skill", None), "value", getattr(activity, "skill", None))
    if skill == "speaking" or task in ARABIC_ANSWER_TASKS:
        return True
    if skill == "writing":
        expected = getattr(activity, "expected_answer", "") or ""
        return not expected or bool(_ARABIC_LETTER.search(expected)) or bool(getattr(activity, "rubric", None))
    return False
