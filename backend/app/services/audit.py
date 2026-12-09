"""Audit event helper — append-only, immutable-style (SRS §3.1)."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.models.audit import AuditEvent


def write_audit(
    db: Session,
    *,
    action: str,
    business_id: str | None = None,
    actor_user_id: str | None = None,
    device_session_id: str | None = None,
    entity_type: str | None = None,
    entity_id: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    ip_address: str | None = None,
    commit: bool = True,
) -> AuditEvent:
    event = AuditEvent(
        business_id=business_id,
        actor_user_id=actor_user_id,
        device_session_id=device_session_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        before_summary=json.dumps(before, default=str) if before else None,
        after_summary=json.dumps(after, default=str) if after else None,
        ip_address=ip_address,
    )
    db.add(event)
    if commit:
        db.commit()
    return event
