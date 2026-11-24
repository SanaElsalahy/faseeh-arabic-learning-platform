"""Building blocks of the November 2026 MSA speech import (offline, no network)."""

import numpy as np
import pytest

from app.content.topic_filter import sensitive_topic
from app.data.importers import audio_utils
from app.data.importers.kalila_importer import KalilaImporter
from app.data.importers.msa_speech_importers import approved_speakers, continues
from app.data.importers.spelling import check


@pytest.mark.parametrize("text, expected", [
    ("قال الرئيس إن الحكومة ستعلن القرار", "politics"),
    ("فَإِنَّ اللَّهَ مَا حَرَّمَ شَيْئًا", "religion"),
    ("ذهبت إلى السوق لشراء الخبز مع أمي", None),
    ("وَفِي الشَّوْطِ الثَّانِي اسْتَعَادَ الْفَرِيقُ مُسْتَوَاهُ", None),
])
def test_topic_filter(text, expected):
    assert sensitive_topic(text) == expected


def test_phonetic_spellings_are_repaired():
    fixed, repairs, unknown = check("أَتاحَت لِلبائِعِ لمُتَجَوِّلِ أَن يَكُونَ جاذِبَن لِلمُواطِنِ لأَقَلِّ دَخلَن", phonetic=True)
    assert fixed == "أَتاحَت لِلبائِعِ المُتَجَوِّلِ أَن يَكُونَ جاذِبًا لِلمُواطِنِ الأَقَلِّ دَخلًا"
    assert repairs == 4 and unknown == 0


def test_standard_spelling_is_left_alone():
    assert check("يُمكِنُ لِلمُواطِنِ أَن يَعمَلَ")[1:] == (0, 0)


def test_passages_only_join_sentences_from_the_same_article():
    a = "مِمَّا قَدْ يُؤَدِّي إِلَى تَرَاجُعِ مَسَاحَاتِ الْأَنْهَارِ الجَّلِيدِيَّةِ"
    b = "وَذَكَرَ التَّقْرِيرُ أَنَ تَرَاجُعَ مَسَاحَةِ الْجَلِيدِ"
    c = "وَفِي الشَّوْطِ الثَّانِي اسْتَعَادَ الْفَرِيقُ مُسْتَوَاهُ"
    assert continues(a, b) and not continues(b, c)


def test_speaker_screening_manifest_lists_approved_voices():
    assert len(approved_speakers("common_voice")) == 22
    assert len(approved_speakers("nahwai")) == 4
    assert len(approved_speakers("kalila")) == 8


def test_audio_join_and_mp3_round_trip(tmp_path):
    rate = 24_000
    tone = (0.3 * np.sin(np.linspace(0, 2 * np.pi * 440, rate))).astype(np.float32)
    joined = audio_utils.join([tone, tone], rate, gap=0.5)
    assert len(joined) > 2 * rate
    seconds = audio_utils.encode_samples(joined, rate, tmp_path / "x.mp3")
    assert 2.4 < seconds < 2.6
    assert 2.3 < audio_utils.duration(tmp_path / "x.mp3") < 2.8


def test_kalila_answer_options_are_phrases():
    text = "زعموا أن أسدا كان في أجمة مجاورة لطريق من طرق الناس، وكان له أصحاب ثلاثة: ذئب وغراب وابن آوى."
    phrases = KalilaImporter.clauses(text)
    assert phrases and all(5 <= len(p.split()) <= 14 for p in phrases)


@pytest.mark.parametrize("text, expected", [
    ("بِشَأْنِ عَزْلِ الرَّئِيسِ الْمِصْرِيِّ السَّابِقِ", "politics"),      # «ئ» in the keyword itself
    ("تَسْلِيمَ شُحْنَاتٍ مِنَ الذَّخِيرَةِ لِإِسْرَائِيلَ", "politics"),
    ("إنّ الفلسطينيّين يعانون في قطاع غزّة", "politics"),
    ("وَما صاحِبُكُم بِمَجنونٍ", "religion"),                            # three-word Qur'an verse
    ("وَبَيْنَ الشَّرْقِ الَّذِي أَحَبَّهُ وَاعْتَنَقَ دِيَانَتَهُ", "reviewed"),  # reviewed rejection list
    ("البيتُ كبيرٌ.", None),
    ("جلس أمام المدرسة", None),
])
def test_topic_filter_catches_folded_keywords_and_reviewed_phrases(text, expected):
    assert sensitive_topic(text) == expected


def test_english_translations_are_checked_too():
    from app.content.topic_filter import record_topic
    assert record_topic({"content": "ذهبت إلى السوق", "english_translation": "The Palestinians are suffering"}) == "politics"
    assert record_topic({"content": "ذهبت إلى السوق", "english_translation": "I went to the market"}) is None


def test_speaking_comparison_ignores_spelling_only_differences():
    from app.speech.metrics import compare_transcripts
    assert compare_transcripts("صَفَاءُ فَتَاةٌ صَغِيرَة", "صفى وفتاته صغيرة", lenient=True).wer == 0.0
    assert compare_transcripts("صَفَاءُ فَتَاةٌ صَغِيرَة", "صفى وفتاته صغيرة").wer > 0.5   # strict mode unchanged
    assert compare_transcripts("قلب", "كلب", lenient=True).wer == 1.0                  # different word stays wrong
