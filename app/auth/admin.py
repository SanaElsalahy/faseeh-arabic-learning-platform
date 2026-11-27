"""Server-side account administration (run on the machine that holds the database).

Developer roles can only be granted here, never through the API, so nobody can promote themselves
from the browser. Each change is written to ``admin_audit`` with actor ``cli``.

Usage (from the repository root, with the backend's .env)::

    python -m app.auth.admin list-users
    python -m app.auth.admin grant-developer <username>
    python -m app.auth.admin revoke-developer <username>
    python -m app.auth.admin disable <username>
    python -m app.auth.admin enable <username>
    python -m app.auth.admin backup
    python -m app.auth.admin check-developer-setup

A developer also needs their username in ``DEVELOPER_USERNAMES`` and the ``DEVELOPER_KEY`` to sign in.
"""

from __future__ import annotations

import argparse
import sys

from app.config import developer_key, developer_keys, get_auth_settings, get_settings
from app.database.repository import SqliteLearnerRepository


def _repo() -> SqliteLearnerRepository:
    return SqliteLearnerRepository(get_settings().database_path)


def _user(repo: SqliteLearnerRepository, username: str) -> dict:
    user = repo.get_user_by_username(username)
    if user is None:
        raise SystemExit(f"No account named {username!r}. The person must sign up in the app first.")
    return user


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.auth.admin", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list-users", help="list accounts (never shows password hashes)")
    for name in ("grant-developer", "revoke-developer", "disable", "enable"):
        sub.add_parser(name).add_argument("username")
    sub.add_parser("backup", help="write a verified copy of the database to var/backups/")
    sub.add_parser("check-developer-setup", help="report whether developer sign-in is configured")
    args = parser.parse_args(argv)

    if args.command == "check-developer-setup":
        s = get_auth_settings()
        personal = developer_keys()
        print(f"DEVELOPERS (personal keys, sign in with username + key): {', '.join(sorted(personal)) or 'none'}")
        print(f"DEVELOPER_KEY (shared key, needs password + role): {'configured' if len(developer_key()) >= 32 else 'not set'}")
        print(f"DEVELOPER_USERNAMES: {len(s.developer_usernames)} name(s)")
        repo = _repo()
        for name in sorted(s.developer_usernames):
            user = repo.get_user_by_username(name)
            state = "no account yet" if user is None else f"account exists, role={user['role']}"
            print(f"  - {name}: {state}")
        return 0

    repo = _repo()
    try:
        if args.command == "list-users":
            rows = repo.dev_list("users", limit=200)["items"]
            for r in rows:
                print(f"{r['user_id']:>4}  {r['username']:<32} {r['role']:<10} learner={r['learner_id']} "
                      f"{'disabled ' if r['disabled'] else ''}last_active={r['last_active']}")
            print(f"{len(rows)} account(s)")
        elif args.command == "backup":
            print(f"Backup written and verified: {repo.backup(label='manual')}")
        else:
            user = _user(repo, args.username)
            if args.command == "grant-developer":
                repo.set_role(user["id"], "developer", actor="cli")
                listed = user["username"] in get_auth_settings().developer_usernames
                print(f"{user['username']} now has the developer role."
                      + ("" if listed else " Add the username to DEVELOPER_USERNAMES before they can sign in."))
            elif args.command == "revoke-developer":
                repo.set_role(user["id"], "learner", actor="cli")
                print(f"{user['username']} is a learner again; their sessions were ended.")
            elif args.command in ("disable", "enable"):
                repo.set_disabled(user["id"], args.command == "disable", actor="cli")
                print(f"{user['username']} {'disabled (sessions ended)' if args.command == 'disable' else 'enabled'}.")
    finally:
        repo.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
