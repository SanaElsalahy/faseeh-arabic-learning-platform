"""Arabic NLP service: tokenization, lemmatization and morphological analysis.

Backend: `CAMeL Tools <https://github.com/CAMeL-Lab/camel_tools>`_ (MIT) with the
``calima-msa-r13`` morphology database when it is installed
(``camel_data -i morphology-db-msa-r13``). Without it, a lexicon fallback strips common clitics
and looks the stem up in the approved vocabulary store, so every caller keeps working.

What this module is for: vocabulary assistance (glossing words in a text), lexical statistics
of learner writing, and lemma lookup. What it is not: a grammar checker or a proficiency
measure. Morphological analysis never decides a CEFR level or replaces rubric assessment.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Optional

from app.services.arabic_text import ARABIC_LETTER, COMPARISON_STRICT, normalize, tokenize

logger = logging.getLogger(__name__)

MORPH_DB_NAME = "calima-msa-r13"
_PREFIXES = ("وال", "فال", "بال", "كال", "لل", "ال", "وب", "ول", "وس", "فس", "و", "ف", "ب", "ل", "ك", "س")
_SUFFIXES = ("كما", "هما", "كم", "كن", "هم", "هن", "نا", "ها", "ات", "ان", "ين", "ون", "ة", "ه", "ك", "ي")
_POS_MAP = {"noun": "noun", "noun_prop": "proper noun", "noun_num": "numeral", "noun_quant": "quantifier",
            "adj": "adjective", "adj_comp": "adjective", "adj_num": "adjective", "verb": "verb",
            "verb_pseudo": "verb", "prep": "preposition", "conj": "conjunction", "conj_sub": "conjunction",
            "pron": "pronoun", "pron_dem": "demonstrative", "pron_rel": "relative pronoun",
            "pron_interrog": "interrogative", "part": "particle", "part_neg": "negative particle",
            "part_verb": "particle", "part_det": "determiner", "part_focus": "particle",
            "part_fut": "future particle", "part_interrog": "interrogative", "part_voc": "particle",
            "adv": "adverb", "adv_interrog": "interrogative", "adv_rel": "adverb", "interj": "interjection",
            "abbrev": "abbreviation", "punc": "punctuation", "digit": "digit", "latin": "foreign"}


@dataclass
class Analysis:
    token: str
    lemma: str
    pos: str
    diacritized: Optional[str] = None
    gloss: Optional[str] = None
    source: str = "fallback"          # "camel" | "lexicon" | "fallback"
    confidence: float = 0.5
    features: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {"token": self.token, "lemma": self.lemma, "pos": self.pos, "diacritized": self.diacritized,
                "gloss": self.gloss, "source": self.source, "confidence": self.confidence,
                **({"features": self.features} if self.features else {})}


# ---------------------------------------------------------------------- backend loading

@lru_cache(maxsize=1)
def _camel_analyzer() -> Optional[Any]:
    try:
        from camel_tools.morphology.analyzer import Analyzer
        from camel_tools.morphology.database import MorphologyDB
    except ImportError:
        return None
    try:
        return Analyzer(MorphologyDB.builtin_db(MORPH_DB_NAME), backoff="NOAN_PROP")
    except Exception as exc:  # database not downloaded, corrupt, ...
        logger.info("CAMeL morphology database unavailable (%s); using the lexicon fallback.",
                    type(exc).__name__)
        return None


@lru_cache(maxsize=1)
def _camel_tokenizer() -> Optional[Any]:
    try:
        from camel_tools.tokenizers.word import simple_word_tokenize
        return simple_word_tokenize
    except ImportError:
        return None


def status() -> dict[str, Any]:
    tokenizer = _camel_tokenizer() is not None
    analyzer = _camel_analyzer() is not None
    try:
        import camel_tools
        version = camel_tools.__version__
    except Exception:  # noqa: BLE001
        version = None
    return {"camel_tools_installed": tokenizer, "version": version,
            "morphology_db": MORPH_DB_NAME if analyzer else None,
            "backend": "camel" if analyzer else ("camel-tokenizer+lexicon" if tokenizer else "lexicon"),
            "install_hint": None if analyzer else "camel_data -i morphology-db-msa-r13"}


# ---------------------------------------------------------------------- tokenization

def word_tokenize(text: str) -> list[str]:
    """Arabic word tokens (punctuation separated), diacritics kept."""
    tokenizer = _camel_tokenizer()
    if tokenizer is not None:
        return [t for t in tokenizer(text) if ARABIC_LETTER.search(t)]
    return [t for t in re.findall(r"[\wؐ-ًؚ-ْٰ]+", text) if ARABIC_LETTER.search(t)]


# ---------------------------------------------------------------------- lexicon fallback

def _lexicon() -> dict[str, tuple[str, str, Optional[str]]]:
    """Unvowelled word -> (lemma, pos, gloss) from the approved vocabulary store."""
    return _lexicon_cached()


@lru_cache(maxsize=1)
def _lexicon_cached() -> dict[str, tuple[str, str, Optional[str]]]:
    try:
        from app.content.store import get_content_store
        records = get_content_store().records.get("vocabulary", [])
    except Exception:  # noqa: BLE001 - the content store may be absent in minimal setups
        return {}
    return {normalize(r.content, COMPARISON_STRICT): (r.lemma, r.part_of_speech, r.english_translation)
            for r in records}


def strip_clitics(word: str) -> list[str]:
    """Candidate stems, longest first (the word itself is always a candidate)."""
    candidates = [word]
    for prefix in _PREFIXES:
        if word.startswith(prefix) and len(word) - len(prefix) >= 2:
            candidates.append(word[len(prefix):])
    for base in list(candidates):
        for suffix in _SUFFIXES:
            if base.endswith(suffix) and len(base) - len(suffix) >= 2:
                candidates.append(base[:-len(suffix)])
    seen: list[str] = []
    for c in candidates:
        if c not in seen:
            seen.append(c)
    return seen


def _fallback_analysis(token: str) -> Analysis:
    bare = normalize(token, COMPARISON_STRICT)
    lexicon = _lexicon()
    for candidate in strip_clitics(bare):
        hit = lexicon.get(candidate)
        if hit:
            lemma, pos, gloss = hit
            return Analysis(token=token, lemma=lemma, pos=pos, gloss=gloss, source="lexicon",
                            confidence=0.7 if candidate == bare else 0.5)
    return Analysis(token=token, lemma=bare, pos="unknown", source="fallback", confidence=0.2)


# ---------------------------------------------------------------------- analysis

def analyze_word(token: str) -> Analysis:
    """Best analysis for one word (CAMeL when available, else the lexicon fallback)."""
    analyzer = _camel_analyzer()
    if analyzer is None:
        return _fallback_analysis(token)
    bare = normalize(token, COMPARISON_STRICT)
    try:
        analyses = analyzer.analyze(bare)
    except Exception:  # noqa: BLE001
        return _fallback_analysis(token)
    if not analyses:
        return _fallback_analysis(token)
    # Prefer analyses without a backoff flag and with a known POS; CAMeL lists them unordered.
    def rank(a: dict[str, Any]) -> tuple:
        return (a.get("source") == "backoff", a.get("pos") in ("noun_prop", "foreign"), -len(a.get("lex", "")))
    best = sorted(analyses, key=rank)[0]
    lemma = normalize(best.get("lex", bare), COMPARISON_STRICT) or bare
    pos = _POS_MAP.get(best.get("pos", ""), best.get("pos", "unknown"))
    gloss = best.get("gloss")
    if gloss:
        gloss = gloss.replace("_", " ").split(";")[0]
    features = {k: best[k] for k in ("gen", "num", "per", "asp", "vox", "stt", "cas") if best.get(k) not in (None, "na", "-")}
    return Analysis(token=token, lemma=lemma, pos=pos, diacritized=best.get("diac"), gloss=gloss,
                    source="camel", confidence=0.6 if best.get("source") != "backoff" else 0.3,
                    features=features)


def analyze_text(text: str) -> list[Analysis]:
    return [analyze_word(token) for token in word_tokenize(text)]


def lemmas(text: str) -> list[str]:
    return [a.lemma for a in analyze_text(text)]


def lexical_stats(text: str) -> dict[str, Any]:
    """Counts used as evidence in writing/placement reports (never as a level by themselves)."""
    analyses = analyze_text(text)
    tokens = [a.token for a in analyses]
    distinct = {a.lemma for a in analyses}
    pos = {}
    for a in analyses:
        pos[a.pos] = pos.get(a.pos, 0) + 1
    return {"tokens": len(tokens), "distinct_lemmas": len(distinct),
            "lexical_diversity": round(len(distinct) / len(tokens), 3) if tokens else 0.0,
            "pos_counts": pos, "backend": status()["backend"]}


def targets_used(text: str, targets: list[str]) -> list[str]:
    """Which target words/lemmas (from a writing prompt) appear in the text, by lemma or form."""
    if not targets:
        return []
    text_lemmas = set(lemmas(text)) | set(tokenize(text, COMPARISON_STRICT))
    used = []
    for target in targets:
        target_forms = {normalize(t, COMPARISON_STRICT) for t in re.split(r"[/,،]| \+ ", target) if t.strip()}
        target_lemmas = {analyze_word(t).lemma for t in target_forms if ARABIC_LETTER.search(t)}
        if (target_forms | target_lemmas) & text_lemmas:
            used.append(target)
    return used
