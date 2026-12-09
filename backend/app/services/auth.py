"""Auth domain service — registration, verification, login, refresh rotation (SRS §8.1, §11)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password, verify_password
from app.core.tokens import (
    create_access_token,
    ensure_utc,
    generate_otp,
    generate_refresh_token,
    hash_refresh_token,
)
from app.models.tenancy import DeviceSession, User, UserProfile
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, VerifyRequest

settings = get_settings()


def _find_user(db: Session, identifier: str) -> User | None:
    return db.scalar(
        select(User).where((User.email == identifier) | (User.phone == identifier))
    )


def _identity_columns(user: User) -> tuple[str | None, str | None]:
    return user.email, user.phone


def register(db: Session, payload: RegisterRequest) -> User:
    """Create an unverified user and generate an OTP."""
    identifier = payload.email or payload.phone
    if not identifier:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, detail="email or phone is required")

    if _find_user(db, identifier) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="An account with this identifier already exists")

    user = User(
        email=payload.email,
        phone=payload.phone,
        password_hash=hash_password(payload.password),
        status="unverified",
        otp_code=generate_otp(),
        otp_expires_at=datetime.now(timezone.utc) + timedelta(minutes=settings.otp_expire_minutes),
    )
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, full_name=payload.full_name, locale=payload.locale))
    db.commit()
    db.refresh(user)
    return user


def verify(db: Session, payload: VerifyRequest) -> tuple[TokenResponse, str | None]:
    """Verify OTP, activate the account, create a device session, return tokens."""
    user = _find_user(db, payload.identifier)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No account found for this identifier")

    if user.status == "active":
        # Already verified — re-issue tokens rather than erroring (idempotent verify).
        return _issue_tokens(db, user, payload.device_id, "verify.reissue")

    if not user.otp_code or user.otp_code != payload.code:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid verification code")

    otp_expires = ensure_utc(user.otp_expires_at)
    if otp_expires and otp_expires < datetime.now(timezone.utc):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Verification code expired")

    user.status = "active"
    user.otp_code = None
    user.otp_expires_at = None
    if user.email:
        user.email_verified_at = datetime.now(timezone.utc)
    if user.phone:
        user.phone_verified_at = datetime.now(timezone.utc)
    db.flush()

    tokens, dev_otp = _issue_tokens(db, user, payload.device_id, "auth.verify")
    db.commit()
    return tokens, dev_otp


def login(db: Session, payload: LoginRequest) -> TokenResponse:
    user = _find_user(db, payload.identifier)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid credentials")

    if user.status != "active":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is not verified")

    tokens, _ = _issue_tokens(db, user, payload.device_id, "auth.login", payload.device_name, payload.platform)
    db.commit()
    return tokens


def refresh(db: Session, raw_refresh: str) -> TokenResponse:
    """Rotate a refresh token: the presented token must match a stored hash.

    Old token is invalidated on success (refresh rotation, §11).
    """
    token_hash = hash_refresh_token(raw_refresh)
    session = db.scalar(select(DeviceSession).where(DeviceSession.refresh_token_hash == token_hash))
    if session is None or session.revoked_at is not None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")

    user = db.get(User, session.user_id)
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account unavailable")

    # Rotate
    new_raw, new_hash = generate_refresh_token()
    session.refresh_token_hash = new_hash
    session.last_seen_at = datetime.now(timezone.utc)
    db.flush()

    tokens = _build_token_response(user, new_raw)
    db.commit()
    return tokens


def logout(db: Session, refresh_token: str) -> None:
    token_hash = hash_refresh_token(refresh_token)
    session = db.scalar(select(DeviceSession).where(DeviceSession.refresh_token_hash == token_hash))
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()


def revoke_session(db: Session, user_id: str, session_id: str) -> None:
    session = db.scalar(
        select(DeviceSession).where(DeviceSession.id == session_id, DeviceSession.user_id == user_id)
    )
    if session is not None:
        session.revoked_at = datetime.now(timezone.utc)
        db.commit()


def list_sessions(db: Session, user_id: str) -> list[DeviceSession]:
    return list(
        db.scalars(
            select(DeviceSession)
            .where(DeviceSession.user_id == user_id)
            .order_by(DeviceSession.last_seen_at.desc())
        ).all()
    )


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    if not verify_password(current_password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Current password is incorrect")
    user.password_hash = hash_password(new_password)
    db.commit()


def export_user_data(db: Session, user: User) -> dict:
    from app.models.tenancy import Business, BusinessMembership

    memberships = list(
        db.scalars(select(BusinessMembership).where(BusinessMembership.user_id == user.id)).all()
    )
    biz_list = []
    for m in memberships:
        b = db.get(Business, m.business_id)
        if b:
            biz_list.append({"id": b.id, "name": b.name, "role": m.role_key, "currency": b.currency_code})
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "phone": user.phone,
            "status": user.status,
            "full_name": user.profile.full_name if user.profile else "",
            "locale": user.profile.locale if user.profile else "en",
            "created_at": user.created_at.isoformat(),
        },
        "businesses": biz_list,
    }


def delete_account(db: Session, user: User, password: str) -> None:
    """Permanently delete personal credentials & anonymize user record (Apple 5.1.1(v) / Google Play Policy)."""
    from app.models.tenancy import BusinessMembership

    if not verify_password(password, user.password_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect password")

    now = datetime.now(timezone.utc)
    # Revoke all device sessions
    for s in db.scalars(select(DeviceSession).where(DeviceSession.user_id == user.id)).all():
        if s.revoked_at is None:
            s.revoked_at = now

    # Deactivate memberships
    for m in db.scalars(select(BusinessMembership).where(BusinessMembership.user_id == user.id)).all():
        m.status = "deleted"

    # Anonymize PII while preserving immutable financial/audit FK integrity
    user.email = None
    user.phone = None
    user.otp_code = None
    user.otp_expires_at = None
    user.status = "deleted"
    user.password_hash = hash_password(f"deleted-{user.id}-{now.timestamp()}")
    if user.profile:
        user.profile.full_name = "Deleted User"
        user.profile.avatar_url = None
    db.commit()


def _issue_tokens(
    db: Session,
    user: User,
    device_id: str,
    action: str,
    device_name: str | None = None,
    platform: str | None = None,
) -> tuple[TokenResponse, str | None]:
    """Issue tokens for (user, device). Reuses an existing session if present —
    a login from the same device rotates the refresh token instead of creating
    a second session (matches real mobile behaviour)."""
    raw, token_hash = generate_refresh_token()
    session = db.scalar(
        select(DeviceSession).where(
            DeviceSession.user_id == user.id,
            DeviceSession.device_id == device_id,
        )
    )
    if session is None:
        db.add(
            DeviceSession(
                user_id=user.id,
                device_id=device_id,
                device_name=device_name,
                platform=platform,
                refresh_token_hash=token_hash,
            )
        )
    else:
        session.refresh_token_hash = token_hash
        session.revoked_at = None
        session.last_seen_at = datetime.now(timezone.utc)
        if device_name:
            session.device_name = device_name
        if platform:
            session.platform = platform
    db.flush()
    return _build_token_response(user, raw), None


def _build_token_response(user: User, raw_refresh: str) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id),
        refresh_token=raw_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        user_id=user.id,
    )
