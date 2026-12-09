"""AI Voice Assistant endpoints — Phase 4 (SRS §5, §10.1, Appendix A)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, UploadFile, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase4 import (
    AIActionDraftRead,
    AICommandRequest,
    AICommandResponse,
    AIConversationRead,
    AIDraftUpdateRequest,
    AIMessageRead,
    ToolExecutionRead,
)
from app.services import ai as ai_service
from app.services.ai_providers import get_stt_provider
from app.services.idempotency import check_idempotency, save_idempotency

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/conversations", response_model=Envelope[list[AIConversationRead]])
def list_conversations(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[AIConversationRead]]:
    rows = ai_service.list_conversations(db, scope)
    return Envelope(data=[AIConversationRead.model_validate(r) for r in rows])


@router.get("/conversations/{conversation_id}/messages", response_model=Envelope[list[AIMessageRead]])
def get_messages(
    conversation_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[AIMessageRead]]:
    return Envelope(data=ai_service.get_conversation_messages(db, scope, conversation_id))


@router.post("/transcribe", response_model=Envelope[dict])
async def transcribe_audio(
    file: UploadFile = File(...),
    language: str = Query(default="en"),
    scope: TenantScope = Depends(get_business_scope),
) -> Envelope[dict]:
    audio_bytes = await file.read()
    try:
        res = get_stt_provider().transcribe(audio_bytes, file.filename or "audio.wav", language)
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    return Envelope(
        data={
            "text": res.text,
            "language": res.language,
            "confidence": str(res.confidence),
            "provider": res.provider,
        }
    )


@router.post("/command", response_model=Envelope[AICommandResponse])
def command(
    payload: AICommandRequest,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[AICommandResponse]:
    res = ai_service.process_command(db, scope, payload)
    return Envelope(data=res)


@router.patch("/drafts/{draft_id}", response_model=Envelope[AIActionDraftRead])
def update_draft(
    draft_id: str,
    payload: AIDraftUpdateRequest,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[AIActionDraftRead]:
    draft = ai_service.update_draft(db, scope, draft_id, payload)
    return Envelope(data=ai_service._serialize_draft(draft))


@router.post("/drafts/{draft_id}/confirm", response_model=Envelope[AIActionDraftRead])
def confirm_draft(
    draft_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    endpoint = f"POST /v1/ai/drafts/{draft_id}/confirm"
    cached = check_idempotency(
        db,
        business_id=scope.business_id,
        endpoint=endpoint,
        idempotency_key=idempotency_key,
        payload={"draft_id": draft_id},
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_200_OK, content=cached)

    draft = ai_service.confirm_draft(db, scope, draft_id)
    envelope = jsonable_encoder(Envelope(data=ai_service._serialize_draft(draft)))
    save_idempotency(
        db,
        business_id=scope.business_id,
        user_id=scope.user.id,
        endpoint=endpoint,
        idempotency_key=idempotency_key,
        payload={"draft_id": draft_id},
        status_code=status.HTTP_200_OK,
        envelope=envelope,
    )
    return JSONResponse(status_code=status.HTTP_200_OK, content=envelope)


@router.post("/drafts/{draft_id}/cancel", response_model=Envelope[AIActionDraftRead])
def cancel_draft(
    draft_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[AIActionDraftRead]:
    draft = ai_service.cancel_draft(db, scope, draft_id)
    return Envelope(data=ai_service._serialize_draft(draft))


@router.get("/tool-executions", response_model=Envelope[list[ToolExecutionRead]])
def list_tool_executions(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[ToolExecutionRead]]:
    scope.require_permission("audit.view")
    rows = ai_service.list_tool_executions(db, scope)
    return Envelope(data=[ToolExecutionRead.model_validate(r) for r in rows])


@router.post("/messages/{message_id}/flag", response_model=Envelope[dict])
def flag_ai_message(
    message_id: str,
    payload: dict | None = None,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[dict]:
    """Allow users to flag/report an inaccurate or unsafe AI reply (App Store / Play Store AI policy)."""
    from app.services.audit import write_audit

    write_audit(
        db,
        action="ai.message.flag",
        business_id=scope.business_id,
        actor_user_id=scope.user.id,
        entity_type="ai_message",
        entity_id=message_id,
        after={"reason": (payload or {}).get("reason", "user_flagged")},
    )
    return Envelope(data={"flagged": True, "message_id": message_id})
