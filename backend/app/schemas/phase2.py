"""Pydantic schemas for Phase 2 — Catalogue, Customers, Inventory, Sales & Dashboard."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------------------------------------------------------------------------
# Catalogue & Units
# ---------------------------------------------------------------------------

class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    parent_id: str | None = None


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    parent_id: str | None = None
    is_active: bool
    created_at: datetime


class UnitCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    symbol: str = Field(min_length=1, max_length=20)


class UnitRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    symbol: str
    created_at: datetime


class UnitConversionCreate(BaseModel):
    from_unit_id: str
    to_unit_id: str
    factor: Decimal = Field(gt=Decimal("0"))


class UnitConversionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    from_unit_id: str
    to_unit_id: str
    factor: Decimal


class ProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    item_type: Literal["product", "service"] = "product"
    category_id: str | None = None
    unit_id: str | None = None
    sku: str | None = Field(default=None, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    description: str | None = None
    cost_price: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    sale_price: Decimal = Field(ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    reorder_level: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    track_stock: bool | None = None


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    category_id: str | None = None
    unit_id: str | None = None
    sku: str | None = Field(default=None, max_length=64)
    barcode: str | None = Field(default=None, max_length=64)
    description: str | None = None
    cost_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    sale_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    tax_rate: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))
    reorder_level: Decimal | None = Field(default=None, ge=Decimal("0"))
    is_active: bool | None = None


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    category_id: str | None = None
    unit_id: str | None = None
    item_type: str
    name: str
    sku: str | None = None
    barcode: str | None = None
    description: str | None = None
    cost_price: Decimal
    sale_price: Decimal
    tax_rate: Decimal
    reorder_level: Decimal
    track_stock: bool
    is_active: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Customers
# ---------------------------------------------------------------------------

class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    address: str | None = None
    tax_number: str | None = Field(default=None, max_length=64)
    credit_limit: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: str | None = None


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    address: str | None = None
    tax_number: str | None = Field(default=None, max_length=64)
    credit_limit: Decimal | None = Field(default=None, ge=Decimal("0"))
    notes: str | None = None
    is_active: bool | None = None


class CustomerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    tax_number: str | None = None
    credit_limit: Decimal
    notes: str | None = None
    is_active: bool
    created_at: datetime


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------

class StockBalanceRead(BaseModel):
    id: str
    business_id: str
    warehouse_id: str
    warehouse_name: str
    product_id: str
    product_name: str
    sku: str | None = None
    quantity: Decimal
    reorder_level: Decimal
    is_low_stock: bool
    updated_at: datetime


class StockLedgerRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    warehouse_id: str
    product_id: str
    movement_type: str
    quantity_delta: Decimal
    balance_after: Decimal
    unit_cost: Decimal
    reference_type: str | None = None
    reference_id: str | None = None
    reason_code: str | None = None
    notes: str | None = None
    created_by: str | None = None
    created_at: datetime


class StockReceiveItem(BaseModel):
    product_id: str
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_cost: Decimal | None = Field(default=None, ge=Decimal("0"))


class StockReceiveRequest(BaseModel):
    warehouse_id: str
    items: list[StockReceiveItem] = Field(min_length=1)
    notes: str | None = None


class StockAdjustmentRequest(BaseModel):
    warehouse_id: str
    product_id: str
    quantity_delta: Decimal
    reason_code: str = Field(min_length=2, max_length=60)
    notes: str | None = None
    allow_negative: bool = False


class StockTransferLineCreate(BaseModel):
    product_id: str
    quantity: Decimal = Field(gt=Decimal("0"))


class StockTransferCreate(BaseModel):
    from_warehouse_id: str
    to_warehouse_id: str
    lines: list[StockTransferLineCreate] = Field(min_length=1)
    notes: str | None = None


class StockTransferLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    quantity: Decimal


class StockTransferRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    from_warehouse_id: str
    to_warehouse_id: str
    status: str
    notes: str | None = None
    dispatched_at: datetime
    received_at: datetime | None = None
    lines: list[StockTransferLineRead]


# ---------------------------------------------------------------------------
# Sales, POS, Payments & Returns
# ---------------------------------------------------------------------------

PaymentMethod = Literal["cash", "card", "bank_transfer", "mobile_wallet", "cheque", "credit"]


class SalesInvoiceLineCreate(BaseModel):
    product_id: str
    quantity: Decimal = Field(gt=Decimal("0"))
    unit_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class InitialPaymentCreate(BaseModel):
    method: PaymentMethod = "cash"
    amount: Decimal = Field(gt=Decimal("0"))
    reference: str | None = Field(default=None, max_length=120)


class SalesInvoiceCreate(BaseModel):
    branch_id: str | None = None
    warehouse_id: str | None = None
    customer_id: str | None = None
    invoice_type: Literal["pos_receipt", "invoice"] = "pos_receipt"
    discount_amount: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    notes: str | None = None
    lines: list[SalesInvoiceLineCreate] = Field(min_length=1)
    payments: list[InitialPaymentCreate] = Field(default_factory=list)
    allow_negative_stock: bool = False


class SalesInvoiceLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    item_name: str
    quantity: Decimal
    unit_price: Decimal
    discount_amount: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    line_total: Decimal
    returned_quantity: Decimal


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    invoice_id: str
    method: str
    amount: Decimal
    currency_code: str
    reference: str | None = None
    paid_at: datetime


class SalesReturnLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    invoice_line_id: str
    product_id: str
    quantity: Decimal
    refund_amount: Decimal


class SalesReturnRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    original_invoice_id: str
    warehouse_id: str
    status: str
    reason_code: str
    notes: str | None = None
    refund_amount: Decimal
    refund_method: str
    currency_code: str
    restock: bool
    created_at: datetime
    lines: list[SalesReturnLineRead]


class SalesInvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    branch_id: str
    warehouse_id: str
    customer_id: str | None = None
    invoice_number: str
    invoice_type: str
    status: str
    currency_code: str
    subtotal: Decimal
    discount_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    refunded_amount: Decimal
    notes: str | None = None
    posted_at: datetime
    lines: list[SalesInvoiceLineRead]
    payments: list[PaymentRead] = Field(default_factory=list)
    returns: list[SalesReturnRead] = Field(default_factory=list)


class AddPaymentRequest(BaseModel):
    method: PaymentMethod = "cash"
    amount: Decimal = Field(gt=Decimal("0"))
    reference: str | None = Field(default=None, max_length=120)


class SalesReturnLineCreate(BaseModel):
    invoice_line_id: str
    quantity: Decimal = Field(gt=Decimal("0"))


class SalesReturnCreate(BaseModel):
    warehouse_id: str | None = None
    reason_code: str = Field(min_length=2, max_length=60)
    notes: str | None = None
    refund_method: PaymentMethod = "cash"
    restock: bool = True
    lines: list[SalesReturnLineCreate] = Field(min_length=1)


# ---------------------------------------------------------------------------
# Dashboard summary
# ---------------------------------------------------------------------------

class DashboardSummaryRead(BaseModel):
    currency_code: str
    gross_sales: Decimal
    net_sales: Decimal
    collections: Decimal
    refunds: Decimal
    invoice_count: int
    low_stock_count: int
    product_count: int
    customer_count: int
