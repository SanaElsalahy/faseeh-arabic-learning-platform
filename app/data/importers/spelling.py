"""Check (and where safe, repair) the spelling of speech-corpus transcripts.

Some speech corpora write words as pronounced rather than as spelled: tanween as a final ن
(«جاذِبَن» for «جاذباً») and the definite article without its silent alif («لمُتَجَوِّلِ» for
«المتجول»). Transcripts become answer keys, so every word must be a real MSA word:

* a word is *known* when it is in the BAREC-derived lexicon or the CAMeL MSA morphology analyser
  (no proper-noun back-off) recognises it;
* the two regular pronunciation spellings above are repaired when the repaired form is known;
* :func:`check` reports how many words stay unknown, so callers can drop the sentence.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Optional

from app.content.leveling import LEXICON_FILENAME, load_lexicon
from app.config import CONTENT_ROOT
from app.services.arabic_text import ARABIC_DIACRITICS

FATHA, DAMMA, KASRA, SUKUN = "َ", "ُ", "ِ", "ْ"
TANWEEN = {FATHA: "ً", DAMMA: "ٌ", KASRA: "ٍ"}
_WORD = re.compile(r"[ء-يً-ْٰ]+")


@lru_cache(maxsize=1)
def _lexicon() -> frozenset:
    return frozenset(load_lexicon(CONTENT_ROOT / "processed" / LEXICON_FILENAME))


@lru_cache(maxsize=1)
def _analyzer():
    try:
        from camel_tools.morphology.analyzer import Analyzer
        from camel_tools.morphology.database import MorphologyDB
        return Analyzer(MorphologyDB.builtin_db("calima-msa-r13"), backoff="NONE")
    except Exception:  # CAMeL data not installed: lexicon only
        return None


def _bare(word: str) -> str:
    return ARABIC_DIACRITICS.sub("", word).replace("ـ", "")


@lru_cache(maxsize=200_000)
def known(bare: str) -> bool:
    if bare in _lexicon():
        return True
    analyzer = _analyzer()
    if analyzer is None:
        return False
    try:
        return any(a.get("lex") and not str(a.get("lex", "")).startswith("NOAN") for a in analyzer.analyze(bare))
    except Exception:
        return False


def _repair(word: str, phonetic: bool = False) -> Optional[str]:
    bare = _bare(word)
    # Tanween written as a final noon: «جاذِبَن» -> «جاذِبًا», «مِئَةُن» -> «مِئَةٌ».
    m = re.search(r"([َُِ])ن[ْ]?$", word)
    if m and len(bare) >= 4:
        stem = word[:m.start()]
        stem_bare = _bare(stem)
        vowel = m.group(1)
        if vowel == FATHA and not stem_bare.endswith("ة"):
            candidate, check_form = stem + TANWEEN[FATHA] + "ا", stem_bare + "ا"
        else:
            candidate, check_form = stem + TANWEEN[vowel], stem_bare
        if known(check_form):
            return candidate
    # Definite article without its silent alif: «لمُتَجَوِّلِ» -> «المُتَجَوِّلِ». In phonetic
    # transcripts the article's lam carries no vowel, while the preposition li- carries a kasra.
    m = re.match(r"^((?:[وفب][َِ]?)?)ل(?![ً-ْ])", word)
    if m:
        prefix = m.group(1)
        candidate = prefix + "ا" + word[len(prefix):]
        if known(_bare(candidate)) and (phonetic or not known(bare)):
            return candidate
    return None


def check(text: str, *, phonetic: bool = False) -> tuple[str, int, int]:
    """Return (repaired text, number of repairs, number of unknown words).

    ``phonetic=True`` is for corpora that systematically write words as pronounced (the Arabic
    Speech Corpus): their patterns are repaired even when the raw form is also a valid word.
    """
    repairs = unknown = 0

    def fix(match: re.Match) -> str:
        nonlocal repairs, unknown
        word = match.group(0)
        if phonetic:
            fixed = _repair(word, phonetic=True)
            if fixed is not None:
                repairs += 1
                return fixed
        if known(_bare(word)):
            return word
        fixed = _repair(word)
        if fixed is not None:
            repairs += 1
            return fixed
        unknown += 1
        return word

    repaired = _WORD.sub(fix, text)
    return repaired, repairs, unknown
