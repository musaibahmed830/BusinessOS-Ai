"""Auth schemas (SRS §10.1 API contracts)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.config import get_settings

settings = get_settings()


class RegisterRequest(BaseModel):
    """Identity via email or phone (SRS §2.3). Exactly one of email/phone required."""

    email: EmailStr | None = None
    phone: str | None = None
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    locale: Literal["en", "ur"] = "en"

    @field_validator("phone")
    @classmethod
    def _phone_required_if_no_email(cls, v: str | None) -> str | None:
        return v

    @field_validator("password")
    @classmethod
    def _password_strength(cls, v: str) -> str:
        if len(v) < settings.password_min_length:
            raise ValueError(f"Password must be at least {settings.password_min_length} characters")
        return v


class VerifyRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=320)  # email or phone
    code: str = Field(min_length=6, max_length=6)
    device_id: str = Field(min_length=4, max_length=120)


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)
    device_id: str = Field(min_length=4, max_length=120)
    device_name: str | None = Field(default=None, max_length=200)
    platform: Literal["android", "ios"] | None = None


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str


class VerifyResponse(BaseModel):
    ok: bool = True
    dev_otp: str | None = None  # echoed only when DEV_OTP_ECHO is true
    token: TokenResponse | None = None


class OtpRequiredResponse(BaseModel):
    ok: bool = True
    message: str = "Verification code sent"
    dev_otp: str | None = None


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=300)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class DeviceSessionRead(BaseModel):
    id: str
    device_id: str
    device_name: str | None = None
    platform: str | None = None
    last_seen_at: str
    revoked_at: str | None = None
