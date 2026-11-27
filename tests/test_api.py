import pytest

from app.data.exercises import ACTIVITY_CATALOG


def test_health_and_profile_progress(client):
    assert client.get("/health").json() == {"status": "ok"}
    profile = client.get("/learners/api-user/profile").json()
    assert set(profile["mastery"]) == {"reading", "listening", "speaking", "writing", "vocabulary", "grammar"}
    assert client.get("/learners/api-user/progress").status_code == 200


@pytest.mark.parametrize("skill", ["reading", "listening", "speaking", "writing"])
def test_activity_creation_routes_by_skill(client, skill):
    response = client.post("/learners/u/activities", json={"skill": skill, "level": "B1", "activity_type": "sentence"})
    assert response.status_code == 200
    assert response.json()["activity"]["skill"] == skill
    assert response.json()["activity"]["level"] == "B1"
    assert "expected_answer" not in response.json()["activity"]
    if skill in ("speaking", "writing"):
        assert response.json()["activity"]["choices"] == []


def test_next_task_can_select_skill(client):
    assert client.get("/learners/u/next-task?skill=listening").json()["activity"]["skill"] == "listening"


def test_submit_returns_critic_feedback_and_updates_state(client):
    activity = next(a for a in ACTIVITY_CATALOG if a.skill.value == "reading" and a.level.value == "A1" and a.activity_type.value == "word")
    response = client.post("/learners/u/submit", json={"activity_id": activity.activity_id, "answer": activity.expected_answer})
    assert response.status_code == 200
    assert response.json()["critic"]["decision"] == "approved"
    assert response.json()["state_updated"] is True


def test_unknown_activity_and_invalid_input(client):
    assert client.post("/learners/u/submit", json={"activity_id": "unknown", "answer": "x"}).status_code == 404
    assert client.post("/learners/u/activities", json={"skill": "dancing"}).status_code == 422
    empty = client.post("/learners/u/submit", json={"activity_id": "x", "answer": ""})
    assert empty.status_code == 422 and empty.json()["detail"]["code"] == "empty_answer"


def test_audio_related_submission_fields_are_accepted(client):
    activity = next(a for a in ACTIVITY_CATALOG if a.skill.value == "listening" and a.level.value == "A1" and a.activity_type.value == "word")
    response = client.post("/learners/u/submit", json={"activity_id": activity.activity_id,
                          "answer": activity.expected_answer, "audio_reference": "recording://learner"})
    assert response.status_code == 200
    speaking = next(a for a in ACTIVITY_CATALOG if a.skill.value == "speaking" and a.level.value == "A1" and a.activity_type.value == "word")
    pending = client.post("/learners/u/submit", json={"activity_id": speaking.activity_id,
                           "audio_reference": "recording://learner"}).json()
    assert pending["critic"]["decision"] == "requires_review"
    assert pending["fallback"] is True


def test_vite_local_origins_are_allowed_by_cors(client):
    response = client.options("/health", headers={
        "Origin": "http://127.0.0.1:5173",
        "Access-Control-Request-Method": "GET",
    })
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_progress_includes_backend_counts_per_skill(client):
    activity = next(a for a in ACTIVITY_CATALOG if a.skill.value == "writing" and a.level.value == "A1" and a.activity_type.value == "word")
    response = client.post("/learners/counts/submit", json={"activity_id": activity.activity_id, "answer": "wrong"})
    assert response.json()["critic"]["decision"] == "approved"
    progress = client.get("/learners/counts/progress").json()
    assert progress["activities_completed"] == 1
    assert progress["activities_completed_by_skill"]["writing"] == 1
    assert progress["activities_completed_by_skill"]["reading"] == 0


def test_api_returns_new_activity_after_correct_and_incorrect_submissions(client):
    import app.main as main_module
    first = client.get("/learners/sequence/next-task?skill=reading").json()["activity"]
    assert "expected_answer" not in first and "accepted_answers" not in first
    expected = main_module.supervisor.find_activity(first["activity_id"]).expected_answer
    correct = client.post("/learners/sequence/submit", json={"activity_id": first["activity_id"], "answer": expected}).json()
    assert correct["result"]["correct"] is True

    second = client.get("/learners/sequence/next-task?skill=reading").json()["activity"]
    assert second["activity_id"] != first["activity_id"]
    incorrect = client.post("/learners/sequence/submit", json={"activity_id": second["activity_id"], "answer": "not the expected response"}).json()
    assert incorrect["result"]["correct"] is False
    assert incorrect["result"]["correction"]

    third = client.get("/learners/sequence/next-task?skill=reading").json()["activity"]
    assert third["activity_id"] not in {first["activity_id"], second["activity_id"]}
    progress = client.get("/learners/sequence/progress").json()
    assert progress["activities_completed_by_skill"]["reading"] == 2
    assert progress["mastery"]["reading"] > 0.2


def test_backend_state_is_available_after_frontend_style_refresh(client):
    activity = next(a for a in ACTIVITY_CATALOG if a.skill.value == "writing" and a.level.value == "A1" and a.activity_type.value == "word")
    client.post("/learners/reload/submit", json={"activity_id": activity.activity_id, "answer": activity.expected_answer})
    profile_after_refresh = client.get("/learners/reload/profile").json()
    progress_after_refresh = client.get("/learners/reload/progress").json()
    assert profile_after_refresh["mastery"]["writing"] > 0.2
    assert progress_after_refresh["activities_completed"] == 1
