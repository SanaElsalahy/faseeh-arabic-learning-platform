"""Stage 2 authentication: sign-up, sign-in, sessions, developer access, CSRF and rate limiting.

No dependency overrides here: every request goes through the real cookies, sessions and checks.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.auth import passwords
from app.auth.sessions import DEVELOPER_COOKIE, LEARNER_COOKIE, token_hash
from app.main import app

DEV_KEY = "k" * 48
PASSWORD = "correct-horse-1"


def signup(client, username="learner1", password=PASSWORD):
    return client.post("/auth/signup", json={"username": username, "password": password})


def make_developer(client, repo, monkeypatch, username="devuser", password=PASSWORD):
    monkeypatch.setenv("DEVELOPER_KEY", DEV_KEY)
    monkeypatch.setenv("DEVELOPER_USERNAMES", f"{username},someone-else")
    assert signup(client, username, password).status_code == 201
    client.post("/auth/logout")
    user = repo.get_user_by_username(username)
    repo.set_role(user["id"], "developer", actor="cli")
    return user


def dev_login(client, username="devuser", password=PASSWORD, key=DEV_KEY):
    return client.post("/auth/developer/login",
                       json={"username": username, "password": password, "developer_key": key})


def age_session(repo, cookie_value, **delta):
    old = (datetime.now(timezone.utc) - timedelta(**delta)).isoformat()
    repo._run("UPDATE auth_sessions SET last_seen_at = ? WHERE token_hash = ?", (old, token_hash(cookie_value)))


# ---------------------------------------------------------------------- sign-up / sign-in

def test_signup_creates_account_and_separate_learner_record(auth_client, auth_repo):
    response = signup(auth_client, "Layla_A")
    assert response.status_code == 201
    body = response.json()
    assert body["authenticated"] is True and body["user"]["role"] == "learner"
    assert body["user"]["username"] == "Layla_A"
    learner_id = body["user"]["learner_id"]
    assert learner_id.startswith("u_") and "layla" not in learner_id.lower()
    user = auth_repo.get_user_by_username("layla_a")
    assert user["username"] == "layla_a" and user["display_name"] == "Layla_A"
    learner = auth_repo._rows("SELECT * FROM learners WHERE learner_id = ?", (learner_id,))[0]
    assert learner["is_demo"] == 0 and learner["current_level"] == "A1" and learner["level_source"] == "estimated"
    assert auth_client.get("/auth/session").json()["user"]["learner_id"] == learner_id


def test_password_is_stored_as_argon2id_only(auth_client, auth_repo):
    signup(auth_client, "hashcheck")
    stored = auth_repo.get_user_credentials("hashcheck")["password_hash"]
    assert stored.startswith("$argon2id$") and PASSWORD not in stored
    dump = "\n".join(auth_repo._conn.iterdump())
    assert PASSWORD not in dump


def test_responses_never_contain_hashes_or_tokens(auth_client):
    response = signup(auth_client, "leakcheck")
    token = response.cookies.get(LEARNER_COOKIE) or auth_client.cookies.get(LEARNER_COOKIE)
    for r in (response, auth_client.get("/auth/session"),
              auth_client.post("/auth/login", json={"username": "leakcheck", "password": PASSWORD})):
        text = r.text
        assert "argon2" not in text and "password_hash" not in text and "token" not in text.lower()
        assert token not in text


def test_duplicate_and_case_insensitive_usernames_are_rejected(auth_client):
    assert signup(auth_client, "Samir").status_code == 201
    auth_client.post("/auth/logout")
    for name in ("Samir", "samir", "SAMIR"):
        response = signup(auth_client, name)
        assert response.status_code == 409 and response.json()["detail"]["code"] == "username_taken"
    login = auth_client.post("/auth/login", json={"username": "SAMIR", "password": PASSWORD})
    assert login.status_code == 200 and login.json()["user"]["username"] == "Samir"


@pytest.mark.parametrize("username, password", [("ab", PASSWORD), ("bad name", PASSWORD), ("ok_name", "short"),
                                                ("ok_name", " " * 10), ("x" * 33, PASSWORD)])
def test_signup_validates_username_and_password(auth_client, username, password):
    assert signup(auth_client, username, password).status_code == 422


def test_signup_ignores_any_role_in_the_request(auth_client, auth_repo):
    response = auth_client.post("/auth/signup", json={"username": "sneaky", "password": PASSWORD,
                                                      "role": "developer", "is_demo": True})
    assert response.status_code == 201 and response.json()["user"]["role"] == "learner"
    assert auth_repo.get_user_by_username("sneaky")["role"] == "learner"


def test_invalid_credentials_are_generic_and_never_create_accounts(auth_client, auth_repo):
    signup(auth_client, "realuser")
    auth_client.post("/auth/logout")
    wrong = auth_client.post("/auth/login", json={"username": "realuser", "password": "wrong-password"})
    unknown = auth_client.post("/auth/login", json={"username": "ghostuser", "password": "wrong-password"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()
    assert auth_repo.get_user_by_username("ghostuser") is None
    assert "set-cookie" not in wrong.headers


def test_session_cookie_flags(auth_client):
    response = signup(auth_client, "cookieflags")
    cookie = response.headers["set-cookie"]
    assert f"{LEARNER_COOKIE}=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert "Path=/" in cookie and "Secure" not in cookie  # localhost: Secure would block plain HTTP


def test_cookie_is_secure_outside_localhost(monkeypatch, auth_repo):
    import app.main as main
    from app.agents.supervisor import Supervisor
    monkeypatch.setattr(main, "supervisor", Supervisor(repository=auth_repo))
    monkeypatch.setenv("CORS_ORIGINS", "https://faseeh.example")
    client = TestClient(app, base_url="https://faseeh.example", headers={"X-Faseeh-Request": "1"})
    response = signup(client, "securecookie")
    assert "Secure" in response.headers["set-cookie"]


def test_logout_revokes_the_server_session(auth_client, auth_repo):
    signup(auth_client, "logoutuser")
    token = auth_client.cookies.get(LEARNER_COOKIE)
    learner_id = auth_client.get("/auth/session").json()["user"]["learner_id"]
    assert auth_client.post("/auth/logout").json() == {"ok": True}
    row = auth_repo._rows("SELECT revoked_at, revoke_reason FROM auth_sessions WHERE token_hash = ?",
                          (token_hash(token),))[0]
    assert row["revoked_at"] and row["revoke_reason"] == "logout"
    # Replaying the old cookie does not work.
    replay = TestClient(app, base_url="http://localhost", cookies={LEARNER_COOKIE: token})
    assert replay.get(f"/learners/{learner_id}/progress").status_code == 401
    assert replay.get("/auth/session").json()["authenticated"] is False


def test_idle_learner_session_expires(auth_client, auth_repo):
    signup(auth_client, "idleuser")
    learner_id = auth_client.get("/auth/session").json()["user"]["learner_id"]
    age_session(auth_repo, auth_client.cookies.get(LEARNER_COOKIE), days=8)
    response = auth_client.get(f"/learners/{learner_id}/progress")
    assert response.status_code == 401 and response.json()["detail"]["code"] == "session_expired"


def test_absolute_session_limit(auth_client, auth_repo):
    signup(auth_client, "olduser")
    token = auth_client.cookies.get(LEARNER_COOKIE)
    past = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
    auth_repo._run("UPDATE auth_sessions SET expires_at = ? WHERE token_hash = ?", (past, token_hash(token)))
    assert auth_client.get("/auth/session").json()["authenticated"] is False


def test_password_reset_revokes_sessions(auth_client, auth_repo):
    signup(auth_client, "resetme")
    user = auth_repo.get_user_by_username("resetme")
    auth_repo.update_password_hash(user["id"], passwords.hash_password("another-password"))
    assert auth_client.get("/auth/session").json()["authenticated"] is False


def test_tampered_or_unknown_cookie_is_rejected(auth_client):
    signup(auth_client, "tamper")
    learner_id = auth_client.get("/auth/session").json()["user"]["learner_id"]
    forged = TestClient(app, base_url="http://localhost", cookies={LEARNER_COOKIE: "forged-token"})
    assert forged.get(f"/learners/{learner_id}/profile").status_code == 401


# ---------------------------------------------------------------------- developer sign-in

def test_developer_login_needs_account_role_allowlist_and_key(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    ok = dev_login(auth_client)
    assert ok.status_code == 200 and ok.json()["user"]["role"] == "developer"
    assert DEVELOPER_COOKIE in ok.headers["set-cookie"]
    assert auth_client.get("/dev/learners").status_code == 200
    assert auth_client.get("/system/status").status_code == 200


def test_developer_failures_are_identical(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    signup(auth_client, "notlisted")  # valid account, not in DEVELOPER_USERNAMES, not a developer
    auth_client.post("/auth/logout")
    monkeypatch.setenv("AUTH_MAX_DEVELOPER_FAILURES", "50")
    monkeypatch.setenv("AUTH_MAX_FAILURES_PER_IP", "50")
    answers = [dev_login(auth_client, key="w" * 48), dev_login(auth_client, password="wrong-password"),
               dev_login(auth_client, username="notlisted"), dev_login(auth_client, username="nobody")]
    assert {r.status_code for r in answers} == {401}
    assert len({r.text for r in answers}) == 1
    assert all("set-cookie" not in r.headers for r in answers)


def test_allowlisted_learner_without_developer_role_is_refused(auth_client, auth_repo, monkeypatch):
    monkeypatch.setenv("DEVELOPER_KEY", DEV_KEY)
    monkeypatch.setenv("DEVELOPER_USERNAMES", "plainlearner")
    signup(auth_client, "plainlearner")
    assert dev_login(auth_client, username="plainlearner").status_code == 401


def test_developer_login_disabled_without_a_strong_key(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    monkeypatch.setenv("DEVELOPER_KEY", "short")
    assert dev_login(auth_client, key="short").status_code == 401


def test_learner_session_cannot_use_developer_endpoints(auth_client):
    signup(auth_client, "justlearner")
    assert auth_client.get("/dev/learners").status_code == 403
    assert auth_client.get("/system/status").status_code == 403
    assert auth_client.post("/dev/users/1/password-reset", json={"new_password": "x" * 10}).status_code == 403


def test_developer_access_ends_when_removed_from_allowlist_or_key_rotates(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    assert dev_login(auth_client).status_code == 200
    monkeypatch.setenv("DEVELOPER_USERNAMES", "someone-else")
    assert auth_client.get("/dev/learners").status_code == 401
    monkeypatch.setenv("DEVELOPER_USERNAMES", "devuser")
    assert dev_login(auth_client).status_code == 200
    monkeypatch.setenv("DEVELOPER_KEY", "n" * 48)  # rotation
    assert auth_client.get("/dev/learners").status_code == 401


def test_idle_developer_session_expires_after_30_minutes(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    dev_login(auth_client)
    age_session(auth_repo, auth_client.cookies.get(DEVELOPER_COOKIE), minutes=31)
    assert auth_client.get("/dev/learners").status_code == 401


def test_developer_logout_closes_developer_endpoints(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    dev_login(auth_client)
    token = auth_client.cookies.get(DEVELOPER_COOKIE)
    auth_client.post("/auth/logout")
    replay = TestClient(app, base_url="http://localhost", cookies={DEVELOPER_COOKIE: token})
    assert replay.get("/dev/learners").status_code == 401


def test_developer_login_is_audited_without_secrets(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    dev_login(auth_client)
    dev_login(auth_client, key="w" * 48)
    rows = auth_repo._rows("SELECT action, detail FROM admin_audit ORDER BY id")
    actions = [r["action"] for r in rows]
    assert "developer_login" in actions and "developer_login_failed" in actions and "role_change" in actions
    dump = "\n".join(auth_repo._conn.iterdump())
    assert DEV_KEY not in dump and "w" * 48 not in dump and PASSWORD not in dump


# ---------------------------------------------------------------------- CSRF / Origin

def test_state_changing_requests_need_the_custom_header(auth_client):
    bare = TestClient(app, base_url="http://localhost")
    response = bare.post("/auth/signup", json={"username": "csrfuser", "password": PASSWORD})
    assert response.status_code == 403 and response.json()["detail"]["code"] == "csrf_header_missing"


def test_foreign_origin_is_refused(auth_client):
    response = auth_client.post("/auth/signup", json={"username": "originuser", "password": PASSWORD},
                                headers={"Origin": "https://evil.example"})
    assert response.status_code == 403 and response.json()["detail"]["code"] == "origin_not_allowed"
    assert auth_client.post("/auth/signup", json={"username": "originuser", "password": PASSWORD},
                            headers={"Origin": "http://127.0.0.1:5173"}).status_code == 201


def test_same_origin_behind_proxy_is_allowed(auth_client):
    response = auth_client.post("/auth/signup", json={"username": "proxyuser", "password": PASSWORD},
                                headers={"Origin": "http://localhost"})
    assert response.status_code == 201


def test_cors_preflight_allows_credentials_only_for_known_origins(auth_client):
    good = auth_client.options("/auth/login", headers={"Origin": "http://localhost:5173",
                                                       "Access-Control-Request-Method": "POST",
                                                       "Access-Control-Request-Headers": "content-type,x-faseeh-request"})
    assert good.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert good.headers.get("access-control-allow-credentials") == "true"
    bad = auth_client.options("/auth/login", headers={"Origin": "https://evil.example",
                                                      "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


# ---------------------------------------------------------------------- rate limiting / lockout

def test_repeated_failures_lock_the_username(auth_client, monkeypatch):
    signup(auth_client, "lockme")
    auth_client.post("/auth/logout")
    for _ in range(5):
        assert auth_client.post("/auth/login", json={"username": "lockme", "password": "wrong-pass"}).status_code == 401
    locked = auth_client.post("/auth/login", json={"username": "lockme", "password": PASSWORD})
    assert locked.status_code == 429 and int(locked.headers["retry-after"]) >= 1
    assert locked.json()["detail"]["code"] == "too_many_attempts"


def test_lockout_backoff_grows_exponentially(auth_client, monkeypatch):
    signup(auth_client, "backoff")
    auth_client.post("/auth/logout")
    monkeypatch.setenv("AUTH_LOCKOUT_MAX_SECONDS", "100000")
    from app.auth.security import _lock_seconds
    assert [_lock_seconds(n, 5) for n in (4, 5, 6, 7)] == [0, 30, 60, 120]


def test_lockout_survives_a_restart(auth_client, auth_repo, monkeypatch, tmp_path):
    import app.main as main
    from app.agents.supervisor import Supervisor
    from app.database.repository import SqliteLearnerRepository
    signup(auth_client, "persist")
    auth_client.post("/auth/logout")
    for _ in range(5):
        auth_client.post("/auth/login", json={"username": "persist", "password": "wrong-pass"})
    restarted = SqliteLearnerRepository(auth_repo.path)
    monkeypatch.setattr(main, "supervisor", Supervisor(repository=restarted))
    fresh = TestClient(app, base_url="http://localhost", headers={"X-Faseeh-Request": "1"})
    assert fresh.post("/auth/login", json={"username": "persist", "password": PASSWORD}).status_code == 429
    restarted.close()


def test_successful_login_clears_failures(auth_client, auth_repo):
    signup(auth_client, "clearme")
    auth_client.post("/auth/logout")
    for _ in range(3):
        auth_client.post("/auth/login", json={"username": "clearme", "password": "wrong-pass"})
    assert auth_client.post("/auth/login", json={"username": "clearme", "password": PASSWORD}).status_code == 200
    assert auth_repo._rows("SELECT COUNT(*) AS n FROM auth_failures WHERE username = 'clearme'")[0]["n"] == 0


def test_developer_lockout_is_stricter(auth_client, auth_repo, monkeypatch):
    make_developer(auth_client, auth_repo, monkeypatch)
    for _ in range(3):
        assert dev_login(auth_client, key="w" * 48).status_code == 401
    assert dev_login(auth_client).status_code == 429


def test_health_stays_public(auth_client):
    assert auth_client.get("/health").json() == {"status": "ok"}
