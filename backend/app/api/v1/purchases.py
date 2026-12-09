"""Purchases & Suppliers API endpoints — Phase 5 (SRS §4.4, §10.1)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase5 import (
    POReceiveRequest,
    PurchaseOrderCreate,
    PurchaseOrderRead,
    SupplierBillCreate,
    SupplierBillRead,
    SupplierCreate,
    SupplierPayablesReport,
    SupplierPaymentCreate,
    SupplierRead,
)
from app.services import purchases as purchase_service

router = APIRouter(prefix="/purchases", tags=["purchases"])


@router.get("/suppliers", response_model=Envelope[list[SupplierRead]])
def list_suppliers(
    q: str | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[SupplierRead]]:
    scope.require_permission("purchase.view")
    rows = purchase_service.list_suppliers(db, scope.business_id, query=q)
    return Envelope(data=[SupplierRead.model_validate(r) for r in rows])


@router.post("/suppliers", response_model=Envelope[SupplierRead], status_code=status.HTTP_201_CREATED)
def create_supplier(
    payload: SupplierCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[SupplierRead]:
    scope.require_permission("purchase.create")
    sup = purchase_service.create_supplier(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=SupplierRead.model_validate(sup))


@router.get("/orders", response_model=Envelope[list[PurchaseOrderRead]])
def list_orders(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[PurchaseOrderRead]]:
    scope.require_permission("purchase.view")
    rows = purchase_service.list_purchase_orders(db, scope.business_id)
    return Envelope(data=[PurchaseOrderRead.model_validate(r) for r in rows])


@router.post("/orders", response_model=Envelope[PurchaseOrderRead], status_code=status.HTTP_201_CREATED)
def create_order(
    payload: PurchaseOrderCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[PurchaseOrderRead]:
    scope.require_permission("purchase.create")
    po = purchase_service.create_purchase_order(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=PurchaseOrderRead.model_validate(po))


@router.post("/orders/{po_id}/approve", response_model=Envelope[PurchaseOrderRead])
def approve_order(
    po_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[PurchaseOrderRead]:
    scope.require_permission("purchase.approve")
    po = purchase_service.approve_purchase_order(db, scope.business_id, scope.user.id, po_id)
    return Envelope(data=PurchaseOrderRead.model_validate(po))


@router.post("/orders/{po_id}/receive", response_model=Envelope[PurchaseOrderRead])
def receive_order(
    po_id: str,
    payload: POReceiveRequest | None = None,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[PurchaseOrderRead]:
    scope.require_permission("purchase.create")
    po = purchase_service.receive_purchase_order(db, scope.business_id, scope.user.id, po_id, payload)
    return Envelope(data=PurchaseOrderRead.model_validate(po))


@router.post("/orders/{po_id}/cancel", response_model=Envelope[PurchaseOrderRead])
def cancel_order(
    po_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[PurchaseOrderRead]:
    scope.require_permission("purchase.edit")
    po = purchase_service.cancel_purchase_order(db, scope.business_id, scope.user.id, po_id)
    return Envelope(data=PurchaseOrderRead.model_validate(po))


@router.get("/bills", response_model=Envelope[list[SupplierBillRead]])
def list_bills(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[SupplierBillRead]]:
    scope.require_permission("purchase.view")
    rows = purchase_service.list_bills(db, scope.business_id)
    return Envelope(data=[SupplierBillRead.model_validate(r) for r in rows])


@router.post("/bills", response_model=Envelope[SupplierBillRead], status_code=status.HTTP_201_CREATED)
def create_bill(
    payload: SupplierBillCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[SupplierBillRead]:
    scope.require_permission("purchase.create")
    bill = purchase_service.create_bill(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=SupplierBillRead.model_validate(bill))


@router.post("/bills/{bill_id}/payments", response_model=Envelope[SupplierBillRead])
def pay_bill(
    bill_id: str,
    payload: SupplierPaymentCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[SupplierBillRead]:
    scope.require_permission("purchase.create")
    bill = purchase_service.pay_bill(db, scope.business_id, scope.user.id, bill_id, payload)
    return Envelope(data=SupplierBillRead.model_validate(bill))


@router.get("/payables", response_model=Envelope[SupplierPayablesReport])
def payables(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[SupplierPayablesReport]:
    scope.require_permission("purchase.view")
    return Envelope(data=purchase_service.get_payables_summary(db, scope.business_id))
