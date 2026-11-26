"""Persistent monitoring: agent events, Critic decisions, application logs, retention, redaction,
and the guarantee that monitoring failures never break learning."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import app.main as main
from app.agents.supervisor import Supervisor
from app.services import monitoring


def _submit_reading(client, learner_id):
    activity = client.get(f"/learners/{learner_id}/next-task?skill=reading").json()["activity"]
    expected = main.supervisor.find_activity(activity["activity_id"]).expected_answer
    return client.post(f"/learners/{learner_id}/submit", json={"activity_id": activity["activity_id"],
                                                               "answer": expected})


def _signup(client, name="monitored"):
    return client.post("/auth/signup", json={"username": name, "password": "monitor-pass-1"}).json()["user"]


def test_graph_runs_store_routing_agent_critic_and_end_events(auth_client, auth_repo):
    user = _signup(auth_client)
    assert _submit_reading(auth_client, user["learner_id"]).status_code == 200
    events = auth_repo._rows("SELECT * FROM agent_events ORDER BY id")
    types = [e["event_type"] for e in events]
    assert types.count("graph_start") == 2 and types.count("graph_end") == 2  # select + submit
    assert "routing" in types and "agent" in types and "critic" in types
    ends = [e for e in events if e["event_type"] == "graph_end"]
    assert {e["flow"] for e in ends} == {"select", "submit"}
    assert all(e["status"] == "ok" and e["duration_ms"] is not None for e in ends)
    assert all(e["learner_id"] == user["learner_id"] and e["user_id"] == user["id"] for e in events)
    submit_end = next(e for e in ends if e["flow"] == "submit")
    assert submit_end["routed_to"] == "reading" and submit_end["critic_decision"] == "approved"
    critic = next(e for e in events if e["event_type"] == "critic")
    assert critic["critic_decision"] == "approved" and critic["agent"] == "critic"
    # Every event of a run shares its run id; the run can be read back in order.
    run = auth_repo.dev_run_events(submit_end["run_id"])
    assert run[0]["event_type"] == "graph_start" and run[-1]["event_type"] == "graph_end"


def test_events_do_not_store_learner_answers(auth_client, auth_repo):
    user = _signup(auth_client, "privacy")
    activity = auth_client.get(f"/learners/{user['learner_id']}/next-task?skill=writing").json()["activity"]
    auth_client.post(f"/learners/{user['learner_id']}/submit",
                     json={"activity_id": activity["activity_id"], "answer": "جملة سرية خاصة جدا"})
    dump = "\n".join(str(r) for r in auth_repo._rows("SELECT * FROM agent_events"))
    assert "سرية" not in dump


def test_agent_failures_are_recorded_as_errors(auth_client, auth_repo):
    user = _signup(auth_client, "failing")
    response = auth_client.post(f"/learners/{user['learner_id']}/submit",
                                json={"activity_id": "no-such-activity", "answer": "x"})
    assert response.status_code == 404
    ends = auth_repo._rows("SELECT * FROM agent_events WHERE event_type = 'graph_end'")
    assert ends and ends[-1]["status"] == "error"
    assert auth_repo._rows("SELECT COUNT(*) AS n FROM agent_events WHERE event_type = 'error'")[0]["n"] >= 1


def test_monitoring_failure_never_breaks_learning(auth_client, auth_repo, monkeypatch):
    user = _signup(auth_client, "resilient")

    def broken(*_args, **_kwargs):
        raise RuntimeError("monitoring store down")

    monkeypatch.setattr(auth_repo, "record_agent_events", broken)
    monkeypatch.setattr(auth_repo, "record_app_log", broken)
    response = _submit_reading(auth_client, user["learner_id"])
    assert response.status_code == 200 and response.json()["state_updated"] is True
    logging.getLogger("app.test").warning("still fine")  # the log handler swallows its own failure


def test_warnings_and_errors_are_stored_in_app_logs(auth_client, auth_repo):
    logging.getLogger("app.agents.example").warning("Agent fallback used; api_key=AIzaSyDUMMYDUMMYDUMMYDUMMY123")
    logging.getLogger("app.example").info("not stored")
    rows = auth_repo._rows("SELECT * FROM app_logs ORDER BY id")
    assert len(rows) == 1
    assert rows[0]["level"] == "WARNING" and rows[0]["event_type"] == "agent"
    assert "AIza" not in rows[0]["message"] and "[redacted" in rows[0]["message"]


def test_api_errors_and_security_refusals_are_logged(auth_client, auth_repo, monkeypatch):
    user = _signup(auth_client, "apilog")
    auth_client.get("/learners/someone-else/progress")                      # 403

    def explode(*_a, **_k):
        raise RuntimeError("database exploded")

    monkeypatch.setattr(main.supervisor, "recommendations", explode)
    from fastapi.testclient import TestClient
    raw = TestClient(main.app, base_url="http://localhost", raise_server_exceptions=False,
                     cookies=dict(auth_client.cookies))
    assert raw.get(f"/learners/{user['learner_id']}/recommendations").status_code == 500
    rows = auth_repo._rows("SELECT * FROM app_logs WHERE logger = 'api' ORDER BY id")
    assert any(r["status"] == 403 and r["event_type"] == "security" for r in rows)
    assert any(r["status"] == 500 and r["level"] == "ERROR" and "RuntimeError" in (r["error"] or "") for r in rows)
    assert all("?" not in r["route"] for r in rows)


def test_retention_removes_only_old_monitoring_rows(auth_repo, monkeypatch):
    old = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
    new = datetime.now(timezone.utc).isoformat()
    auth_repo.ensure_learner("keeper")
    attempts_before = auth_repo._rows("SELECT COUNT(*) AS n FROM learners")[0]["n"]
    base = {"run_id": "r", "flow": "select", "status": "ok"}
    auth_repo.record_agent_events([{**base, "event_type": "agent", "created_at": old},
                                   {**base, "event_type": "agent", "created_at": new}])
    auth_repo.record_app_log({"created_at": old, "level": "WARNING", "event_type": "backend", "message": "old"})
    auth_repo.record_app_log({"created_at": new, "level": "WARNING", "event_type": "backend", "message": "new"})
    monkeypatch.setenv("MONITORING_RETENTION_DAYS", "30")
    removed = monitoring.maybe_purge(auth_repo, force=True)
    assert removed == {"agent_events": 1, "app_logs": 1}
    assert [r["message"] for r in auth_repo._rows("SELECT message FROM app_logs")] == ["new"]
    assert auth_repo._rows("SELECT COUNT(*) AS n FROM learners")[0]["n"] == attempts_before


def test_retention_row_cap_keeps_newest(auth_repo):
    now = datetime.now(timezone.utc).isoformat()
    auth_repo.record_agent_events([{"run_id": str(i), "flow": "select", "event_type": "agent", "status": "ok",
                                    "created_at": now} for i in range(150)])
    auth_repo.purge_monitoring(older_than=None, max_agent_events=100, max_app_logs=100)
    ids = [r["run_id"] for r in auth_repo._rows("SELECT run_id FROM agent_events ORDER BY id")]
    assert len(ids) == 100 and ids[0] == "50" and ids[-1] == "149"


def test_redaction():
    data = {"password": "hunter2", "developer_key": "abc", "nested": {"api_key": "x", "Authorization": "Bearer t"},
            "answer": "learner text", "note": "token=abc123 and AIzaSyABCDEFGHIJKLMNOPQRSTUVWX",
            "hash": "$argon2id$v=19$m=65536,t=3,p=4$abc$def", "long": "a" * 2000}
    out = monitoring.redact(data)
    assert out["password"] == out["developer_key"] == out["hash"] == "[redacted]"
    assert out["nested"] == {"api_key": "[redacted]", "Authorization": "[redacted]"}
    assert "answer" not in out
    assert "abc123" not in out["note"] and "AIza" not in out["note"]
    assert len(out["long"]) <= monitoring.MAX_TEXT + 1


def test_monitoring_is_a_no_op_without_a_database(client):
    # The functional client uses a Supervisor without a repository: learning still works.
    assert isinstance(main.supervisor, Supervisor) and main.supervisor.memory.repository is None
    assert client.get("/learners/no-db/next-task?skill=reading").status_code == 200
