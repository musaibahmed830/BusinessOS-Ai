"""Idempotency service — prevents duplicate mutations on mobile retries (SRS §10.1, §15.3)."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.sales import IdempotencyRecord


def compute_request_hash(payload: Any) -> str:
    canonical = json.dumps(jsonable_encoder(payload), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_idempotency(
    db: Session,
    *,
    business_id: str,
    endpoint: str,
    idempotency_key: str | None,
    payload: Any,
) -> dict[str, Any] | None:
    """Return cached envelope dict if this key already completed with the same payload."""
    if not idempotency_key:
        return None
    req_hash = compute_request_hash(payload)
    existing = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.business_id == business_id,
            IdempotencyRecord.endpoint == endpoint,
            IdempotencyRecord.idempotency_key == idempotency_key,
        )
    )
    if existing is None:
        return None
    if existing.request_hash != req_hash:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Idempotency-Key reused with a different request payload",
        )
    return json.loads(existing.response_body)


def save_idempotency(
    db: Session,
    *,
    business_id: str,
    user_id: str | None,
    endpoint: str,
    idempotency_key: str | None,
    payload: Any,
    status_code: int,
    envelope: Any,
) -> None:
    if not idempotency_key:
        return
    record = IdempotencyRecord(
        business_id=business_id,
        user_id=user_id,
        endpoint=endpoint,
        idempotency_key=idempotency_key,
        request_hash=compute_request_hash(payload),
        status_code=status_code,
        response_body=json.dumps(jsonable_encoder(envelope)),
    )
    db.add(record)
    db.commit()
