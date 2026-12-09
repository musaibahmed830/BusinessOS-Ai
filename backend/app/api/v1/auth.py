"""Auth endpoints (SRS §10.1)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.tenancy import User
from app.schemas.auth import (
    ChangePasswordRequest,
    DeleteAccountRequest,
    DeviceSessionRead,
    LoginRequest,
    OtpRequiredResponse,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    VerifyRequest,
    VerifyResponse,
)
from app.schemas.common import Envelope
from app.services import auth as auth_service
from app.services.audit import write_audit

router = APIRouter(prefix="/auth", tags=["auth"])
settings = get_settings()


@router.post("/register", response_model=Envelope[OtpRequiredResponse], status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> Envelope[OtpRequiredResponse]:
    user = auth_service.register(db, payload)
    dev_otp = user.otp_code if settings.dev_otp_echo else None
    return Envelope(data=OtpRequiredResponse(message="Verification code sent", dev_otp=dev_otp))


@router.post("/verify", response_model=Envelope[VerifyResponse])
def verify(payload: VerifyRequest, db: Session = Depends(get_db)) -> Envelope[VerifyResponse]:
    tokens, _ = auth_service.verify(db, payload)
    return Envelope(data=VerifyResponse(ok=True, token=tokens))


@router.post("/login", response_model=Envelope[TokenResponse])
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> Envelope[TokenResponse]:
    tokens = auth_service.login(db, payload)
    user = db.get(User, tokens.user_id)
    write_audit(
        db,
        action="auth.login",
        business_id=None,
        actor_user_id=tokens.user_id,
        entity_type="user",
        entity_id=tokens.user_id,
        after={"identifier": payload.identifier},
        ip_address=request.client.host if request.client else None,
    )
    return Envelope(data=tokens)


@router.post("/refresh", response_model=Envelope[TokenResponse])
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> Envelope[TokenResponse]:
    tokens = auth_service.refresh(db, payload.refresh_token)
    return Envelope(data=tokens)


@router.post("/logout", response_model=Envelope[dict])
def logout(payload: RefreshRequest, db: Session = Depends(get_db)) -> Envelope[dict]:
    auth_service.logout(db, payload.refresh_token)
    return Envelope(data={"ok": True})


@router.get("/sessions", response_model=Envelope[list[DeviceSessionRead]])
def sessions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[list[DeviceSessionRead]]:
    rows = auth_service.list_sessions(db, user.id)
    return Envelope(
        data=[
            DeviceSessionRead(
                id=s.id,
                device_id=s.device_id,
                device_name=s.device_name,
                platform=s.platform,
                last_seen_at=s.last_seen_at.isoformat(),
                revoked_at=s.revoked_at.isoformat() if s.revoked_at else None,
            )
            for s in rows
        ]
    )


@router.post("/sessions/{session_id}/revoke", response_model=Envelope[dict])
def revoke_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[dict]:
    auth_service.revoke_session(db, user.id, session_id)
    return Envelope(data={"ok": True})


@router.post("/change-password", response_model=Envelope[dict])
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[dict]:
    auth_service.change_password(db, user, payload.current_password, payload.new_password)
    return Envelope(data={"ok": True})


@router.get("/export-data", response_model=Envelope[dict])
def export_my_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[dict]:
    return Envelope(data=auth_service.export_user_data(db, user))


@router.post("/delete-account", response_model=Envelope[dict])
def delete_account(
    payload: DeleteAccountRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Envelope[dict]:
    user_id = user.id
    auth_service.delete_account(db, user, payload.password)
    write_audit(
        db,
        action="auth.delete_account",
        business_id=None,
        actor_user_id=user_id,
        entity_type="user",
        entity_id=user_id,
        after={"reason": payload.reason or "user_requested"},
    )
    return Envelope(data={"deleted": True})
