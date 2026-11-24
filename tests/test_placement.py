"""Adaptive placement test: mock learners at every level, mixed profiles, incomplete runs,
invalid answers, persistence, recommendations and Supervisor integration."""

import pytest

from app.agents.supervisor import Supervisor
from app.content.models import CEFR_LEVELS
from app.database.repository import SqliteLearnerRepository
from app.placement.engine import ITEMS_PER_SKILL, PLACEMENT_SKILLS, PlacementEngine
from app.schemas.responses import ProficiencyLevel, Skill
from tests.conftest import make_rubric_mock


def run_mock_learner(sup: Supervisor, learner_id: str, ability: dict[str, str], writing_text: str = "نص قصير") -> dict:
    """Deterministic learner: answers correctly iff the item level <= their ability for that skill."""
    view = sup.placement.start(learner_id)
    steps = 0
    while view["status"] == "in_progress":
        activity = view["activity"]
        full = sup.find_activity(activity["activity_id"])
        knows = CEFR_LEVELS.index(activity["level"]) <= CEFR_LEVELS.index(ability[activity["skill"]])
        if activity["task"] in ("free_writing", "scenario"):
            answer, transcript = (writing_text, None) if activity["skill"] == "writing" else (None, writing_text)
        elif activity["task"] == "read_aloud":
            answer, transcript = None, (full.expected_answer if knows else "كلام آخر مختلف تماما")
        else:
            answer, transcript = (full.expected_answer if knows else "إجابة خاطئة"), None
        view = sup.placement.answer(view["session_id"], activity["activity_id"], answer, transcript)
        steps += 1
        assert steps <= sum(ITEMS_PER_SKILL.values())
    return view


LONG_TEXT = ("أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة. "
             "في المساء أقرأ كتابًا أو أزور أصدقائي ثم أنام مبكرًا. " * 2)


@pytest.mark.parametrize("level", CEFR_LEVELS)
def test_uniform_learner_is_placed_at_their_level_for_objective_skills(level):
    sup = Supervisor()
    view = run_mock_learner(sup, f"uniform-{level}", {s: level for s in PLACEMENT_SKILLS}, writing_text=LONG_TEXT)
    report = view["report"]
    assert report["status"] == "complete"
    # Reading, listening and speaking (read-aloud): exact band, including the A1 and C2 ends.
    assert report["skill_levels"]["reading"] == level
    assert report["skill_levels"]["listening"] == level
    assert report["skill_levels"]["speaking"] == level
    assert report["overall_level"] == level
    assert report["skill_levels"]["writing"] is None  # no LLM: held for review, honestly unassessed
    assert report["estimates"]["writing"]["held_for_review"] == 2
    assert report["overall_level"] in CEFR_LEVELS and report["disclaimer"].startswith("Estimated")
    assert all(0 <= e["confidence"] <= 1 for e in report["estimates"].values())


def test_mixed_profile_keeps_skills_separate():
    sup = Supervisor()
    view = run_mock_learner(sup, "mixed", {"reading": "B2", "listening": "A1", "writing": "A2", "speaking": "A2"})
    report = view["report"]
    assert report["skill_levels"]["reading"] == "B2" and report["skill_levels"]["listening"] == "A1"
    assert "reading" in report["strengths"] and "listening" in report["weaknesses"]
    assert "rounded down" in report["overall_method"]  # skills differ by two bands or more
    state = sup.get_state("mixed")
    assert state.level_source == "placement" and state.level.value == report["overall_level"]
    assert sup.progress.skill_level(state, Skill.reading) == ProficiencyLevel.b2
    assert sup.progress.skill_level(state, Skill.listening) == ProficiencyLevel.a1
    # The Supervisor now selects per-skill levels from the placement.
    assert sup.select_activity("mixed", Skill.reading).level == ProficiencyLevel.b2
    assert sup.select_activity("mixed", Skill.listening).level == ProficiencyLevel.a1
    assert report["recommendations"] and any(r["skill"] == "listening" for r in report["recommendations"])


def test_writing_is_assessed_when_an_llm_is_available():
    sup = Supervisor(llm=make_rubric_mock(score=0.85))
    long_text = ("أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة. "
                 "في المساء أقرأ كتابًا أو أزور أصدقائي ثم أنام مبكرًا.")
    view = run_mock_learner(sup, "llm", {s: "B1" for s in PLACEMENT_SKILLS}, writing_text=long_text)
    report = view["report"]
    assert report["skill_levels"]["writing"] is not None
    assert report["estimates"]["writing"]["held_for_review"] == 0


def test_placement_writing_uses_the_critic_revision_loop(monkeypatch):
    """A Critic revision request (e.g. the AI second opinion disagrees) gets a reassessment,
    as in practice, instead of holding the placement answer for review straight away."""
    sup = Supervisor(llm=make_rubric_mock(score=0.85))
    real_review = sup.critic.review
    calls = []

    def review(result, activity, **kwargs):
        report = real_review(result, activity, **kwargs)
        calls.append(kwargs.get("revisions_left"))
        if len(calls) == 1 and kwargs.get("revisions_left", 0) > 0:
            return report.model_copy(update={"revision_requested": True,
                                             "revision_instructions": "Re-check task completion."})
        return report

    monkeypatch.setattr(sup.critic, "review", review)
    view = sup.placement.start("rev")
    while view["current_skill"] != "writing":
        view = sup.placement.answer(view["session_id"], view["activity"]["activity_id"], skip=True)
    view = sup.placement.answer(view["session_id"], view["activity"]["activity_id"], LONG_TEXT)
    assert calls[:2] == [sup.max_revisions, sup.max_revisions - 1]
    assert view["last"]["held_for_review"] is False and view["last"]["correct"] is True


def test_incomplete_assessment_gives_partial_report():
    sup = Supervisor()
    view = sup.placement.start("partial")
    activity = view["activity"]
    full = sup.find_activity(activity["activity_id"])
    view = sup.placement.answer(view["session_id"], activity["activity_id"], full.expected_answer)
    activity = view["activity"]
    full = sup.find_activity(activity["activity_id"])
    view = sup.placement.answer(view["session_id"], activity["activity_id"], full.expected_answer)
    finished = sup.placement.finish(view["session_id"])
    report = finished["report"]
    assert finished["status"] == "partial" and report["status"] == "partial"
    assert report["skill_levels"]["reading"] is not None            # two judged items are enough
    assert report["skill_levels"]["listening"] is None and "not enough" in report["estimates"]["listening"]["note"] or \
        report["skill_levels"]["listening"] is None
    assert sup.get_state("partial").level_source == "placement"
    with pytest.raises(ValueError):
        sup.placement.answer(view["session_id"], activity["activity_id"], "late answer")


def test_invalid_answers_and_wrong_item():
    sup = Supervisor()
    view = sup.placement.start("invalid")
    with pytest.raises(ValueError, match="current placement item"):
        sup.placement.answer(view["session_id"], "reading:not-the-current-one", "x")
    skipped = sup.placement.answer(view["session_id"], view["activity"]["activity_id"], "   ")
    assert skipped["last"]["skipped"] is True and skipped["last"]["correct"] is False
    with pytest.raises(KeyError):
        sup.placement.status("no-such-session")


def test_persistence_and_repeatability(tmp_path):
    path = tmp_path / "db.sqlite3"
    sup = Supervisor(repository=SqliteLearnerRepository(path))
    first = run_mock_learner(sup, "repeat", {s: "A2" for s in PLACEMENT_SKILLS})["report"]
    second = run_mock_learner(sup, "repeat", {s: "B2" for s in PLACEMENT_SKILLS})["report"]
    assert first["session_id"] != second["session_id"]
    assert CEFR_LEVELS.index(second["skill_levels"]["reading"]) > CEFR_LEVELS.index(first["skill_levels"]["reading"])
    rows = sup.memory.repository.placements("repeat")
    assert len(rows) == 2 and rows[0]["session_id"] == second["session_id"]
    sup.memory.repository.close()
    # A new process sees the latest placement and the per-skill levels.
    again = Supervisor(repository=SqliteLearnerRepository(path))
    state = again.get_state("repeat")
    assert state.placement["session_id"] == second["session_id"] and state.level_source == "placement"
    assert again.placement.latest_report("repeat").session_id == second["session_id"]
    assert again.placement.get(second["session_id"]).status == "complete"
    again.memory.repository.close()


def test_placement_never_updates_mastery_item_by_item():
    sup = Supervisor()
    view = sup.placement.start("nomastery")
    before = dict(sup.get_state("nomastery").mastery)
    activity = view["activity"]
    sup.placement.answer(view["session_id"], activity["activity_id"], sup.find_activity(activity["activity_id"]).expected_answer)
    assert sup.get_state("nomastery").mastery == before and not sup.get_state("nomastery").history


def test_each_placement_session_draws_different_questions():
    """Items are chosen at random among those at the learner's current level (not always the first
    item), while the level still adapts to the answers."""
    sup = Supervisor()
    sequences = []
    for n in range(3):
        view = sup.placement.start(f"varied-{n}")
        served = []
        for _ in range(6):  # the reading part, answering everything correctly
            activity = view["activity"]
            served.append(activity["activity_id"])
            full = sup.find_activity(activity["activity_id"])
            view = sup.placement.answer(view["session_id"], activity["activity_id"], full.expected_answer)
        sequences.append(tuple(served))
    assert len(set(sequences)) > 1, "every session served the same questions"


def test_writing_starts_with_a_short_prompt():
    sup = Supervisor()
    view = sup.placement.start("short-writing")
    while view["current_skill"] != "writing":
        view = sup.placement.answer(view["session_id"], view["activity"]["activity_id"], skip=True)
    first = sup.find_activity(view["activity"]["activity_id"])
    assert first.level.value == "A2" and (first.details or {}).get("min_words", 0) <= 25
