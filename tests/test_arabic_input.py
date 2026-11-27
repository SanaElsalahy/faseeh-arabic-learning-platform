"""Arabic-only answer validation (service + API gate) and the Stage 1 auth / developer API stubs."""

import json
from pathlib import Path

import pytest

from app.data.exercises.catalog import ACTIVITY_CATALOG
from app.services.arabic_input import (find_disallowed, requires_arabic_answer, strip_formatting,
                                       validate_arabic_answer)

CASES = json.loads((Path(__file__).parent / "fixtures" / "arabic_input_cases.json").read_text(encoding="utf-8"))
FREE_TEXT = "أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة في كل يوم."


# ------------------------------------------------------------------ service (shared cases)

@pytest.mark.parametrize("case", CASES["validate"], ids=lambda c: c["name"])
def test_validate_shared_cases(case):
    result = validate_arabic_answer(case["text"])
    assert result.ok is case["ok"]
    if not case["ok"]:
        assert result.reason == case["reason"]


@pytest.mark.parametrize("case", CASES["disallowed"], ids=lambda c: c["text"])
def test_disallowed_characters_are_reported_once_in_order(case):
    assert find_disallowed(case["text"]) == case["chars"]


@pytest.mark.parametrize("case", CASES["strip"], ids=lambda c: c["text"][:12])
def test_formatting_markers_are_removed_before_grading(case):
    assert strip_formatting(case["text"]) == case["plain"]


def test_rejection_detail_has_stable_code_and_no_learner_text():
    detail = validate_arabic_answer("hello مرحبا").as_detail()
    assert detail["code"] == "arabic_only_disallowed"
    assert set(detail["invalid_characters"]) == set("helo")
    assert "مرحبا" not in json.dumps(detail, ensure_ascii=False)


# ------------------------------------------------------------------ which answers are restricted

def _activity(**overrides):
    base = next(a for a in ACTIVITY_CATALOG if a.skill.value == "writing")
    return base.model_copy(update={"choices": [], "rubric": [], **overrides})


def test_restricted_tasks():
    assert requires_arabic_answer(_activity(task="translate_to_arabic"))
    assert requires_arabic_answer(_activity(task="dictation"))
    assert requires_arabic_answer(_activity(task="free_writing"))
    speaking = next(a for a in ACTIVITY_CATALOG if a.skill.value == "speaking")
    assert requires_arabic_answer(speaking.model_copy(update={"choices": []}))


def test_unrestricted_answers():
    assert not requires_arabic_answer(_activity(task="ar_to_en"))
    assert not requires_arabic_answer(_activity(task="free_writing", choices=["أ", "ب"]))   # multiple choice
    assert not requires_arabic_answer(_activity(task=None, expected_answer="school"))         # English key
    reading = next(a for a in ACTIVITY_CATALOG if a.skill.value == "reading")
    assert not requires_arabic_answer(reading.model_copy(update={"choices": [], "task": "word_meaning"}))


# ------------------------------------------------------------------ API gate

def _free_writing(client, learner="arabic-gate"):
    return client.post(f"/learners/{learner}/activities",
                       json={"skill": "writing", "level": "A1", "task": "free_writing"}).json()["activity"]


@pytest.mark.parametrize("answer, code", [
    ("I wake up at seven and go to work.", "arabic_only_disallowed"),
    ("أستيقظ at seven", "arabic_only_disallowed"),
    ("123 !!", "arabic_only_no_arabic"),
    ("**  **", "arabic_only_empty"),
])
def test_submit_rejects_non_arabic_before_grading(client, monkeypatch, answer, code):
    import app.main as main
    activity = _free_writing(client)
    graded = []
    monkeypatch.setattr(main.supervisor, "submit", lambda *a, **k: graded.append(a) or {})
    response = client.post("/learners/arabic-gate/submit", json={"activity_id": activity["activity_id"], "answer": answer})
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code
    assert graded == []  # the agent never saw the answer


def test_submit_grades_plain_arabic_without_formatting_markers(client, monkeypatch):
    import app.main as main
    activity = _free_writing(client)
    seen = {}
    original = main.supervisor.submit

    def spy(learner_id, activity_id, answer, *args, **kwargs):
        seen["answer"] = answer
        return original(learner_id, activity_id, answer, *args, **kwargs)

    monkeypatch.setattr(main.supervisor, "submit", spy)
    formatted = "**صباحي**\n- " + FREE_TEXT + "\n1. أقرأ الأخبار"
    response = client.post("/learners/arabic-gate/submit", json={"activity_id": activity["activity_id"], "answer": formatted})
    assert response.status_code == 200
    assert seen["answer"] == "صباحي\n" + FREE_TEXT + "\nأقرأ الأخبار"


def test_typed_speaking_transcript_must_be_arabic(client):
    speaking = client.post("/learners/arabic-gate/activities", json={"skill": "speaking", "level": "A1"}).json()["activity"]
    rejected = client.post("/learners/arabic-gate/submit", json={"activity_id": speaking["activity_id"], "transcript": "hello there"})
    assert rejected.status_code == 422
    accepted = client.post("/learners/arabic-gate/submit", json={"activity_id": speaking["activity_id"], "transcript": "مرحبا"})
    assert accepted.status_code == 200


def test_answers_that_may_be_english_are_not_blocked(client):
    reading = client.post("/learners/arabic-gate/activities",
                          json={"skill": "reading", "level": "A1", "task": "word_meaning"}).json()["activity"]
    response = client.post("/learners/arabic-gate/submit", json={"activity_id": reading["activity_id"], "answer": "school"})
    assert response.status_code == 200


def test_empty_answer_keeps_existing_no_answer_feedback(client):
    activity = _free_writing(client)
    response = client.post("/learners/arabic-gate/submit", json={"activity_id": activity["activity_id"], "answer": "   "})
    # An empty answer is refused before grading, so it can never count as a wrong attempt.
    assert response.status_code == 422 and response.json()["detail"]["code"] == "empty_answer"


def test_placement_writing_items_must_be_arabic(client):
    view = client.post("/learners/placement-gate/placement/start").json()
    while view["status"] == "in_progress" and view["activity"]["skill"] != "writing":
        view = client.post(f"/placement/{view['session_id']}/answer",
                           json={"activity_id": view["activity"]["activity_id"], "skip": True}).json()
    activity = view["activity"]
    assert activity["skill"] == "writing"
    if activity["choices"]:
        pytest.skip("the first placement writing item is multiple choice")
    rejected = client.post(f"/placement/{view['session_id']}/answer",
                           json={"activity_id": activity["activity_id"], "answer": "I like reading books"})
    assert rejected.status_code == 422 and rejected.json()["detail"]["code"] == "arabic_only_disallowed"
    accepted = client.post(f"/placement/{view['session_id']}/answer",
                           json={"activity_id": activity["activity_id"], "answer": FREE_TEXT})
    assert accepted.status_code == 200


# ------------------------------------------------------------------ auth and developer API (Stage 2)
# Stage 1 asserted 501 placeholders here. Stage 2 implements the endpoints, so the same guarantees
# are checked against the real behaviour: nothing pretends a sign-in worked, failures set no cookie,
# and the developer API gives no data without a verified developer session.

def test_auth_session_reports_signed_out_with_accounts_available(auth_client):
    body = auth_client.get("/auth/session").json()
    assert body == {"authenticated": False, "auth_available": True, "user": None}


@pytest.mark.parametrize("path, payload", [
    ("/auth/login", {"username": "arwa", "password": "longenough"}),
    ("/auth/developer/login", {"username": "dev", "password": "longenough", "developer_key": "anything"}),
])
def test_failed_sign_in_does_not_pretend_to_work(auth_client, path, payload):
    response = auth_client.post(path, json=payload)
    assert response.status_code == 401
    assert "set-cookie" not in response.headers
    assert auth_client.get("/auth/session").json()["authenticated"] is False


def test_sign_in_inputs_are_validated(client):
    assert client.post("/auth/login", json={"username": "ab", "password": "x"}).status_code == 422


def test_developer_api_returns_no_data_without_a_developer_session(auth_client):
    assert auth_client.get("/dev").status_code == 401
    for section in ("learners", "users", "attempts", "logs", "errors"):
        response = auth_client.get(f"/dev/{section}")
        assert response.status_code == 401
        assert "items" not in response.json()
    assert auth_client.get("/dev/not-a-section").status_code == 401  # nothing is revealed before auth


def test_frontend_has_no_developer_secret_or_client_side_switch():
    src = Path(__file__).resolve().parents[1] / "frontend" / "src"
    code = "\n".join(p.read_text(encoding="utf-8") for p in src.rglob("*.ts*"))
    for forbidden in ("VITE_DEVELOPER_TOOLS", "VITE_DEVELOPER_KEY", "DEVELOPER_KEY=", "faseeh.devMode", "get('dev')"):
        assert forbidden not in code, forbidden
