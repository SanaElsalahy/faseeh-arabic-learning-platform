"""Learner-progress persistence: migrations, attempts, mastery, reviews, placement, hydration."""

from app.agents.supervisor import Supervisor
from app.database.repository import SCHEMA_VERSION, SqliteLearnerRepository
from app.schemas.responses import ProficiencyLevel, Skill
from app.services.shared_memory import SharedMemory


def test_migrations_are_idempotent(tmp_path):
    repo = SqliteLearnerRepository(tmp_path / "db.sqlite3")
    assert repo.schema_version() == SCHEMA_VERSION
    assert repo.migrate() == SCHEMA_VERSION
    tables = repo.summary()["rows"]
    assert {"learners", "attempts", "skill_mastery", "vocabulary_mastery", "grammar_mastery",
            "review_schedule", "placements"} <= set(tables)
    repo.close()


def test_duplicate_attempts_are_ignored():
    repo = SqliteLearnerRepository()
    attempt = {"attempt_key": "k1", "learner_id": "u", "skill": "reading", "activity_id": "a", "answer": "x",
               "correct": True, "critic_decision": "approved", "critic_approved": True, "state_updated": True}
    assert repo.record_attempt(attempt) is True
    assert repo.record_attempt(attempt) is False
    assert len(repo.attempts("u")) == 1
    assert repo.attempts("u")[0]["answer"] == "x" and repo.attempts("u")[0]["correct"] is True


def test_answers_are_truncated_and_no_audio_stored():
    repo = SqliteLearnerRepository()
    repo.record_attempt({"attempt_key": "k", "learner_id": "u", "skill": "writing", "activity_id": "a",
                         "answer": "ب" * 5000, "correct": None, "critic_decision": "requires_review",
                         "critic_approved": False, "state_updated": False})
    row = repo.attempts("u")[0]
    assert len(row["answer"]) == 2000 and row["correct"] is None and "audio" not in row


def test_mastery_vocabulary_grammar_and_reviews():
    repo = SqliteLearnerRepository()
    repo.save_skill_mastery("u", "reading", 0.4, True)
    repo.save_skill_mastery("u", "reading", 0.5, False)
    mastery = repo.skill_mastery("u")["reading"]
    assert mastery["mastery"] == 0.5 and mastery["approved_attempts"] == 2 and mastery["correct_attempts"] == 1
    repo.save_vocabulary("u", "كتاب", {"correct_streak": 3, "exposures": 4, "review_interval_days": 8,
                                        "next_review": "2030-01-01T00:00:00+00:00"})
    assert repo.vocabulary("u")["كتاب"]["status"] == "known"
    grammar = repo.save_grammar("u", "idafa", False)
    assert grammar["attempts"] == 1 and grammar["mastery"] < 0.2
    repo.schedule_review("u", "grammar", "idafa", "2000-01-01T00:00:00+00:00", 1, "incorrect")
    assert repo.reviews("u", due_before="2001-01-01T00:00:00+00:00")[0]["item_id"] == "idafa"
    repo.add_mistake("u", "reading", "vocabulary", "a1")
    assert repo.mistakes("u")[0]["tag"] == "vocabulary"
    repo.save_recommendations("u", [{"skill": "reading", "reason": "x"}])
    assert repo.recommendations("u")[0]["skill"] == "reading"


def test_state_persists_across_supervisor_restarts(tmp_path):
    path = tmp_path / "learners.sqlite3"
    first = Supervisor(repository=SqliteLearnerRepository(path))
    activity = first.select_activity("persist", Skill.vocabulary, ProficiencyLevel.a1)
    response = first.submit("persist", activity.activity_id, activity.expected_answer, submission_id="s1")
    assert response["state_updated"]
    mastery_after = first.get_state("persist").mastery[Skill.vocabulary]
    first.memory.repository.close()

    second = Supervisor(repository=SqliteLearnerRepository(path))  # fresh process
    state = second.get_state("persist")
    assert state.mastery[Skill.vocabulary] == mastery_after
    assert state.history and state.history[-1]["activity_id"] == activity.activity_id
    assert activity.vocabulary[0] in state.vocabulary
    second.memory.repository.close()


def test_duplicate_submission_id_returns_original_result():
    sup = Supervisor(repository=SqliteLearnerRepository())
    activity = sup.select_activity("dup", Skill.grammar, ProficiencyLevel.a1)
    first = sup.submit("dup", activity.activity_id, activity.expected_answer, submission_id="same")
    again = sup.submit("dup", activity.activity_id, "wrong", submission_id="same")
    assert again["duplicate"] is True and again["result"].correct is True
    assert len(sup.memory.repository.attempts("dup")) == 1


def test_rejected_results_never_change_mastery():
    repo = SqliteLearnerRepository()
    memory = SharedMemory(repo)
    sup = Supervisor(memory=memory)
    activity = sup.select_activity("rej", Skill.speaking, ProficiencyLevel.a1)
    prior = sup.get_state("rej").mastery[Skill.speaking]
    response = sup.submit("rej", activity.activity_id, None, transcript=None)  # no speech at all
    assert response["result"].correct is False and response["critic"].decision.value == "approved"
    # An honest "no speech" verdict is approved but says nothing about ability: mastery stays.
    assert sup.get_state("rej").mastery[Skill.speaking] == prior and not response["state_updated"]
    before = sup.get_state("rej").mastery[Skill.writing]
    writing = next(a for a in sup.agents[Skill.writing].pool("A1") if a.task == "free_writing")
    held = sup.submit("rej", writing.activity_id, "اسمي سامي وأنا من المغرب وأنا طالب في الجامعة وأحب القراءة كثيرا")
    assert held["critic"].decision.value == "requires_review" and not held["state_updated"]
    assert sup.get_state("rej").mastery[Skill.writing] == before
    assert repo.attempts("rej")[0]["critic_approved"] is False
