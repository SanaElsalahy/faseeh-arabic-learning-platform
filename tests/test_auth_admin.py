"""Server-side admin command: the only way to grant the developer role."""

from __future__ import annotations

import pytest

from app.auth import admin
from app.database.repository import SqliteLearnerRepository


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "admin.sqlite3"
    monkeypatch.setenv("LEARNER_DB_PATH", str(path))
    repo = SqliteLearnerRepository(path)
    repo.create_user_with_learner("teammate", "Teammate", "hash")
    repo.close()
    return path


def test_grant_and_revoke_developer_role_is_audited(db, capsys):
    assert admin.main(["grant-developer", "TEAMMATE"]) == 0
    repo = SqliteLearnerRepository(db)
    assert repo.get_user_by_username("teammate")["role"] == "developer"
    assert admin.main(["revoke-developer", "teammate"]) == 0
    assert repo.get_user_by_username("teammate")["role"] == "learner"
    actions = [r["actor"] + ":" + r["action"] for r in repo._rows("SELECT actor, action FROM admin_audit")]
    assert actions == ["cli:role_change", "cli:role_change"]
    repo.close()
    assert "DEVELOPER_USERNAMES" in capsys.readouterr().out  # reminds to add the allow-list entry


def test_unknown_user_and_listing_never_show_hashes(db, capsys):
    with pytest.raises(SystemExit):
        admin.main(["grant-developer", "nobody"])
    admin.main(["list-users"])
    out = capsys.readouterr().out
    assert "teammate" in out and "hash" not in out


def test_disable_ends_access_and_backup_is_verified(db, capsys):
    admin.main(["disable", "teammate"])
    repo = SqliteLearnerRepository(db)
    assert repo.get_user_by_username("teammate")["disabled"] == 1
    repo.close()
    admin.main(["backup"])
    assert "verified" in capsys.readouterr().out
    assert list((db.parent / "backups").glob("admin.manual.*.sqlite3"))


def test_check_developer_setup_never_prints_the_key(db, capsys, monkeypatch):
    monkeypatch.setenv("DEVELOPER_KEY", "s" * 40)
    monkeypatch.setenv("DEVELOPER_USERNAMES", "teammate")
    admin.main(["check-developer-setup"])
    out = capsys.readouterr().out
    assert "configured" in out and "s" * 40 not in out
