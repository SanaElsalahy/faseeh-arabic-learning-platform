"""Migrations v3/v4: backup, preservation of existing learners, demo marking, constraints, rollback,
and the audited learner-linking process."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

import app.database.repository as repository
from app.database.auth_store import LinkError
from app.database.repository import MIGRATIONS, MigrationError, PRESERVED_TABLES, SqliteLearnerRepository
from app.main import app

ORIGINAL = ["Arwa", "arwa", "demo", "demo_student"]


def make_v2_database(path) -> None:
    """A schema-v2 database like the team's: four learners with progress, placement and recommendations."""
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
    for version in (1, 2):
        for statement in MIGRATIONS[version]:
            conn.execute(statement)
        conn.execute("INSERT INTO schema_version VALUES (?)", (version,))
    for i, learner in enumerate(ORIGINAL):
        conn.execute("INSERT INTO learners VALUES (?, ?, 'placement', '2026-11-01T00:00:00+00:00', "
                     "'2026-11-02T00:00:00+00:00')", (learner, ["A2", "B1", "A1", "B1"][i]))
        conn.execute("INSERT INTO skill_mastery VALUES (?, 'reading', ?, 3, 2, '2026-11-02T00:00:00+00:00')",
                     (learner, 0.3 + i / 10))
        conn.execute("""INSERT INTO attempts (attempt_key, learner_id, skill, activity_id, answer, correct, score,
                            critic_decision, critic_approved, state_updated, created_at)
                        VALUES (?, ?, 'reading', 'act-1', 'جواب', 1, 1.0, 'approved', 1, 1, '2026-11-02')""",
                     (f"key-{learner}", learner))
        conn.execute("INSERT INTO recommendations (learner_id, created_at, payload) VALUES (?, '2026-11-02', ?)",
                     (learner, '[{"skill": "reading", "priority": "practice", "reason": "keep going"}]'))
        conn.execute("INSERT INTO placements (session_id, learner_id, overall_level, skill_levels, report, created_at) "
                     "VALUES (?, ?, 'B1', '{}', '{}', '2026-11-02')", (f"p-{learner}", learner))
        conn.execute("INSERT INTO grammar_mastery VALUES (?, 'idafa', 2, 1, 0.4, '2026-11-02')", (learner,))
    conn.commit()
    conn.close()


def snapshot(path) -> dict[str, list[tuple]]:
    conn = sqlite3.connect(path)
    data = {}
    for table in PRESERVED_TABLES:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})") if r[1] != "is_demo"]
        data[table] = sorted(conn.execute(f"SELECT {', '.join(cols)} FROM {table}").fetchall(), key=repr)
    conn.close()
    return data


@pytest.fixture
def v2_path(tmp_path):
    path = tmp_path / "faseeh_learners.sqlite3"
    make_v2_database(path)
    return path


def test_v2_database_upgrades_to_v4_with_every_row_unchanged(v2_path):
    before = snapshot(v2_path)
    repo = SqliteLearnerRepository(v2_path)
    assert repo.schema_version() == 4 == repository.SCHEMA_VERSION
    assert snapshot(v2_path) == before
    learners = {r["learner_id"]: r for r in repo._rows("SELECT * FROM learners")}
    assert sorted(learners) == sorted(ORIGINAL)                       # Arwa and arwa stay separate
    assert all(r["is_demo"] == 1 for r in learners.values())
    assert repo._rows("SELECT COUNT(*) AS n FROM users")[0]["n"] == 0  # nothing claimed automatically
    tables = {r["name"] for r in repo._rows("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"users", "auth_sessions", "auth_failures", "admin_audit", "agent_events", "app_logs"} <= tables
    repo.close()


def test_migration_writes_a_verified_backup_first(v2_path):
    repo = SqliteLearnerRepository(v2_path)
    backup = repo.last_backup
    assert backup is not None and backup.exists() and backup.parent.name == "backups"
    conn = sqlite3.connect(f"file:{backup.as_posix()}?mode=ro", uri=True)
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 2
    assert sorted(r[0] for r in conn.execute("SELECT learner_id FROM learners")) == sorted(ORIGINAL)
    conn.close()
    repo.close()


def test_migration_is_idempotent_and_new_learners_are_not_demo(v2_path):
    SqliteLearnerRepository(v2_path).close()
    repo = SqliteLearnerRepository(v2_path)
    assert repo.last_backup is None                      # nothing pending, no new backup
    repo.ensure_learner("created_later")
    assert repo.learner_is_demo("created_later") is False and repo.learner_is_demo("Arwa") is True
    repo.close()


def test_failed_migration_rolls_back_completely(v2_path, monkeypatch):
    SqliteLearnerRepository(v2_path).close()
    before = snapshot(v2_path)
    monkeypatch.setitem(repository.MIGRATIONS, 5, ["CREATE TABLE half_done (x INTEGER)",
                                                   "INSERT INTO missing_table VALUES (1)"])
    with pytest.raises(MigrationError):
        SqliteLearnerRepository(v2_path)
    conn = sqlite3.connect(v2_path)
    assert conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == 4
    assert conn.execute("SELECT name FROM sqlite_master WHERE name = 'half_done'").fetchone() is None
    conn.close()
    assert snapshot(v2_path) == before


def test_migration_that_would_lose_rows_is_refused(v2_path, monkeypatch):
    SqliteLearnerRepository(v2_path).close()
    monkeypatch.setitem(repository.MIGRATIONS, 5, ["DELETE FROM attempts"])
    with pytest.raises(MigrationError, match="lose rows"):
        SqliteLearnerRepository(v2_path)
    conn = sqlite3.connect(v2_path)
    assert conn.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == len(ORIGINAL)
    conn.close()


def test_manual_backup_is_verified(v2_path, tmp_path):
    repo = SqliteLearnerRepository(v2_path)
    path = repo.backup(label="manual", directory=tmp_path / "manual")
    assert path.exists() and "manual" in path.name
    repo.close()


# ---------------------------------------------------------------------- constraints and transactions

def test_database_constraints(v2_path):
    repo = SqliteLearnerRepository(v2_path)
    user = repo.create_user_with_learner("unique1", "Unique1", "hash")
    with pytest.raises(sqlite3.IntegrityError):  # case-insensitive unique index
        repo._run("INSERT INTO users (username, display_name, password_hash, learner_id, created_at) "
                  "VALUES ('UNIQUE1', 'x', 'h', 'demo', 'now')")
    with pytest.raises(sqlite3.IntegrityError):  # foreign key to learners
        repo._run("INSERT INTO users (username, display_name, password_hash, learner_id, created_at) "
                  "VALUES ('fkcheck', 'x', 'h', 'no-such-learner', 'now')")
    with pytest.raises(sqlite3.IntegrityError):  # role must be learner or developer
        repo._run("INSERT INTO users (username, display_name, password_hash, role, learner_id, created_at) "
                  "VALUES ('rolecheck', 'x', 'h', 'admin', 'demo', 'now')")
    with pytest.raises(sqlite3.IntegrityError):  # one account per learner record
        repo._run("INSERT INTO users (username, display_name, password_hash, learner_id, created_at) "
                  "VALUES ('second', 'x', 'h', ?, 'now')", (user["learner_id"],))
    with pytest.raises(sqlite3.IntegrityError):  # sessions must point at a real account
        repo._run("INSERT INTO auth_sessions (id, token_hash, user_id, kind, created_at, last_seen_at, expires_at) "
                  "VALUES ('s', 't', 9999, 'learner', 'now', 'now', 'later')")
    repo.close()


def test_transaction_rolls_back_every_statement(v2_path):
    repo = SqliteLearnerRepository(v2_path)
    with pytest.raises(RuntimeError):
        with repo.transaction() as conn:
            conn.execute("INSERT INTO learners (learner_id, created_at, updated_at) VALUES ('tx', 'n', 'n')")
            raise RuntimeError("boom")
    assert repo._rows("SELECT COUNT(*) AS n FROM learners WHERE learner_id = 'tx'")[0]["n"] == 0
    repo.close()


def test_new_accounts_get_unique_learner_records(v2_path):
    repo = SqliteLearnerRepository(v2_path)
    ids = {repo.create_user_with_learner(f"user{i}", f"user{i}", "h")["learner_id"] for i in range(20)}
    assert len(ids) == 20 and not ids & set(ORIGINAL)
    repo.close()


# ---------------------------------------------------------------------- linking existing records

def test_linking_requires_existing_unlinked_targets_and_is_audited(v2_path):
    repo = SqliteLearnerRepository(v2_path)
    user = repo.create_user_with_learner("arwa_owner", "Arwa_owner", "h")
    previous = user["learner_id"]
    progress_before = repo.skill_mastery("Arwa")
    linked = repo.link_learner(user["id"], "Arwa", actor="devuser", actor_user_id=user["id"])
    assert linked["learner_id"] == "Arwa"
    assert repo.skill_mastery("Arwa") == progress_before          # progress untouched
    assert repo.learner_is_demo("Arwa") is False and repo.learner_is_demo("arwa") is True
    assert repo._rows("SELECT COUNT(*) AS n FROM learners WHERE learner_id = ?", (previous,))[0]["n"] == 1
    audit = repo._rows("SELECT * FROM admin_audit WHERE action = 'link_learner'")
    assert len(audit) == 1 and '"previous_learner_id"' in audit[0]["detail"]

    other = repo.create_user_with_learner("second_owner", "x", "h")
    with pytest.raises(LinkError, match="already linked"):
        repo.link_learner(other["id"], "Arwa", actor="devuser", actor_user_id=user["id"])
    with pytest.raises(LinkError, match="does not exist"):
        repo.link_learner(other["id"], "nobody", actor="devuser", actor_user_id=user["id"])
    with pytest.raises(LinkError, match="account does not exist"):
        repo.link_learner(9999, "demo", actor="devuser", actor_user_id=user["id"])
    repo.close()


def _developer_client(monkeypatch, repo):
    import app.main as main
    from app.agents.supervisor import Supervisor
    monkeypatch.setattr(main, "supervisor", Supervisor(repository=repo))
    monkeypatch.setenv("DEVELOPER_KEY", "d" * 48)
    monkeypatch.setenv("DEVELOPER_USERNAMES", "devlead")
    client = TestClient(app, base_url="http://localhost", headers={"X-Faseeh-Request": "1"})
    client.post("/auth/signup", json={"username": "devlead", "password": "dev-password-1"})
    client.post("/auth/logout")
    repo.set_role(repo.get_user_by_username("devlead")["id"], "developer", actor="cli")
    assert client.post("/auth/developer/login", json={"username": "devlead", "password": "dev-password-1",
                                                      "developer_key": "d" * 48}).status_code == 200
    return client


def test_developer_links_a_demo_record_through_the_api(v2_path, monkeypatch):
    repo = SqliteLearnerRepository(v2_path)
    owner = TestClient(app, base_url="http://localhost", headers={"X-Faseeh-Request": "1"})
    dev = _developer_client(monkeypatch, repo)
    owner.post("/auth/signup", json={"username": "ArwaB", "password": "owner-password"})
    user_id = repo.get_user_by_username("arwab")["id"]

    # An ordinary learner cannot link anything.
    assert owner.post(f"/dev/users/{user_id}/link-learner", json={"learner_id": "Arwa", "confirm": True}).status_code == 403
    # Explicit confirmation is required.
    assert dev.post(f"/dev/users/{user_id}/link-learner", json={"learner_id": "Arwa"}).status_code == 400
    response = dev.post(f"/dev/users/{user_id}/link-learner", json={"learner_id": "Arwa", "confirm": True})
    assert response.status_code == 200 and response.json()["user"]["learner_id"] == "Arwa"
    assert dev.post(f"/dev/users/{user_id}/link-learner", json={"learner_id": "Arwa", "confirm": True}).status_code == 409

    # The owner signs in again (linking ended old sessions) and now reaches the original record.
    assert owner.get("/auth/session").json()["authenticated"] is False
    login = owner.post("/auth/login", json={"username": "ArwaB", "password": "owner-password"})
    assert login.json()["user"]["learner_id"] == "Arwa"
    assert owner.get("/learners/Arwa/progress").status_code == 200
    assert owner.get("/learners/arwa/progress").status_code == 403   # the lower-case record is separate
    repo.close()


# ---------------------------------------------------------------------- developer read API

def test_developer_sections_return_real_rows_without_secrets(v2_path, monkeypatch):
    repo = SqliteLearnerRepository(v2_path)
    dev = _developer_client(monkeypatch, repo)
    sections = [s["id"] for s in dev.get("/dev").json()["sections"]]
    for name in sections:
        response = dev.get(f"/dev/{name}")
        assert response.status_code == 200, name
        body = response.json()
        assert set(body) >= {"items", "total", "next_cursor"}
        text = response.text
        assert "password_hash" not in text and "$argon2" not in text and "token_hash" not in text
        assert "key_fingerprint" not in text and "d" * 48 not in text
    learners = dev.get("/dev/learners?is_demo=true").json()
    assert {r["learner_id"] for r in learners["items"]} == set(ORIGINAL)
    assert all(r["is_demo"] is True for r in learners["items"])
    assert dev.get("/dev/learners?q=arw").json()["total"] == 2
    page = dev.get("/dev/learners?limit=2").json()
    assert len(page["items"]) == 2 and page["next_cursor"] == "2"
    rest = dev.get(f"/dev/learners?limit=2&cursor={page['next_cursor']}").json()
    assert len(rest["items"]) >= 2 and not {r["learner_id"] for r in rest["items"]} & {r["learner_id"] for r in page["items"]}
    overview = dev.get("/dev/learners/demo_student/overview").json()
    assert overview["learner"]["is_demo"] is True and overview["placements"]
    assert dev.get("/dev/recommendations?learner_id=Arwa").json()["items"][0]["reason"] == "keep going"
    repo.close()


def test_developer_api_is_read_only_for_learner_data(v2_path, monkeypatch):
    repo = SqliteLearnerRepository(v2_path)
    dev = _developer_client(monkeypatch, repo)
    before = snapshot(v2_path)
    for method in ("post", "put", "delete"):
        for path in ("/dev/learners", "/dev/progress", "/dev/mastery", "/dev/attempts"):
            assert getattr(dev, method)(path).status_code in (404, 405), (method, path)
    # Developers cannot write another learner's progress through the learner routes either.
    assert dev.post("/learners/Arwa/submit", json={"activity_id": "x", "answer": "y"}).status_code == 403
    assert dev.put("/learners/Arwa/level", json={"level": "C2"}).status_code == 403
    assert snapshot(v2_path) == before
    repo.close()


def test_password_reset_by_developer_is_audited_and_ends_sessions(v2_path, monkeypatch):
    repo = SqliteLearnerRepository(v2_path)
    learner = TestClient(app, base_url="http://localhost", headers={"X-Faseeh-Request": "1"})
    dev = _developer_client(monkeypatch, repo)
    learner.post("/auth/signup", json={"username": "forgetful", "password": "old-password"})
    user_id = repo.get_user_by_username("forgetful")["id"]
    assert dev.post(f"/dev/users/{user_id}/password-reset", json={"new_password": "new-password-9"}).json() == {"ok": True}
    assert learner.get("/auth/session").json()["authenticated"] is False
    assert learner.post("/auth/login", json={"username": "forgetful", "password": "old-password"}).status_code == 401
    assert learner.post("/auth/login", json={"username": "forgetful", "password": "new-password-9"}).status_code == 200
    audit = repo._rows("SELECT detail FROM admin_audit WHERE action = 'password_reset'")
    assert len(audit) == 1 and "new-password-9" not in audit[0]["detail"]
    repo.close()
