"""Finance, double-entry journals, expenses, bank reconciliation & reports — Phase 3 (SRS §4.6, §4.11)."""
from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import TenantScope, get_business_scope
from app.core.database import get_db
from app.schemas.common import Envelope
from app.schemas.phase3 import (
    AccountCreate,
    AccountRead,
    BalanceSheetReport,
    BankAccountCreate,
    BankAccountRead,
    BankTransactionCreate,
    BankTransactionRead,
    BankTransactionReconcileRequest,
    CashFlowReport,
    ExpenseCreate,
    ExpenseRead,
    FiscalPeriodCreate,
    FiscalPeriodRead,
    JournalEntryCreate,
    JournalEntryRead,
    JournalReverseRequest,
    ProfitAndLossReport,
    ReceivablesAgeingReport,
    TrialBalanceReport,
)
from app.services import finance as finance_service
from app.services.idempotency import check_idempotency, save_idempotency

router = APIRouter(prefix="/finance", tags=["finance"])


def _require_report_read(scope: TenantScope) -> None:
    if not (scope.has_permission("finance.view") or scope.has_permission("report.view")):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Missing permission: finance.view or report.view")


# ---------------------------------------------------------------------------
# Chart of Accounts & Bank Accounts
# ---------------------------------------------------------------------------

@router.get("/accounts", response_model=Envelope[list[AccountRead]])
def list_accounts(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[AccountRead]]:
    scope.require_permission("finance.view")
    rows = finance_service.list_accounts(db, scope.business_id)
    return Envelope(data=[AccountRead.model_validate(r) for r in rows])


@router.post("/accounts", response_model=Envelope[AccountRead], status_code=status.HTTP_201_CREATED)
def create_account(
    payload: AccountCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[AccountRead]:
    scope.require_permission("finance.create")
    acc = finance_service.create_account(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=AccountRead.model_validate(acc))


@router.get("/bank-accounts", response_model=Envelope[list[BankAccountRead]])
def list_bank_accounts(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[BankAccountRead]]:
    scope.require_permission("finance.view")
    return Envelope(data=finance_service.list_bank_accounts(db, scope.business_id))


@router.post("/bank-accounts", response_model=Envelope[BankAccountRead], status_code=status.HTTP_201_CREATED)
def create_bank_account(
    payload: BankAccountCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[BankAccountRead]:
    scope.require_permission("finance.create")
    bank = finance_service.create_bank_account(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=bank)


# ---------------------------------------------------------------------------
# Fiscal Periods
# ---------------------------------------------------------------------------

@router.get("/periods", response_model=Envelope[list[FiscalPeriodRead]])
def list_periods(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[FiscalPeriodRead]]:
    scope.require_permission("finance.view")
    rows = finance_service.list_fiscal_periods(db, scope.business_id)
    return Envelope(data=[FiscalPeriodRead.model_validate(r) for r in rows])


@router.post("/periods", response_model=Envelope[FiscalPeriodRead], status_code=status.HTTP_201_CREATED)
def create_period(
    payload: FiscalPeriodCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[FiscalPeriodRead]:
    scope.require_permission("finance.approve")
    period = finance_service.create_fiscal_period(db, scope.business_id, scope.user.id, payload)
    return Envelope(data=FiscalPeriodRead.model_validate(period))


@router.post("/periods/{period_id}/lock", response_model=Envelope[FiscalPeriodRead])
def lock_period(
    period_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[FiscalPeriodRead]:
    scope.require_permission("finance.approve")
    period = finance_service.set_fiscal_period_lock(db, scope.business_id, scope.user.id, period_id, True)
    return Envelope(data=FiscalPeriodRead.model_validate(period))


@router.post("/periods/{period_id}/unlock", response_model=Envelope[FiscalPeriodRead])
def unlock_period(
    period_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[FiscalPeriodRead]:
    scope.require_permission("finance.approve")
    period = finance_service.set_fiscal_period_lock(db, scope.business_id, scope.user.id, period_id, False)
    return Envelope(data=FiscalPeriodRead.model_validate(period))


# ---------------------------------------------------------------------------
# Double-entry Journals
# ---------------------------------------------------------------------------

@router.get("/journals", response_model=Envelope[list[JournalEntryRead]])
def list_journals(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[JournalEntryRead]]:
    scope.require_permission("finance.view")
    entries = finance_service.list_journals(db, scope.business_id)
    return Envelope(data=[finance_service.serialize_journal(e) for e in entries])


@router.get("/journals/{entry_id}", response_model=Envelope[JournalEntryRead])
def get_journal(
    entry_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[JournalEntryRead]:
    scope.require_permission("finance.view")
    entry = finance_service.get_journal(db, scope.business_id, entry_id)
    return Envelope(data=finance_service.serialize_journal(entry))


@router.post("/journals", response_model=Envelope[JournalEntryRead], status_code=status.HTTP_201_CREATED)
def create_journal(
    payload: JournalEntryCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("finance.create")
    endpoint = "POST /v1/finance/journals"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    entry = finance_service.create_journal_entry(
        db,
        business_id=scope.business_id,
        actor_user_id=scope.user.id,
        payload=payload,
        can_post=scope.has_permission("finance.approve"),
    )
    envelope = jsonable_encoder(Envelope(data=finance_service.serialize_journal(entry)))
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


@router.post("/journals/{entry_id}/post", response_model=Envelope[JournalEntryRead])
def post_journal(
    entry_id: str,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[JournalEntryRead]:
    scope.require_permission("finance.approve")
    entry = finance_service.post_journal_entry(db, scope.business_id, scope.user.id, entry_id)
    return Envelope(data=finance_service.serialize_journal(entry))


@router.post("/journals/{entry_id}/reverse", response_model=Envelope[JournalEntryRead], status_code=status.HTTP_201_CREATED)
def reverse_journal(
    entry_id: str,
    payload: JournalReverseRequest | None = None,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("finance.approve")
    req = payload or JournalReverseRequest()
    endpoint = f"POST /v1/finance/journals/{entry_id}/reverse"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=req
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    reversal = finance_service.reverse_journal_entry(
        db, business_id=scope.business_id, actor_user_id=scope.user.id, entry_id=entry_id, payload=req
    )
    envelope = jsonable_encoder(Envelope(data=finance_service.serialize_journal(reversal)))
    save_idempotency(
        db,
        business_id=scope.business_id,
        user_id=scope.user.id,
        endpoint=endpoint,
        idempotency_key=idempotency_key,
        payload=req,
        status_code=status.HTTP_201_CREATED,
        envelope=envelope,
    )
    return JSONResponse(status_code=status.HTTP_201_CREATED, content=envelope)


# ---------------------------------------------------------------------------
# Expenses
# ---------------------------------------------------------------------------

@router.get("/expenses", response_model=Envelope[list[ExpenseRead]])
def list_expenses(
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[ExpenseRead]]:
    scope.require_permission("finance.view")
    rows = finance_service.list_expenses(db, scope.business_id)
    return Envelope(data=[ExpenseRead.model_validate(r) for r in rows])


@router.post("/expenses", response_model=Envelope[ExpenseRead], status_code=status.HTTP_201_CREATED)
def create_expense(
    payload: ExpenseCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
):
    scope.require_permission("finance.create")
    endpoint = "POST /v1/finance/expenses"
    cached = check_idempotency(
        db, business_id=scope.business_id, endpoint=endpoint, idempotency_key=idempotency_key, payload=payload
    )
    if cached is not None:
        return JSONResponse(status_code=status.HTTP_201_CREATED, content=cached)

    expense = finance_service.create_expense(db, scope.business_id, scope.user.id, payload)
    envelope = jsonable_encoder(Envelope(data=ExpenseRead.model_validate(expense)))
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


# ---------------------------------------------------------------------------
# Bank Reconciliation
# ---------------------------------------------------------------------------

@router.get("/bank-transactions", response_model=Envelope[list[BankTransactionRead]])
def list_bank_transactions(
    bank_account_id: str | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[list[BankTransactionRead]]:
    scope.require_permission("finance.view")
    rows = finance_service.list_bank_transactions(db, scope.business_id, bank_account_id=bank_account_id)
    return Envelope(data=[BankTransactionRead.model_validate(r) for r in rows])


@router.post("/bank-transactions", response_model=Envelope[BankTransactionRead], status_code=status.HTTP_201_CREATED)
def create_bank_transaction(
    payload: BankTransactionCreate,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[BankTransactionRead]:
    scope.require_permission("finance.create")
    tx = finance_service.create_bank_transaction(db, scope.business_id, payload)
    return Envelope(data=BankTransactionRead.model_validate(tx))


@router.post("/bank-transactions/{tx_id}/reconcile", response_model=Envelope[BankTransactionRead])
def reconcile_bank_transaction(
    tx_id: str,
    payload: BankTransactionReconcileRequest,
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[BankTransactionRead]:
    scope.require_permission("finance.approve")
    tx = finance_service.reconcile_bank_transaction(
        db, scope.business_id, scope.user.id, tx_id, payload.journal_line_id
    )
    return Envelope(data=BankTransactionRead.model_validate(tx))


# ---------------------------------------------------------------------------
# Financial Reports
# ---------------------------------------------------------------------------

@router.get("/reports/trial-balance", response_model=Envelope[TrialBalanceReport])
def report_trial_balance(
    as_of: date | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[TrialBalanceReport]:
    _require_report_read(scope)
    return Envelope(data=finance_service.get_trial_balance(db, scope.business_id, as_of=as_of))


@router.get("/reports/pnl", response_model=Envelope[ProfitAndLossReport])
def report_pnl(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[ProfitAndLossReport]:
    _require_report_read(scope)
    end = end_date or date.today()
    start = start_date or end.replace(day=1)
    return Envelope(data=finance_service.get_profit_and_loss(db, scope.business_id, start, end))


@router.get("/reports/balance-sheet", response_model=Envelope[BalanceSheetReport])
def report_balance_sheet(
    as_of: date | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[BalanceSheetReport]:
    _require_report_read(scope)
    return Envelope(data=finance_service.get_balance_sheet(db, scope.business_id, as_of=as_of))


@router.get("/reports/cash-flow", response_model=Envelope[CashFlowReport])
def report_cash_flow(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[CashFlowReport]:
    _require_report_read(scope)
    end = end_date or date.today()
    start = start_date or (end - timedelta(days=30))
    return Envelope(data=finance_service.get_cash_flow(db, scope.business_id, start, end))


@router.get("/reports/receivables", response_model=Envelope[ReceivablesAgeingReport])
def report_receivables(
    as_of: date | None = Query(default=None),
    scope: TenantScope = Depends(get_business_scope),
    db: Session = Depends(get_db),
) -> Envelope[ReceivablesAgeingReport]:
    _require_report_read(scope)
    return Envelope(data=finance_service.get_receivables_ageing(db, scope.business_id, as_of=as_of))
