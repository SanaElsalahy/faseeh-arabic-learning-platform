"""Critic decisions, the LangGraph revision loop, routing, error handling and checkpointing."""

import pytest

from app.agents.graph import graph_definition
from app.agents.intent import parse_intent, understand
from app.agents.supervisor import Supervisor
from app.integrations.llm import LLMError, MockLLM, NullLLM
from app.schemas.responses import CriticDecision, ProficiencyLevel, Skill
from app.services.critic import Critic
from tests.conftest import make_rubric_mock, rubric_lines

TEXT = ("أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة. "
        "في المساء أقرأ كتابًا أو أزور أصدقائي ثم أنام مبكرًا.")


def free_writing(sup, level="A2"):
    return next(a for a in sup.agents[Skill.writing].pool(level) if a.task == "free_writing")


class TestCriticDeterministic:
    @pytest.fixture
    def keyed(self):
        sup = Supervisor()
        activity = next(a for a in sup.agents[Skill.vocabulary].pool("A1") if a.task == "ar_to_en")
        result = sup.agents[Skill.vocabulary].assess(activity, activity.expected_answer, None, None, sup.get_state("c"))
        return sup, activity, result

    def test_approves_consistent_result_with_checks(self, keyed):
        sup, activity, result = keyed
        report = sup.critic.review(result, activity, answer=activity.expected_answer)
        assert report.decision == CriticDecision.approved
        assert all(c.passed for c in report.checks) and {"relevance", "assessment_consistency"} <= {c.name for c in report.checks}

    def test_rejects_verdict_that_contradicts_the_key(self, keyed):
        sup, activity, result = keyed
        flipped = result.model_copy(update={"correct": False, "feedback": activity.approved_feedback_incorrect})
        report = sup.critic.review(flipped, activity, answer=activity.expected_answer)
        assert report.decision == CriticDecision.rejected and "assessment_consistency" in [c.name for c in report.checks if not c.passed]

    def test_rejects_unapproved_feedback_correction_explanation(self, keyed):
        sup, activity, result = keyed
        for field, value in (("feedback", "hallucinated"), ("correction", "not a key"), ("explanation", "made up")):
            bad = result.model_copy(update={field: value})
            assert sup.critic.review(bad, activity, answer=activity.expected_answer).decision == CriticDecision.rejected

    def test_requires_review_for_low_confidence_or_no_verdict(self, keyed):
        sup, activity, result = keyed
        assert sup.critic.review(result.model_copy(update={"confidence": 0.5}), activity).decision == CriticDecision.requires_review
        assert sup.critic.review(result.model_copy(update={"correct": None}), activity).decision == CriticDecision.requires_review

    def test_rejects_mismatched_activity_and_level(self, keyed):
        sup, activity, result = keyed
        other = sup.agents[Skill.vocabulary].pool("A1")[3]
        assert sup.critic.review(result, other).decision == CriticDecision.rejected
        wrong_level = result.model_copy(update={"level": ProficiencyLevel.c2})
        assert sup.critic.review(wrong_level, activity, answer=activity.expected_answer).decision == CriticDecision.rejected


class TestCriticRubric:
    def test_ungrounded_correction_requests_revision(self):
        llm = make_rubric_mock(corrections=[{"original": "كلمة لم تُكتب", "corrected": "x", "explanation": "e"}])
        sup = Supervisor(llm=llm)
        activity = free_writing(sup)
        result = sup.agents[Skill.writing].assess(activity, TEXT, None, None, sup.get_state("c"))
        report = Critic(llm=llm, use_second_opinion=False).review(result, activity, answer=TEXT, revisions_left=1)
        assert report.decision == CriticDecision.rejected and report.revision_requested and report.revision_instructions
        final = Critic(llm=llm, use_second_opinion=False).review(result, activity, answer=TEXT, revisions_left=0)
        assert final.decision == CriticDecision.rejected and not final.revision_requested

    def test_short_criterion_names_from_the_llm_are_aligned_and_approved(self):
        """Gemini shortens 'Task completion: does what the prompt asks' to 'Task completion'."""
        def short_names(prompt):
            return {"scores": [{"criterion": c.split(":")[0], "score": 0.8} for c in rubric_lines(prompt)],
                    "overall": 0.8, "task_completed": True, "corrections": [], "feedback": "Good work."}
        llm = MockLLM({"RubricEvaluation": short_names,
                       "SecondOpinion": {"overall": 0.8, "task_completed": True, "concerns": []}})
        sup = Supervisor(llm=llm)
        activity = free_writing(sup)
        response = sup.submit("short", activity.activity_id, TEXT)
        assert response["critic"].decision == CriticDecision.approved and response["revisions"] == 0
        assert set(response["result"].rubric_scores) == set(activity.rubric)

    def test_dialect_in_feedback_is_rejected(self):
        llm = make_rubric_mock(feedback="Good. مش كده، قول كده: أنا عايز.")
        sup = Supervisor(llm=llm)
        activity = free_writing(sup)
        result = sup.agents[Skill.writing].assess(activity, TEXT, None, None, sup.get_state("c"))
        report = Critic(llm=llm, use_second_opinion=False).review(result, activity, answer=TEXT, revisions_left=1)
        assert report.decision == CriticDecision.rejected and "msa_only" in [c.name for c in report.checks if not c.passed]

    def test_second_opinion_disagreement(self):
        llm = make_rubric_mock(score=0.9, second_overall=0.2)
        sup = Supervisor(llm=llm)
        activity = free_writing(sup)
        result = sup.agents[Skill.writing].assess(activity, TEXT, None, None, sup.get_state("c"))
        report = Critic(llm=llm).review(result, activity, answer=TEXT, revisions_left=0)
        assert report.decision == CriticDecision.requires_review and report.reviewed_by.startswith("deterministic+")
        again = Critic(llm=llm).review(result, activity, answer=TEXT, revisions_left=1)
        assert again.revision_requested

    def test_inconsistent_scores_are_rejected(self):
        llm = make_rubric_mock(score=0.8)
        sup = Supervisor(llm=llm)
        activity = free_writing(sup)
        result = sup.agents[Skill.writing].assess(activity, TEXT, None, None, sup.get_state("c"))
        bad = result.model_copy(update={"score": 0.2})
        assert Critic(llm=llm, use_second_opinion=False).review(bad, activity, answer=TEXT).decision == CriticDecision.rejected


class TestGraph:
    def test_definition_lists_all_nodes_and_agents(self):
        definition = graph_definition()
        assert set(definition["agents"]) == {s.value for s in Skill}
        assert "critic" in definition["nodes"] and "(revise -> assess)*" in definition["submit_flow"]

    def test_revision_loop_retries_once_then_approves(self):
        calls = {"n": 0}

        def responder(prompt):
            calls["n"] += 1
            ungrounded = calls["n"] == 1
            return {"scores": [{"criterion": c, "score": 0.7} for c in rubric_lines(prompt)], "overall": 0.7,
                    "task_completed": True, "feedback": "Nice work.",
                    "corrections": [{"original": "غير موجود", "corrected": "x"}] if ungrounded else []}
        llm = MockLLM({"RubricEvaluation": responder, "SecondOpinion": {"overall": 0.7, "task_completed": True, "concerns": []}})
        sup = Supervisor(llm=llm, max_revisions=2)
        activity = free_writing(sup)
        response = sup.submit("g", activity.activity_id, TEXT)
        assert response["revisions"] == 1 and calls["n"] == 2
        assert response["critic"].decision == CriticDecision.approved and response["state_updated"]
        nodes = [s["node"] for s in response["trace"]]
        assert nodes.count("assess") == 2 and nodes[-1] == "recommend"
        # The second assessment saw the Critic's instructions.
        assert "reviewer rejected" in llm.calls[1]["prompt"]

    def test_revision_loop_is_bounded(self):
        def always_ungrounded(prompt):
            return {"scores": [{"criterion": c, "score": 0.7} for c in rubric_lines(prompt)], "overall": 0.7,
                    "task_completed": True, "feedback": "ok", "corrections": [{"original": "غير موجود", "corrected": "x"}]}
        llm = MockLLM({"RubricEvaluation": always_ungrounded, "SecondOpinion": {"overall": 0.7, "task_completed": True}})
        sup = Supervisor(llm=llm, max_revisions=2)
        activity = free_writing(sup)
        response = sup.submit("g", activity.activity_id, TEXT)
        assert response["revisions"] == 2 and llm.usage.calls == 3  # initial + 2 revisions, then stop
        assert response["critic"].decision == CriticDecision.rejected and not response["state_updated"]
        assert response["presented_feedback"].startswith("Your response was saved for review")
        assert "corrections" not in response["reveal"]

    def test_llm_failure_degrades_to_review_not_crash(self):
        llm = MockLLM({"RubricEvaluation": LLMError("boom")})
        sup = Supervisor(llm=llm)
        activity = free_writing(sup)
        response = sup.submit("g", activity.activity_id, TEXT)
        assert response["critic"].decision == CriticDecision.requires_review
        assert "llm_error" in response["result"].error_tags and not response["state_updated"]

    def test_unknown_activity_and_missing_content_errors(self):
        sup = Supervisor()
        with pytest.raises(KeyError):
            sup.submit("g", "nope:xyz", "x")
        with pytest.raises(LookupError):
            sup.select_activity("g", Skill.grammar, ProficiencyLevel.a1, task="does_not_exist")

    def test_trace_and_checkpoint_per_session(self):
        sup = Supervisor()
        output = sup.run_select("g", skill=Skill.reading, level=ProficiencyLevel.a1, session_id="sess-1")
        assert [s["node"] for s in output["trace"]] == ["load_learner", "understand_request", "choose_skill",
                                                        "select_activity", "recommend"]
        snapshot = sup.graph.get_state({"configurable": {"thread_id": "sess-1"}})
        assert snapshot.values["activity_id"] == output["activity"].activity_id

    def test_real_whisper_numpy_metadata_passes_through_the_graph(self):
        """faster-whisper returns numpy scalars; the checkpointer must still serialise the state."""
        import numpy as np

        from app.speech.stt import SpeechToText, Transcription

        class NumpySTT(SpeechToText):
            name = "numpy-fake"

            def __init__(self, text):
                self.text = text

            def available(self):
                return True, "fake"

            def transcribe(self, data, filename=None):
                words = [{"word": w, "probability": np.float64(0.42), "start": np.float64(0.1 * i),
                          "end": np.float64(0.1 * i + 0.1)} for i, w in enumerate(self.text.split())]
                return Transcription(text=self.text, provider=self.name, model="small",
                                     language_probability=np.float64(0.99), duration_seconds=np.float64(2.5),
                                     words=words)

        sup = Supervisor()
        activity = next(a for a in sup.agents[Skill.speaking].pool("A1") if a.task == "read_aloud")
        sup._stt = NumpySTT(activity.expected_answer)
        wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 2000
        response = sup.submit("np", activity.activity_id, None, audio_bytes=wav, audio_filename="x.wav")
        assert response["result"].correct is True
        metrics = response["result"].metrics
        assert metrics["word_clarity"] == 0.42 and metrics["unclear_words"]  # all words below 0.5
        assert isinstance(response["asr"]["duration_seconds"], float)

    def test_stt_in_graph_uses_mock_provider(self):
        from app.speech.stt import MockSTT
        sup = Supervisor(stt=MockSTT("كلام"))
        activity = next(a for a in sup.agents[Skill.speaking].pool("A1") if a.task == "read_aloud")
        sup._stt = MockSTT(activity.expected_answer)
        wav = b"RIFF" + b"\x00" * 4 + b"WAVE" + b"\x00" * 2000
        response = sup.submit("g", activity.activity_id, None, audio_bytes=wav, audio_filename="x.wav")
        assert response["result"].correct is True and response["asr"]["provider"] == "mock"
        assert any(s["node"] == "transcribe" and s.get("provider") == "mock" for s in response["trace"])


class TestRouting:
    @pytest.mark.parametrize("message,skill,level", [
        ("I want to practise reading at B1", "reading", "B1"), ("grammar please", "grammar", None),
        ("أريد مفردات", "vocabulary", None), ("let me speak, advanced", "speaking", "C1"),
        ("listening exercise", "listening", None), ("dictation", "writing", None), ("hello", None, None)])
    def test_keyword_intent(self, message, skill, level):
        intent = parse_intent(message)
        assert (intent.skill.value if intent.skill else None) == skill
        assert (intent.level.value if intent.level else None) == level

    def test_handle_request_routes_or_asks(self):
        sup = Supervisor()
        routed = sup.handle_request("r", "I want B1 grammar")
        assert routed["activity"].skill == Skill.grammar and routed["activity"].level == ProficiencyLevel.b1
        assert any(s["node"] == "understand_request" for s in routed["trace"])
        asked = sup.handle_request("r", "hello there")
        assert asked["activity"] is None and "which skill" in asked["message"]

    def test_llm_fallback_for_ambiguous_requests(self):
        llm = MockLLM({"Intent": {"skill": "speaking", "level": None, "confidence": 0.9}})
        intent = understand("Je veux parler", llm)
        assert intent.skill == Skill.speaking and intent.method.startswith("llm:")
        assert understand("Je veux parler", NullLLM()).skill is None

    def test_supervisor_picks_least_mastered_skill(self):
        sup = Supervisor()
        state = sup.get_state("auto")
        state.mastery[Skill.listening] = 0.05
        assert sup.select_activity("auto").skill == Skill.listening
