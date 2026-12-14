"""Difficulty-band estimation for Arabic text that has no CEFR label.

Most open Arabic corpora carry no CEFR annotation, so Faseeh estimates a band from two
observable features and labels the result ``level_basis = "estimated"``:

* sentence length in words, and
* lexical difficulty: each word's band comes from ``lexicon_bands.tsv``, which is derived from
  the BAREC corpus (expert sentence-level readability labels). A word's band is the lowest
  readability level at which the word is attested in at least three sentences.

The estimate is a screening aid for sequencing content. It is not a CEFR certification, and the
BAREC-readability-to-CEFR band mapping is a project convention.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

from app.config import get_settings
from app.content.models import CEFR_LEVELS
from app.services.arabic_text import ARABIC_LETTER, COMPARISON_STRICT, tokenize

# Team convention (scripts/data_pipeline scripts): BAREC 19-level scale -> CEFR band.
BAREC_TO_CEFR = [(3, "A1"), (6, "A2"), (9, "B1"), (12, "B2"), (15, "C1"), (19, "C2")]
# Team convention: sentence length in words -> band.
LENGTH_STEPS = [(4, 0), (6, 1), (9, 2), (13, 3), (20, 4)]
UNKNOWN_WORD_BAND = 3  # words without corpus evidence are treated as B2
LEXICON_FILENAME = "lexicon_bands.tsv"
_SENTENCE_SPLIT = re.compile(r"[.!?؟۔\n]+")


def barec_band(level19: int) -> Optional[str]:
    for limit, cefr in BAREC_TO_CEFR:
        if level19 <= limit:
            return cefr
    return None


def length_band(word_count: int) -> int:
    for limit, band in LENGTH_STEPS:
        if word_count <= limit:
            return band
    return 5


def arabic_tokens(text: str) -> list[str]:
    """Arabic word tokens without diacritics or punctuation; hamza spellings are kept."""
    return [t for t in tokenize(text, COMPARISON_STRICT) if ARABIC_LETTER.search(t)]


@dataclass(frozen=True)
class LevelEstimate:
    level: str
    length_band: int
    lexical_band: int
    words: int
    known_ratio: float

    @property
    def note(self) -> str:
        return (f"estimated: {self.words} words (length band {CEFR_LEVELS[self.length_band]}), "
                f"lexical band {CEFR_LEVELS[self.lexical_band]} "
                f"({self.known_ratio:.0%} of words in the BAREC-derived lexicon)")


class LevelEstimator:
    def __init__(self, lexicon: dict[str, int]) -> None:
        self.lexicon = lexicon

    def word_band(self, word: str) -> Optional[int]:
        return self.lexicon.get(word)

    def lexical_band(self, tokens: list[str]) -> tuple[int, float]:
        """80th-percentile word band and the share of tokens with corpus evidence."""
        if not tokens:
            return 0, 0.0
        bands = sorted(self.lexicon.get(t, UNKNOWN_WORD_BAND) for t in tokens)
        known = sum(1 for t in tokens if t in self.lexicon) / len(tokens)
        index = min(len(bands) - 1, int(round(0.8 * (len(bands) - 1))))
        return bands[index], known

    def estimate_sentence(self, text: str) -> LevelEstimate:
        tokens = arabic_tokens(text)
        lexical, known = self.lexical_band(tokens)
        length = length_band(len(tokens))
        band = (length + lexical) // 2  # the easier band wins a tie
        return LevelEstimate(CEFR_LEVELS[band], length, lexical, len(tokens), known)

    def estimate_passage(self, text: str) -> LevelEstimate:
        """Passages: mean sentence length replaces total length."""
        tokens = arabic_tokens(text)
        sentences = [s for s in _SENTENCE_SPLIT.split(text) if arabic_tokens(s)]
        mean_length = len(tokens) / max(1, len(sentences))
        lexical, known = self.lexical_band(tokens)
        length = length_band(int(round(mean_length)))
        band = (length + lexical + 1) // 2  # connected text: the harder band wins a tie
        return LevelEstimate(CEFR_LEVELS[band], length, lexical, len(tokens), known)


def load_lexicon(path: Path) -> dict[str, int]:
    lexicon: dict[str, int] = {}
    if not path.is_file():
        return lexicon
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("#") or not line.strip():
                continue
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 2 and parts[1] in CEFR_LEVELS:
                lexicon[parts[0]] = CEFR_LEVELS.index(parts[1])
    return lexicon


@lru_cache(maxsize=4)
def _cached(path: str, mtime: float) -> LevelEstimator:
    return LevelEstimator(load_lexicon(Path(path)))


def get_level_estimator(content_dir: Optional[Path] = None) -> LevelEstimator:
    path = (content_dir or get_settings().content_dir) / LEXICON_FILENAME
    mtime = path.stat().st_mtime if path.is_file() else 0.0
    return _cached(str(path), mtime)
