"""Personal developer keys (DEVELOPERS=name:key): sign in with username + own key; learners unchanged."""

from app.auth.bootstrap import ensure_developers_from_env
from app.config import developer_keys, get_auth_settings

ALICE_KEY = "a" * 40
BOB_KEY = "b" * 40


def developers(monkeypatch):
    monkeypatch.setenv("DEVELOPERS", f"Alice:{ALICE_KEY}, bob:{BOB_KEY}, shorty:tooshort")
    monkeypatch.delenv("DEVELOPER_KEY", raising=False)
    monkeypatch.delenv("DEVELOPER_USERNAMES", raising=False)


def dev_login(client, username, key, password=None):
    body = {"username": username, "developer_key": key}
    if password is not None:
        body["password"] = password
    return client.post("/auth/developer/login", json=body)


def test_keys_are_parsed_per_developer(monkeypatch):
    developers(monkeypatch)
    assert developer_keys() == {"alice": ALICE_KEY, "bob": BOB_KEY}      # short keys are ignored
    assert {"alice", "bob"} <= get_auth_settings().developer_usernames


def test_accounts_are_created_at_startup(monkeypatch, auth_repo):
    developers(monkeypatch)
    assert ensure_developers_from_env(auth_repo) == ["alice", "bob"]
    assert auth_repo.get_user_by_username("alice")["role"] == "developer"


def test_username_and_own_key_sign_in_without_password(monkeypatch, auth_client):
    developers(monkeypatch)
    response = dev_login(auth_client, "alice", ALICE_KEY)
    assert response.status_code == 200 and response.json()["user"]["role"] == "developer"
    assert auth_client.get("/system/status").status_code == 200           # developer-only route works


def test_a_key_only_works_for_its_own_developer(monkeypatch, auth_client):
    developers(monkeypatch)
    assert dev_login(auth_client, "alice", BOB_KEY).status_code == 401
    assert dev_login(auth_client, "carol", ALICE_KEY).status_code == 401  # not listed
    assert dev_login(auth_client, "shorty", "tooshort").status_code == 401


def test_changing_a_key_signs_that_developer_out(monkeypatch, auth_client):
    developers(monkeypatch)
    assert dev_login(auth_client, "alice", ALICE_KEY).status_code == 200
    monkeypatch.setenv("DEVELOPERS", f"alice:{'z' * 40},bob:{BOB_KEY}")
    assert auth_client.get("/system/status").status_code in (401, 403)


def test_learners_still_use_their_password(monkeypatch, auth_client):
    developers(monkeypatch)
    assert auth_client.post("/auth/signup", json={"username": "learner9", "password": "learner-pass-1"}).status_code == 201
    auth_client.post("/auth/logout")
    assert auth_client.post("/auth/login", json={"username": "learner9", "password": "wrong-pass-1"}).status_code == 401
    assert auth_client.post("/auth/login", json={"username": "learner9", "password": "learner-pass-1"}).status_code == 200
    assert dev_login(auth_client, "learner9", ALICE_KEY).status_code == 401   # a learner cannot use a key
