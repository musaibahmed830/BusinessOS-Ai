"""Inventory & warehouse endpoints — Phase 2 (SRS §4.5, §10.1, §15.3)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Query, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase2 import (
    StockAdjustmentRequest,
    StockBalanceRead,
    StockLedgerRead,
    StockReceiveRequest,
    StockTransferCreate,
    StockTransferRead,
)
from app.services import inventory as inventory_service
from app.services.idempotency import check_idempotency, save_idempotency

router = APIRouter(prefix="/inventory", tags=["inventory"])


@router.get("/stock", response_model=Envelope[list[StockBalanceRead]])
def list_stock(
    warehouse_id: str | None = Query(default=None),
    low_stock_only: bool = Query(default=False),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[StockBalanceRead]]:
    scope.require_permission("inventory.view")
    balances = inventory_service.list_stock_balances(
        db, scope.business_id, warehouse_id=warehouse_id, low_stock_only=low_stock_only
    )
    return Envelope(data=balances)


@router.get("/ledger", response_model=Envelope[list[StockLedgerRead]])
def list_ledger(
    warehouse_id: str | None = Query(default=None),
    product_id: str | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[StockLedgerRead]]:
    scope.require_permission("inventory.view")
    rows = inventory_service.list_ledger(
        db, scope.business_id, warehouse_id=warehouse_id, product_id=product_id
    )
    return Envelope(data=[StockLedgerRead.model_validate(r) for r in rows])


@router.post("/receiving", response_model=Envelope[list[StockLedgerRead]], status_code=status.HTTP_201_CREATED)
def receive_stock(
    payload: StockReceiveRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("inventory.create")
    endpoint = "POST /v1/inventory/receiving"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    entries = inventory_service.receive_stock(db, scope.business_id, scope.user.id, payload)
    envelope = jsonable_encoder(Envelope(data=[StockLedgerRead.model_validate(e) for e in entries]))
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


@router.post("/adjustments", response_model=Envelope[StockLedgerRead], status_code=status.HTTP_201_CREATED)
def adjust_stock(
    payload: StockAdjustmentRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("inventory.edit")
    if payload.reason_code == "write_off":
        scope.require_permission("inventory.approve")
    endpoint = "POST /v1/inventory/adjustments"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    entry = inventory_service.adjust_stock(
        db,
        scope.business_id,
        scope.user.id,
        payload,
        can_override_negative=scope.has_permission("inventory.approve"),
    )
    envelope = jsonable_encoder(Envelope(data=StockLedgerRead.model_validate(entry)))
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


@router.get("/transfers", response_model=Envelope[list[StockTransferRead]])
def list_transfers(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[StockTransferRead]]:
    scope.require_permission("inventory.view")
    transfers = inventory_service.list_transfers(db, scope.business_id)
    return Envelope(data=[StockTransferRead.model_validate(t) for t in transfers])


@router.post("/transfers", response_model=Envelope[StockTransferRead], status_code=status.HTTP_201_CREATED)
def create_transfer(
    payload: StockTransferCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("inventory.create")
    endpoint = "POST /v1/inventory/transfers"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    transfer = inventory_service.create_transfer(db, scope.business_id, scope.user.id, payload)
    envelope = jsonable_encoder(Envelope(data=StockTransferRead.model_validate(transfer)))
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


@router.post("/transfers/{transfer_id}/receive", response_model=Envelope[StockTransferRead])
def receive_transfer(
    transfer_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[StockTransferRead]:
    scope.require_permission("inventory.edit")
    transfer = inventory_service.receive_transfer(db, scope.business_id, scope.user.id, transfer_id)
    return Envelope(data=StockTransferRead.model_validate(transfer))
