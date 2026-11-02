import pytest

from app.agents.supervisor import Supervisor
from app.data.exercises import ACTIVITY_CATALOG
from app.schemas.responses import ActivityType, CriticDecision, ProficiencyLevel, Skill
from app.services.critic import Critic
from app.services.learner_model import update_mastery
from app.services.policy_guard import SAFE_FALLBACK, fallback_feedback, may_present
from app.services.shared_memory import SharedMemory


@pytest.mark.parametrize("skill", list(Skill))
def test_supervisor_routes_to_all_agents(skill):
    activity = Supervisor().select_activity("learner", skill=skill, level=ProficiencyLevel.a1)
    assert activity.skill == skill


@pytest.mark.parametrize("level", list(ProficiencyLevel))
@pytest.mark.parametrize("skill", list(Skill))
def test_agents_generate_and_assess_all_levels(skill, level):
    supervisor = Supervisor()
    activity = supervisor.select_activity("learner", skill=skill, level=level, activity_type=ActivityType.word)
    state = supervisor.get_state("learner")
    audio = "recording://sample" if skill in (Skill.listening, Skill.speaking) else None
    transcript = activity.expected_answer if skill == Skill.speaking else None
    result = supervisor.agents[skill].assess(activity, activity.expected_answer, audio, transcript, state)
    assert result.activity_id == activity.activity_id
    assert result.correct is True
    if skill == Skill.speaking:
        assert result.needs_external_review


def test_all_agents_receive_same_shared_learner_state():
    supervisor = Supervisor()
    state = supervisor.get_state("same-person")
    for agent in supervisor.agents.values():
        activity = agent.generate_activity(ProficiencyLevel.a1, ActivityType.word, ACTIVITY_CATALOG)
        agent.assess(activity, activity.expected_answer, "audio://x", activity.expected_answer, state)
    assert supervisor.memory.get("same-person") is state


@pytest.mark.parametrize("skill", list(Skill))
def test_bkt_updates_separately_for_each_skill(skill):
    supervisor = Supervisor()
    state = supervisor.get_state("learner")
    prior = state.mastery[skill]
    activity = supervisor.select_activity("learner", skill=skill, level=ProficiencyLevel.a1,
                                          activity_type=ActivityType.word)
    audio = "audio://sample" if skill in (Skill.listening, Skill.speaking) else None
    response = supervisor.submit("learner", activity.activity_id, activity.expected_answer, audio,
                                 activity.expected_answer if skill == Skill.speaking else None)
    if skill == Skill.speaking:
        assert not response["state_updated"]
        assert state.mastery[skill] == prior
    else:
        assert response["state_updated"]
        assert state.mastery[skill] > prior


def test_cross_skill_vocabulary_memory_and_spaced_review():
    memory = SharedMemory()
    state = memory.get("learner")
    state.record_vocabulary("كتاب", False)
    from datetime import datetime, timedelta, timezone
    state.vocabulary["كتاب"]["next_review"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    assert "كتاب" in state.due_vocabulary()
    state.record_vocabulary("كتاب", True)
    assert state.vocabulary["كتاب"]["correct_streak"] == 1
    assert state.vocabulary["كتاب"]["review_interval_days"] == 2
    assert memory.get("learner") is state


def test_recurring_mistakes_are_tracked():
    state = SharedMemory().get("learner")
    state.record_mistake(Skill.reading, "vocabulary", "one")
    state.record_mistake(Skill.reading, "vocabulary", "two")
    assert "reading:vocabulary" in state.recurring_weaknesses()


def test_critic_approval_rejection_and_review():
    supervisor = Supervisor()
    activity = supervisor.select_activity("critic", Skill.reading, ProficiencyLevel.a1, ActivityType.word)
    agent = supervisor.agents[Skill.reading]
    approved = agent.assess(activity, activity.expected_answer, None, None, supervisor.get_state("critic"))
    critic = Critic()
    assert critic.review(approved, activity).decision == CriticDecision.approved
    unsupported = approved.model_copy(update={"feedback": "An unsupported explanation"})
    assert critic.review(unsupported, activity).decision == CriticDecision.rejected
    uncertain = approved.model_copy(update={"confidence": 0.2})
    assert critic.review(uncertain, activity).decision == CriticDecision.requires_review
    assert not may_present(critic.review(uncertain, activity))
    assert fallback_feedback(critic.review(uncertain, activity)) == SAFE_FALLBACK


def test_wrong_answer_tracks_mistake_and_vocabulary():
    supervisor = Supervisor()
    activity = supervisor.select_activity("learner", Skill.writing, ProficiencyLevel.a1, ActivityType.word)
    result = supervisor.submit("learner", activity.activity_id, "wrong")
    state = supervisor.get_state("learner")
    assert result["state_updated"]
    assert state.mistakes
    assert activity.vocabulary[0] in state.vocabulary


def test_bkt_correct_and_incorrect_are_bounded_and_move_expected_direction():
    assert update_mastery(0.4, True) > 0.4
    assert update_mastery(0.4, False) < 0.4
    assert 0 <= update_mastery(0.4, True) <= 1


def test_vocabulary_discovered_by_reading_guides_writing_review():
    from datetime import datetime, timedelta, timezone

    supervisor = Supervisor()
    state = supervisor.get_state("cross-skill")
    state.record_vocabulary("كتاب", False)
    state.vocabulary["كتاب"]["next_review"] = (datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat()
    activity = supervisor.select_activity("cross-skill", Skill.writing,
                                           ProficiencyLevel.a1, ActivityType.word)
    assert "كتاب" in activity.vocabulary
    assert activity.skill == Skill.writing


def test_critic_rejects_unsupported_correction():
    supervisor = Supervisor()
    activity = supervisor.select_activity("critic", Skill.writing, ProficiencyLevel.a1, ActivityType.word)
    result = supervisor.agents[Skill.writing].assess(
        activity, "wrong", None, None, supervisor.get_state("critic"))
    bad_result = result.model_copy(update={"correction": "incorrect and unsupported"})
    assert Critic().review(bad_result, activity).decision == CriticDecision.rejected
