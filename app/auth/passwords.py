"""Password hashing with Argon2id (argon2-cffi).

``argon2.PasswordHasher()`` uses Argon2id with the library's recommended parameters (RFC 9106 low
memory profile). Only the resulting PHC string (``$argon2id$v=19$m=...``) is stored; it embeds its
own random salt and parameters, so older hashes keep verifying after the parameters change and
:func:`needs_rehash` tells sign-in to upgrade them.
"""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_hasher = PasswordHasher()
# Verified when the username does not exist, so a sign-in takes about as long either way and the
# response time does not reveal which usernames are registered.
_DUMMY_HASH = _hasher.hash("faseeh-timing-equaliser-not-a-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """True when ``password`` matches. Never raises for a wrong password or a malformed hash."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False
