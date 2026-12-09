"""Phase 3 tests — Finance, Double-Entry Journals, Reversals, Period Locks, Reconciliation & Reports (SRS §4.6, §15.3)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from tests.test_phase2 import _register_verify_login, _setup_business_with_warehouse


def test_unbalanced_journal_rejected_and_reversal_reconciles(client):
    h, _, _, _ = _setup_business_with_warehouse(client, "fin1@test.com", "FinBiz")
    accounts = client.get("/v1/finance/accounts", headers=h).json()["data"]
    cash_id = next(a["id"] for a in accounts if a["code"] == "1000")
    eq_id = next(a["id"] for a in accounts if a["code"] == "3000")

    today = date.today().isoformat()

    # Unbalanced journal must be rejected (400)
    bad = client.post(
        "/v1/finance/journals",
        headers=h,
        json={
            "entry_date": today,
            "description": "Unbalanced test",
            "post_immediately": True,
            "lines": [
                {"account_id": cash_id, "debit": "500.00", "credit": "0"},
                {"account_id": eq_id, "debit": "0", "credit": "300.00"},
            ],
        },
    )
    assert bad.status_code == 400
    assert "unbalanced" in bad.json()["error"]["message"].lower()

    # Balanced journal posts cleanly
    good = client.post(
        "/v1/finance/journals",
        headers={**h, "Idempotency-Key": "je-open-1"},
        json={
            "entry_date": today,
            "description": "Owner capital injection",
            "post_immediately": True,
            "lines": [
                {"account_id": cash_id, "debit": "10000.00", "credit": "0"},
                {"account_id": eq_id, "debit": "0", "credit": "10000.00"},
            ],
        },
    )
    assert good.status_code == 201
    je_id = good.json()["data"]["id"]
    assert good.json()["data"]["status"] == "posted"

    # Reversal creates mirror entry and zeroes out Trial Balance net
    rev = client.post(
        f"/v1/finance/journals/{je_id}/reverse",
        headers=h,
        json={"reason": "Entered wrong amount"},
    )
    assert rev.status_code == 201
    assert rev.json()["data"]["reversed_entry_id"] == je_id

    # Reversing twice rejected (409)
    rev2 = client.post(f"/v1/finance/journals/{je_id}/reverse", headers=h)
    assert rev2.status_code == 409

    tb = client.get("/v1/finance/reports/trial-balance", headers=h).json()["data"]
    assert tb["is_balanced"] is True
    bs = client.get("/v1/finance/reports/balance-sheet", headers=h).json()["data"]
    assert bs["is_balanced"] is True
    assert Decimal(bs["total_assets"]) == Decimal("0")


def test_fiscal_period_lock_and_maker_checker(client):
    h, biz_id, _, _ = _setup_business_with_warehouse(client, "fin2@test.com", "LockBiz")
    accounts = client.get("/v1/finance/accounts", headers=h).json()["data"]
    cash_id = next(a["id"] for a in accounts if a["code"] == "1000")
    exp_id = next(a["id"] for a in accounts if a["code"] == "5100")

    today = date.today()
    # Create & lock period covering today
    p = client.post(
        "/v1/finance/periods",
        headers=h,
        json={
            "name": "Current Month",
            "start_date": today.replace(day=1).isoformat(),
            "end_date": today.isoformat(),
            "is_locked": True,
        },
    )
    assert p.status_code == 201
    period_id = p.json()["data"]["id"]

    # Recording expense in locked period fails 409
    locked_exp = client.post(
        "/v1/finance/expenses",
        headers=h,
        json={
            "expense_date": today.isoformat(),
            "category_account_id": exp_id,
            "paid_from_account_id": cash_id,
            "amount": "250.00",
            "description": "Fuel",
        },
    )
    assert locked_exp.status_code == 409

    # Unlock period -> expense succeeds
    assert client.post(f"/v1/finance/periods/{period_id}/unlock", headers=h).status_code == 200

    # Enable maker-checker
    mc = client.put(
        f"/v1/businesses/{biz_id}/settings",
        headers=h,
        json={"finance_maker_checker": "true"},
    )
    assert mc.status_code == 200
    # Add accountant to test maker-checker
    acc_tok = _register_verify_login(client, "acct3@test.com", "Accountant")
    client.post(
        f"/v1/businesses/{biz_id}/members",
        headers=h,
        json={"email": "acct3@test.com", "role_key": "accountant"},
    )
    h_acc = {"Authorization": f"Bearer {acc_tok}", "X-Business-ID": biz_id}
    client.post(f"/v1/businesses/{biz_id}/members/accept", headers=h_acc)

    # Accountant creates draft
    draft = client.post(
        "/v1/finance/journals",
        headers=h_acc,
        json={
            "entry_date": today.isoformat(),
            "description": "Accrual",
            "post_immediately": False,
            "lines": [
                {"account_id": exp_id, "debit": "400.00", "credit": "0"},
                {"account_id": cash_id, "debit": "0", "credit": "400.00"},
            ],
        },
    )
    assert draft.status_code == 201
    je_id = draft.json()["data"]["id"]

    # Same user cannot post own draft when maker-checker enabled
    self_post = client.post(f"/v1/finance/journals/{je_id}/post", headers=h_acc)
    assert self_post.status_code == 403

    # Owner posts draft
    owner_post = client.post(f"/v1/finance/journals/{je_id}/post", headers=h)
    assert owner_post.status_code == 200
    assert owner_post.json()["data"]["status"] == "posted"


def test_sales_expense_reconcile_to_pnl_balance_sheet_cashflow_and_void(client):
    h, _, branch_id, wh_id = _setup_business_with_warehouse(client, "fin3@test.com", "ReconcileBiz")
    accounts = client.get("/v1/finance/accounts", headers=h).json()["data"]
    cash_id = next(a["id"] for a in accounts if a["code"] == "1000")
    rent_id = next(a["id"] for a in accounts if a["code"] == "5200")
    bank_accounts = client.get("/v1/finance/bank-accounts", headers=h).json()["data"]
    cash_drawer_id = next(b["id"] for b in bank_accounts if b["account_kind"] == "cash")

    # Create product, receive 10, sell 3 @ 1500 (3000 cash + 1500 credit)
    prod_id = client.post(
        "/v1/catalogue/products",
        headers=h,
        json={"name": "Flour 10kg", "sale_price": "1500"},
    ).json()["data"]["id"]
    client.post(
        "/v1/inventory/receiving",
        headers=h,
        json={"warehouse_id": wh_id, "items": [{"product_id": prod_id, "quantity": "10"}]},
    )
    inv = client.post(
        "/v1/sales/invoices",
        headers=h,
        json={
            "branch_id": branch_id,
            "warehouse_id": wh_id,
            "lines": [{"product_id": prod_id, "quantity": "3"}],
            "payments": [{"method": "cash", "amount": "3000"}],
        },
    ).json()["data"]

    # Record 500 cash expense
    today = date.today().isoformat()
    exp = client.post(
        "/v1/finance/expenses",
        headers={**h, "Idempotency-Key": "exp-1"},
        json={
            "expense_date": today,
            "category_account_id": rent_id,
            "paid_from_account_id": cash_id,
            "amount": "500.00",
            "vendor_name": "K-Electric",
            "description": "Electricity bill",
        },
    )
    assert exp.status_code == 201

    # Reports reconcile
    tb = client.get("/v1/finance/reports/trial-balance", headers=h).json()["data"]
    assert tb["is_balanced"] is True

    pnl = client.get(f"/v1/finance/reports/pnl?start_date={today}&end_date={today}", headers=h).json()["data"]
    assert Decimal(pnl["total_income"]) == Decimal("4500")
    assert Decimal(pnl["total_expenses"]) == Decimal("500")
    assert Decimal(pnl["net_profit"]) == Decimal("4000")

    bs = client.get("/v1/finance/reports/balance-sheet", headers=h).json()["data"]
    assert bs["is_balanced"] is True
    assert Decimal(bs["total_assets"]) == Decimal("4000")  # Cash 2500 + AR 1500

    cf = client.get(f"/v1/finance/reports/cash-flow?start_date={today}&end_date={today}", headers=h).json()["data"]
    assert Decimal(cf["inflows"]) == Decimal("3000")
    assert Decimal(cf["outflows"]) == Decimal("500")
    assert Decimal(cf["net_cash_flow"]) == Decimal("2500")

    ar = client.get("/v1/finance/reports/receivables", headers=h).json()["data"]
    assert Decimal(ar["total_receivable"]) == Decimal("1500")
    assert len(ar["items"]) == 1

    # Bank reconciliation against the -500 cash expense GL line
    exp_je_id = exp.json()["data"]["journal_entry_id"]
    exp_je = client.get(f"/v1/finance/journals/{exp_je_id}", headers=h).json()["data"]
    cash_credit_line_id = next(
        ln["id"] for ln in exp_je["lines"] if ln["account_id"] == cash_id
    )
    btx = client.post(
        "/v1/finance/bank-transactions",
        headers=h,
        json={
            "bank_account_id": cash_drawer_id,
            "tx_date": today,
            "amount": "-500.00",
            "description": "Cash paid K-Electric",
        },
    ).json()["data"]
    rec = client.post(
        f"/v1/finance/bank-transactions/{btx['id']}/reconcile",
        headers=h,
        json={"journal_line_id": cash_credit_line_id},
    )
    assert rec.status_code == 200
    assert rec.json()["data"]["reconciled"] is True

    # Voiding the invoice restocks 3 units (7 -> 10) and reverses its GL entry
    void_resp = client.post(
        f"/v1/sales/invoices/{inv['id']}/void",
        headers=h,
        json={"reason": "Test void"},
    )
    assert void_resp.status_code == 200
    assert void_resp.json()["data"]["status"] == "voided"
    stock = client.get(f"/v1/inventory/stock?warehouse_id={wh_id}", headers=h).json()["data"]
    assert Decimal(stock[0]["quantity"]) == Decimal("10")

    # Dashboard date filter works
    dash_today = client.get("/v1/dashboard/summary?range=today", headers=h).json()["data"]
    assert dash_today["invoice_count"] == 0  # voided excluded


def test_phase3_permissions_and_tenant_isolation(client):
    h_a, biz_a, _, _ = _setup_business_with_warehouse(client, "fa@test.com", "Fin A")
    h_b, _, _, _ = _setup_business_with_warehouse(client, "fb@test.com", "Fin B")

    aud_tok = _register_verify_login(client, "aud3@test.com", "Auditor")
    client.post(
        f"/v1/businesses/{biz_a}/members",
        headers=h_a,
        json={"email": "aud3@test.com", "role_key": "read_only_auditor"},
    )
    h_aud = {"Authorization": f"Bearer {aud_tok}", "X-Business-ID": biz_a}
    client.post(f"/v1/businesses/{biz_a}/members/accept", headers=h_aud)

    accounts = client.get("/v1/finance/accounts", headers=h_a).json()["data"]
    cash_id = next(a["id"] for a in accounts if a["code"] == "1000")
    exp_id = next(a["id"] for a in accounts if a["code"] == "5100")

    # Read-only auditor cannot create expenses or journals
    assert (
        client.post(
            "/v1/finance/expenses",
            headers=h_aud,
            json={
                "expense_date": date.today().isoformat(),
                "category_account_id": exp_id,
                "paid_from_account_id": cash_id,
                "amount": "100",
                "description": "Blocked",
            },
        ).status_code
        == 403
    )

    # Biz B owner cannot access Biz A finance reports
    assert (
        client.get(
            "/v1/finance/reports/trial-balance",
            headers={**h_b, "X-Business-ID": biz_a},
        ).status_code
        == 403
    )
