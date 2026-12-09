"""Sales, POS, payments, returns & dashboard endpoints — Phase 2 (SRS §4.2, §4.3, §10.1, §15.3)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase2 import (
    AddPaymentRequest,
    DashboardSummaryRead,
    SalesInvoiceCreate,
    SalesInvoiceRead,
    SalesReturnCreate,
    SalesReturnRead,
)
from app.services import sales as sales_service
from app.services.idempotency import check_idempotency, save_idempotency

router = APIRouter(tags=["sales-dashboard"])


@router.get("/sales/invoices", response_model=Envelope[list[SalesInvoiceRead]])
def list_invoices(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[SalesInvoiceRead]]:
    scope.require_permission("sales.view")
    invoices = sales_service.list_invoices(db, scope.business_id)
    return Envelope(data=[SalesInvoiceRead.model_validate(i) for i in invoices])


@router.post("/sales/invoices", response_model=Envelope[SalesInvoiceRead], status_code=status.HTTP_201_CREATED)
def create_invoice(
    payload: SalesInvoiceCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("sales.create")
    endpoint = "POST /v1/sales/invoices"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    invoice = sales_service.create_invoice(
        db,
        business_id=scope.business_id,
        actor_user_id=scope.user.id,
        payload=payload,
        can_override_negative=scope.has_permission("inventory.approve"),
    )
    envelope = jsonable_encoder(Envelope(data=SalesInvoiceRead.model_validate(invoice)))
    save_idempotency(
        db,
        business_id=scope.business_id,
        user_id=scope.user.id,
        endpoint=endpoint,
        idempotency_key=idempotency_key,
        payload=payload,
        status_code=status.HTTP_201_CREATED,
        envelope=envelope,
    )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=envelope)


@router.get("/sales/invoices/{invoice_id}", response_model=Envelope[SalesInvoiceRead])
def get_invoice(
    invoice_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[SalesInvoiceRead]:
    scope.require_permission("sales.view")
    invoice = sales_service.get_invoice(db, scope.business_id, invoice_id)
    return Envelope(data=SalesInvoiceRead.model_validate(invoice))


@router.post("/sales/invoices/{invoice_id}/payments", response_model=Envelope[SalesInvoiceRead])
def add_payment(
    invoice_id: str,
    payload: AddPaymentRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("sales.create")
    endpoint = f"POST /v1/sales/invoices/{invoice_id}/payments"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_200_OK, content=cached)

    invoice = sales_service.add_payment(
        db,
        business_id=scope.business_id,
        actor_user_id=scope.user.id,
        invoice_id=invoice_id,
        payload=payload,
    )
    envelope = jsonable_encoder(Envelope(data=SalesInvoiceRead.model_validate(invoice)))
    save_idempotency(
        db,
        business_id=scope.business_id,
        user_id=scope.user.id,
        endpoint=endpoint,
        idempotency_key=idempotency_key,
        payload=payload,
        status_code=status.HTTP_200_OK,
        envelope=envelope,
    )
    return JSONResponse(status_code=status.HTTP_200_OK, content=envelope)


@router.post(
    "/sales/invoices/{invoice_id}/returns",
    response_model=Envelope[SalesReturnRead],
    status_code=status.HTTP_201_CREATED,
)
def create_return(
    invoice_id: str,
    payload: SalesReturnCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("sales.approve")
    endpoint = f"POST /v1/sales/invoices/{invoice_id}/returns"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    ret = sales_service.create_return(
        db,
        business_id=scope.business_id,
        actor_user_id=scope.user.id,
        invoice_id=invoice_id,
        payload=payload,
    )
    envelope = jsonable_encoder(Envelope(data=SalesReturnRead.model_validate(ret)))
    save_idempotency(
        db,
        business_id=scope.business_id,
        user_id=scope.user.id,
        endpoint=endpoint,
        idempotency_key=idempotency_key,
        payload=payload,
        status_code=status.HTTP_201_CREATED,
        envelope=envelope,
    )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=envelope)


class VoidInvoiceRequest(BaseModel):
    reason: str = Field(default="Customer cancelled", min_length=2, max_length=255)


@router.post("/sales/invoices/{invoice_id}/void", response_model=Envelope[SalesInvoiceRead])
def void_invoice(
    invoice_id: str,
    payload: VoidInvoiceRequest | None = None,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[SalesInvoiceRead]:
    scope.require_permission("sales.approve")
    inv = sales_service.void_invoice(
        db,
        business_id=scope.business_id,
        actor_user_id=scope.user.id,
        invoice_id=invoice_id,
        reason=payload.reason if payload else "Voided",
    )
    return Envelope(data=SalesInvoiceRead.model_validate(inv))


@router.get("/dashboard/summary", response_model=Envelope[DashboardSummaryRead])
def dashboard_summary(
    range: Literal["all", "today", "week", "month"] = Query(default="all"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[DashboardSummaryRead]:
    scope.require_permission("dashboard.view")
    summary = sales_service.get_dashboard_summary(db, scope.business_id, date_range=range)
    return Envelope(data=summary)
