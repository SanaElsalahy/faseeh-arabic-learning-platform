"""Arabic text normalization for display, search, and answer comparison.

Three separate views of a text are provided, and the original string is never mutated:

* :func:`display_text` - what the learner sees. Only Unicode NFC, whitespace, and (optionally)
  tatweel are touched; diacritics, hamza, and every letter are preserved.
* :func:`search_text` - an aggressive key used ONLY for lookup/indexing (never for grading).
* :func:`comparison_text` / :func:`normalize_answer` - a conservative key used to compare a
  learner answer with an answer key.

Every letter-variant fold is opt-in through :class:`NormalizationOptions`. The default options
preserve hamza distinctions and all letters. No fuzzy or similarity matching is done anywhere in
this module: two strings are equal after normalization or they are not, and extra acceptable
answers must be listed explicitly (see :func:`matches_any`).
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, replace
from typing import Iterable, Optional

# Harakat, tanween, shadda, sukun, superscript alef, Quranic annotation marks.
ARABIC_DIACRITICS = re.compile("[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06DC\u06DF-\u06E8\u06EA-\u06ED]")
TATWEEL = "ـ"
ARABIC_LETTER = re.compile("[\u0621-\u064A\u0671-\u06D3]")
_ARABIC_SCRIPT = re.compile("[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_ALEF_HAMZA_SEATS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
_ALL_HAMZA = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ؤ": "و", "ئ": "ي"})
_TEH_MARBUTA = str.maketrans({"ة": "ه"})
_ALEF_MAKSURA = str.maketrans({"ى": "ي"})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# Arabic punctuation mapped to its Latin counterpart (used only when punctuation is kept).
_PUNCT_MAP = str.maketrans({"،": ",", "؛": ";", "؟": "?", "٪": "%", "«": '"', "»": '"',
                            "“": '"', "”": '"', "‘": "'", "’": "'", "۔": "."})
_PUNCTUATION = re.compile(r"[^\w\s]|_", re.UNICODE)
_WHITESPACE = re.compile(r"\s+")
# Zero-width and bidi control characters that are invisible but break equality.
_INVISIBLE = re.compile("[\u200B-\u200F\u202A-\u202E\u2060-\u2064\uFEFF]")
# Presentation forms (ﻻ, ﺍ, ...) are compatibility characters; NFKC maps them to base letters.
_PRESENTATION_FORMS = re.compile("[\uFB50-\uFDFF\uFE70-\uFEFC]")


@dataclass(frozen=True)
class NormalizationOptions:
    """Explicit switches; the defaults change nothing that carries linguistic meaning."""

    remove_diacritics: bool = False
    remove_tatweel: bool = True
    fold_alef_hamza: bool = False      # أ إ آ ٱ -> ا   (hamza on an alef seat only)
    fold_all_hamza: bool = False       # also ؤ -> و and ئ -> ي  (search only; changes words)
    fold_teh_marbuta: bool = False     # ة -> ه            (search only; changes words)
    fold_alef_maksura: bool = False    # ى -> ي            (search only; changes words)
    unify_digits: bool = False         # Arabic-Indic -> ASCII digits
    punctuation: str = "keep"          # keep | unify | remove
    casefold: bool = False             # Latin letters only


DISPLAY = NormalizationOptions()
SEARCH = NormalizationOptions(remove_diacritics=True, fold_alef_hamza=True, fold_all_hamza=True,
                              fold_teh_marbuta=True, fold_alef_maksura=True, unify_digits=True,
                              punctuation="remove", casefold=True)
# Answer comparison: orthographic noise only. Hamza on an alef seat is folded because it is
# routinely omitted when typing; ؤ / ئ / ة / ى still distinguish words and are kept.
COMPARISON = NormalizationOptions(remove_diacritics=True, fold_alef_hamza=True, unify_digits=True,
                                  punctuation="remove", casefold=True)
COMPARISON_STRICT = replace(COMPARISON, fold_alef_hamza=False)


def normalize(text: Optional[str], options: NormalizationOptions = DISPLAY) -> str:
    """Return a normalized copy of ``text``; the input string itself is left untouched."""
    if not text:
        return ""
    value = unicodedata.normalize("NFC", text)
    if _PRESENTATION_FORMS.search(value):
        value = _PRESENTATION_FORMS.sub(lambda m: unicodedata.normalize("NFKC", m.group()), value)
    value = _INVISIBLE.sub("", value)
    if options.remove_tatweel:
        value = value.replace(TATWEEL, "")
    if options.remove_diacritics:
        value = ARABIC_DIACRITICS.sub("", value)
    if options.fold_all_hamza:
        value = value.translate(_ALL_HAMZA)
    elif options.fold_alef_hamza:
        value = value.translate(_ALEF_HAMZA_SEATS)
    if options.fold_teh_marbuta:
        value = value.translate(_TEH_MARBUTA)
    if options.fold_alef_maksura:
        value = value.translate(_ALEF_MAKSURA)
    if options.unify_digits:
        value = value.translate(_DIGITS)
    if options.punctuation == "unify":
        value = value.translate(_PUNCT_MAP)
    elif options.punctuation == "remove":
        value = _PUNCTUATION.sub(" ", value)
    if options.casefold:
        value = value.casefold()
    return _WHITESPACE.sub(" ", value).strip()


def display_text(text: Optional[str]) -> str:
    """Learner-facing text: NFC, tidy whitespace, no tatweel. Letters and diacritics untouched."""
    return normalize(text, DISPLAY)


def search_text(text: Optional[str]) -> str:
    """Lookup key. Folds letter variants, so it must never be used to grade an answer."""
    return normalize(text, SEARCH)


def comparison_options() -> NormalizationOptions:
    """Comparison profile; ``ANSWER_HAMZA_STRICT=true`` keeps hamza-on-alef distinctions."""
    strict = (os.getenv("ANSWER_HAMZA_STRICT") or "").strip().lower() in {"1", "true", "yes", "on"}
    return COMPARISON_STRICT if strict else COMPARISON


def comparison_text(text: Optional[str], options: Optional[NormalizationOptions] = None) -> str:
    """Canonical form for comparing a learner answer with an answer key."""
    return normalize(text, options or comparison_options())


def normalize_answer(text: Optional[str]) -> str:
    """Backward-compatible name for :func:`comparison_text` with the default profile."""
    return normalize(text, COMPARISON)


def matches_any(answer: Optional[str], accepted: Iterable[str],
                options: Optional[NormalizationOptions] = None) -> Optional[str]:
    """Return ``"exact"``/``"normalized"`` when ``answer`` equals an explicitly accepted answer.

    Alternatives must be listed in ``accepted``; nothing is matched by similarity.
    """
    if not answer or not answer.strip():
        return None
    keys = [key for key in accepted if key and key.strip()]
    if any(answer.strip() == key.strip() for key in keys):
        return "exact"
    given = comparison_text(answer, options)
    if given and any(given == comparison_text(key, options) for key in keys):
        return "normalized"
    return None


def strip_diacritics(text: str) -> str:
    """Remove tashkeel and tatweel only; consonants and letter shapes are preserved."""
    return ARABIC_DIACRITICS.sub("", text).replace(TATWEEL, "")


def same_base_text(original: str, diacritized: str) -> bool:
    """True when ``diacritized`` only adds diacritics to ``original`` (letters unchanged)."""
    def base(value: str) -> str:
        return _WHITESPACE.sub(" ", strip_diacritics(unicodedata.normalize("NFC", value))).strip()
    return base(original) == base(diacritized)


def tokenize(text: Optional[str], options: NormalizationOptions = COMPARISON) -> list[str]:
    """Whitespace tokens of the normalized text (punctuation removed with the default profile)."""
    return normalize(text, options).split()


def contains_arabic(text: Optional[str]) -> bool:
    return bool(text and _ARABIC_SCRIPT.search(text))


def arabic_ratio(text: Optional[str]) -> float:
    """Share of alphabetic characters that are Arabic letters (0.0 for empty text)."""
    if not text:
        return 0.0
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for ch in letters if ARABIC_LETTER.match(ch)) / len(letters)


# Frequent dialect-only function words. A hit means "not plain MSA, needs a human look"; the
# list is a screening aid for imported or generated text, not a dialect classifier.
DIALECT_MARKERS = frozenset({
    "مش", "موش", "ايه", "إيه", "عايز", "عاوز", "عايزة", "دلوقتي", "كده", "كدا", "ازاي", "إزاي",
    "بتاع", "بتاعة", "لسه", "فين", "بدي", "بدك", "شو", "ليش", "هلق", "هلأ", "هيك", "وين", "شلون",
    "وش", "ايش", "إيش", "مو", "ماكو", "اكو", "شنو", "هسه", "هسا", "زي", "اللي", "علشان", "عشان",
    "برضه", "برضو", "اوي", "أوي", "قوي", "كتير", "منيح", "هاد", "هاي", "هدول", "ديال", "بزاف",
    "واش", "شحال", "دابا", "باش", "راني", "تاع",
})
_AMBIGUOUS_MARKERS = frozenset({"قوي", "زي", "مو", "هاي"})  # valid MSA words in other senses


def dialect_markers(text: Optional[str]) -> list[str]:
    """Unambiguous dialect function words found in ``text`` (empty list for plain MSA)."""
    found = []
    for token in tokenize(text, replace(COMPARISON, fold_alef_hamza=False)):
        if token in DIALECT_MARKERS and token not in _AMBIGUOUS_MARKERS and token not in found:
            found.append(token)
    return found
