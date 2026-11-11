"""Conservative Arabic/English answer normalization for deterministic assessment.

Only orthographic variation that does not change the word is removed: diacritics (tashkeel),
tatweel, hamza-carrying alef forms, Arabic-Indic digits, punctuation, whitespace, and Latin case.
Letters that distinguish words (ة/ه, ى/ي, ؤ, ئ, ...) are deliberately left untouched, and no
fuzzy or similarity-based matching is performed.
"""

import re
import unicodedata

# Harakat, tanween, shadda, sukun, superscript alef, Quranic annotation marks.
ARABIC_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۜ۟-۪ۨ-ۭ]")
TATWEEL = "ـ"
_ALEF_VARIANTS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا"})
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_PUNCTUATION = re.compile(r"[^\w\s]|_", re.UNICODE)
_WHITESPACE = re.compile(r"\s+")


def strip_diacritics(text: str) -> str:
    """Remove tashkeel and tatweel only; consonants and letter shapes are preserved."""
    return ARABIC_DIACRITICS.sub("", text).replace(TATWEEL, "")


def normalize_answer(text: str | None) -> str:
    """Canonical form for comparing a learner answer with an answer key."""
    if not text:
        return ""
    value = unicodedata.normalize("NFC", text)
    value = strip_diacritics(value).translate(_ALEF_VARIANTS).translate(_DIGITS)
    value = _PUNCTUATION.sub(" ", value)
    return _WHITESPACE.sub(" ", value).strip().casefold()


def same_base_text(original: str, diacritized: str) -> bool:
    """True when ``diacritized`` only adds diacritics to ``original`` (letters unchanged)."""
    def base(value: str) -> str:
        return _WHITESPACE.sub(" ", strip_diacritics(unicodedata.normalize("NFC", value))).strip()
    return base(original) == base(diacritized)
