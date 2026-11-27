"""Developer accounts from ``.env``: one personal key per developer.

Set in ``.env`` (never commit it):

    DEVELOPERS=sana:<key of 32+ characters>,remaz:<another key>

Each developer then signs in on the "Developer" tab with **their username and their own key** —
no password. A key works only with its own username; changing one developer's key signs out only
that developer. The accounts are created (with the developer role) when the backend starts, or at
the first developer sign-in. Learners are unaffected: they sign up / sign in with a password.

Generate a key:  python -c "import secrets; print(secrets.token_urlsafe(32))"
"""

from __future__ import annotations

import logging
import secrets
from typing import Any, Optional

from app.auth import passwords
from app.config import developer_keys

logger = logging.getLogger(__name__)


def ensure_developer_account(repo: Any, username: str) -> Optional[dict[str, Any]]:
    """The account for a personal-key developer, created and given the developer role if needed."""
    username = username.strip().lower()
    user = repo.get_user_by_username(username)
    if user is None:
        # The password is random and never shown: developers sign in with their key, not a password.
        repo.create_user_with_learner(username, username, passwords.hash_password(secrets.token_urlsafe(32)))
        user = repo.get_user_by_username(username)
        logger.info("Developer account %r created from DEVELOPERS", username)
    if user is not None and user.get("role") != "developer":
        repo.set_role(user["id"], "developer", actor="env")
        user = repo.get_user_by_username(username)
        logger.info("Developer role granted to %r from DEVELOPERS", username)
    return user


def ensure_developers_from_env(repo: Any) -> list[str]:
    """Create/update every developer listed in ``DEVELOPERS``; returns their usernames."""
    names = list(developer_keys())
    for name in names:
        ensure_developer_account(repo, name)
    return names
