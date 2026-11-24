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
