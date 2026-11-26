"""Learner ownership, cross-user isolation, demo-record protection and progress persistence.

Real sessions only (no dependency overrides).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.agents.supervisor import Supervisor
from app.database.repository import SqliteLearnerRepository
from app.main import app

PASSWORD = "isolation-pass-1"


def new_client() -> TestClient:
    return TestClient(app, base_url="http://localhost", headers={"X-Faseeh-Request": "1"})


def account(username: str) -> tuple[TestClient, str]:
    client = new_client()
    response = client.post("/auth/signup", json={"username": username, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return client, response.json()["user"]["learner_id"]


def complete_reading_activity(client: TestClient, learner_id: str) -> str:
    activity = client.get(f"/learners/{learner_id}/next-task?skill=reading").json()["activity"]
    expected = main.supervisor.find_activity(activity["activity_id"]).expected_answer
    result = client.post(f"/learners/{learner_id}/submit",
                         json={"activity_id": activity["activity_id"], "answer": expected})
    assert result.status_code == 200, result.text
    return activity["activity_id"]


LEARNER_GETS = ["/profile", "/progress", "/recommendations", "/vocabulary", "/next-task", "/placement/latest"]


def test_unauthenticated_requests_are_refused(auth_client):
    for suffix in LEARNER_GETS:
        assert auth_client.get(f"/learners/demo_student{suffix}").status_code == 401
    assert auth_client.post("/learners/demo_student/submit", json={"activity_id": "x", "answer": "y"}).status_code == 401
    assert auth_client.post("/learners/demo_student/placement/start").status_code == 401
    for path in ("/grammar/topics", "/content/stats", "/vocabulary/search?q=book", "/speech/tts?text=hi",
                 "/activities/x/lesson", "/nlp/analyze?text=hi", "/audio/x.mp3"):
        assert auth_client.get(path).status_code == 401, path
    assert auth_client.get("/system/status").status_code == 401


def test_users_cannot_read_or_change_each_others_progress(auth_client, auth_repo):
    alice, alice_id = account("alice")
    bob, bob_id = account("bob")
    assert alice_id != bob_id
    complete_reading_activity(alice, alice_id)
    complete_reading_activity(bob, bob_id)
    before = auth_repo.attempts(alice_id)

    for suffix in LEARNER_GETS:
        assert bob.get(f"/learners/{alice_id}{suffix}").status_code == 403, suffix
    activity = bob.get(f"/learners/{bob_id}/next-task?skill=reading").json()["activity"]
    assert bob.post(f"/learners/{alice_id}/submit", json={"activity_id": activity["activity_id"],
                                                          "answer": "x"}).status_code == 403
    assert bob.put(f"/learners/{alice_id}/level", json={"level": "C2"}).status_code == 403
    assert bob.post(f"/learners/{alice_id}/activities", json={"skill": "reading"}).status_code == 403
    assert bob.post(f"/learners/{alice_id}/request", json={"message": "reading please"}).status_code == 403
    assert bob.post(f"/learners/{alice_id}/placement/start").status_code == 403

    assert auth_repo.attempts(alice_id) == before
    assert alice.get(f"/learners/{alice_id}/progress").json()["activities_completed"] == 1
    assert bob.get(f"/learners/{bob_id}/progress").json()["activities_completed"] == 1


def test_guessed_and_demo_learner_ids_are_refused(auth_client, auth_repo):
    auth_repo.ensure_learner("demo_student")
    auth_repo._run("UPDATE learners SET is_demo = 1 WHERE learner_id = 'demo_student'")
    client, _ = account("guesser")
    for target in ("demo_student", "Arwa", "arwa", "demo", "u_0000000000000000", "guesser"):
        assert client.get(f"/learners/{target}/progress").status_code == 403
    # Refusing access never creates a learner record for the guessed name.
    assert auth_repo._rows("SELECT COUNT(*) AS n FROM learners WHERE learner_id IN ('Arwa', 'guesser')")[0]["n"] == 0


def test_placement_sessions_belong_to_their_owner(auth_client):
    owner, owner_id = account("placer")
    other, _ = account("intruder")
    view = owner.post(f"/learners/{owner_id}/placement/start").json()
    session_id = view["session_id"]
    assert owner.get(f"/placement/{session_id}").status_code == 200
    activity_id = view["activity"]["activity_id"] if view.get("activity") else "x"
    assert other.get(f"/placement/{session_id}").status_code == 404
    assert other.post(f"/placement/{session_id}/answer", json={"activity_id": activity_id, "skip": True}).status_code == 404
    assert other.post(f"/placement/{session_id}/finish").status_code == 404
    assert owner.get("/placement/does-not-exist").status_code == 404


def test_progress_persists_across_logout_login_and_restart(auth_client, auth_repo, monkeypatch):
    client, learner_id = account("persistent")
    complete_reading_activity(client, learner_id)
    client.post("/auth/logout")
    assert client.get(f"/learners/{learner_id}/progress").status_code == 401

    login = client.post("/auth/login", json={"username": "persistent", "password": PASSWORD})
    assert login.json()["user"]["learner_id"] == learner_id
    assert client.get(f"/learners/{learner_id}/progress").json()["activities_completed"] == 1

    # Restart: new repository on the same file, new Supervisor (empty in-memory state).
    restarted = SqliteLearnerRepository(auth_repo.path)
    monkeypatch.setattr(main, "supervisor", Supervisor(repository=restarted))
    fresh = new_client()
    login = fresh.post("/auth/login", json={"username": "persistent", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["user"]["learner_id"] == learner_id
    progress = fresh.get(f"/learners/{learner_id}/progress").json()
    assert progress["mastery"]["reading"] > 0.2
    assert len(restarted.attempts(learner_id)) == 1
    restarted.close()


def test_submissions_are_saved_to_the_authenticated_learner(auth_client, auth_repo):
    client, learner_id = account("saver")
    activity_id = complete_reading_activity(client, learner_id)
    rows = auth_repo._rows("SELECT learner_id FROM attempts WHERE activity_id = ?", (activity_id,))
    assert rows and {r["learner_id"] for r in rows} == {learner_id}


def test_arabic_only_validation_still_applies_with_accounts(auth_client):
    client, learner_id = account("arabicwriter")
    activity = client.post(f"/learners/{learner_id}/activities",
                           json={"skill": "writing", "level": "A1", "task": "free_writing"}).json()["activity"]
    found = main.supervisor.find_activity(activity["activity_id"])
    from app.services.arabic_input import requires_arabic_answer
    if not requires_arabic_answer(found):
        pytest.skip("selected writing item does not require Arabic")
    rejected = client.post(f"/learners/{learner_id}/submit", json={"activity_id": activity["activity_id"],
                                                                    "answer": "This is English"})
    assert rejected.status_code == 422 and rejected.json()["detail"]["code"] == "arabic_only_disallowed"
