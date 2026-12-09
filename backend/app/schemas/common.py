"""Shared response envelopes & common schemas (SRS §10.1).

Consistent response envelope: { data, meta } / { error }.
Correlation/request IDs and pagination meta included.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class PaginationMeta(BaseModel):
    next_cursor: str | None = None
    limit: int | None = None


class Envelope(BaseModel, Generic[T]):
    data: T
    meta: dict[str, Any] = Field(default_factory=dict)


class ErrorDetail(BaseModel):
    code: str
    message: str
    field_errors: list[dict[str, str]] | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorDetail


class UserMe(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str | None = None
    phone: str | None = None
    full_name: str
    locale: str
    status: str
    mfa_enabled: bool


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str | None = None
    actor_user_id: str | None = None
    action: str
    entity_type: str | None = None
    entity_id: str | None = None
    before_summary: str | None = None
    after_summary: str | None = None
    created_at: datetime
