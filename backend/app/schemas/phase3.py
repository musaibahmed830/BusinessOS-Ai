"""Pydantic schemas for Phase 3 — Finance, Accounting, Reconciliation & Reports."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AccountType = Literal["asset", "liability", "equity", "income", "expense"]


# ---------------------------------------------------------------------------
# Chart of Accounts & Bank Accounts
# ---------------------------------------------------------------------------

class AccountCreate(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    account_type: AccountType
    parent_id: str | None = None


class AccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    code: str
    name: str
    account_type: str
    parent_id: str | None = None
    is_system: bool
    is_active: bool
    created_at: datetime


class BankAccountCreate(BaseModel):
    account_id: str | None = None
    name: str = Field(min_length=1, max_length=120)
    account_kind: Literal["cash", "bank", "mobile_wallet"] = "bank"
    bank_name: str | None = Field(default=None, max_length=120)
    account_number_masked: str | None = Field(default=None, max_length=40)


class BankAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    account_id: str
    name: str
    account_kind: str
    bank_name: str | None = None
    account_number_masked: str | None = None
    currency_code: str
    is_active: bool
    balance: Decimal = Decimal("0.0000")


# ---------------------------------------------------------------------------
# Fiscal Periods
# ---------------------------------------------------------------------------

class FiscalPeriodCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    start_date: date
    end_date: date
    is_locked: bool = False


class FiscalPeriodRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    name: str
    start_date: date
    end_date: date
    is_locked: bool
    locked_at: datetime | None = None


# ---------------------------------------------------------------------------
# Double-entry Journals
# ---------------------------------------------------------------------------

class JournalLineCreate(BaseModel):
    account_id: str
    description: str | None = Field(default=None, max_length=255)
    debit: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))
    credit: Decimal = Field(default=Decimal("0"), ge=Decimal("0"))


class JournalEntryCreate(BaseModel):
    entry_date: date
    description: str = Field(min_length=1, max_length=500)
    branch_id: str | None = None
    reference_type: str = Field(default="manual", max_length=40)
    reference_id: str | None = None
    post_immediately: bool = False
    lines: list[JournalLineCreate] = Field(min_length=2)


class JournalLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    account_id: str
    account_code: str | None = None
    account_name: str | None = None
    description: str | None = None
    debit: Decimal
    credit: Decimal


class JournalEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    branch_id: str | None = None
    entry_number: str
    entry_date: date
    reference_type: str
    reference_id: str | None = None
    description: str
    status: str
    currency_code: str
    created_by: str | None = None
    posted_by: str | None = None
    posted_at: datetime | None = None
    reversed_entry_id: str | None = None
    created_at: datetime
    lines: list[JournalLineRead] = Field(default_factory=list)


class JournalReverseRequest(BaseModel):
    reversal_date: date | None = None
    reason: str = Field(default="Correction / reversal", min_length=2, max_length=255)


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------

class ExpenseCreate(BaseModel):
    expense_date: date
    category_account_id: str
    paid_from_account_id: str
    amount: Decimal = Field(gt=Decimal("0"))
    vendor_name: str | None = Field(default=None, max_length=160)
    description: str = Field(min_length=1, max_length=500)
    branch_id: str | None = None


class ExpenseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    branch_id: str | None = None
    expense_number: str
    expense_date: date
    category_account_id: str
    paid_from_account_id: str
    amount: Decimal
    currency_code: str
    vendor_name: str | None = None
    description: str
    status: str
    journal_entry_id: str | None = None
    created_at: datetime


# ---------------------------------------------------------------------------
# Bank Transactions & Reconciliation
# ---------------------------------------------------------------------------

class BankTransactionCreate(BaseModel):
    bank_account_id: str
    tx_date: date
    amount: Decimal
    description: str = Field(min_length=1, max_length=255)
    reference: str | None = Field(default=None, max_length=120)


class BankTransactionReconcileRequest(BaseModel):
    journal_line_id: str


class BankTransactionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    business_id: str
    bank_account_id: str
    tx_date: date
    amount: Decimal
    description: str
    reference: str | None = None
    reconciled: bool
    matched_journal_line_id: str | None = None
    reconciled_at: datetime | None = None


# ---------------------------------------------------------------------------
# Financial Reports
# ---------------------------------------------------------------------------

class ReportAccountBalance(BaseModel):
    account_id: str
    code: str
    name: str
    account_type: str
    debit: Decimal
    credit: Decimal
    balance: Decimal


class TrialBalanceReport(BaseModel):
    currency_code: str
    as_of: date
    rows: list[ReportAccountBalance]
    total_debits: Decimal
    total_credits: Decimal
    is_balanced: bool


class ProfitAndLossReport(BaseModel):
    currency_code: str
    start_date: date
    end_date: date
    income_rows: list[ReportAccountBalance]
    expense_rows: list[ReportAccountBalance]
    total_income: Decimal
    total_expenses: Decimal
    net_profit: Decimal


class BalanceSheetReport(BaseModel):
    currency_code: str
    as_of: date
    assets: list[ReportAccountBalance]
    liabilities: list[ReportAccountBalance]
    equity: list[ReportAccountBalance]
    total_assets: Decimal
    total_liabilities: Decimal
    total_equity: Decimal
    net_profit: Decimal
    is_balanced: bool


class CashFlowReport(BaseModel):
    currency_code: str
    start_date: date
    end_date: date
    inflows: Decimal
    outflows: Decimal
    net_cash_flow: Decimal
    accounts: list[ReportAccountBalance]


class ReceivableAgeingRow(BaseModel):
    invoice_id: str
    invoice_number: str
    customer_id: str | None = None
    customer_name: str
    posted_date: date
    days_outstanding: int
    bucket: str
    balance_due: Decimal


class ReceivablesAgeingReport(BaseModel):
    currency_code: str
    as_of: date
    total_receivable: Decimal
    buckets: dict[str, Decimal]
    items: list[ReceivableAgeingRow]
