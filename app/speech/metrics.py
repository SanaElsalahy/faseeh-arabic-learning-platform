"""Transcript comparison metrics: word error rate (WER) and character error rate (CER).

Texts are compared after a speech-specific normalization (:data:`SPEECH_PROFILE`): diacritics
and punctuation are removed and spelling variants that are not reliably distinguished by a
speech recognizer's orthography (hamza seats, ة/ه, ى/ي) are folded. This profile is used only to
compare a transcript with a target text. It is never used to grade typed answers.
"""

from __future__ import annotations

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


def compare_transcripts(reference: str, hypothesis: str) -> TranscriptComparison:
    ref, hyp = tokenize(reference, SPEECH_PROFILE), tokenize(hypothesis, SPEECH_PROFILE)
    subs, dels, inss = edit_operations(ref, hyp)
    wer = (subs + dels + inss) / len(ref) if ref else (0.0 if not hyp else 1.0)
    ref_chars, hyp_chars = "".join(ref), "".join(hyp)
    c_subs, c_dels, c_ins = edit_operations(ref_chars, hyp_chars)
    cer = (c_subs + c_dels + c_ins) / len(ref_chars) if ref_chars else (0.0 if not hyp_chars else 1.0)
    remaining = list(hyp)
    missing = []
    for word in ref:
        if word in remaining:
            remaining.remove(word)
        else:
            missing.append(word)
    return TranscriptComparison(len(ref), len(hyp), subs, dels, inss, wer, cer, missing, remaining)


def word_error_rate(reference: str, hypothesis: str) -> float:
    return compare_transcripts(reference, hypothesis).wer
