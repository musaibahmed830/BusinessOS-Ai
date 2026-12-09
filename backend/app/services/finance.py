"""Finance, double-entry posting engine, reconciliation & reporting service — Phase 3 (SRS §4.6, §4.11, §15.3)."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.catalogue import Customer
from app.models.finance import (
    Account,
    BankAccount,
    BankTransaction,
    Expense,
    FiscalPeriod,
    JournalEntry,
    JournalLine,
)
from app.models.sales import SalesInvoice
from app.models.tenancy import Business, BusinessSetting
from app.schemas.phase3 import (
    AccountCreate,
    BalanceSheetReport,
    BankAccountCreate,
    BankAccountRead,
    BankTransactionCreate,
    CashFlowReport,
    ExpenseCreate,
    FiscalPeriodCreate,
    JournalEntryCreate,
    JournalEntryRead,
    JournalLineCreate,
    JournalLineRead,
    JournalReverseRequest,
    ProfitAndLossReport,
    ReceivableAgeingRow,
    ReceivablesAgeingReport,
    ReportAccountBalance,
    TrialBalanceReport,
)
from app.services.audit import write_audit

QUANT = Decimal("0.0001")

DEFAULT_ACCOUNTS: list[tuple[str, str, str]] = [
    ("1000", "Cash on Hand", "asset"),
    ("1010", "Bank Account", "asset"),
    ("1020", "Mobile Wallet", "asset"),
    ("1100", "Accounts Receivable", "asset"),
    ("1200", "Inventory Asset", "asset"),
    ("2000", "Accounts Payable", "liability"),
    ("2100", "Sales Tax Payable", "liability"),
    ("3000", "Owner's Equity", "equity"),
    ("4000", "Sales Revenue", "income"),
    ("4100", "Sales Returns & Allowances", "income"),
    ("5000", "Cost of Goods Sold", "expense"),
    ("5100", "Operating Expenses", "expense"),
    ("5200", "Rent & Utilities", "expense"),
    ("5300", "Salaries & Wages", "expense"),
]


def _q(val: Decimal) -> Decimal:
    return val.quantize(QUANT, rounding=ROUND_HALF_UP)


def ensure_default_chart_of_accounts(db: Session, business_id: str) -> dict[str, Account]:
    """Idempotently seed standard CoA + default Cash/Bank accounts for a business."""
    existing = list(
        db.scalars(select(Account).where(Account.business_id == business_id)).all()
    )
    by_code = {a.code: a for a in existing}
    created_any = False
    for code, name, acc_type in DEFAULT_ACCOUNTS:
        if code not in by_code:
            acc = Account(
                business_id=business_id,
                code=code,
                name=name,
                account_type=acc_type,
                is_system=True,
            )
            db.add(acc)
            db.flush()
            by_code[code] = acc
            created_any = True

    existing_banks = db.scalar(
        select(BankAccount.id).where(BankAccount.business_id == business_id).limit(1)
    )
    if existing_banks is None:
        business = db.get(Business, business_id)
        currency = business.currency_code if business else "PKR"
        db.add(
            BankAccount(
                business_id=business_id,
                account_id=by_code["1000"].id,
                name="Cash Drawer",
                account_kind="cash",
                currency_code=currency,
            )
        )
        db.add(
            BankAccount(
                business_id=business_id,
                account_id=by_code["1010"].id,
                name="Primary Bank",
                account_kind="bank",
                currency_code=currency,
            )
        )
        created_any = True

    if created_any:
        db.flush()
    return by_code


def _check_period_not_locked(db: Session, business_id: str, entry_date: date) -> None:
    locked = db.scalar(
        select(FiscalPeriod).where(
            FiscalPeriod.business_id == business_id,
            FiscalPeriod.is_locked.is_(True),
            FiscalPeriod.start_date <= entry_date,
            FiscalPeriod.end_date >= entry_date,
        )
    )
    if locked is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Financial period '{locked.name}' is locked for date {entry_date}",
        )


def _maker_checker_enabled(db: Session, business_id: str) -> bool:
    setting = db.scalar(
        select(BusinessSetting).where(
            BusinessSetting.business_id == business_id,
            BusinessSetting.setting_key == "finance_maker_checker",
        )
    )
    return setting is not None and (setting.setting_value or "").lower() == "true"


def _validate_balanced_lines(
    db: Session, business_id: str, lines: list[JournalLineCreate]
) -> tuple[Decimal, Decimal]:
    if len(lines) < 2:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "A journal entry requires at least 2 lines")
    total_debit = Decimal("0.0000")
    total_credit = Decimal("0.0000")
    for line in lines:
        acc = db.scalar(
            select(Account).where(
                Account.id == line.account_id,
                Account.business_id == business_id,
                Account.is_active.is_(True),
            )
        )
        if acc is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Account {line.account_id} not found")
        if line.debit < 0 or line.credit < 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Debit and credit must be non-negative")
        if line.debit > 0 and line.credit > 0:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST, "A single journal line cannot have both debit and credit"
            )
        if line.debit == 0 and line.credit == 0:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Journal line amount cannot be zero")
        total_debit += _q(line.debit)
        total_credit += _q(line.credit)

    if total_debit <= Decimal("0") or total_debit != total_credit:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Journal entry is unbalanced: debits ({total_debit}) != credits ({total_credit})",
        )
    return total_debit, total_credit


def _next_entry_number(db: Session, business_id: str, entry_date: date) -> str:
    count = db.scalar(
        select(func.count(JournalEntry.id)).where(JournalEntry.business_id == business_id)
    ) or 0
    return f"JE-{entry_date.strftime('%Y%m%d')}-{int(count) + 1:04d}"


def serialize_journal(entry: JournalEntry) -> JournalEntryRead:
    lines = [
        JournalLineRead(
            id=ln.id,
            account_id=ln.account_id,
            account_code=ln.account.code if ln.account else None,
            account_name=ln.account.name if ln.account else None,
            description=ln.description,
            debit=Decimal(ln.debit),
            credit=Decimal(ln.credit),
        )
        for ln in entry.lines
    ]
    return JournalEntryRead(
        id=entry.id,
        business_id=entry.business_id,
        branch_id=entry.branch_id,
        entry_number=entry.entry_number,
        entry_date=entry.entry_date,
        reference_type=entry.reference_type,
        reference_id=entry.reference_id,
        description=entry.description,
        status=entry.status,
        currency_code=entry.currency_code,
        created_by=entry.created_by,
        posted_by=entry.posted_by,
        posted_at=entry.posted_at,
        reversed_entry_id=entry.reversed_entry_id,
        created_at=entry.created_at,
        lines=lines,
    )


# ---------------------------------------------------------------------------
# Chart of Accounts & Bank Accounts
# ---------------------------------------------------------------------------

def list_accounts(db: Session, business_id: str) -> list[Account]:
    ensure_default_chart_of_accounts(db, business_id)
    db.commit()
    return list(
        db.scalars(
            select(Account)
            .where(Account.business_id == business_id)
            .order_by(Account.code)
        ).all()
    )


def create_account(
    db: Session, business_id: str, actor_user_id: str, payload: AccountCreate
) -> Account:
    ensure_default_chart_of_accounts(db, business_id)
    code = payload.code.strip()
    dup = db.scalar(
        select(Account).where(Account.business_id == business_id, Account.code == code)
    )
    if dup is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Account code '{code}' already exists")
    acc = Account(
        business_id=business_id,
        code=code,
        name=payload.name.strip(),
        account_type=payload.account_type,
        parent_id=payload.parent_id,
        is_system=False,
    )
    db.add(acc)
    db.flush()
    write_audit(
        db,
        action="finance.account.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="account",
        entity_id=acc.id,
        after={"code": acc.code, "name": acc.name, "type": acc.account_type},
        commit=False,
    )
    db.commit()
    db.refresh(acc)
    return acc


def list_bank_accounts(db: Session, business_id: str) -> list[BankAccountRead]:
    ensure_default_chart_of_accounts(db, business_id)
    db.commit()
    banks = list(
        db.scalars(
            select(BankAccount).where(BankAccount.business_id == business_id).order_by(BankAccount.name)
        ).all()
    )
    out: list[BankAccountRead] = []
    for b in banks:
        sums = db.execute(
            select(
                func.coalesce(func.sum(JournalLine.debit), 0),
                func.coalesce(func.sum(JournalLine.credit), 0),
            )
            .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
            .where(
                JournalEntry.business_id == business_id,
                JournalEntry.status.in_(["posted", "reversed"]),
                JournalLine.account_id == b.account_id,
            )
        ).one()
        bal = _q(Decimal(sums[0]) - Decimal(sums[1]))
        out.append(
            BankAccountRead(
                id=b.id,
                business_id=b.business_id,
                account_id=b.account_id,
                name=b.name,
                account_kind=b.account_kind,
                bank_name=b.bank_name,
                account_number_masked=b.account_number_masked,
                currency_code=b.currency_code,
                is_active=b.is_active,
                balance=bal,
            )
        )
    return out


def create_bank_account(
    db: Session, business_id: str, actor_user_id: str, payload: BankAccountCreate
) -> BankAccountRead:
    by_code = ensure_default_chart_of_accounts(db, business_id)
    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"

    if payload.account_id:
        gl_acc = db.scalar(
            select(Account).where(Account.id == payload.account_id, Account.business_id == business_id)
        )
        if gl_acc is None or gl_acc.account_type != "asset":
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Linked GL account must be an Asset account")
        acc_id = gl_acc.id
    else:
        default_code = "1000" if payload.account_kind == "cash" else ("1020" if payload.account_kind == "mobile_wallet" else "1010")
        acc_id = by_code[default_code].id

    bank = BankAccount(
        business_id=business_id,
        account_id=acc_id,
        name=payload.name.strip(),
        account_kind=payload.account_kind,
        bank_name=payload.bank_name,
        account_number_masked=payload.account_number_masked,
        currency_code=currency,
    )
    db.add(bank)
    db.flush()
    write_audit(
        db,
        action="finance.bank_account.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="bank_account",
        entity_id=bank.id,
        after={"name": bank.name, "kind": bank.account_kind},
        commit=False,
    )
    db.commit()
    db.refresh(bank)
    return BankAccountRead(
        id=bank.id,
        business_id=bank.business_id,
        account_id=bank.account_id,
        name=bank.name,
        account_kind=bank.account_kind,
        bank_name=bank.bank_name,
        account_number_masked=bank.account_number_masked,
        currency_code=bank.currency_code,
        is_active=bank.is_active,
        balance=Decimal("0.0000"),
    )


# ---------------------------------------------------------------------------
# Fiscal Periods
# ---------------------------------------------------------------------------

def list_fiscal_periods(db: Session, business_id: str) -> list[FiscalPeriod]:
    return list(
        db.scalars(
            select(FiscalPeriod)
            .where(FiscalPeriod.business_id == business_id)
            .order_by(FiscalPeriod.start_date.desc())
        ).all()
    )


def create_fiscal_period(
    db: Session, business_id: str, actor_user_id: str, payload: FiscalPeriodCreate
) -> FiscalPeriod:
    if payload.end_date < payload.start_date:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "end_date must be >= start_date")
    period = FiscalPeriod(
        business_id=business_id,
        name=payload.name.strip(),
        start_date=payload.start_date,
        end_date=payload.end_date,
        is_locked=payload.is_locked,
        locked_by=actor_user_id if payload.is_locked else None,
        locked_at=datetime.now(timezone.utc) if payload.is_locked else None,
    )
    db.add(period)
    db.commit()
    db.refresh(period)
    return period


def set_fiscal_period_lock(
    db: Session, business_id: str, actor_user_id: str, period_id: str, locked: bool
) -> FiscalPeriod:
    period = db.scalar(
        select(FiscalPeriod).where(FiscalPeriod.id == period_id, FiscalPeriod.business_id == business_id)
    )
    if period is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fiscal period not found")
    period.is_locked = locked
    period.locked_by = actor_user_id if locked else None
    period.locked_at = datetime.now(timezone.utc) if locked else None
    write_audit(
        db,
        action="finance.period.lock" if locked else "finance.period.unlock",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="fiscal_period",
        entity_id=period.id,
        after={"name": period.name, "is_locked": locked},
        commit=False,
    )
    db.commit()
    db.refresh(period)
    return period


# ---------------------------------------------------------------------------
# Journals (Draft → Post → Immutable / Reverse)
# ---------------------------------------------------------------------------

def list_journals(db: Session, business_id: str) -> list[JournalEntry]:
    return list(
        db.scalars(
            select(JournalEntry)
            .where(JournalEntry.business_id == business_id)
            .order_by(JournalEntry.entry_date.desc(), JournalEntry.created_at.desc())
            .limit(100)
        ).all()
    )


def get_journal(db: Session, business_id: str, entry_id: str) -> JournalEntry:
    entry = db.scalar(
        select(JournalEntry).where(
            JournalEntry.id == entry_id, JournalEntry.business_id == business_id
        )
    )
    if entry is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Journal entry not found")
    return entry


def create_journal_entry(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    payload: JournalEntryCreate,
    can_post: bool,
    commit: bool = True,
) -> JournalEntry:
    ensure_default_chart_of_accounts(db, business_id)
    _validate_balanced_lines(db, business_id, payload.lines)
    if payload.post_immediately:
        if not can_post:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Missing permission finance.approve to post journal entries",
            )
        _check_period_not_locked(db, business_id, payload.entry_date)

    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"

    entry = JournalEntry(
        business_id=business_id,
        branch_id=payload.branch_id,
        entry_number=_next_entry_number(db, business_id, payload.entry_date),
        entry_date=payload.entry_date,
        reference_type=payload.reference_type,
        reference_id=payload.reference_id,
        description=payload.description.strip(),
        status="posted" if payload.post_immediately else "draft",
        currency_code=currency,
        created_by=actor_user_id,
        posted_by=actor_user_id if payload.post_immediately else None,
        posted_at=datetime.now(timezone.utc) if payload.post_immediately else None,
    )
    db.add(entry)
    db.flush()

    for ln in payload.lines:
        db.add(
            JournalLine(
                journal_entry_id=entry.id,
                account_id=ln.account_id,
                description=ln.description,
                debit=_q(ln.debit),
                credit=_q(ln.credit),
            )
        )
    db.flush()

    write_audit(
        db,
        action="finance.journal.post" if payload.post_immediately else "finance.journal.draft",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="journal_entry",
        entity_id=entry.id,
        after={"entry_number": entry.entry_number, "status": entry.status},
        commit=False,
    )
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def post_journal_entry(
    db: Session, business_id: str, actor_user_id: str, entry_id: str
) -> JournalEntry:
    entry = get_journal(db, business_id, entry_id)
    if entry.status != "draft":
        raise HTTPException(status.HTTP_409_CONFLICT, f"Journal entry is already {entry.status}")
    if _maker_checker_enabled(db, business_id) and entry.created_by == actor_user_id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Maker-checker enabled: creator cannot post their own journal entry",
        )
    _check_period_not_locked(db, business_id, entry.entry_date)
    lines_check = [
        JournalLineCreate(account_id=ln.account_id, debit=Decimal(ln.debit), credit=Decimal(ln.credit))
        for ln in entry.lines
    ]
    _validate_balanced_lines(db, business_id, lines_check)

    entry.status = "posted"
    entry.posted_by = actor_user_id
    entry.posted_at = datetime.now(timezone.utc)
    write_audit(
        db,
        action="finance.journal.post",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="journal_entry",
        entity_id=entry.id,
        before={"status": "draft"},
        after={"status": "posted"},
        commit=False,
    )
    db.commit()
    db.refresh(entry)
    return entry


def reverse_journal_entry(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    entry_id: str,
    payload: JournalReverseRequest,
    commit: bool = True,
) -> JournalEntry:
    original = get_journal(db, business_id, entry_id)
    if original.status == "draft":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Draft entries do not need reversal")
    if original.status == "reversed":
        raise HTTPException(status.HTTP_409_CONFLICT, "Journal entry has already been reversed")

    rev_date = payload.reversal_date or date.today()
    _check_period_not_locked(db, business_id, rev_date)

    reversal = JournalEntry(
        business_id=business_id,
        branch_id=original.branch_id,
        entry_number=_next_entry_number(db, business_id, rev_date),
        entry_date=rev_date,
        reference_type="reversal",
        reference_id=original.id,
        description=f"Reversal of {original.entry_number}: {payload.reason}",
        status="posted",
        currency_code=original.currency_code,
        created_by=actor_user_id,
        posted_by=actor_user_id,
        posted_at=datetime.now(timezone.utc),
        reversed_entry_id=original.id,
    )
    db.add(reversal)
    db.flush()

    for ln in original.lines:
        db.add(
            JournalLine(
                journal_entry_id=reversal.id,
                account_id=ln.account_id,
                description=f"Reversal: {ln.description or original.description}",
                debit=Decimal(ln.credit),
                credit=Decimal(ln.debit),
            )
        )
    original.status = "reversed"
    db.flush()

    write_audit(
        db,
        action="finance.journal.reverse",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="journal_entry",
        entity_id=original.id,
        before={"status": "posted"},
        after={"status": "reversed", "reversal_entry_id": reversal.id},
        commit=False,
    )
    if commit:
        db.commit()
        db.refresh(reversal)
    return reversal


# ---------------------------------------------------------------------------
# Expenses (creates Expense + balanced GL JournalEntry atomically)
# ---------------------------------------------------------------------------

def list_expenses(db: Session, business_id: str) -> list[Expense]:
    return list(
        db.scalars(
            select(Expense)
            .where(Expense.business_id == business_id)
            .order_by(Expense.expense_date.desc(), Expense.created_at.desc())
            .limit(100)
        ).all()
    )


def create_expense(
    db: Session, business_id: str, actor_user_id: str, payload: ExpenseCreate
) -> Expense:
    ensure_default_chart_of_accounts(db, business_id)
    _check_period_not_locked(db, business_id, payload.expense_date)

    cat_acc = db.scalar(
        select(Account).where(Account.id == payload.category_account_id, Account.business_id == business_id)
    )
    paid_acc = db.scalar(
        select(Account).where(Account.id == payload.paid_from_account_id, Account.business_id == business_id)
    )
    if cat_acc is None or cat_acc.account_type != "expense":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "category_account_id must be an Expense account")
    if paid_acc is None or paid_acc.account_type != "asset":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "paid_from_account_id must be an Asset account")

    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"
    count = db.scalar(select(func.count(Expense.id)).where(Expense.business_id == business_id)) or 0
    exp_num = f"EXP-{payload.expense_date.strftime('%Y%m%d')}-{int(count) + 1:04d}"

    je = create_journal_entry(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        can_post=True,
        commit=False,
        payload=JournalEntryCreate(
            entry_date=payload.expense_date,
            branch_id=payload.branch_id,
            reference_type="expense",
            description=f"{exp_num}: {payload.description}",
            post_immediately=True,
            lines=[
                JournalLineCreate(
                    account_id=cat_acc.id,
                    description=payload.description,
                    debit=_q(payload.amount),
                ),
                JournalLineCreate(
                    account_id=paid_acc.id,
                    description=f"Paid {payload.vendor_name or ''}".strip(),
                    credit=_q(payload.amount),
                ),
            ],
        ),
    )

    expense = Expense(
        business_id=business_id,
        branch_id=payload.branch_id,
        expense_number=exp_num,
        expense_date=payload.expense_date,
        category_account_id=cat_acc.id,
        paid_from_account_id=paid_acc.id,
        amount=_q(payload.amount),
        currency_code=currency,
        vendor_name=payload.vendor_name,
        description=payload.description.strip(),
        status="posted",
        journal_entry_id=je.id,
        created_by=actor_user_id,
    )
    db.add(expense)
    db.flush()
    je.reference_id = expense.id

    write_audit(
        db,
        action="finance.expense.create",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="expense",
        entity_id=expense.id,
        after={"expense_number": expense.expense_number, "amount": str(expense.amount)},
        commit=False,
    )
    db.commit()
    db.refresh(expense)
    return expense


# ---------------------------------------------------------------------------
# Auto-GL hooks for Phase 2 Sales, Payments, Returns & Voids
# ---------------------------------------------------------------------------

def _payment_asset_code(method: str) -> str:
    if method == "cash":
        return "1000"
    if method == "mobile_wallet":
        return "1020"
    return "1010"


def post_sale_journal(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    invoice: SalesInvoice,
    payments_by_method: list[tuple[str, Decimal]],
) -> JournalEntry | None:
    """Post balanced GL entry for a SalesInvoice (Cash/Bank/AR vs Revenue + Tax)."""
    by_code = ensure_default_chart_of_accounts(db, business_id)
    total = _q(Decimal(invoice.total_amount))
    if total <= Decimal("0"):
        return None
    tax_amt = _q(Decimal(invoice.tax_amount))
    net_rev = _q(total - tax_amt)

    lines: list[JournalLineCreate] = []
    paid_total = Decimal("0.0000")
    for method, amt in payments_by_method:
        if amt <= 0 or method == "credit":
            continue
        paid_total += _q(amt)
        lines.append(
            JournalLineCreate(
                account_id=by_code[_payment_asset_code(method)].id,
                description=f"{invoice.invoice_number} ({method})",
                debit=_q(amt),
            )
        )
    ar_amt = _q(total - paid_total)
    if ar_amt > Decimal("0"):
        lines.append(
            JournalLineCreate(
                account_id=by_code["1100"].id,
                description=f"AR {invoice.invoice_number}",
                debit=ar_amt,
            )
        )
    if net_rev > Decimal("0"):
        lines.append(
            JournalLineCreate(
                account_id=by_code["4000"].id,
                description=f"Sales {invoice.invoice_number}",
                credit=net_rev,
            )
        )
    if tax_amt > Decimal("0"):
        lines.append(
            JournalLineCreate(
                account_id=by_code["2100"].id,
                description=f"Tax {invoice.invoice_number}",
                credit=tax_amt,
            )
        )

    return create_journal_entry(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        can_post=True,
        commit=False,
        payload=JournalEntryCreate(
            entry_date=invoice.posted_at.date(),
            branch_id=invoice.branch_id,
            reference_type="sales_invoice",
            reference_id=invoice.id,
            description=f"POS/Invoice {invoice.invoice_number}",
            post_immediately=True,
            lines=lines,
        ),
    )


def post_payment_journal(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    invoice: SalesInvoice,
    method: str,
    amount: Decimal,
) -> JournalEntry:
    by_code = ensure_default_chart_of_accounts(db, business_id)
    amt = _q(amount)
    return create_journal_entry(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        can_post=True,
        commit=False,
        payload=JournalEntryCreate(
            entry_date=datetime.now(timezone.utc).date(),
            branch_id=invoice.branch_id,
            reference_type="payment",
            reference_id=invoice.id,
            description=f"Payment for {invoice.invoice_number}",
            post_immediately=True,
            lines=[
                JournalLineCreate(
                    account_id=by_code[_payment_asset_code(method)].id,
                    description=f"Payment ({method})",
                    debit=amt,
                ),
                JournalLineCreate(
                    account_id=by_code["1100"].id,
                    description=f"Settle AR {invoice.invoice_number}",
                    credit=amt,
                ),
            ],
        ),
    )


def post_return_journal(
    db: Session,
    *,
    business_id: str,
    actor_user_id: str,
    invoice: SalesInvoice,
    refund_method: str,
    refund_amount: Decimal,
) -> JournalEntry | None:
    amt = _q(refund_amount)
    if amt <= Decimal("0"):
        return None
    by_code = ensure_default_chart_of_accounts(db, business_id)
    return create_journal_entry(
        db,
        business_id=business_id,
        actor_user_id=actor_user_id,
        can_post=True,
        commit=False,
        payload=JournalEntryCreate(
            entry_date=datetime.now(timezone.utc).date(),
            branch_id=invoice.branch_id,
            reference_type="sales_return",
            reference_id=invoice.id,
            description=f"Sales return on {invoice.invoice_number}",
            post_immediately=True,
            lines=[
                JournalLineCreate(
                    account_id=by_code["4100"].id,
                    description=f"Return {invoice.invoice_number}",
                    debit=amt,
                ),
                JournalLineCreate(
                    account_id=by_code[_payment_asset_code(refund_method)].id,
                    description=f"Refund ({refund_method})",
                    credit=amt,
                ),
            ],
        ),
    )


# ---------------------------------------------------------------------------
# Bank Reconciliation
# ---------------------------------------------------------------------------

def list_bank_transactions(
    db: Session, business_id: str, bank_account_id: str | None = None
) -> list[BankTransaction]:
    stmt = select(BankTransaction).where(BankTransaction.business_id == business_id)
    if bank_account_id:
        stmt = stmt.where(BankTransaction.bank_account_id == bank_account_id)
    return list(db.scalars(stmt.order_by(BankTransaction.tx_date.desc())).all())


def create_bank_transaction(
    db: Session, business_id: str, payload: BankTransactionCreate
) -> BankTransaction:
    bank = db.scalar(
        select(BankAccount).where(
            BankAccount.id == payload.bank_account_id, BankAccount.business_id == business_id
        )
    )
    if bank is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank account not found")
    tx = BankTransaction(
        business_id=business_id,
        bank_account_id=bank.id,
        tx_date=payload.tx_date,
        amount=_q(payload.amount),
        description=payload.description.strip(),
        reference=payload.reference,
    )
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


def reconcile_bank_transaction(
    db: Session,
    business_id: str,
    actor_user_id: str,
    tx_id: str,
    journal_line_id: str,
) -> BankTransaction:
    tx = db.scalar(
        select(BankTransaction).where(
            BankTransaction.id == tx_id, BankTransaction.business_id == business_id
        )
    )
    if tx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank transaction not found")
    bank = db.get(BankAccount, tx.bank_account_id)
    assert bank is not None

    line_row = db.execute(
        select(JournalLine, JournalEntry)
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .where(
            JournalLine.id == journal_line_id,
            JournalEntry.business_id == business_id,
            JournalEntry.status == "posted",
        )
    ).first()
    if line_row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Posted journal line not found")
    jline, _ = line_row
    if jline.account_id != bank.account_id:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Journal line account does not match bank account's GL account",
        )
    signed_gl_amount = _q(Decimal(jline.debit) - Decimal(jline.credit))
    if signed_gl_amount != Decimal(tx.amount):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"Amount mismatch: bank tx {tx.amount} != ledger line {signed_gl_amount}",
        )

    tx.reconciled = True
    tx.matched_journal_line_id = jline.id
    tx.reconciled_by = actor_user_id
    tx.reconciled_at = datetime.now(timezone.utc)
    write_audit(
        db,
        action="finance.reconcile",
        business_id=business_id,
        actor_user_id=actor_user_id,
        entity_type="bank_transaction",
        entity_id=tx.id,
        after={"matched_journal_line_id": jline.id, "amount": str(tx.amount)},
        commit=False,
    )
    db.commit()
    db.refresh(tx)
    return tx


# ---------------------------------------------------------------------------
# Financial Reports (Trial Balance, P&L, Balance Sheet, Cash Flow, AR Ageing)
# ---------------------------------------------------------------------------

def _aggregate_account_balances(
    db: Session,
    business_id: str,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[ReportAccountBalance]:
    ensure_default_chart_of_accounts(db, business_id)
    accounts = list(
        db.scalars(select(Account).where(Account.business_id == business_id).order_by(Account.code)).all()
    )

    stmt = (
        select(
            JournalLine.account_id,
            func.coalesce(func.sum(JournalLine.debit), 0),
            func.coalesce(func.sum(JournalLine.credit), 0),
        )
        .join(JournalEntry, JournalEntry.id == JournalLine.journal_entry_id)
        .where(
            JournalEntry.business_id == business_id,
            JournalEntry.status.in_(["posted", "reversed"]),
        )
    )
    if start_date is not None:
        stmt = stmt.where(JournalEntry.entry_date >= start_date)
    if end_date is not None:
        stmt = stmt.where(JournalEntry.entry_date <= end_date)
    stmt = stmt.group_by(JournalLine.account_id)

    sums_by_acc = {row[0]: (_q(Decimal(row[1])), _q(Decimal(row[2]))) for row in db.execute(stmt).all()}

    out: list[ReportAccountBalance] = []
    for acc in accounts:
        dr, cr = sums_by_acc.get(acc.id, (Decimal("0.0000"), Decimal("0.0000")))
        if acc.account_type in {"asset", "expense"}:
            bal = _q(dr - cr)
        else:
            bal = _q(cr - dr)
        out.append(
            ReportAccountBalance(
                account_id=acc.id,
                code=acc.code,
                name=acc.name,
                account_type=acc.account_type,
                debit=dr,
                credit=cr,
                balance=bal,
            )
        )
    return out


def get_trial_balance(db: Session, business_id: str, as_of: date | None = None) -> TrialBalanceReport:
    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"
    end = as_of or date.today()
    rows = _aggregate_account_balances(db, business_id, end_date=end)
    non_zero = [r for r in rows if r.debit != 0 or r.credit != 0]
    total_dr = _q(sum((r.debit for r in non_zero), Decimal("0.0000")))
    total_cr = _q(sum((r.credit for r in non_zero), Decimal("0.0000")))
    return TrialBalanceReport(
        currency_code=currency,
        as_of=end,
        rows=non_zero,
        total_debits=total_dr,
        total_credits=total_cr,
        is_balanced=(total_dr == total_cr),
    )


def get_profit_and_loss(
    db: Session, business_id: str, start_date: date, end_date: date
) -> ProfitAndLossReport:
    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"
    rows = _aggregate_account_balances(db, business_id, start_date=start_date, end_date=end_date)
    income_rows = [r for r in rows if r.account_type == "income" and (r.debit != 0 or r.credit != 0)]
    expense_rows = [r for r in rows if r.account_type == "expense" and (r.debit != 0 or r.credit != 0)]
    total_income = _q(sum((r.balance for r in income_rows), Decimal("0.0000")))
    total_expenses = _q(sum((r.balance for r in expense_rows), Decimal("0.0000")))
    return ProfitAndLossReport(
        currency_code=currency,
        start_date=start_date,
        end_date=end_date,
        income_rows=income_rows,
        expense_rows=expense_rows,
        total_income=total_income,
        total_expenses=total_expenses,
        net_profit=_q(total_income - total_expenses),
    )


def get_balance_sheet(db: Session, business_id: str, as_of: date | None = None) -> BalanceSheetReport:
    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"
    end = as_of or date.today()
    rows = _aggregate_account_balances(db, business_id, end_date=end)
    assets = [r for r in rows if r.account_type == "asset" and r.balance != 0]
    liabilities = [r for r in rows if r.account_type == "liability" and r.balance != 0]
    equity = [r for r in rows if r.account_type == "equity" and r.balance != 0]

    total_income = _q(sum((r.balance for r in rows if r.account_type == "income"), Decimal("0.0000")))
    total_expenses = _q(sum((r.balance for r in rows if r.account_type == "expense"), Decimal("0.0000")))
    net_profit = _q(total_income - total_expenses)

    total_assets = _q(sum((r.balance for r in assets), Decimal("0.0000")))
    total_liabilities = _q(sum((r.balance for r in liabilities), Decimal("0.0000")))
    total_equity = _q(sum((r.balance for r in equity), Decimal("0.0000")) + net_profit)

    return BalanceSheetReport(
        currency_code=currency,
        as_of=end,
        assets=assets,
        liabilities=liabilities,
        equity=equity,
        total_assets=total_assets,
        total_liabilities=total_liabilities,
        total_equity=total_equity,
        net_profit=net_profit,
        is_balanced=(total_assets == _q(total_liabilities + total_equity)),
    )


def get_cash_flow(
    db: Session, business_id: str, start_date: date, end_date: date
) -> CashFlowReport:
    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"
    ensure_default_chart_of_accounts(db, business_id)
    cash_account_ids = set(
        db.scalars(select(BankAccount.account_id).where(BankAccount.business_id == business_id)).all()
    )
    rows = _aggregate_account_balances(db, business_id, start_date=start_date, end_date=end_date)
    cash_rows = [r for r in rows if r.account_id in cash_account_ids]
    inflows = _q(sum((r.debit for r in cash_rows), Decimal("0.0000")))
    outflows = _q(sum((r.credit for r in cash_rows), Decimal("0.0000")))
    return CashFlowReport(
        currency_code=currency,
        start_date=start_date,
        end_date=end_date,
        inflows=inflows,
        outflows=outflows,
        net_cash_flow=_q(inflows - outflows),
        accounts=cash_rows,
    )


def get_receivables_ageing(db: Session, business_id: str, as_of: date | None = None) -> ReceivablesAgeingReport:
    business = db.get(Business, business_id)
    currency = business.currency_code if business else "PKR"
    ref_date = as_of or date.today()
    invoices = list(
        db.scalars(
            select(SalesInvoice).where(
                SalesInvoice.business_id == business_id,
                SalesInvoice.status.in_(["posted", "partially_paid"]),
            )
        ).all()
    )
    cust_names = {
        c.id: c.name
        for c in db.scalars(select(Customer).where(Customer.business_id == business_id)).all()
    }
    buckets = {
        "0-30": Decimal("0.0000"),
        "31-60": Decimal("0.0000"),
        "61-90": Decimal("0.0000"),
        "90+": Decimal("0.0000"),
    }
    items: list[ReceivableAgeingRow] = []
    total = Decimal("0.0000")
    for inv in invoices:
        due = _q(Decimal(inv.total_amount) - Decimal(inv.paid_amount) - Decimal(inv.refunded_amount))
        if due <= Decimal("0"):
            continue
        p_date = inv.posted_at.date()
        days = max(0, (ref_date - p_date).days)
        if days <= 30:
            bucket = "0-30"
        elif days <= 60:
            bucket = "31-60"
        elif days <= 90:
            bucket = "61-90"
        else:
            bucket = "90+"
        buckets[bucket] = _q(buckets[bucket] + due)
        total = _q(total + due)
        items.append(
            ReceivableAgeingRow(
                invoice_id=inv.id,
                invoice_number=inv.invoice_number,
                customer_id=inv.customer_id,
                customer_name=cust_names.get(inv.customer_id or "", "Walk-in customer"),
                posted_date=p_date,
                days_outstanding=days,
                bucket=bucket,
                balance_due=due,
            )
        )
    return ReceivablesAgeingReport(
        currency_code=currency,
        as_of=ref_date,
        total_receivable=total,
        buckets=buckets,
        items=items,
    )
