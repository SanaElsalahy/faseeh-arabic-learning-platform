"""Arabic normalization: display / search / comparison profiles, no fuzzy matching."""

import pytest

from app.services.arabic_text import (COMPARISON, COMPARISON_STRICT, arabic_ratio, comparison_text,
                                      contains_arabic, dialect_markers, display_text, matches_any,
                                      normalize, same_base_text, search_text, tokenize)


def test_display_text_preserves_letters_and_diacritics():
    assert display_text("كِتَابٌ   جَدِيدٌ") == "كِتَابٌ جَدِيدٌ"
    assert display_text("كـــتاب") == "كتاب"          # tatweel only
    assert display_text("مدرسة") == "مدرسة"            # ة untouched
    assert display_text(None) == ""


def test_comparison_removes_orthographic_noise_only():
    assert comparison_text("كِتَابٌ،") == "كتاب"
    assert comparison_text("أحمد") == comparison_text("احمد")       # hamza on alef folded
    assert comparison_text("مدرسة") != comparison_text("مدرسه")     # ة kept
    assert comparison_text("على") != comparison_text("علي")         # ى kept
    assert comparison_text("سؤال") != comparison_text("سوال")       # ؤ kept
    assert comparison_text("٢٠١٤") == "2014"
    assert comparison_text("The Book!") == "the book"


def test_strict_profile_keeps_hamza(monkeypatch):
    assert normalize("أحمد", COMPARISON_STRICT) != normalize("احمد", COMPARISON_STRICT)
    monkeypatch.setenv("ANSWER_HAMZA_STRICT", "true")
    assert matches_any("احمد", ["أحمد"]) is None
    monkeypatch.delenv("ANSWER_HAMZA_STRICT")
    assert matches_any("احمد", ["أحمد"]) == "normalized"


def test_search_profile_folds_more_and_is_never_used_for_grading():
    assert search_text("مدرسه") == search_text("مدرسة")
    assert search_text("علي") == search_text("على")
    assert matches_any("مدرسه", ["مدرسة"]) is None  # grading stays strict


def test_matches_any_requires_explicit_alternatives():
    assert matches_any("book", ["book"]) == "exact"
    assert matches_any("Book.", ["book"]) == "normalized"
    assert matches_any("a book", ["book", "a book"]) == "exact"
    assert matches_any("books", ["book"]) is None            # no fuzzy / stemming
    assert matches_any("ktab", ["كتاب"]) is None
    assert matches_any("", ["كتاب"]) is None
    assert matches_any(None, ["كتاب"]) is None


def test_invisible_and_presentation_forms_are_normalized():
    assert comparison_text("كتاب‏") == "كتاب"
    assert comparison_text("﻿كتاب") == "كتاب"
    assert normalize("ﻛﺘﺎب") == "كتاب"  # presentation forms -> base letters


def test_same_base_text_and_tokenize():
    assert same_base_text("ذهب الولد", "ذَهَبَ الوَلَدُ")
    assert not same_base_text("ذهب الولد", "ذهبت البنت")
    assert tokenize("ذَهَبَ الوَلَدُ، إلى المدرسة.") == ["ذهب", "الولد", "الى", "المدرسة"]
    assert tokenize("ذهب إلى", COMPARISON) == ["ذهب", "الى"]


def test_script_detection_and_dialect_markers():
    assert contains_arabic("hello كتاب") and not contains_arabic("hello")
    assert arabic_ratio("كتاب") == 1.0 and arabic_ratio("hello") == 0.0 and arabic_ratio("") == 0.0
    assert dialect_markers("أنا مش عايز أروح") == ["مش", "عايز"]
    assert dialect_markers("ذهب الولد إلى المدرسة") == []
    assert dialect_markers("هو رجل قوي") == []  # ambiguous marker ignored


@pytest.mark.parametrize("text", ["", None, "   "])
def test_empty_inputs(text):
    assert normalize(text) == "" and comparison_text(text) == "" and search_text(text) == ""
