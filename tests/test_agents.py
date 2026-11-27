"""Each skill agent independently, at every CEFR level with content, plus the Progress agent."""

import json

import pytest

from app.agents.supervisor import Supervisor
from app.content.models import CEFR_LEVELS
from app.schemas.responses import HIDDEN_ACTIVITY_FIELDS, ActivityType, ProficiencyLevel, Skill
from app.services.arabic_text import comparison_text
from tests.conftest import make_rubric_mock

LEVELS = [ProficiencyLevel(level) for level in CEFR_LEVELS]
LONG_TEXT = ("أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة. "
             "في المساء أقرأ كتابًا أو أزور أصدقائي ثم أنام مبكرًا.")


@pytest.fixture(scope="module")
def sup():
    return Supervisor()


# ----------------------------------------------------------------------------- coverage

@pytest.mark.parametrize("level", LEVELS)
@pytest.mark.parametrize("skill", list(Skill))
def test_every_skill_serves_approved_content_at_every_level(sup, skill, level):
    pool = sup.agents[skill].pool(level.value)
    assert pool, f"no approved {skill.value} content at {level.value}"
    activity = sup.select_activity(f"cov-{skill.value}", skill, level)
    assert activity.skill == skill and activity.level == level
    assert "synthetic" not in (activity.source or "")
    assert activity.review_status in ("approved", "team_draft")
    assert activity.license and activity.attribution
    public = json.dumps(activity.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS), ensure_ascii=False)
    if activity.expected_answer and not activity.choices and activity.task not in (
            "read_aloud", "repeat_after_audio", "dictation", "sentence_construction") \
            and comparison_text(activity.expected_answer) not in comparison_text(activity.content):
        assert comparison_text(activity.expected_answer) not in comparison_text(public)


@pytest.mark.parametrize("skill", list(Skill))
def test_correct_and_wrong_answers_on_keyed_items(sup, skill):
    state = sup.get_state("keyed")
    agent = sup.agents[skill]
    activity = next(a for lvl in CEFR_LEVELS for a in agent.pool(lvl)
                    if a.expected_answer and a.task not in ("free_writing", "scenario"))
    transcript = activity.expected_answer if skill == Skill.speaking else None
    good = agent.assess(activity, activity.expected_answer, None, transcript, state)
    assert good.correct is True and good.score == 1.0 and good.measured
    bad = agent.assess(activity, "xyz غير صحيح", None, "xyz غير صحيح" if skill == Skill.speaking else None, state)
    if activity.choices or skill in (Skill.vocabulary, Skill.grammar, Skill.listening):
        assert bad.correct is False and bad.correction == activity.expected_answer
    assert bad.correct in (False, None)
    assert good.reveal.get("reference_answer") or good.reveal.get("target_text")


# ----------------------------------------------------------------------------- reading

class TestReading:
    def test_multiple_choice_comprehension_and_reveal(self, sup):
        agent = sup.agents[Skill.reading]
        activity = next(a for a in agent.pool("A1") if a.task == "comprehension" and a.choices)
        state = sup.get_state("r")
        result = agent.assess(activity, activity.choices[0], None, None, state)
        assert result.correct == (activity.choices[0] == activity.expected_answer)
        assert "english_translation" in result.reveal or "reference_answer" in result.reveal

    def test_word_meaning_accepts_listed_alternatives_only(self, sup):
        agent = sup.agents[Skill.reading]
        activity = next(a for a in agent.pool("A1") if a.task == "word_meaning" and a.accepted_answers)
        state = sup.get_state("r")
        assert agent.assess(activity, activity.accepted_answers[0], None, None, state).correct is True
        assert agent.assess(activity, activity.expected_answer + "xyz", None, None, state).correct is not True

    def test_open_comprehension_answer_is_held_for_review(self, sup):
        agent = sup.agents[Skill.reading]
        activity = next(a for a in agent.pool("B2") if a.task == "comprehension" and not a.choices)
        result = agent.assess(activity, "جواب مختلف تمامًا", None, None, sup.get_state("r"))
        assert result.correct is None and result.needs_external_review and "review_needed" in result.error_tags

    def test_offline_lesson_never_contains_answer(self, sup):
        agent = sup.agents[Skill.reading]
        activity = next(a for a in agent.pool("A2") if a.task == "read_sentence")
        lesson = agent.lesson(activity, use_llm=False)
        assert lesson["generated_by"] == "offline-template"
        assert comparison_text(activity.expected_answer) not in comparison_text(json.dumps(lesson, ensure_ascii=False))

    def test_glossary_assistance_excludes_answer(self, sup):
        activity = next(a for a in sup.agents[Skill.reading].pool("A1") if a.task == "comprehension")
        glossary = sup.agents[Skill.vocabulary].glossary(activity.content, exclude=[activity.expected_answer])
        assert isinstance(glossary, list)
        assert all(comparison_text(g["english"]) != comparison_text(activity.expected_answer) for g in glossary)


# ----------------------------------------------------------------------------- writing

class TestWriting:
    def test_dictation_reports_missing_words(self, sup):
        agent = sup.agents[Skill.writing]
        activity = next(a for a in agent.pool("A1") if a.task == "dictation")
        words = activity.expected_answer.split()
        result = agent.assess(activity, " ".join(words[:-1]), None, None, sup.get_state("w"))
        assert result.correct is False and result.metrics["missing_or_misspelled"]
        assert 0 <= result.score < 1

    def test_translation_match_is_deterministic_and_other_wording_needs_rubric(self, sup):
        agent = sup.agents[Skill.writing]
        activity = next(a for a in agent.pool("A1") if a.task == "translate_to_arabic")
        state = sup.get_state("w")
        assert agent.assess(activity, activity.expected_answer, None, None, state).correct is True
        held = agent.assess(activity, "جملة عربية مختلفة تمامًا", None, None, state)
        assert held.correct is None and held.needs_external_review  # no LLM configured

    def test_free_writing_prechecks(self, sup):
        agent = sup.agents[Skill.writing]
        activity = next(a for a in agent.pool("A2") if a.task == "free_writing")
        state = sup.get_state("w")
        assert agent.assess(activity, "", None, None, state).error_tags == ["no_answer"]
        assert agent.assess(activity, "This is English text only", None, None, state).error_tags == ["not_arabic"]
        assert agent.assess(activity, "كلمة", None, None, state).error_tags == ["too_short"]

    def test_free_writing_rubric_with_mock_llm(self):
        sup = Supervisor(llm=make_rubric_mock(score=0.8))
        agent = sup.agents[Skill.writing]
        activity = next(a for a in agent.pool("A2") if a.task == "free_writing")
        result = agent.assess(activity, LONG_TEXT, None, None, sup.get_state("w"))
        assert result.correct is True and set(result.rubric_scores) == set(activity.rubric)
        assert result.tutor_feedback and result.generated_by == "mock-llm"
        assert result.metrics.get("lexical_diversity") is not None  # CAMeL / lexicon evidence
        failing = Supervisor(llm=make_rubric_mock(score=0.4)).agents[Skill.writing]
        assert failing.assess(activity, LONG_TEXT, None, None, sup.get_state("w")).correct is False


# ----------------------------------------------------------------------------- listening

class TestListening:
    def test_transcript_hidden_until_answered(self, sup):
        activity = next(a for a in sup.agents[Skill.listening].pool("A2"))
        public = activity.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS)
        assert public["content"] == "" and "transcript" not in public
        assert public["audio_reference"] or public["tts_text"]
        result = sup.agents[Skill.listening].assess(activity, activity.expected_answer, None, None, sup.get_state("l"))
        assert result.reveal["transcript"]

    def test_every_listening_item_is_a_human_recording_on_disk(self, sup):
        from app.config import get_settings
        for level in CEFR_LEVELS:
            pool = list(sup.agents[Skill.listening].pool(level))
            assert pool, f"no listening items at {level}"
            for activity in pool:
                assert activity.audio_kind == "human_recording" and not activity.tts_text
                assert (get_settings().audio_dir / activity.audio_reference.removeprefix("/audio/")).is_file()
                assert activity.details["speaker_note"]

    def test_listening_uses_only_approved_msa_sources(self, sup):
        """November 2026 data review: FLEURS (Egyptian accent) and the Iraqi corpus (synthetic-sounding
        voice) are retired; the studio MSA voice covers A2–C2 (C2 = long sentences)."""
        approved = {"nahwai", "asc", "iraqi_msa", "common_voice", "kalila"}
        sources_by_level = {}
        for level in CEFR_LEVELS:
            pool = list(sup.agents[Skill.listening].pool(level))
            sources = {a.source for a in pool}
            assert sources <= approved, f"{level}: unapproved sources {sources - approved}"
            sources_by_level[level] = sources
        for level in ("B1", "B2", "C1"):
            assert sources_by_level[level] & {"asc", "iraqi_msa"}, f"no studio MSA voice at {level}"
        c2 = list(sup.agents[Skill.listening].pool("C2"))
        assert c2, "no C2 listening"
        assert all(a.source == "asc" and (a.details or {}).get("duration_seconds", 0) >= 16 for a in c2),             "C2 should be long studio recordings"
        assert not any(a.source == "iraqi_msa" for lvl in CEFR_LEVELS for a in sup.agents[Skill.listening].pool(lvl)),             "the Iraqi corpus is retired"

    def test_listening_and_dictation_avoid_religion_and_politics(self, sup):
        from app.content.topic_filter import sensitive_topic
        for skill in (Skill.listening, Skill.writing):
            for level in CEFR_LEVELS:
                for activity in sup.agents[skill].pool(level):
                    if activity.audio_reference and activity.source != "faseeh_team":
                        text = activity.transcript or activity.expected_answer or ""
                        assert sensitive_topic(text) is None, (activity.activity_id, text)


# ----------------------------------------------------------------------------- speaking

class TestSpeaking:
    def test_read_aloud_uses_wer_and_never_claims_pronunciation(self, sup):
        agent = sup.agents[Skill.speaking]
        activity = next(a for a in agent.pool("A1") if a.task == "read_aloud")
        state = sup.get_state("s")
        good = agent.assess(activity, None, None, activity.expected_answer, state)
        assert good.correct is True and good.metrics["wer"] == 0.0
        assert any("pronunciation" in n for n in good.not_measured)
        assert activity.details["pronunciation_scored"] is False
        bad = agent.assess(activity, None, None, "كلام آخر تماما", state)
        assert bad.correct is False and bad.metrics["wer"] > 0.25 and bad.vocabulary_difficulties

    def test_audio_transcript_metadata_is_recorded(self, sup):
        agent = sup.agents[Skill.speaking]
        activity = next(a for a in agent.pool("B1") if a.task == "read_aloud")
        result = agent.assess(activity, None, "upload:x", activity.expected_answer, sup.get_state("s"),
                              {"asr": {"provider": "faster_whisper", "model": "small", "duration_seconds": 2.5}})
        assert result.metrics["transcript_source"] == "Whisper transcript" and result.metrics["model"] == "small"

    def test_no_speech(self, sup):
        agent = sup.agents[Skill.speaking]
        activity = next(a for a in agent.pool("A1") if a.task == "read_aloud")
        result = agent.assess(activity, None, None, None, sup.get_state("s"))
        assert result.correct is False and result.error_tags == ["no_speech"]

    def test_scenario_with_mock_llm_reports_fluency_only_with_timing(self):
        sup = Supervisor(llm=make_rubric_mock(score=0.75))
        agent = sup.agents[Skill.speaking]
        activity = next(a for a in agent.pool("A1") if a.task == "scenario")
        no_timing = agent.assess(activity, None, None, "مرحبا اسمي سامي وأنا من المغرب وأدرس هنا", sup.get_state("s"))
        assert no_timing.correct is True and any("fluency" in n for n in no_timing.not_measured)
        timed = agent.assess(activity, None, None, "مرحبا اسمي سامي وأنا من المغرب وأدرس هنا", sup.get_state("s"),
                             {"asr": {"provider": "faster_whisper", "duration_seconds": 4.0}})
        assert timed.metrics["words_per_minute"] > 0


# ----------------------------------------------------------------------------- vocabulary & grammar

class TestVocabularyGrammar:
    def test_vocabulary_three_practice_forms_and_search(self, sup):
        agent = sup.agents[Skill.vocabulary]
        tasks = {a.task for a in agent.pool("A1")}
        assert tasks == {"recognise", "ar_to_en", "en_to_ar"}
        en_to_ar = next(a for a in agent.pool("A1") if a.task == "en_to_ar")
        public = en_to_ar.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS)
        assert comparison_text(en_to_ar.expected_answer) not in comparison_text(json.dumps(public, ensure_ascii=False))
        hits = agent.search("كتاب")
        assert isinstance(hits, list)
        assert agent.search("") == []

    def test_due_vocabulary_is_served_first(self, sup):
        agent = sup.agents[Skill.vocabulary]
        state = sup.get_state("due")
        target = agent.pool("A1")[5]
        state.record_vocabulary(target.vocabulary[0], False)
        state.vocabulary[target.vocabulary[0]]["next_review"] = "2000-01-01T00:00:00+00:00"
        chosen = agent.generate_for_learner(ProficiencyLevel.a1, None, [], state)
        assert chosen.vocabulary == target.vocabulary

    def test_grammar_exercises_explain_and_tag_topic(self, sup):
        agent = sup.agents[Skill.grammar]
        activity = agent.pool("B1")[0]
        state = sup.get_state("g")
        wrong = agent.assess(activity, "خطأ", None, None, state)
        assert wrong.correct is False and wrong.weakness_tags == [activity.details["topic"]]
        assert wrong.reveal["explanation"] and wrong.tutor_feedback
        lesson = agent.lesson(activity)
        assert lesson["rules"] and lesson["cefr_justification"] and lesson["generated_by"] == "content"
        assert len(agent.topics("A1")) >= 3 and len(agent.topics()) >= 18  # 4 per level since 27 Nov 2026

    def test_grammar_weakness_tracking_and_recommendation(self, sup):
        agent = sup.agents[Skill.grammar]
        state = sup.get_state("gw")
        activity = agent.pool("A1")[0]
        for _ in range(2):
            state.record_grammar(activity.details["topic"], False)
        assert activity.details["topic"] in state.grammar_weaknesses()
        recs = sup.progress.recommend(state)
        assert any(r.get("topic") == activity.details["topic"] for r in recs)


# ----------------------------------------------------------------------------- progress agent

class TestProgressAgent:
    def test_apply_only_when_approved(self, sup):
        state = sup.get_state("p")
        activity = sup.agents[Skill.vocabulary].pool("A1")[0]
        result = sup.agents[Skill.vocabulary].assess(activity, activity.expected_answer, None, None, state)
        before = state.mastery[Skill.vocabulary]
        assert sup.progress.apply(state, activity, result, approved=False)["mastery_updated"] is False
        assert state.mastery[Skill.vocabulary] == before
        assert sup.progress.apply(state, activity, result, approved=True)["mastery_updated"] is True
        assert state.mastery[Skill.vocabulary] > before and activity.vocabulary[0] in state.vocabulary

    def test_per_skill_levels_and_self_selected_level(self, sup):
        state = sup.get_state("lvl")
        sup.set_level("lvl", ProficiencyLevel.b2)
        assert state.level == ProficiencyLevel.b2 and state.level_source == "self_selected"
        assert sup.progress.skill_level(state, Skill.reading) == ProficiencyLevel.b2
        activity = sup.select_activity("lvl", Skill.reading)
        assert activity.level == ProficiencyLevel.b2  # per-skill level drives selection

    def test_recommendations_name_a_reason(self, sup):
        recs = sup.recommendations("fresh")
        assert recs and all(r["skill"] in {s.value for s in Skill} and r["reason"] for r in recs)
