"""Pydantic schemas for Phase 5 — Purchases, CRM, HR & Payroll, Tasks & Search (SRS §4.4, §4.7-4.9, §4.13)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# ---------------------------------------------------------------------------
# Tenancy Settings / Business Update & Global Search
# ---------------------------------------------------------------------------

class BusinessUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=32)
    tax_number: str | None = Field(default=None, max_length=64)
    fiscal_year_start: str | None = Field(default=None, pattern=r"^\d{2}-\d{2}$")
    language: str | None = Field(default=None, max_length=10)


class GlobalSearchHit(BaseModel):
    kind: str  # customer | product | invoice | supplier | lead | task | project
    id: str
    title: str
    subtitle: str | None = None
    route: str


class ApprovalItemRead(BaseModel):
    entity_type: str  # purchase_order | leave_request | payroll_run | journal_entry
    entity_id: str
    title: str
    subtitle: str
    status: str
    requested_by: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Purchases & Suppliers
# ---------------------------------------------------------------------------

class SupplierCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    contact_name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    address: str | None = None
    tax_number: str | None = Field(default=None, max_length=64)
    payment_terms_days: int = Field(default=30, ge=0, le=365)
    rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = None


class SupplierRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    contact_name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    tax_number: str | None = None
    payment_terms_days: int
    rating: int | None = None
    notes: str | None = None
    is_active: bool
    created_at: datetime


class PurchaseOrderLineCreate(BaseModel):
    product_id: str
    quantity_ordered: Decimal = Field(gt=Decimal("0"))
    unit_cost: Decimal = Field(ge=Decimal("0"))
    tax_rate: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("100"))
    description: str | None = None


class PurchaseOrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    product_id: str
    description: str
    quantity_ordered: Decimal
    quantity_received: Decimal
    unit_cost: Decimal
    tax_rate: Decimal
    line_total: Decimal


class PurchaseOrderCreate(BaseModel):
    supplier_id: str
    warehouse_id: str | None = None
    order_date: date | None = None
    expected_date: date | None = None
    notes: str | None = None
    lines: list[PurchaseOrderLineCreate] = Field(min_length=1)


class PurchaseOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    po_number: str
    supplier_id: str
    warehouse_id: str
    status: str
    order_date: date
    expected_date: date | None = None
    currency_code: str
    subtotal: Decimal
    tax_total: Decimal
    total: Decimal
    notes: str | None = None
    created_by: str
    approved_by: str | None = None
    created_at: datetime
    lines: list[PurchaseOrderLineRead] = Field(default_factory=list)


class POReceiveLineItem(BaseModel):
    line_id: str
    quantity_received: Decimal = Field(gt=Decimal("0"))


class POReceiveRequest(BaseModel):
    items: list[POReceiveLineItem] | None = None  # None = receive all remaining


class SupplierBillCreate(BaseModel):
    supplier_id: str
    po_id: str | None = None
    bill_date: date | None = None
    due_date: date | None = None
    total: Decimal = Field(gt=Decimal("0"))
    notes: str | None = None


class SupplierBillRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    bill_number: str
    supplier_id: str
    po_id: str | None = None
    bill_date: date
    due_date: date | None = None
    status: str
    currency_code: str
    total: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    notes: str | None = None
    created_at: datetime


class SupplierPaymentCreate(BaseModel):
    amount: Decimal = Field(gt=Decimal("0"))
    method: Literal["cash", "bank", "wallet"] = "cash"
    reference: str | None = None


class SupplierPayablesReport(BaseModel):
    currency_code: str
    total_payable: Decimal
    items: list[dict[str, Any]] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# CRM — Leads & Interactions
# ---------------------------------------------------------------------------

class LeadCreate(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    contact_name: str = Field(min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    source: str | None = Field(default=None, max_length=60)
    stage: Literal["new", "qualified", "proposal", "negotiation", "won", "lost"] = "new"
    expected_value: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    next_follow_up_at: datetime | None = None
    consent_marketing: bool = False
    notes: str | None = None


class LeadUpdate(BaseModel):
    title: str | None = None
    stage: Literal["new", "qualified", "proposal", "negotiation", "won", "lost"] | None = None
    expected_value: Decimal | None = Field(default=None, ge=Decimal("0"))
    next_follow_up_at: datetime | None = None
    notes: str | None = None


class LeadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    title: str
    contact_name: str
    phone: str | None = None
    email: str | None = None
    source: str | None = None
    stage: str
    expected_value: Decimal
    customer_id: str | None = None
    next_follow_up_at: datetime | None = None
    consent_marketing: bool
    notes: str | None = None
    created_at: datetime


class CRMInteractionCreate(BaseModel):
    lead_id: str | None = None
    customer_id: str | None = None
    interaction_type: Literal["call", "meeting", "follow_up", "complaint", "note"] = "note"
    summary: str = Field(min_length=1)
    outcome: str | None = None
    follow_up_at: datetime | None = None


class CRMInteractionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    lead_id: str | None = None
    customer_id: str | None = None
    interaction_type: str
    summary: str
    outcome: str | None = None
    follow_up_at: datetime | None = None
    created_at: datetime


# ---------------------------------------------------------------------------
# HR & Payroll
# ---------------------------------------------------------------------------

class EmployeeCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    job_role: str = Field(min_length=1, max_length=100)
    department: str | None = None
    branch_id: str | None = None
    phone: str | None = Field(default=None, max_length=32)
    email: EmailStr | None = None
    joining_date: date | None = None
    base_salary: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    pay_frequency: Literal["monthly", "biweekly", "weekly"] = "monthly"
    overtime_hourly_rate: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    default_deduction: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class EmployeeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    branch_id: str | None = None
    full_name: str
    job_role: str
    department: str | None = None
    phone: str | None = None
    email: str | None = None
    joining_date: date
    employment_status: str
    base_salary: Decimal
    pay_frequency: str
    overtime_hourly_rate: Decimal
    default_deduction: Decimal
    created_at: datetime


class AttendanceCreate(BaseModel):
    employee_id: str
    work_date: date | None = None
    status: Literal["present", "absent", "late", "half_day", "leave"] = "present"
    overtime_hours: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    source: Literal["manual", "device"] = "manual"
    notes: str | None = None


class AttendanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    employee_id: str
    work_date: date
    status: str
    overtime_hours: Decimal
    source: str
    notes: str | None = None


class LeaveRequestCreate(BaseModel):
    employee_id: str
    leave_type: Literal["annual", "sick", "casual", "unpaid"] = "casual"
    start_date: date
    end_date: date
    reason: str = Field(min_length=1)


class LeaveDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]


class LeaveRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    employee_id: str
    leave_type: str
    start_date: date
    end_date: date
    days_count: Decimal
    reason: str
    status: str
    reviewed_by: str | None = None
    created_at: datetime


class PayrollCreate(BaseModel):
    period_label: str = Field(min_length=1, max_length=40)
    period_start: date
    period_end: date
    bonuses: dict[str, Decimal] = Field(default_factory=dict)


class PayrollLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    employee_id: str
    employee_name: str
    base_pay: Decimal
    overtime_pay: Decimal
    bonus: Decimal
    deductions: Decimal
    net_pay: Decimal


class PayrollRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    period_label: str
    period_start: date
    period_end: date
    status: str
    currency_code: str
    total_gross: Decimal
    total_deductions: Decimal
    total_net: Decimal
    prepared_by: str
    approved_by: str | None = None
    created_at: datetime
    lines: list[PayrollLineRead] = Field(default_factory=list)


class PayrollPayRequest(BaseModel):
    method: Literal["cash", "bank", "wallet"] = "bank"


# ---------------------------------------------------------------------------
# Tasks & Projects
# ---------------------------------------------------------------------------

class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = None
    budget: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    start_date: date | None = None
    due_date: date | None = None
    customer_id: str | None = None


class ProjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    description: str | None = None
    status: str
    budget: Decimal
    start_date: date | None = None
    due_date: date | None = None
    customer_id: str | None = None
    created_at: datetime


class TaskCreate(BaseModel):
    project_id: str | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    priority: Literal["low", "medium", "high", "urgent"] = "medium"
    due_date: date | None = None
    assignee_user_id: str | None = None


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    priority: Literal["low", "medium", "high", "urgent"] | None = None
    status: Literal["todo", "in_progress", "done", "blocked"] | None = None
    due_date: date | None = None


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    project_id: str | None = None
    title: str
    description: str | None = None
    priority: str
    status: str
    assignee_user_id: str | None = None
    due_date: date | None = None
    created_at: datetime
