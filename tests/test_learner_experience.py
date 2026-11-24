"""Learner-facing fixes: grammar answer keys, clear prompts, feedback presentation, speech speed.

The grammar checks run every exercise through the real Grammar agent and the Critic, so an item
whose options normalise to the same text, whose key is not an option, or whose verdict would be
contradicted by the Critic fails here before a learner ever sees it.
"""

from __future__ import annotations

import re

import pytest

from app.agents.supervisor import Supervisor
from app.content.models import GrammarRecord, SpeakingRecord, WritingRecord
from app.content.store import get_content_store
from app.schemas.responses import CriticDecision, Skill
from app.services.arabic_text import normalize_answer
from app.services.critic import Critic
from tests.conftest import make_rubric_mock

ARABIC = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")


def grammar_records() -> list[GrammarRecord]:
    records = get_content_store().records.get("grammar", [])
    assert records, "no grammar content loaded"
    return [r for r in records if isinstance(r, GrammarRecord)]


def grammar_cases():
    for record in grammar_records():
        for number, exercise in enumerate(record.exercises, start=1):
            yield pytest.param(record, number, exercise, id=f"{record.id}#ex{number}")


# ---------------------------------------------------------------------- grammar: data integrity

@pytest.mark.parametrize("record,number,exercise", list(grammar_cases()))
def test_grammar_exercise_has_one_unambiguous_correct_option(record, number, exercise):
    assert len(exercise.choices) >= 2, "multiple-choice exercise needs at least two options"
    assert exercise.answer in exercise.choices, "the answer key must be one of the options"
    normalised = [normalize_answer(c) for c in exercise.choices]
    assert len(set(normalised)) == len(normalised), (
        f"two options are identical once vowel marks/spelling are normalised: {exercise.choices}")
    distractors = {normalize_answer(c) for c in exercise.choices if c != exercise.answer}
    for accepted in exercise.accepted_answers:
        assert normalize_answer(accepted) not in distractors, f"accepted answer {accepted!r} equals a distractor"
    assert exercise.explanation and len(exercise.explanation) > 10, "every exercise explains its answer"


@pytest.mark.parametrize("record,number,exercise", list(grammar_cases()))
def test_grammar_fill_in_items_have_an_english_gloss(record, number, exercise):
    """'Complete: ... ___ ...' items with Arabic must say in English what the sentence means."""
    outside = re.sub(r"\([^)]*\)", "", exercise.question)
    arabic_words = [w for w in outside.split() if ARABIC.search(w)]
    if "___" in exercise.question and len(arabic_words) >= 2:  # the blank sits in an Arabic sentence
        glosses = re.findall(r"\(([^)]*)\)", exercise.question)
        assert any(LATIN.search(g) for g in glosses), f"no English gloss in: {exercise.question}"


@pytest.mark.parametrize("record", grammar_records(), ids=lambda r: r.id)
def test_grammar_lesson_has_all_sections(record):
    assert record.summary and len(record.summary) > 20, "plain-English rule summary"
    assert len(record.common_mistakes) >= 2, "common mistakes section"
    assert len(record.rules) >= 1 and len(record.examples) >= 2
    for example in record.examples:
        assert ARABIC.search(example.arabic), "examples are Arabic"
        assert example.english and LATIN.search(example.english), "each example has an English translation"


def test_relative_clause_item_tests_the_rule_it_teaches():
    """Regression: the 'correct sentence' option used to contain no relative clause at all."""
    record = next(r for r in grammar_records() if r.topic == "relative_pronouns")
    pronouns = ("الذي", "التي", "الذين")
    for exercise in record.exercises:
        if not all(len(c.split()) >= 3 for c in exercise.choices):
            continue  # single-word (pronoun) items
        key = exercise.answer
        assert not any(p in key for p in pronouns), "after an indefinite noun the key uses no pronoun"
        assert any(any(p in c for p in pronouns) for c in exercise.choices if c != key), \
            "a distractor wrongly inserts a relative pronoun"
        assert len(key.split()) >= 3, "the key contains a clause, not just an adjective"


# ---------------------------------------------------------------------- grammar: through the agents

@pytest.mark.parametrize("record,number,exercise", list(grammar_cases()))
def test_grammar_answer_key_agrees_with_agent_and_critic(record, number, exercise):
    sup = Supervisor()
    agent = sup.agents[Skill.grammar]
    activity = sup.find_activity(f"{record.id}#ex{number}")
    assert activity is not None and activity.expected_answer == exercise.answer
    assert activity.content == "", "the lesson text is not repeated on every exercise screen"
    learner = sup.get_state("grammar-check")
    critic = Critic(use_second_opinion=False)
    for choice in exercise.choices:
        result = agent.assess(activity, choice, None, None, learner)
        assert result.correct is (choice == exercise.answer), (choice, exercise.answer)
        report = critic.review(result, activity, answer=choice)
        assert report.decision == CriticDecision.approved, (choice, report.reasons)


# ---------------------------------------------------------------------- prompts and help

def test_every_free_writing_prompt_offers_ideas():
    prompts = [r for r in get_content_store().records["writing"]
               if isinstance(r, WritingRecord) and r.task == "free_writing"]
    assert prompts
    for record in prompts:
        assert len(record.ideas) >= 2, f"{record.id} has no 'Need some ideas?' suggestions"
        for idea in record.ideas:
            assert len(idea) < 220, "ideas are short pointers, not model answers"
            assert not (record.reference_answers and idea in record.reference_answers)


def test_vague_prompts_were_made_specific():
    by_id = {r.id: r for r in get_content_store().records["writing"]}
    argument = by_id["writing:wr_b2_argument"]
    assert "Arabic" in argument.prompt and "reason" in argument.prompt
    assert "a specified audience" not in by_id["writing:wr_c2_analytical"].prompt
    assert "comparing perspectives on a topic" not in by_id["writing:wr_c1_compare"].prompt


def test_advice_prompt_is_a_feedback_activity():
    sup = Supervisor()
    activity = sup.find_activity("writing:wr_b1_advice")
    assert activity.details["response_kind"] == "feedback"
    assert activity.details["ideas"]
    assert "feedback" in activity.instructions and "Arabic" in activity.instructions
    other = sup.find_activity("writing:wr_b2_argument")
    assert other.details["response_kind"] == "answer"


def test_open_speaking_scenarios_carry_ideas():
    scenarios = {r.id: r for r in get_content_store().records["speaking"]
                 if isinstance(r, SpeakingRecord) and r.task == "scenario"}
    activity = Supervisor().find_activity("speaking:sp_c1_presentation")
    assert scenarios["speaking:sp_c1_presentation"].ideas and activity.details["ideas"]


def test_grammar_lesson_exposes_summary_and_common_mistakes():
    sup = Supervisor()
    activity = next(a for a in sup.agents[Skill.grammar].pool("B1") if a.details.get("topic") == "relative_pronouns")
    lesson = sup.lesson(activity.activity_id)
    assert lesson["summary"] and lesson["common_mistakes"] and lesson["exercise_count"] == 4
    assert all(e["english"] for e in lesson["examples"])


# ---------------------------------------------------------------------- feedback, not right/wrong

ADVICE = ("أنصحك بأن تقرأ نصًّا قصيرًا كلّ يوم وأن تكتب الكلمات الجديدة في دفتر صغير. من المهمّ أن "
          "تستمع إلى الأخبار العربية وأن تتكلّم مع زملائك بالعربية في الصف وخارجه، لأنّ الممارسة "
          "اليومية تجعل التعلّم أسهل وأسرع. لا تخف من الأخطاء، فكلّ خطأ درس جديد يساعدك على التقدّم "
          "في اللغة وعلى فهم القواعد بشكل أفضل مع الوقت.")


def test_open_writing_feedback_is_presented_without_a_verdict_line():
    sup = Supervisor(llm=make_rubric_mock(score=0.82, feedback="Clear, well organised advice."))
    response = sup.submit("feedback-learner", "writing:wr_b1_advice", ADVICE)
    assert response["critic"].decision == CriticDecision.approved
    assert response["presented_feedback"] == "Clear, well organised advice."
    assert not response["presented_feedback"].startswith(("Correct", "Not quite"))
    assert response["result"].rubric_scores and response["reveal"]["strengths"]
    assert response["state_updated"], "knowledge tracing still learns from the rubric result"


def test_keyed_items_keep_the_verdict_line():
    sup = Supervisor()
    activity = next(a for a in sup.agents[Skill.grammar].pool("A1"))
    response = sup.submit("keyed-learner", activity.activity_id, activity.expected_answer)
    assert response["presented_feedback"].startswith("Correct")


# ---------------------------------------------------------------------- speech speed settings

def test_whisper_speed_settings_come_from_the_environment(monkeypatch):
    from app.speech.stt import FasterWhisperSTT
    monkeypatch.setenv("WHISPER_BEAM_SIZE", "2")
    monkeypatch.setenv("WHISPER_CPU_THREADS", "3")
    stt = FasterWhisperSTT()
    assert stt.beam_size == 2 and stt.cpu_threads == 3
    monkeypatch.delenv("WHISPER_BEAM_SIZE")
    monkeypatch.delenv("WHISPER_CPU_THREADS")
    default = FasterWhisperSTT()
    assert default.beam_size == 5, "accuracy-first default"
    assert 1 <= default.cpu_threads <= 8


def test_preload_is_skipped_for_other_providers_and_when_disabled(monkeypatch):
    import app.speech.stt as stt
    assert stt.preload_stt_in_background() is False  # tests use the mock provider
    monkeypatch.setenv("SPEECH_TO_TEXT_PROVIDER", "faster_whisper")
    monkeypatch.setenv("WHISPER_PRELOAD", "false")
    assert stt.preload_stt_in_background() is False


def test_transcription_reads_audio_from_memory(monkeypatch):
    """No temporary file: the bytes go to the model as a file-like object."""
    import io

    from app.speech import stt as stt_module

    seen = {}

    class FakeModel:
        def transcribe(self, audio, **options):
            seen["audio"], seen["options"] = audio, options
            info = type("Info", (), {"language": "ar", "language_probability": 0.99, "duration": 1.5})()
            return iter([]), info

    service = stt_module.FasterWhisperSTT(beam_size=5, cpu_threads=2)
    monkeypatch.setattr(service, "_model", lambda: FakeModel())
    result = service.transcribe(b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 2048, "a.wav")
    assert isinstance(seen["audio"], io.BytesIO)
    assert seen["options"]["beam_size"] == 5 and seen["options"]["vad_filter"] is True
    assert result.warnings == ["No speech was detected in the recording."]
