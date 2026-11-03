import pytest

from app.data.exercises import ACTIVITY_CATALOG


def test_health_and_profile_progress(client):
    assert client.get("/health").json() == {"status": "ok"}
    profile = client.get("/learners/api-user/profile").json()
    assert set(profile["mastery"]) == {"reading", "listening", "speaking", "writing"}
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
    assert client.post("/learners/u/submit", json={"activity_id": "x", "answer": ""}).status_code == 404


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
