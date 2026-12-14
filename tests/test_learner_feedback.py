"""Learner-facing feedback: say why an answer is right or wrong, never how the grader works."""

from app.agents.content_agent import keyed_tutor_feedback
from app.agents.supervisor import Supervisor
from app.integrations.llm import NullLLM
from app.schemas.responses import Skill
from app.speech.metrics import compare_transcripts

JARGON = ("normaliz", "answer key", "fuzzy", "tatweel", "dataset")


def first(agent, pick):
    return next(a for level in ("A1", "A2", "B1", "B2") for a in agent.pool(level) if pick(a))


def supervisor():
    return Supervisor(llm=NullLLM("off"))


def test_an_answer_that_is_not_an_option_is_called_out():
    sup = supervisor()
    activity = first(sup.agents[Skill.grammar], lambda a: bool(a.choices))
    response = sup.submit("fb1", activity.activity_id, "خطأ")
    text = response["presented_feedback"]
    assert "is not one of the options" in text and activity.expected_answer in text
    assert not any(word in text.lower() for word in JARGON)
    assert response["result"].explanation is None


def test_a_wrong_choice_names_both_answers_and_gives_the_rule_once():
    sup = supervisor()
    activity = first(sup.agents[Skill.grammar], lambda a: bool(a.choices))
    wrong = next(c for c in activity.choices if c != activity.expected_answer)
    response = sup.submit("fb2", activity.activity_id, wrong)
    text = response["presented_feedback"]
    assert f"You chose “{wrong}”" in text and activity.expected_answer in text
    rule = response["reveal"]["explanation"]
    assert rule and text.count(rule) == 1


def test_too_short_writing_says_how_many_words_are_needed():
    sup = supervisor()
    activity = first(sup.agents[Skill.writing], lambda a: a.task == "free_writing" and a.level.value == "B1")
    response = sup.submit("fb3", activity.activity_id, "أحب القراءة.")
    result = response["result"]
    assert result.error_tags == ["too_short"] and result.correction is None
    # The learner is told the length the task asks for, not the lower scoring gate.
    asked = sup.agents[Skill.writing].record_for_activity(activity.activity_id).min_words
    assert f"asks for at least {asked}" in response["presented_feedback"]
    assert result.metrics["min_words"] == asked >= result.metrics["scoring_min_words"]


def test_same_meaning_and_vocabulary_meaning_are_explained():
    class Item:
        expected_answer, choices = "كتاب", []
    text = keyed_tutor_feedback(Item(), "الكتاب", True, by_meaning=True, reveal={"meaning": "book"})
    assert "means the same" in text and "“كتاب” means “book”" in text
    assert keyed_tutor_feedback(Item(), "كتاب", True, reveal={}) is None  # plain "Correct. Well done!"


def test_speaking_lists_missing_words_as_written():
    comparison = compare_transcripts("ذهبَ الطلابُ إلى المدرسةِ، وعادوا.", "ذهب الطلاب", lenient=True)
    assert comparison.missing_words == ["إلى", "المدرسةِ", "وعادوا"]
    assert compare_transcripts("إلى البيت", "الى البيت", lenient=True).missing_words == []
