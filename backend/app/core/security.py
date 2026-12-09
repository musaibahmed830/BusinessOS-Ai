"""Password hashing & verification (SRS §11).

Uses bcrypt directly (modern adaptive hash). passlib is deliberately avoided:
passlib 1.7.4 is unmaintained and breaks with bcrypt >= 4.1
(``AttributeError: module 'bcrypt' has no attribute '__about__'``).
"""
from __future__ import annotations

import bcrypt


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except (ValueError, TypeError):
        return False
