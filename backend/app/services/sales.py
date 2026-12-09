"""Sales, POS, payments, returns & dashboard reconciliation service — Phase 2 (SRS §4.2, §4.3, §15.3)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalogue import Customer, Product
from app.models.finance import JournalEntry
from app.models.inventory import StockBalance
from app.models.sales import (
    Payment,
    SalesInvoice,
    SalesInvoiceLine,
    SalesReturn,
    SalesReturnLine,
)
from app.models.tenancy import Branch, Business, Warehouse
from app.schemas.phase2 import (
    AddPaymentRequest,
    DashboardSummaryRead,
    SalesInvoiceCreate,
    SalesReturnCreate,
)
from app.schemas.phase3 import JournalReverseRequest
from app.services.audit import write_audit
from app.services import finance as finance_service
from app.services.inventory import record_movement

QUANT = Decimal("0.0001")


def _q(val: Decimal) -> Decimal:
    return val.quantize(QUANT, rounding=ROUND_HALF_UP)


def _resolve_branch_and_warehouse(
    db: Session, business_id: str, branch_id: str | None, warehouse_id: str | None
) -> tuple[Branch, Warehouse]:
    if branch_id:
        branch = db.scalar(
            select(Branch).where(Branch.id == branch_id, Branch.business_id == business_id)
        )
        if branch is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Branch not found")
    else:
        branch = db.scalar(
            select(Branch)
            .where(Branch.business_id == business_id)
            .order_by(Branch.is_head_office.desc(), Branch.created_at)
        )
        if branch is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "No branch exists for this business")

    if warehouse_id:
        warehouse = db.scalar(
            select(Warehouse).where(Warehouse.id == warehouse_id, Warehouse.business_id == business_id)
        )
        if warehouse is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Warehouse not found")
    else:
        warehouse = db.scalar(
            select(Warehouse)
            .where(Warehouse.business_id == business_id, Warehouse.branch_id == branch.id)
            .order_by(Warehouse.created_at)
        )
        if warehouse is None:
            warehouse = db.scalar(
                select(Warehouse).where(Warehouse.business_id == business_id).order_by(Warehouse.created_at)
            )
        if warehouse is None:
            warehouse = Warehouse(
                business_id=business_id,
                branch_id=branch.id,
                name="Main Warehouse",
                code="WH1",
            )
            db.add(warehouse)
            db.flush()

    return branch, warehouse


def _next_invoice_number(db: Session, business_id: str, invoice_type: str) -> str:
    prefix = "POS" if invoice_type == "pos_receipt" else "INV"
    count = db.scalar(
        select(func.count(SalesInvoice.id)).where(SalesInvoice.business_id == business_id)
    ) or 0
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{prefix}-{date_part}-{int(count) + 1:04d}"


def list_invoices(db: Session, business_id: str) -> list[SalesInvoice]:
    return list(
        db.scalars(
            select(SalesInvoice)
            .where(SalesInvoice.business_id == business_id)
            .order_by(SalesInvoice.posted_at.desc())
            .limit(100)
        ).all()
    )


def get_invoice(db: Session, business_id: str, invoice_id: str) -> SalesInvoice:
    inv = db.scalar(
        select(SalesInvoice).where(
            SalesInvoice.id == invoice_id, SalesInvoice.business_id == business_id
        )
    )
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invoice not found")
    return inv


def create_invoice(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    payload: SalesInvoiceCreate,
    can_override_negative: bool,
) -> SalesInvoice:
    business = db.get(Business, business_id)
    assert business is not None
    branch, warehouse = _resolve_branch_and_warehouse(
        db, business_id, payload.branch_id, payload.warehouse_id
    )
    if payload.customer_id:
        customer = db.scalar(
            select(Customer).where(
                Customer.id == payload.customer_id, Customer.business_id == business_id
            )
        )
        if customer is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Customer not found")

    if payload.allow_negative_stock and not can_override_negative:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Missing permission inventory.approve for negative stock override",
        )

    invoice = SalesInvoice(
        business_id=business_id,
        branch_id=branch.id,
        warehouse_id=warehouse.id,
        customer_id=payload.customer_id,
        invoice_number=_next_invoice_number(db, business_id, payload.invoice_type),
        invoice_type=payload.invoice_type,
        status="posted",
        currency_code=business.currency_code,
        subtotal=Decimal("0.0000"),
        discount_amount=_q(payload.discount_amount),
        tax_amount=Decimal("0.0000"),
        total_amount=Decimal("0.0000"),
        paid_amount=Decimal("0.0000"),
        refunded_amount=Decimal("0.0000"),
        notes=payload.notes,
        cashier_user_id=actor_user_id,
    )
    db.add(invoice)
    db.flush()

    subtotal = Decimal("0.0000")
    total_tax = Decimal("0.0000")

    for line_in in payload.lines:
        prod = db.scalar(
            select(Product).where(
                Product.id == line_in.product_id, Product.business_id == business_id
            )
        )
        if prod is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Product {line_in.product_id} not found")

        unit_price = line_in.unit_price if line_in.unit_price is not None else Decimal(prod.sale_price)
        gross_line = _q(line_in.quantity * unit_price)
        if line_in.discount_amount > gross_line:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Line discount exceeds line gross amount")
        net_line = _q(gross_line - line_in.discount_amount)
        tax_rate = Decimal(prod.tax_rate)
        line_tax = _q(net_line * tax_rate / Decimal("100"))
        line_total = _q(net_line + line_tax)

        subtotal += gross_line - line_in.discount_amount
        total_tax += line_tax

        db.add(
            SalesInvoiceLine(
                invoice_id=invoice.id,
                product_id=prod.id,
                item_name=prod.name,
                quantity=line_in.quantity,
                unit_price=unit_price,
                discount_amount=line_in.discount_amount,
                tax_rate=tax_rate,
                tax_amount=line_tax,
                line_total=line_total,
            )
        )

        record_movement(
            db,
            business_id=business_id,
            warehouse_id=warehouse.id,
            product=prod,
            movement_type="sale",
            quantity_delta=-line_in.quantity,
            reference_type="sales_invoice",
            reference_id=invoice.id,
            actor_user_id=actor_user_id,
            allow_negative=payload.allow_negative_stock and can_override_negative,
        )

    if payload.discount_amount > subtotal + total_tax:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invoice discount exceeds total")

    invoice.subtotal = _q(subtotal)
    invoice.tax_amount = _q(total_tax)
    invoice.total_amount = _q(subtotal + total_tax - payload.discount_amount)

    paid_sum = Decimal("0.0000")
    payments_by_method: list[tuple[str, Decimal]] = []
    for pay_in in payload.payments:
        if pay_in.method == "credit":
            continue
        amt_q = _q(pay_in.amount)
        paid_sum += amt_q
        payments_by_method.append((pay_in.method, amt_q))
        db.add(
            Payment(
                business_id=business_id,
                invoice_id=invoice.id,
                customer_id=payload.customer_id,
                method=pay_in.method,
                amount=amt_q,
                currency_code=business.currency_code,
                reference=pay_in.reference,
                received_by=actor_user_id,
            )
        )

    if paid_sum > invoice.total_amount:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Payment exceeds invoice total")

    invoice.paid_amount = _q(paid_sum)
    if invoice.total_amount == Decimal("0") or invoice.paid_amount >= invoice.total_amount:
        invoice.status = "paid"
    elif invoice.paid_amount > Decimal("0"):
        invoice.status = "partially_paid"
    else:
        invoice.status = "posted"

    finance_service.post_sale_journal(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        invoice=invoice,
        payments_by_method=payments_by_method,
    )

    write_audit(
        db,
        action="sales.invoice.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="sales_invoice",
        entity_id=invoice.id,
        after={
            "invoice_number": invoice.invoice_number,
            "total_amount": str(invoice.total_amount),
            "paid_amount": str(invoice.paid_amount),
            "status": invoice.status,
        },
        commit=False,
    )
    db.commit()
    db.refresh(invoice)
    return invoice


def add_payment(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    invoice_id: str,
    payload: AddPaymentRequest,
) -> SalesInvoice:
    invoice = get_invoice(db, business_id, invoice_id)
    if invoice.status == "voided":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cannot add payment to a voided invoice")
    remaining = _q(Decimal(invoice.total_amount) - Decimal(invoice.paid_amount))
    if payload.amount > remaining:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Payment amount {payload.amount} exceeds remaining balance {remaining}",
        )
    db.add(
        Payment(
            business_id=business_id,
            invoice_id=invoice.id,
            customer_id=invoice.customer_id,
            method=payload.method,
            amount=_q(payload.amount),
            currency_code=invoice.currency_code,
            reference=payload.reference,
            received_by=actor_user_id,
        )
    )
    invoice.paid_amount = _q(Decimal(invoice.paid_amount) + payload.amount)
    invoice.status = "paid" if invoice.paid_amount >= Decimal(invoice.total_amount) else "partially_paid"
    finance_service.post_payment_journal(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        invoice=invoice,
        method=payload.method,
        amount=payload.amount,
    )
    write_audit(
        db,
        action="sales.payment.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="sales_invoice",
        entity_id=invoice.id,
        after={"amount": str(payload.amount), "method": payload.method, "paid_amount": str(invoice.paid_amount)},
        commit=False,
    )
    db.commit()
    db.refresh(invoice)
    return invoice


def create_return(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    invoice_id: str,
    payload: SalesReturnCreate,
) -> SalesReturn:
    """Create a return referencing the original invoice (§15.3 return & refund limits)."""
    invoice = get_invoice(db, business_id, invoice_id)
    warehouse_id = payload.warehouse_id or invoice.warehouse_id
    wh = db.scalar(
        select(Warehouse).where(Warehouse.id == warehouse_id, Warehouse.business_id == business_id)
    )
    if wh is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Warehouse not found")

    line_map = {ln.id: ln for ln in invoice.lines}
    total_refund = Decimal("0.0000")

    sales_return = SalesReturn(
        business_id=business_id,
        original_invoice_id=invoice.id,
        warehouse_id=warehouse_id,
        reason_code=payload.reason_code,
        notes=payload.notes,
        refund_amount=Decimal("0.0000"),
        refund_method=payload.refund_method,
        currency_code=invoice.currency_code,
        restock=payload.restock,
        created_by=actor_user_id,
        approved_by=actor_user_id,
    )
    db.add(sales_return)
    db.flush()

    for ret_line in payload.lines:
        inv_line = line_map.get(ret_line.invoice_line_id)
        if inv_line is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                f"Invoice line {ret_line.invoice_line_id} does not belong to this invoice",
            )
        remaining_qty = _q(Decimal(inv_line.quantity) - Decimal(inv_line.returned_quantity))
        if ret_line.quantity > remaining_qty:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Return quantity {ret_line.quantity} exceeds remaining returnable quantity {remaining_qty}",
            )

        per_unit_net = _q(Decimal(inv_line.line_total) / Decimal(inv_line.quantity))
        line_refund = _q(per_unit_net * ret_line.quantity)
        inv_line.returned_quantity = _q(Decimal(inv_line.returned_quantity) + ret_line.quantity)
        total_refund += line_refund

        db.add(
            SalesReturnLine(
                return_id=sales_return.id,
                invoice_line_id=inv_line.id,
                product_id=inv_line.product_id,
                quantity=ret_line.quantity,
                refund_amount=line_refund,
            )
        )

        if payload.restock:
            prod = db.get(Product, inv_line.product_id)
            if prod is not None:
                record_movement(
                    db,
                    business_id=business_id,
                    warehouse_id=warehouse_id,
                    product=prod,
                    movement_type="return_restock",
                    quantity_delta=ret_line.quantity,
                    reference_type="sales_return",
                    reference_id=sales_return.id,
                    reason_code=payload.reason_code,
                    actor_user_id=actor_user_id,
                )

    eligible_refund = _q(Decimal(invoice.paid_amount) - Decimal(invoice.refunded_amount))
    if total_refund > eligible_refund:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Refund amount {total_refund} exceeds eligible paid amount {eligible_refund}",
        )

    sales_return.refund_amount = _q(total_refund)
    invoice.refunded_amount = _q(Decimal(invoice.refunded_amount) + total_refund)

    finance_service.post_return_journal(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        invoice=invoice,
        refund_method=payload.refund_method,
        refund_amount=sales_return.refund_amount,
    )

    write_audit(
        db,
        action="sales.return.approve",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="sales_return",
        entity_id=sales_return.id,
        after={
            "original_invoice_id": invoice.id,
            "refund_amount": str(sales_return.refund_amount),
            "reason_code": payload.reason_code,
            "restock": payload.restock,
        },
        commit=False,
    )
    db.commit()
    db.refresh(sales_return)
    return sales_return


def void_invoice(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    invoice_id: str,
    reason: str = "Voided",
) -> SalesInvoice:
    invoice = get_invoice(db, business_id, invoice_id)
    if invoice.status == "voided":
        raise HTTPException(status.HTTP_409_CONFLICT, "Invoice is already voided")
    if Decimal(invoice.refunded_amount) > Decimal("0"):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Cannot void an invoice with processed refunds"
        )

    for ln in invoice.lines:
        remaining = _q(Decimal(ln.quantity) - Decimal(ln.returned_quantity))
        if remaining > Decimal("0"):
            prod = db.get(Product, ln.product_id)
            if prod is not None:
                record_movement(
                    db,
                    business_id=business_id,
                    warehouse_id=invoice.warehouse_id,
                    product=prod,
                    movement_type="return_restock",
                    quantity_delta=remaining,
                    reference_type="sales_void",
                    reference_id=invoice.id,
                    reason_code="void",
                    notes=reason,
                    actor_user_id=actor_user_id,
                )

    gl_entries = db.scalars(
        select(JournalEntry).where(
            JournalEntry.business_id == business_id,
            JournalEntry.reference_type.in_(["sales_invoice", "payment"]),
            JournalEntry.reference_id == invoice.id,
            JournalEntry.status == "posted",
        )
    ).all()
    for je in gl_entries:
        finance_service.reverse_journal_entry(
            db,
            business_id=business_id,
            actor_user_id=actor_user_id,
            entry_id=je.id,
            payload=JournalReverseRequest(reason=f"Void {invoice.invoice_number}: {reason}"),
            commit=False,
        )

    invoice.status = "voided"
    write_audit(
        db,
        action="sales.invoice.void",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="sales_invoice",
        entity_id=invoice.id,
        after={"invoice_number": invoice.invoice_number, "reason": reason},
        commit=False,
    )
    db.commit()
    db.refresh(invoice)
    return invoice


def get_dashboard_summary(
    db: Session, business_id: str, date_range: str = "all"
) -> DashboardSummaryRead:
    business = db.get(Business, business_id)
    assert business is not None

    now = datetime.now(timezone.utc)
    start_dt: datetime | None = None
    if date_range == "today":
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
    elif date_range == "week":
        start_dt = (now - timedelta(days=7)).replace(hour=0, minute=0, second=0, microsecond=0)
    elif date_range == "month":
        start_dt = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    gross_sales = Decimal("0.0000")
    net_sales = Decimal("0.0000")
    collections = Decimal("0.0000")
    refunds = Decimal("0.0000")

    stmt = select(SalesInvoice).where(
        SalesInvoice.business_id == business_id, SalesInvoice.status != "voided"
    )
    if start_dt is not None:
        stmt = stmt.where(SalesInvoice.posted_at >= start_dt)
    invoices = db.scalars(stmt).all()
    for inv in invoices:
        gross_sales += Decimal(inv.subtotal) + Decimal(inv.discount_amount)
        net_sales += Decimal(inv.total_amount) - Decimal(inv.refunded_amount)
        collections += Decimal(inv.paid_amount)
        refunds += Decimal(inv.refunded_amount)

    low_stock_count = 0
    rows = db.execute(
        select(StockBalance, Product)
        .join(Product, Product.id == StockBalance.product_id)
        .where(StockBalance.business_id == business_id, Product.track_stock.is_(True))
    ).all()
    for bal, prod in rows:
        if Decimal(bal.quantity) <= Decimal(prod.reorder_level):
            low_stock_count += 1

    product_count = db.scalar(
        select(func.count(Product.id)).where(
            Product.business_id == business_id, Product.is_active.is_(True)
        )
    ) or 0
    customer_count = db.scalar(
        select(func.count(Customer.id)).where(
            Customer.business_id == business_id, Customer.is_active.is_(True)
        )
    ) or 0

    return DashboardSummaryRead(
        currency_code=business.currency_code,
        gross_sales=_q(gross_sales),
        net_sales=_q(net_sales),
        collections=_q(collections),
        refunds=_q(refunds),
        invoice_count=len(invoices),
        low_stock_count=low_stock_count,
        product_count=int(product_count),
        customer_count=int(customer_count),
    )
