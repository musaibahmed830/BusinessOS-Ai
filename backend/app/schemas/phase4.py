"""Pydantic schemas for Phase 4 — AI Voice Assistant, Transcripts, Drafts & Tool Logs."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AICommandRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    raw_transcript: str | None = Field(default=None, max_length=2000)
    conversation_id: str | None = None
    language: Literal["en", "ur", "roman_ur"] = "en"
    confidence: Decimal = Field(default=Decimal("1.0"), ge=Decimal("0"), le=Decimal("1"))
    stt_provider: str = Field(default="text", max_length=40)
    retain_audio: bool = False


class ClarificationOption(BaseModel):
    id: str
    label: str
    field: str
    value: Any


class AIActionDraftRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    intent_class: str
    action_type: str
    status: str
    payload: dict[str, Any] = Field(default_factory=dict)
    summary_text: str
    clarification_question: str | None = None
    clarification_options: list[ClarificationOption] = Field(default_factory=list)
    confidence: Decimal
    requires_confirmation: bool
    result_entity_type: str | None = None
    result_entity_id: str | None = None
    created_at: datetime


class AIDraftUpdateRequest(BaseModel):
    payload_updates: dict[str, Any] = Field(default_factory=dict)
    action_type: str | None = None


class AIMessageRead(BaseModel):
    id: str
    role: str
    content: str
    intent_class: str | None = None
    draft: AIActionDraftRead | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AICommandResponse(BaseModel):
    conversation_id: str
    user_message: AIMessageRead
    assistant_message: AIMessageRead


class AIConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    language: str
    retain_audio: bool
    created_at: datetime
    updated_at: datetime


class ToolExecutionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    draft_id: str | None = None
    model_version: str
    tool_name: str
    arguments_json: str
    validation_result: str
    outcome: str
    error_message: str | None = None
    created_at: datetime
