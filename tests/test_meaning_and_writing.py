"""Answers judged by meaning (LLM), word-writing items, and the sensitive-topic filter."""

import pytest

from app.agents.vocabulary_agent import VocabularyAgent
from app.agents.writing_agent import WritingAgent
from app.content.glosses import clearly_different
from app.content.topic_filter import sensitive_topic
from app.integrations.llm import MockLLM
from app.services import answer_judge
from app.services.critic import Critic
from app.services.shared_memory import LearnerState


@pytest.fixture(autouse=True)
def fresh_cache():
    answer_judge.clear_cache()
    yield
    answer_judge.clear_cache()


def judge(same: bool) -> MockLLM:
    return MockLLM({"MeaningVerdict": {"same_meaning": same, "reason": "test"}})


def typed_meaning_item(agent: VocabularyAgent):
    for level in ("A1", "A2", "B1"):
        items = agent.pool(level, task="ar_to_en")
        if items:
            return items[0]
    pytest.skip("no ar_to_en vocabulary items")


def test_a_different_wording_with_the_same_meaning_is_correct_and_the_critic_agrees():
    llm = judge(True)
    agent = VocabularyAgent(llm=llm)
    item = typed_meaning_item(agent)
    result = agent.assess(item, "alot of them", None, None, LearnerState(learner_id="m"))
    assert result.correct is True and result.metrics["meaning_check"] is True
    report = Critic(llm=llm).review(result, item, answer="alot of them")
    assert report.decision.value == "approved"
    assert len(llm.calls) == 1  # the Critic re-used the cached verdict


def test_a_different_meaning_stays_wrong():
    agent = VocabularyAgent(llm=judge(False))
    item = typed_meaning_item(agent)
    result = agent.assess(item, "something unrelated", None, None, LearnerState(learner_id="m"))
    assert result.correct is False


def test_the_critic_rejects_an_unconfirmed_correct_verdict():
    agent = VocabularyAgent(llm=judge(True))
    item = typed_meaning_item(agent)
    result = agent.assess(item, "alot", None, None, LearnerState(learner_id="m"))
    answer_judge.clear_cache()
    report = Critic(llm=judge(False)).review(result, item, answer="alot")
    assert report.decision.value == "rejected"


def test_without_an_llm_only_the_answer_key_counts():
    agent = VocabularyAgent()
    item = typed_meaning_item(agent)
    from app.integrations.llm import NullLLM
    agent._llm = NullLLM()
    result = agent.assess(item, "alot", None, None, LearnerState(learner_id="m"))
    assert result.correct is False


def test_word_writing_items_exist_at_a1_and_a2_and_accept_the_word():
    agent = WritingAgent(llm=judge(False))
    for level in ("A1", "A2"):
        words = agent.word_activities(level)
        assert words and all(a.task == "write_word" and a.skill.value == "writing" for a in words)
    item = agent.word_activities("A1")[0]
    assert agent.find_activity(item.activity_id).activity_id == item.activity_id
    ok = agent.assess(item, item.expected_answer, None, None, LearnerState(learner_id="w"))
    assert ok.correct is True
    assert agent.word_activities("B1") == []


def test_wrong_options_do_not_share_a_meaning_word_with_the_answer():
    assert not clearly_different("interval, a while, a period of time", ["while"])
    assert clearly_different("to do, to undertake", ["while"])


@pytest.mark.parametrize("text,expected", [("كان صديقي مثلي في الصف.", None), ("He is gay.", "sensitive"),
                                           ("قلت لهم شكرًا", None), ("أعطيته له", None), ("ذهب إلى المسجد", "religion"),
                                           ("شرب الخمر", "sensitive"), ("الجنسية السعودية", None),
                                           ("الغرفة كبيرة", None), ("He has drunk the water.", None)])
def test_sensitive_topics(text, expected):
    assert sensitive_topic(text) == expected
