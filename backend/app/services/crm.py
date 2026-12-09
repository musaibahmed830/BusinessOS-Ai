"""CRM Leads, Interactions & Customer Timeline service — Phase 5 (SRS §4.7)."""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalogue import Customer
from app.models.crm import CRMInteraction, Lead
from app.models.sales import SalesInvoice
from app.schemas.phase2 import CustomerCreate
from app.schemas.phase5 import CRMInteractionCreate, LeadCreate, LeadUpdate
from app.services import catalogue as catalogue_service
from app.services.audit import write_audit


def list_leads(db: Session, business_id: str, stage: str | None = None) -> list[Lead]:
    stmt = select(Lead).where(Lead.business_id == business_id)
    if stage:
        stmt = stmt.where(Lead.stage == stage)
    return list(db.scalars(stmt.order_by(Lead.created_at.desc())).all())


def create_lead(db: Session, business_id: str, actor_user_id: str, payload: LeadCreate) -> Lead:
    lead = Lead(
        business_id=business_id,
        title=payload.title.strip(),
        contact_name=payload.contact_name.strip(),
        phone=payload.phone,
        email=str(payload.email) if payload.email else None,
        source=payload.source,
        stage=payload.stage,
        expected_value=payload.expected_value,
        next_follow_up_at=payload.next_follow_up_at,
        consent_marketing=payload.consent_marketing,
        notes=payload.notes,
        created_by=actor_user_id,
    )
    db.add(lead)
    db.flush()
    write_audit(
        db,
        action="crm.lead.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="lead",
        entity_id=lead.id,
        after={"title": lead.title, "stage": lead.stage},
        commit=False,
    )
    db.commit()
    db.refresh(lead)
    return lead


def update_lead(db: Session, business_id: str, actor_user_id: str, lead_id: str, payload: LeadUpdate) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.business_id == business_id))
    if lead is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(lead, k, v)
    db.commit()
    db.refresh(lead)
    return lead


def convert_lead_to_customer(db: Session, business_id: str, actor_user_id: str, lead_id: str) -> Lead:
    lead = db.scalar(select(Lead).where(Lead.id == lead_id, Lead.business_id == business_id))
    if lead is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lead not found")
    if not lead.customer_id:
        cust = catalogue_service.create_customer(
            db,
            business_id,
            actor_user_id,
            CustomerCreate(name=lead.contact_name, phone=lead.phone, email=lead.email, notes=f"Converted from lead: {lead.title}"),
        )
        lead.customer_id = cust.id
    lead.stage = "won"
    db.commit()
    db.refresh(lead)
    return lead


def list_interactions(
    db: Session, business_id: str, lead_id: str | None = None, customer_id: str | None = None
) -> list[CRMInteraction]:
    stmt = select(CRMInteraction).where(CRMInteraction.business_id == business_id)
    if lead_id:
        stmt = stmt.where(CRMInteraction.lead_id == lead_id)
    if customer_id:
        stmt = stmt.where(CRMInteraction.customer_id == customer_id)
    return list(db.scalars(stmt.order_by(CRMInteraction.created_at.desc())).all())


def create_interaction(
    db: Session, business_id: str, actor_user_id: str, payload: CRMInteractionCreate
) -> CRMInteraction:
    if not payload.lead_id and not payload.customer_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "lead_id or customer_id is required")
    item = CRMInteraction(
        business_id=business_id,
        lead_id=payload.lead_id,
        customer_id=payload.customer_id,
        interaction_type=payload.interaction_type,
        summary=payload.summary.strip(),
        outcome=payload.outcome,
        follow_up_at=payload.follow_up_at,
        created_by=actor_user_id,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def get_customer_timeline(db: Session, business_id: str, customer_id: str) -> list[dict]:
    cust = db.scalar(select(Customer).where(Customer.id == customer_id, Customer.business_id == business_id))
    if cust is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")

    events: list[dict] = []
    for inv in db.scalars(
        select(SalesInvoice).where(SalesInvoice.business_id == business_id, SalesInvoice.customer_id == customer_id)
    ).all():
        events.append(
            {
                "kind": "invoice",
                "title": f"{inv.invoice_number} ({inv.status})",
                "subtitle": f"Total: {inv.total} · Due: {inv.balance_due}",
                "timestamp": inv.created_at.isoformat(),
            }
        )
    for inter in list_interactions(db, business_id, customer_id=customer_id):
        events.append(
            {
                "kind": inter.interaction_type,
                "title": inter.interaction_type.title(),
                "subtitle": inter.summary,
                "timestamp": inter.created_at.isoformat(),
            }
        )
    events.sort(key=lambda e: e["timestamp"], reverse=True)
    return events
