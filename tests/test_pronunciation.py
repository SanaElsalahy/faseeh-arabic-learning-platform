"""Pronunciation assessment: phonetiser rules, scoring and feedback, agent + Critic agreement.

The acoustic model is not loaded here (PRONUNCIATION_ENABLED=false in conftest); "heard" phonemes are
built from the expected phonemes, so these tests check the logic, not the model. The model itself was
validated on 30 human recordings (see docs/evaluation/final-audit-report.md).
"""

import pytest

from app.agents.speaking_agent import SpeakingAgent
from app.schemas.responses import Skill
from app.services.critic import Critic
from app.services.shared_memory import LearnerState
from app.speech import pronunciation as P


def sounds(text: str) -> list[str]:
    return [p.symbol for p in P.phonemes_for_text(text)[0]]


@pytest.mark.parametrize("text,expected", [
    ("وَالشَّمْسُ", "w a $ $ a m s u"),            # article + sun letter: lam silent, shadda doubles
    ("وَالْوَلَدُ", "w a l w a l a d u"),           # moon letter: lam pronounced, no long vowel
    ("وَالِدِي", "w aa l i d ii"),                  # a real long ā is kept
    ("قَالُوا", "q aa l uu"),                      # silent alif after the plural waw
    ("كِتَابًا", "k i t aa b a n"),                # tanween al-fath on the alif
    ("هَٰذَا", "h aa * aa"),                       # dagger alif
    ("عَرَبِيَّةٌ", "E a r a b ii y a t"),          # -iyya read as long ī + y; pausal final ة
    ("فِي البَيْتِ", "f ii l b a y t i"),            # wasl alif silent; ي with sukun after fatha = ay
    ("الوَحيدَ", "< a l w a H ii d a"),            # partly vowelled: bare ي after an unvowelled letter = ī
])
def test_phonetiser(text, expected):
    assert " ".join(sounds(text)) == expected


def test_a_correct_reading_scores_full_marks():
    text = "ذَهَبَ الوَلَدُ إِلَى الحَدِيقَةِ"
    result = P.assess(text, sounds(text))
    assert result.score == 1.0 and not result.findings


def test_dropping_final_case_endings_is_not_an_error():
    text = "ذَهَبَ الوَلَدُ إِلَى الحَدِيقَةِ"
    paused = [s for s in sounds(text)]
    paused = paused[:-2]                           # reader stops on the last word: no -ti
    assert P.assess(text, paused).score >= 0.95


def test_a_typical_learner_confusion_is_named_in_the_right_word():
    text = "ذَهَبَ الوَلَدُ إِلَى الحَدِيقَةِ"
    heard = ["h" if s == "H" else s for s in sounds(text)]    # ح said as ه
    result = P.assess(text, heard)
    assert result.score < 1.0
    assert any(f["kind"] == "consonant" and "ح" in f["message"] and "ه" in f["message"]
               and f["word"] == "الحَدِيقَةِ" for f in result.findings)


def test_a_different_sentence_fails():
    assert P.assess("ذَهَبَ الوَلَدُ إِلَى الحَدِيقَةِ", sounds("أَنَا أُحِبُّ القِرَاءَةَ كَثِيرًا")).score < P.PASS_SCORE


def test_model_tokens_are_normalised():
    assert P.normalise_model_phonemes(["sil", "AA", "bb", "sh", "U"]) == ["aa", "b", "b", "$", "u"]


def test_agent_and_critic_agree_on_pronunciation():
    agent = SpeakingAgent()
    activity = next(a for level in ("A1", "A2", "B1") for a in agent.pool(level, task="read_aloud")
                    if P.vowelled_ratio(a.expected_answer) >= 0.6)
    state = LearnerState(learner_id="p")
    good = agent.assess(activity, None, None, activity.expected_answer, state,
                        {"asr": {"provider": "test", "phonemes": sounds(activity.expected_answer)}})
    assert good.correct is True and good.metrics["pronunciation_score"] == 1.0
    assert Critic().review(good, activity, answer=activity.expected_answer).decision.value == "approved"
    garbled = agent.assess(activity, None, None, activity.expected_answer, state,
                           {"asr": {"provider": "test", "phonemes": sounds("أَنَا أُحِبُّ القِرَاءَةَ كَثِيرًا")}})
    assert garbled.correct is False and "pronunciation" in garbled.error_tags
    assert Critic().review(garbled, activity, answer=activity.expected_answer).decision.value == "approved"


def test_without_the_model_pronunciation_is_reported_as_not_measured():
    agent = SpeakingAgent()
    activity = agent.pool("A1", task="read_aloud")[0]
    result = agent.assess(activity, None, None, activity.expected_answer, LearnerState(learner_id="p"),
                          {"asr": {"provider": "test"}})
    assert "pronunciation_score" not in result.metrics
    assert any("pronunciation" in n for n in result.not_measured)
    assert P.recognise(b"") is None                # switched off in tests: never raises
