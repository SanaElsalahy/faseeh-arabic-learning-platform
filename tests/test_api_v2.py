"""API coverage for the new endpoints and the complete learner journey over HTTP (offline mocks)."""

import io

import pytest

from app.integrations.llm import set_llm
from app.speech.stt import MockSTT, set_stt
from tests.conftest import make_rubric_mock

WAV = b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"\x00" * 4000


def test_system_status_has_no_secrets(client):
    body = client.get("/system/status").json()
    assert body["config"]["gemini_api_key"] in ("configured", "missing")
    assert "AIza" not in str(body) and set(body["agents"]) == {"reading", "listening", "speaking", "writing", "vocabulary", "grammar"}
    assert body["content"]["total_records"] > 0 and body["speech"]["stt"]["provider"] == "mock"
    assert body["nlp"]["backend"]


def test_activity_endpoint_hides_keys_and_supports_task_filter(client):
    body = client.post("/learners/u/activities", json={"skill": "vocabulary", "level": "A1", "task": "en_to_ar"}).json()
    activity = body["activity"]
    assert activity["task"] == "en_to_ar" and "expected_answer" not in activity and "vocabulary" not in activity
    missing = client.post("/learners/u/activities", json={"skill": "grammar", "level": "A1", "task": "nope"})
    assert missing.status_code == 404


def test_lesson_glossary_vocabulary_grammar_endpoints(client):
    activity = client.post("/learners/u/activities", json={"skill": "reading", "level": "A2", "activity_type": "sentence"}).json()["activity"]
    lesson = client.get(f"/activities/{activity['activity_id']}/lesson").json()["lesson"]
    assert lesson["generated_by"] == "offline-template"
    assert client.get("/activities/unknown/lesson").status_code == 404
    assert client.get("/vocabulary/search", params={"q": "كتاب"}).status_code == 200
    topics = client.get("/grammar/topics", params={"level": "B1"}).json()["topics"]
    assert len(topics) >= 3
    analysis = client.get("/nlp/analyze", params={"text": "ذهب الولد إلى المدرسة"}).json()
    assert len(analysis["tokens"]) == 4
    assert client.get("/content/stats").json()["total_records"] > 0


def test_free_text_request_routes_to_agent(client):
    body = client.post("/learners/u/request", json={"message": "I want to practise B1 grammar"}).json()
    assert body["activity"]["skill"] == "grammar" and body["activity"]["level"] == "B1"
    assert "expected_answer" not in body["activity"]
    asked = client.post("/learners/u/request", json={"message": "hi"}).json()
    assert asked["activity"] is None


def test_listening_audio_served_and_tts_request(client):
    activity = client.post("/learners/u/activities", json={"skill": "listening", "level": "A2"}).json()["activity"]
    assert activity["content"] == ""
    if activity["audio_reference"]:
        audio = client.get(activity["audio_reference"])
        assert audio.status_code == 200 and audio.headers["content-type"].startswith("audio")
    assert client.get("/audio/../../.env").status_code == 404
    tts = client.get("/speech/tts", params={"text": "مرحبا بكم في فصيح"}).json()
    assert tts["provider"] == "browser" and tts["language"] == "ar"
    assert client.get("/speech/tts", params={"text": "english"}).status_code == 400


def test_speech_transcribe_and_submit_audio(client):
    import app.main as main_module
    activity = client.post("/learners/u/activities", json={"skill": "speaking", "level": "A1", "activity_type": "sentence"}).json()["activity"]
    target = main_module.supervisor.find_activity(activity["activity_id"]).expected_answer
    set_stt(MockSTT(target))
    transcribed = client.post("/speech/transcribe", files={"file": ("a.wav", io.BytesIO(WAV), "audio/wav")}).json()
    assert transcribed["text"] == target
    response = client.post("/learners/u/submit-audio", data={"activity_id": activity["activity_id"]},
                           files={"file": ("a.wav", io.BytesIO(WAV), "audio/wav")}).json()
    assert response["result"]["correct"] is True and response["transcript"] == target
    bad = client.post("/speech/transcribe", files={"file": ("a.txt", io.BytesIO(b"x" * 3000), "text/plain")})
    assert bad.status_code == 400


def _ndjson_events(response) -> list[dict]:
    import json
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_submit_audio_streams_transcript_before_result(client):
    """?stream=true: the learner gets 'received', then what was heard, then the graded result."""
    import app.main as main_module
    activity = client.post("/learners/u/activities", json={"skill": "speaking", "level": "A1", "activity_type": "sentence"}).json()["activity"]
    target = main_module.supervisor.find_activity(activity["activity_id"]).expected_answer
    set_stt(MockSTT(target))
    response = client.post("/learners/u/submit-audio?stream=true", data={"activity_id": activity["activity_id"]},
                           files={"file": ("a.wav", io.BytesIO(WAV), "audio/wav")})
    assert response.status_code == 200 and response.headers["content-type"].startswith("application/x-ndjson")
    events = _ndjson_events(response)
    assert [e["event"] for e in events] == ["received", "transcript", "result"]
    assert events[1]["text"] == target
    result = events[2]["data"]
    # Same body as the non-streaming route, still reviewed by the Critic and applied by Progress.
    assert result["result"]["correct"] is True and result["transcript"] == target
    assert result["critic"]["decision"] == "approved" and result["state_updated"] is True


def test_submit_audio_stream_reports_errors_as_events(client):
    response = client.post("/learners/u/submit-audio?stream=true", data={"activity_id": "no_such_activity"},
                           files={"file": ("a.wav", io.BytesIO(WAV), "audio/wav")})
    events = _ndjson_events(response)
    assert events[0]["event"] == "received" and events[-1]["event"] == "error"
    assert events[-1]["status"] == 404


def test_submit_audio_stream_reports_bad_audio(client):
    activity = client.post("/learners/u/activities", json={"skill": "speaking", "level": "A1", "activity_type": "sentence"}).json()["activity"]
    set_stt(MockSTT("مرحبا"))
    response = client.post("/learners/u/submit-audio?stream=true", data={"activity_id": activity["activity_id"]},
                           files={"file": ("a.txt", io.BytesIO(b"x" * 3000), "text/plain")})
    events = _ndjson_events(response)
    assert events[-1]["event"] == "error" and events[-1]["status"] == 400
    assert not any(e["event"] == "transcript" for e in events)


def test_submit_audio_duplicate_submission_is_not_processed_twice(client):
    import app.main as main_module
    activity = client.post("/learners/u/activities", json={"skill": "speaking", "level": "A1", "activity_type": "sentence"}).json()["activity"]
    target = main_module.supervisor.find_activity(activity["activity_id"]).expected_answer
    calls = []

    class CountingSTT(MockSTT):
        def transcribe(self, data, filename=None):
            calls.append(1)
            return super().transcribe(data, filename)

    set_stt(CountingSTT(target))
    form = {"activity_id": activity["activity_id"], "submission_id": "rec-1"}
    first = client.post("/learners/u/submit-audio", data=form, files={"file": ("a.wav", io.BytesIO(WAV), "audio/wav")}).json()
    again = client.post("/learners/u/submit-audio", data=form, files={"file": ("a.wav", io.BytesIO(WAV), "audio/wav")}).json()
    assert first["duplicate"] is False and again["duplicate"] is True and len(calls) == 1


def test_submission_idempotency_and_level_endpoint(client):
    import app.main as main_module
    activity = client.post("/learners/u/activities", json={"skill": "grammar", "level": "A1"}).json()["activity"]
    expected = main_module.supervisor.find_activity(activity["activity_id"]).expected_answer
    first = client.post("/learners/u/submit", json={"activity_id": activity["activity_id"], "answer": expected, "submission_id": "x1"}).json()
    again = client.post("/learners/u/submit", json={"activity_id": activity["activity_id"], "answer": "wrong", "submission_id": "x1"}).json()
    assert first["duplicate"] is False and again["duplicate"] is True and again["result"]["correct"] is True
    level = client.put("/learners/u/level", json={"level": "B1"}).json()
    assert level["level"] == "B1" and level["level_source"] == "self_selected"
    progress = client.get("/learners/u/progress").json()
    assert progress["skill_levels"]["grammar"] in ("B1", "B2") and "pending_review" in progress
    assert client.get("/learners/u/recommendations").json()["recommendations"]
    assert "known" in client.get("/learners/u/vocabulary").json()


def test_end_to_end_learner_journey(client):
    """New learner -> placement -> dashboard -> one activity per primary skill -> progress."""
    import app.main as main_module
    set_llm(make_rubric_mock(score=0.8))
    sup = main_module.supervisor
    learner = "journey"
    # 1-9: placement
    view = client.post(f"/learners/{learner}/placement/start").json()
    answered = 0
    while view["status"] == "in_progress":
        activity = view["activity"]
        full = sup.find_activity(activity["activity_id"])
        if activity["task"] in ("free_writing", "scenario"):
            payload = {"activity_id": activity["activity_id"],
                       "answer": "أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة في كل يوم."}
            if activity["skill"] == "speaking":
                payload = {"activity_id": activity["activity_id"], "transcript": payload["answer"]}
        elif activity["task"] == "read_aloud":
            payload = {"activity_id": activity["activity_id"], "transcript": full.expected_answer}
        else:
            payload = {"activity_id": activity["activity_id"], "answer": full.expected_answer}
        view = client.post(f"/placement/{view['session_id']}/answer", json=payload).json()
        answered += 1
    report = view["report"]
    assert report["overall_level"] and all(report["skill_levels"][s] for s in ("reading", "listening", "speaking"))
    assert client.get(f"/learners/{learner}/placement/latest").json()["report"]["session_id"] == report["session_id"]
    # 10-11: dashboard shows four skill levels from the placement
    progress = client.get(f"/learners/{learner}/progress").json()
    assert progress["level_source"] == "placement"
    assert {progress["skill_levels"][s] for s in ("reading", "writing", "listening", "speaking")} <= set("A1 A2 B1 B2 C1 C2".split())
    # 12-22: one activity per skill, submitted, feedback received
    before = progress["mastery"]
    for skill in ("reading", "writing", "listening", "speaking"):
        activity = client.get(f"/learners/{learner}/next-task", params={"skill": skill}).json()["activity"]
        assert activity["level"] == progress["skill_levels"][skill]  # Supervisor uses the placement state
        full = sup.find_activity(activity["activity_id"])
        if activity["task"] in ("free_writing", "scenario"):
            payload = {"activity_id": activity["activity_id"],
                       "answer": "أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة في كل يوم."}
            if skill == "speaking":
                payload = {"activity_id": activity["activity_id"], "transcript": payload["answer"]}
        elif skill == "speaking":
            payload = {"activity_id": activity["activity_id"], "transcript": full.expected_answer}
        else:
            payload = {"activity_id": activity["activity_id"], "answer": full.expected_answer}
        response = client.post(f"/learners/{learner}/submit", json=payload).json()
        assert response["critic"]["decision"] == "approved" and response["presented_feedback"]
        assert response["state_updated"] is True
    # 23-25: progress updated only through approved results
    after = client.get(f"/learners/{learner}/progress").json()
    assert after["activities_completed"] == 4
    assert all(after["mastery"][s] != before[s] for s in ("reading", "writing", "listening", "speaking"))
    set_llm(None)  # no LLM: a free-writing answer is held and does not change mastery
    writing = client.post(f"/learners/{learner}/activities", json={"skill": "writing", "level": "A1", "task": "free_writing"}).json()["activity"]
    held = client.post(f"/learners/{learner}/submit", json={"activity_id": writing["activity_id"],
                       "answer": "اسمي سامي وأنا من المغرب وأنا طالب في الجامعة وأحب القراءة والسفر كثيرا."}).json()
    assert held["critic"]["decision"] == "requires_review" and held["state_updated"] is False
    assert client.get(f"/learners/{learner}/progress").json()["mastery"]["writing"] == after["mastery"]["writing"]
