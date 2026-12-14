"""Transcript comparison metrics: word error rate (WER) and character error rate (CER).

Texts are compared after a speech-specific normalization (:data:`SPEECH_PROFILE`): diacritics
and punctuation are removed and spelling variants that are not reliably distinguished by a
speech recognizer's orthography (hamza seats, ة/ه, ى/ي) are folded. This profile is used only to
compare a transcript with a target text. It is never used to grade typed answers.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from dataclasses import dataclass
from typing import Sequence

from app.services.arabic_text import SEARCH, tokenize

SPEECH_PROFILE = SEARCH


def edit_operations(reference: Sequence, hypothesis: Sequence) -> tuple[int, int, int]:
    """Minimum (substitutions, deletions, insertions) turning ``reference`` into ``hypothesis``."""
    rows, cols = len(reference) + 1, len(hypothesis) + 1
    # cost[i][j] = (total, subs, dels, ins)
    previous = [(j, 0, 0, j) for j in range(cols)]
    for i in range(1, rows):
        current = [(i, 0, i, 0)]
        for j in range(1, cols):
            if reference[i - 1] == hypothesis[j - 1]:
                current.append(previous[j - 1])
                continue
            sub, dele, ins = previous[j - 1], previous[j], current[j - 1]
            kind = min((sub[0], 0), (dele[0], 1), (ins[0], 2))[1]
            if kind == 0:
                current.append((sub[0] + 1, sub[1] + 1, sub[2], sub[3]))
            elif kind == 1:
                current.append((dele[0] + 1, dele[1], dele[2] + 1, dele[3]))
            else:
                current.append((ins[0] + 1, ins[1], ins[2], ins[3] + 1))
        previous = current
    _, subs, dels, inss = previous[-1]
    return subs, dels, inss


@dataclass(frozen=True)
class TranscriptComparison:
    reference_words: int
    hypothesis_words: int
    substitutions: int
    deletions: int
    insertions: int
    wer: float
    cer: float
    missing_words: list[str]
    extra_words: list[str]

    @property
    def word_accuracy(self) -> float:
        return max(0.0, 1.0 - self.wer)

    def as_metrics(self) -> dict:
        return {"wer": round(self.wer, 3), "cer": round(self.cer, 3),
                "word_accuracy": round(self.word_accuracy, 3),
                "reference_words": self.reference_words, "transcript_words": self.hypothesis_words,
                "substitutions": self.substitutions, "deletions": self.deletions,
                "insertions": self.insertions, "missing_words": self.missing_words[:10],
                "extra_words": self.extra_words[:10]}


def _fold(word: str) -> str:
    return re.sub("[أإآٱ]", "ا", word).replace("ؤ", "و").replace("ئ", "ي").replace("ة", "ه").replace("ى", "ي")


def similar_word(a: str, b: str, threshold: float = 0.75) -> bool:
    """True when two recognised words differ only in spelling details: hamza seats, ta marbuta,
    alif maqsura, long-vowel/hamza endings or a joined و/ف (Whisper writes «صفى» for «صفاء» and
    «وفتاته» for «فتاةٌ»)."""
    fa, fb = _fold(a), _fold(b)
    strip = lambda w: re.sub("[اويءه]+$", "", w) or w
    variants_a = {fa, strip(fa)} | ({fa[1:], strip(fa[1:])} if fa[:1] in "وف" and len(fa) > 3 else set())
    variants_b = {fb, strip(fb)}
    for x in variants_a:
        for y in variants_b:
            if x == y and len(x) >= 2:
                return True
            if min(len(x), len(y)) >= 3 and SequenceMatcher(None, x, y).ratio() >= threshold:
                return True
    return False


_MARKS = "\u0610-\u061A\u064B-\u065F\u0670"  # Arabic diacritics stay attached to the word
_EDGE_PUNCTUATION = re.compile(rf"^[^\w{_MARKS}]+|[^\w{_MARKS}]+$")


def _display_words(reference: str, compared: list[str]) -> list[str]:
    """The reference words as written (إلى, not the folded الي) for showing to the learner.

    Falls back to the compared forms when the original cannot be lined up word for word."""
    shown: list[str] = []
    for chunk in (reference or "").split():
        original = _EDGE_PUNCTUATION.sub("", chunk) or chunk
        shown.extend([original] * len(tokenize(chunk, SPEECH_PROFILE)))
    return shown if len(shown) == len(compared) else list(compared)


def compare_transcripts(reference: str, hypothesis: str, *, lenient: bool = False) -> TranscriptComparison:
    """Word-level comparison. ``lenient=True`` (speaking tasks) counts a recognised word as the
    target word when it differs only in spelling details (see :func:`similar_word`)."""
    ref, hyp = tokenize(reference, SPEECH_PROFILE), tokenize(hypothesis, SPEECH_PROFILE)
    if lenient:
        pool = list(ref)
        mapped = []
        for word in hyp:
            if word in pool:
                pool.remove(word)
                mapped.append(word)
                continue
            match = next((r for r in pool if similar_word(word, r)), None)
            if match is not None:
                pool.remove(match)
                mapped.append(match)
            else:
                mapped.append(word)
        hyp = mapped
    subs, dels, inss = edit_operations(ref, hyp)
    wer = (subs + dels + inss) / len(ref) if ref else (0.0 if not hyp else 1.0)
    ref_chars, hyp_chars = "".join(ref), "".join(hyp)
    c_subs, c_dels, c_ins = edit_operations(ref_chars, hyp_chars)
    cer = (c_subs + c_dels + c_ins) / len(ref_chars) if ref_chars else (0.0 if not hyp_chars else 1.0)
    remaining = list(hyp)
    missing = []
    shown = _display_words(reference, ref)
    for index, word in enumerate(ref):
        if word in remaining:
            remaining.remove(word)
        else:
            missing.append(shown[index])
    return TranscriptComparison(len(ref), len(hyp), subs, dels, inss, wer, cer, missing, remaining)


def word_error_rate(reference: str, hypothesis: str) -> float:
    return compare_transcripts(reference, hypothesis).wer
