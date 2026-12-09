"""Purchases & Suppliers domain service — Phase 5 (SRS §4.4)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalogue import Product
from app.models.purchases import PurchaseOrder, PurchaseOrderLine, Supplier, SupplierBill, SupplierPayment
from app.models.tenancy import Branch, Business, Warehouse
from app.schemas.phase3 import JournalEntryCreate, JournalLineCreate
from app.schemas.phase5 import (
    POReceiveRequest,
    PurchaseOrderCreate,
    SupplierBillCreate,
    SupplierCreate,
    SupplierPayablesReport,
    SupplierPaymentCreate,
)
from app.services import finance as finance_service
from app.services import inventory as inventory_service
from app.services.audit import write_audit


def _resolve_warehouse(db: Session, business_id: str, warehouse_id: str | None) -> Warehouse:
    if warehouse_id:
        wh = db.scalar(select(Warehouse).where(Warehouse.id == warehouse_id, Warehouse.business_id == business_id))
        if wh is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Warehouse not found")
        return wh
    wh = db.scalar(select(Warehouse).where(Warehouse.business_id == business_id))
    if wh is not None:
        return wh
    branch = db.scalar(select(Branch).where(Branch.business_id == business_id))
    if branch is None:
        branch = Branch(business_id=business_id, name="Head Office", is_head_office=True)
        db.add(branch)
        db.flush()
    wh = Warehouse(business_id=business_id, branch_id=branch.id, name="Main Warehouse", code="MAIN")
    db.add(wh)
    db.flush()
    return wh


def list_suppliers(db: Session, business_id: str, query: str | None = None) -> list[Supplier]:
    stmt = select(Supplier).where(Supplier.business_id == business_id, Supplier.is_active.is_(True))
    if query:
        q = f"%{query.strip()}%"
        stmt = stmt.where(Supplier.name.ilike(q) | Supplier.phone.ilike(q))
    return list(db.scalars(stmt.order_by(Supplier.name)).all())


def create_supplier(db: Session, business_id: str, actor_user_id: str, payload: SupplierCreate) -> Supplier:
    sup = Supplier(
        business_id=business_id,
        name=payload.name.strip(),
        contact_name=payload.contact_name,
        phone=payload.phone,
        email=str(payload.email) if payload.email else None,
        address=payload.address,
        tax_number=payload.tax_number,
        payment_terms_days=payload.payment_terms_days,
        rating=payload.rating,
        notes=payload.notes,
    )
    db.add(sup)
    db.flush()
    write_audit(
        db,
        action="purchase.supplier.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="supplier",
        entity_id=sup.id,
        after={"name": sup.name},
        commit=False,
    )
    db.commit()
    db.refresh(sup)
    return sup


def list_purchase_orders(db: Session, business_id: str) -> list[PurchaseOrder]:
    return list(
        db.scalars(
            select(PurchaseOrder)
            .where(PurchaseOrder.business_id == business_id)
            .order_by(PurchaseOrder.created_at.desc())
        ).all()
    )


def create_purchase_order(
    db: Session, business_id: str, actor_user_id: str, payload: PurchaseOrderCreate
) -> PurchaseOrder:
    sup = db.scalar(select(Supplier).where(Supplier.id == payload.supplier_id, Supplier.business_id == business_id))
    if sup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found")
    wh = _resolve_warehouse(db, business_id, payload.warehouse_id)
    biz = db.get(Business, business_id)
    count = db.scalar(select(func.count(PurchaseOrder.id)).where(PurchaseOrder.business_id == business_id)) or 0
    order_date = payload.order_date or date.today()
    po_number = f"PO-{order_date.strftime('%Y%m%d')}-{int(count) + 1:04d}"

    po = PurchaseOrder(
        business_id=business_id,
        po_number=po_number,
        supplier_id=sup.id,
        warehouse_id=wh.id,
        status="draft",
        order_date=order_date,
        expected_date=payload.expected_date,
        currency_code=biz.currency_code if biz else "PKR",
        notes=payload.notes,
        created_by=actor_user_id,
    )
    subtotal = Decimal("0")
    tax_total = Decimal("0")
    for ln in payload.lines:
        prod = db.scalar(select(Product).where(Product.id == ln.product_id, Product.business_id == business_id))
        if prod is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Product {ln.product_id} not found")
        base = ln.quantity_ordered * ln.unit_cost
        tax = (base * ln.tax_rate / Decimal("100")).quantize(Decimal("0.0001"))
        line_total = base + tax
        subtotal += base
        tax_total += tax
        po.lines.append(
            PurchaseOrderLine(
                product_id=prod.id,
                description=ln.description or prod.name,
                quantity_ordered=ln.quantity_ordered,
                unit_cost=ln.unit_cost,
                tax_rate=ln.tax_rate,
                line_total=line_total,
            )
        )
    po.subtotal = subtotal
    po.tax_total = tax_total
    po.total = subtotal + tax_total
    db.add(po)
    db.flush()
    write_audit(
        db,
        action="purchase.order.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="purchase_order",
        entity_id=po.id,
        after={"po_number": po.po_number, "total": str(po.total)},
        commit=False,
    )
    db.commit()
    db.refresh(po)
    return po


def approve_purchase_order(db: Session, business_id: str, actor_user_id: str, po_id: str) -> PurchaseOrder:
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.business_id == business_id))
    if po is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Purchase order not found")
    if po.status != "draft":
        raise HTTPException(status.HTTP_409_CONFLICT, f"PO cannot be approved from '{po.status}'")
    po.status = "approved"
    po.approved_by = actor_user_id
    po.approved_at = datetime.now(timezone.utc)
    write_audit(
        db,
        action="purchase.order.approve",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="purchase_order",
        entity_id=po.id,
        commit=False,
    )
    db.commit()
    db.refresh(po)
    return po


def receive_purchase_order(
    db: Session, business_id: str, actor_user_id: str, po_id: str, payload: POReceiveRequest | None
) -> PurchaseOrder:
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.business_id == business_id))
    if po is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Purchase order not found")
    if po.status in {"cancelled", "received"}:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot receive PO in status '{po.status}'")

    by_line = {ln.id: ln for ln in po.lines}
    if payload and payload.items:
        pairs = []
        for it in payload.items:
            ln = by_line.get(it.line_id)
            if ln is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, f"PO line {it.line_id} not found")
            pairs.append((ln, it.quantity_received))
    else:
        pairs = [
            (ln, Decimal(ln.quantity_ordered) - Decimal(ln.quantity_received))
            for ln in po.lines
            if Decimal(ln.quantity_ordered) > Decimal(ln.quantity_received)
        ]

    if not pairs:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No remaining quantity to receive")

    for ln, qty in pairs:
        rem = Decimal(ln.quantity_ordered) - Decimal(ln.quantity_received)
        if qty > rem:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Cannot receive {qty}; only {rem} remaining")
        prod = db.get(Product, ln.product_id)
        if prod and prod.track_stock:
            inventory_service.record_movement(
                db,
                business_id=business_id,
                warehouse_id=po.warehouse_id,
                product=prod,
                movement_type="receive",
                quantity_delta=qty,
                unit_cost=Decimal(ln.unit_cost),
                reference_type="purchase_order",
                reference_id=po.id,
                notes=f"PO receipt {po.po_number}",
                actor_user_id=actor_user_id,
            )
        ln.quantity_received = Decimal(ln.quantity_received) + qty

    all_done = all(Decimal(l.quantity_received) >= Decimal(l.quantity_ordered) for l in po.lines)
    po.status = "received" if all_done else "partially_received"
    write_audit(
        db,
        action="purchase.order.receive",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="purchase_order",
        entity_id=po.id,
        after={"status": po.status},
        commit=False,
    )
    db.commit()
    db.refresh(po)
    return po


def cancel_purchase_order(db: Session, business_id: str, actor_user_id: str, po_id: str) -> PurchaseOrder:
    po = db.scalar(select(PurchaseOrder).where(PurchaseOrder.id == po_id, PurchaseOrder.business_id == business_id))
    if po is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Purchase order not found")
    if po.status == "received":
        raise HTTPException(status.HTTP_409_CONFLICT, "Received PO cannot be cancelled")
    po.status = "cancelled"
    db.commit()
    db.refresh(po)
    return po


def list_bills(db: Session, business_id: str) -> list[SupplierBill]:
    return list(
        db.scalars(
            select(SupplierBill)
            .where(SupplierBill.business_id == business_id)
            .order_by(SupplierBill.bill_date.desc())
        ).all()
    )


def create_bill(db: Session, business_id: str, actor_user_id: str, payload: SupplierBillCreate) -> SupplierBill:
    sup = db.scalar(select(Supplier).where(Supplier.id == payload.supplier_id, Supplier.business_id == business_id))
    if sup is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier not found")
    biz = db.get(Business, business_id)
    count = db.scalar(select(func.count(SupplierBill.id)).where(SupplierBill.business_id == business_id)) or 0
    bill_date = payload.bill_date or date.today()
    bill_num = f"BILL-{bill_date.strftime('%Y%m%d')}-{int(count) + 1:04d}"

    bill = SupplierBill(
        business_id=business_id,
        bill_number=bill_num,
        supplier_id=sup.id,
        po_id=payload.po_id,
        bill_date=bill_date,
        due_date=payload.due_date,
        status="posted",
        currency_code=biz.currency_code if biz else "PKR",
        total=payload.total,
        amount_paid=Decimal("0"),
        balance_due=payload.total,
        notes=payload.notes,
        created_by=actor_user_id,
    )
    db.add(bill)
    db.flush()

    by_code = finance_service.ensure_default_chart_of_accounts(db, business_id)
    finance_service.create_journal_entry(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        can_post=True,
        commit=False,
        payload=JournalEntryCreate(
            entry_date=bill_date,
            reference_type="supplier_bill",
            reference_id=bill.id,
            description=f"Supplier bill {bill_num} ({sup.name})",
            post_immediately=True,
            lines=[
                JournalLineCreate(account_id=by_code["1200"].id, description=f"Purchases/Stock {bill_num}", debit=payload.total),
                JournalLineCreate(account_id=by_code["2000"].id, description=f"AP {sup.name}", credit=payload.total),
            ],
        ),
    )
    db.commit()
    db.refresh(bill)
    return bill


def pay_bill(
    db: Session, business_id: str, actor_user_id: str, bill_id: str, payload: SupplierPaymentCreate
) -> SupplierBill:
    bill = db.scalar(select(SupplierBill).where(SupplierBill.id == bill_id, SupplierBill.business_id == business_id))
    if bill is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Supplier bill not found")
    if payload.amount > Decimal(bill.balance_due):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payment exceeds bill balance due")

    pmt = SupplierPayment(
        business_id=business_id,
        bill_id=bill.id,
        supplier_id=bill.supplier_id,
        amount=payload.amount,
        method=payload.method,
        reference=payload.reference,
        created_by=actor_user_id,
    )
    db.add(pmt)
    bill.amount_paid = Decimal(bill.amount_paid) + payload.amount
    bill.balance_due = Decimal(bill.total) - Decimal(bill.amount_paid)
    bill.status = "paid" if bill.balance_due <= Decimal("0") else "partially_paid"

    by_code = finance_service.ensure_default_chart_of_accounts(db, business_id)
    asset_code = "1000" if payload.method == "cash" else ("1020" if payload.method == "wallet" else "1010")
    finance_service.create_journal_entry(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        can_post=True,
        commit=False,
        payload=JournalEntryCreate(
            entry_date=date.today(),
            reference_type="supplier_payment",
            reference_id=bill.id,
            description=f"Payment for {bill.bill_number}",
            post_immediately=True,
            lines=[
                JournalLineCreate(account_id=by_code["2000"].id, description=f"Settle AP {bill.bill_number}", debit=payload.amount),
                JournalLineCreate(account_id=by_code[asset_code].id, description=f"Paid ({payload.method})", credit=payload.amount),
            ],
        ),
    )
    db.commit()
    db.refresh(bill)
    return bill


def get_payables_summary(db: Session, business_id: str) -> SupplierPayablesReport:
    biz = db.get(Business, business_id)
    rows = db.execute(
        select(SupplierBill, Supplier)
        .join(Supplier, Supplier.id == SupplierBill.supplier_id)
        .where(SupplierBill.business_id == business_id, SupplierBill.balance_due > Decimal("0"))
        .order_by(SupplierBill.bill_date.asc())
    ).all()
    items = [
        {
            "bill_id": b.id,
            "bill_number": b.bill_number,
            "supplier_id": s.id,
            "supplier_name": s.name,
            "bill_date": b.bill_date.isoformat(),
            "balance_due": str(Decimal(b.balance_due)),
        }
        for b, s in rows
    ]
    total = sum((Decimal(b.balance_due) for b, _ in rows), Decimal("0"))
    return SupplierPayablesReport(
        currency_code=biz.currency_code if biz else "PKR",
        total_payable=total,
        items=items,
    )
