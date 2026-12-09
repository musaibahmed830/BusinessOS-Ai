"""JWT access tokens + refresh token rotation (SRS §8.1, §11).

- Short-lived access tokens (default 30 min).
- Refresh tokens stored hashed (SHA-256) server-side, rotated on every use.
- Device/session revocation supported.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt

from app.core.config import get_settings

settings = get_settings()


def create_access_token(subject: str, claims: dict[str, Any] | None = None) -> str:
    """Create a short-lived JWT access token for the given user UUID."""
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "type": "access",
    }
    if claims:
        payload.update(claims)
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    """Decode + validate an access token. Raises JWTError on failure."""
    payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    if payload.get("type") != "access":
        raise JWTError("Not an access token")
    return payload


def generate_refresh_token() -> tuple[str, str]:
    """Return (raw_refresh_token, sha256_hash) — only the hash is stored."""
    raw = secrets.token_urlsafe(48)
    return raw, hashlib.sha256(raw.encode()).hexdigest()


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def generate_otp() -> str:
    """6-digit one-time password for email/phone verification."""
    return f"{secrets.randbelow(1_000_000):06d}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime | None) -> datetime | None:
    """Normalise a possibly-naive datetime to aware UTC.

    SQLite returns naive datetimes even for DateTime(timezone=True) columns;
    this keeps comparisons against datetime.now(timezone.utc) safe (§9.1).
    """
    if dt is None or dt.tzinfo is not None:
        return dt
    return dt.replace(tzinfo=timezone.utc)
