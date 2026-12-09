"""Tenancy schemas (SRS §10.1 API contracts)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

# ISO 4217 currency codes — a curated subset plus the common set.
_SUPPORTED_CURRENCIES = {
    "PKR", "USD", "EUR", "GBP", "AED", "SAR", "INR", "CNY", "JPY", "AUD", "CAD", "SAR",
}

_LANGUAGES = {"en", "ur", "ar", "hi", "pn", "bn"}


class BusinessCreate(BaseModel):
    """Business profile creation — validates country, currency, timezone, category (UC-01)."""

    name: str = Field(min_length=1, max_length=160)
    country: str = Field(min_length=2, max_length=2)
    currency_code: str = Field(min_length=3, max_length=3)
    timezone: str = Field(min_length=1, max_length=64)
    language: str = Field(default="en", max_length=10)
    contact_email: EmailStr | None = None
    contact_phone: str | None = None
    registration_number: str | None = None
    tax_number: str | None = None
    fiscal_year_start: str = Field(default="01-01", pattern=r"^\d{2}-\d{2}$")
    industry_keys: list[str] = Field(default_factory=list, max_length=10)
    create_branch: bool = True  # create a default head-office branch in the same step

    @field_validator("currency_code")
    @classmethod
    def _validate_currency(cls, v: str) -> str:
        v = v.upper()
        if v not in _SUPPORTED_CURRENCIES:
            raise ValueError("Unsupported currency code")
        return v

    @field_validator("language")
    @classmethod
    def _validate_language(cls, v: str) -> str:
        v = v.lower()
        if v not in _LANGUAGES:
            raise ValueError("Unsupported language")
        return v


class BusinessRead(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    name: str
    country: str
    currency_code: str
    timezone: str
    language: str
    plan: str
    status: str
    created_at: datetime


class BranchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=20)
    address: str | None = None
    is_head_office: bool = False


class BranchRead(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    business_id: str
    name: str
    code: str | None = None
    address: str | None = None
    is_head_office: bool


class WarehouseCreate(BaseModel):
    branch_id: str
    name: str = Field(min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=20)
    address: str | None = None


class WarehouseRead(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    business_id: str
    branch_id: str
    name: str
    code: str | None = None
    address: str | None = None


class IndustryActivate(BaseModel):
    industry_keys: list[str] = Field(min_length=1, max_length=10)


class InviteMemberRequest(BaseModel):
    email: EmailStr | None = None
    phone: str | None = None
    role_key: str = Field(min_length=1, max_length=40)
    branch_ids: list[str] = Field(default_factory=list)


class MemberRead(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    user_id: str
    business_id: str
    role_key: str
    status: str
    branch_scope: str | None = None
    created_at: datetime


class MeResponse(BaseModel):
    user: object
    active_business: BusinessRead | None = None
    permissions: list[str] = Field(default_factory=list)
    role_key: str | None = None
