"""Reviewed CEFR levels: AI-rater rule and calibration from real learners' answers."""

import json

import pytest

from app.content import level_review as LR
from app.database.repository import SqliteLearnerRepository


@pytest.fixture
def manifests(tmp_path, monkeypatch):
    monkeypatch.setattr(LR, "AI_FILE", tmp_path / "level_review.json")
    monkeypatch.setattr(LR, "LEARNER_FILE", tmp_path / "learner_calibration.json")
    LR.reset_cache()
    yield tmp_path
    LR.reset_cache()


def write(path, items):
    path.write_text(json.dumps({"items": items}), encoding="utf-8")
    LR.reset_cache()


def test_small_disagreements_keep_the_corpus_level(manifests):
    write(LR.AI_FILE, {"r1": {"ai_level": "A2", "corpus_level": "A1"}})
    assert LR.adjusted_level("r1", "A1") == ("A1", None)


def test_two_band_disagreement_moves_to_the_harder_midpoint(manifests):
    write(LR.AI_FILE, {"r1": {"ai_level": "B2", "corpus_level": "A1"},
                       "r2": {"ai_level": "A1", "corpus_level": "C1"}})
    level, note = LR.adjusted_level("r1", "A1")
    assert level == "B1" and "AI rater said B2" in note          # (0 + 3) / 2 -> 2 (B1), rounded up
    assert LR.adjusted_level("r2", "C1")[0] == "B1"              # (4 + 0) / 2 = 2


def test_learner_calibration_wins_over_the_ai_rater(manifests):
    write(LR.AI_FILE, {"r1": {"ai_level": "C2", "corpus_level": "A1"}})
    write(LR.LEARNER_FILE, {"r1": {"suggested_level": "A2", "responses": 12, "correct": 3}})
    assert LR.adjusted_level("r1", "A1")[0] == "A2"


def test_calibration_from_learner_answers(manifests, tmp_path, monkeypatch):
    processed = tmp_path / "processed"; processed.mkdir()
    (processed / "reading.jsonl").write_text(json.dumps({"id": "reading:hard", "level": "A1", "source": "tatoeba"}) + "\n"
                                             + json.dumps({"id": "reading:easy", "level": "B2", "source": "tatoeba"}) + "\n",
                                             encoding="utf-8")
    monkeypatch.setattr(LR, "PROCESSED", processed)
    db = tmp_path / "learners.sqlite3"
    repo = SqliteLearnerRepository(str(db))
    for n in range(10):
        learner = f"l{n}"
        repo.ensure_learner(learner)
        repo.save_placement_result(f"s{n}", learner, {"overall_level": "B1", "skill_levels": {"reading": "B1"}})
        # B1 learners: all miss the "A1" item, all get the "B2" item right
        for item, correct in (("reading:hard", False), ("reading:easy", True)):
            repo.record_attempt({"attempt_key": f"{learner}-{item}", "learner_id": learner, "session_id": None,
                                 "skill": "reading", "activity_id": item, "task": "read_sentence", "level": "A1",
                                 "answer": "x", "correct": correct, "score": float(correct), "critic_decision": "approved",
                                 "critic_approved": True, "state_updated": True, "revisions": 0,
                                 "error_tags": [], "metrics": {}})
    repo.close()
    out = LR.calibrate_from_learners(db)
    assert out["reading:hard"]["suggested_level"] == "A2"         # learners above A1 mostly fail it
    assert out["reading:easy"]["suggested_level"] == "B1"         # learners one level below pass it

