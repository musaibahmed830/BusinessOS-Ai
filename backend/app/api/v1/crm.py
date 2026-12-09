"""CRM Leads, Interactions & Customer Timeline endpoints — Phase 5 (SRS §4.7)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase5 import (
    CRMInteractionCreate,
    CRMInteractionRead,
    LeadCreate,
    LeadRead,
    LeadUpdate,
)
from app.services import crm as crm_service

router = APIRouter(prefix="/crm", tags=["crm"])


@router.get("/leads", response_model=Envelope[list[LeadRead]])
def list_leads(
    stage: str | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[LeadRead]]:
    scope.require_permission("crm.view")
    rows = crm_service.list_leads(db, scope.business_id, stage=stage)
    return Envelope(data=[LeadRead.model_validate(r) for r in rows])


@router.post("/leads", response_model=Envelope[LeadRead], status_code=status.HTTP_201_CREATED)
def create_lead(
    payload: LeadCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[LeadRead]:
    scope.require_permission("crm.create")
    lead = crm_service.create_lead(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=LeadRead.model_validate(lead))


@router.patch("/leads/{lead_id}", response_model=Envelope[LeadRead])
def update_lead(
    lead_id: str,
    payload: LeadUpdate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[LeadRead]:
    scope.require_permission("crm.edit")
    lead = crm_service.update_lead(db, scope.business_id, scope.user.id, lead_id, payload)
    return Envelope(data=LeadRead.model_validate(lead))


@router.post("/leads/{lead_id}/convert", response_model=Envelope[LeadRead])
def convert_lead(
    lead_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[LeadRead]:
    scope.require_permission("crm.create")
    lead = crm_service.convert_lead_to_customer(db, scope.business_id, scope.user.id, lead_id)
    return Envelope(data=LeadRead.model_validate(lead))


@router.get("/interactions", response_model=Envelope[list[CRMInteractionRead]])
def list_interactions(
    lead_id: str | None = Query(default=None),
    customer_id: str | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[CRMInteractionRead]]:
    scope.require_permission("crm.view")
    rows = crm_service.list_interactions(db, scope.business_id, lead_id=lead_id, customer_id=customer_id)
    return Envelope(data=[CRMInteractionRead.model_validate(r) for r in rows])


@router.post("/interactions", response_model=Envelope[CRMInteractionRead], status_code=status.HTTP_201_CREATED)
def create_interaction(
    payload: CRMInteractionCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[CRMInteractionRead]:
    scope.require_permission("crm.create")
    item = crm_service.create_interaction(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=CRMInteractionRead.model_validate(item))


@router.get("/customers/{customer_id}/timeline", response_model=Envelope[list[dict]])
def customer_timeline(
    customer_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[dict]]:
    scope.require_permission("crm.view")
    return Envelope(data=crm_service.get_customer_timeline(db, scope.business_id, customer_id))
