"""Inventory & warehouse stock ledger service — Phase 2 (SRS §4.5, §15.3)."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.catalogue import Product
from app.models.inventory import StockBalance, StockLedger, StockTransfer, StockTransferLine
from app.models.tenancy import Warehouse
from app.schemas.phase2 import (
    StockAdjustmentRequest,
    StockBalanceRead,
    StockReceiveRequest,
    StockTransferCreate,
)
from app.services.audit import write_audit


def _get_warehouse(db: Session, business_id: str, warehouse_id: str) -> Warehouse:
    wh = db.scalar(
        select(Warehouse).where(Warehouse.id == warehouse_id, Warehouse.business_id == business_id)
    )
    if wh is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Warehouse not found")
    return wh


def _get_product(db: Session, business_id: str, product_id: str) -> Product:
    prod = db.scalar(
        select(Product).where(Product.id == product_id, Product.business_id == business_id)
    )
    if prod is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Product not found")
    return prod


def record_movement(
    db: Session,
    *,
    business_id: str,
    warehouse_id: str,
    product: Product,
    movement_type: str,
    quantity_delta: Decimal,
    unit_cost: Decimal | None = None,
    reference_type: str | None = None,
    reference_id: str | None = None,
    reason_code: str | None = None,
    notes: str | None = None,
    actor_user_id: str | None = None,
    allow_negative: bool = False,
) -> StockLedger | None:
    """Atomically append a StockLedger entry and update StockBalance."""
    if not product.track_stock:
        return None

    balance = db.scalar(
        select(StockBalance).where(
            StockBalance.business_id == business_id,
            StockBalance.warehouse_id == warehouse_id,
            StockBalance.product_id == product.id,
        )
    )
    current_qty = Decimal(balance.quantity) if balance is not None else Decimal("0.0000")
    new_qty = current_qty + quantity_delta

    if new_qty < Decimal("0") and not allow_negative:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Insufficient stock for {product.name} (available: {current_qty}, requested change: {quantity_delta})",
        )

    if balance is None:
        balance = StockBalance(
            business_id=business_id,
            warehouse_id=warehouse_id,
            product_id=product.id,
            quantity=new_qty,
        )
        db.add(balance)
    else:
        balance.quantity = new_qty

    entry = StockLedger(
        business_id=business_id,
        warehouse_id=warehouse_id,
        product_id=product.id,
        movement_type=movement_type,
        quantity_delta=quantity_delta,
        balance_after=new_qty,
        unit_cost=unit_cost if unit_cost is not None else Decimal(product.cost_price),
        reference_type=reference_type,
        reference_id=reference_id,
        reason_code=reason_code,
        notes=notes,
        created_by=actor_user_id,
    )
    db.add(entry)
    db.flush()
    return entry


def list_stock_balances(
    db: Session,
    business_id: str,
    warehouse_id: str | None = None,
    low_stock_only: bool = False,
) -> list[StockBalanceRead]:
    stmt = (
        select(StockBalance, Warehouse, Product)
        .join(Warehouse, Warehouse.id == StockBalance.warehouse_id)
        .join(Product, Product.id == StockBalance.product_id)
        .where(StockBalance.business_id == business_id)
    )
    if warehouse_id:
        stmt = stmt.where(StockBalance.warehouse_id == warehouse_id)
    rows = db.execute(stmt.order_by(Product.name)).all()
    out: list[StockBalanceRead] = []
    for bal, wh, prod in rows:
        is_low = prod.track_stock and Decimal(bal.quantity) <= Decimal(prod.reorder_level)
        if low_stock_only and not is_low:
            continue
        out.append(
            StockBalanceRead(
                id=bal.id,
                business_id=bal.business_id,
                warehouse_id=wh.id,
                warehouse_name=wh.name,
                product_id=prod.id,
                product_name=prod.name,
                sku=prod.sku,
                quantity=Decimal(bal.quantity),
                reorder_level=Decimal(prod.reorder_level),
                is_low_stock=is_low,
                updated_at=bal.updated_at,
            )
        )
    return out


def list_ledger(
    db: Session,
    business_id: str,
    warehouse_id: str | None = None,
    product_id: str | None = None,
) -> list[StockLedger]:
    stmt = select(StockLedger).where(StockLedger.business_id == business_id)
    if warehouse_id:
        stmt = stmt.where(StockLedger.warehouse_id == warehouse_id)
    if product_id:
        stmt = stmt.where(StockLedger.product_id == product_id)
    return list(db.scalars(stmt.order_by(StockLedger.created_at.desc()).limit(200)).all())


def receive_stock(
    db: Session, business_id: str, actor_user_id: str, payload: StockReceiveRequest
) -> list[StockLedger]:
    _get_warehouse(db, business_id, payload.warehouse_id)
    entries: list[StockLedger] = []
    for item in payload.items:
        prod = _get_product(db, business_id, item.product_id)
        if not prod.track_stock:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Cannot receive stock for non-stocked item '{prod.name}'",
            )
        entry = record_movement(
            db,
            business_id=business_id,
            warehouse_id=payload.warehouse_id,
            product=prod,
            movement_type="receive",
            quantity_delta=item.quantity,
            unit_cost=item.unit_cost,
            reference_type="stock_receive",
            notes=payload.notes,
            actor_user_id=actor_user_id,
        )
        if entry is not None:
            entries.append(entry)
    write_audit(
        db,
        action="inventory.receive",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="warehouse",
        entity_id=payload.warehouse_id,
        after={"item_count": len(entries), "notes": payload.notes},
        commit=False,
    )
    db.commit()
    return entries


def adjust_stock(
    db: Session,
    business_id: str,
    actor_user_id: str,
    payload: StockAdjustmentRequest,
    can_override_negative: bool,
) -> StockLedger:
    if payload.quantity_delta == Decimal("0"):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "quantity_delta cannot be zero")
    _get_warehouse(db, business_id, payload.warehouse_id)
    prod = _get_product(db, business_id, payload.product_id)
    if not prod.track_stock:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot adjust non-stocked item")
    if payload.allow_negative and not can_override_negative:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Missing permission inventory.approve for negative stock override",
        )
    entry = record_movement(
        db,
        business_id=business_id,
        warehouse_id=payload.warehouse_id,
        product=prod,
        movement_type="adjustment",
        quantity_delta=payload.quantity_delta,
        reference_type="stock_adjustment",
        reason_code=payload.reason_code,
        notes=payload.notes,
        actor_user_id=actor_user_id,
        allow_negative=payload.allow_negative and can_override_negative,
    )
    assert entry is not None
    write_audit(
        db,
        action="inventory.adjustment",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="product",
        entity_id=prod.id,
        after={
            "warehouse_id": payload.warehouse_id,
            "quantity_delta": str(payload.quantity_delta),
            "reason_code": payload.reason_code,
        },
        commit=False,
    )
    db.commit()
    db.refresh(entry)
    return entry


def list_transfers(db: Session, business_id: str) -> list[StockTransfer]:
    return list(
        db.scalars(
            select(StockTransfer)
            .where(StockTransfer.business_id == business_id)
            .order_by(StockTransfer.created_at.desc())
        ).all()
    )


def create_transfer(
    db: Session, business_id: str, actor_user_id: str, payload: StockTransferCreate
) -> StockTransfer:
    """Create transfer in_transit: deducts source immediately; destination waits for receive (§15.3)."""
    if payload.from_warehouse_id == payload.to_warehouse_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Source and destination warehouses must differ")
    _get_warehouse(db, business_id, payload.from_warehouse_id)
    _get_warehouse(db, business_id, payload.to_warehouse_id)

    transfer = StockTransfer(
        business_id=business_id,
        from_warehouse_id=payload.from_warehouse_id,
        to_warehouse_id=payload.to_warehouse_id,
        status="in_transit",
        notes=payload.notes,
        created_by=actor_user_id,
    )
    db.add(transfer)
    db.flush()

    for line in payload.lines:
        prod = _get_product(db, business_id, line.product_id)
        if not prod.track_stock:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Cannot transfer non-stocked item '{prod.name}'")
        db.add(
            StockTransferLine(
                transfer_id=transfer.id,
                product_id=prod.id,
                quantity=line.quantity,
            )
        )
        record_movement(
            db,
            business_id=business_id,
            warehouse_id=payload.from_warehouse_id,
            product=prod,
            movement_type="transfer_out",
            quantity_delta=-line.quantity,
            reference_type="stock_transfer",
            reference_id=transfer.id,
            notes=payload.notes,
            actor_user_id=actor_user_id,
        )

    write_audit(
        db,
        action="inventory.transfer.dispatch",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="stock_transfer",
        entity_id=transfer.id,
        after={
            "from_warehouse_id": payload.from_warehouse_id,
            "to_warehouse_id": payload.to_warehouse_id,
            "status": "in_transit",
        },
        commit=False,
    )
    db.commit()
    db.refresh(transfer)
    return transfer


def receive_transfer(
    db: Session, business_id: str, actor_user_id: str, transfer_id: str
) -> StockTransfer:
    transfer = db.scalar(
        select(StockTransfer).where(
            StockTransfer.id == transfer_id, StockTransfer.business_id == business_id
        )
    )
    if transfer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transfer not found")
    if transfer.status == "received":
        raise HTTPException(status.HTTP_409_CONFLICT, "Transfer has already been received")

    for line in transfer.lines:
        prod = _get_product(db, business_id, line.product_id)
        record_movement(
            db,
            business_id=business_id,
            warehouse_id=transfer.to_warehouse_id,
            product=prod,
            movement_type="transfer_in",
            quantity_delta=Decimal(line.quantity),
            reference_type="stock_transfer",
            reference_id=transfer.id,
            actor_user_id=actor_user_id,
        )

    transfer.status = "received"
    transfer.received_by = actor_user_id
    transfer.received_at = datetime.now(timezone.utc)

    write_audit(
        db,
        action="inventory.transfer.receive",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="stock_transfer",
        entity_id=transfer.id,
        before={"status": "in_transit"},
        after={"status": "received"},
        commit=False,
    )
    db.commit()
    db.refresh(transfer)
    return transfer
