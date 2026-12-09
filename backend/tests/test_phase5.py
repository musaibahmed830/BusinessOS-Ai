"""Phase 5 tests — Purchases, CRM Leads, HR/Payroll separation of duties, Tasks, Search & Settings (SRS §4.4, §4.7-4.9, §4.13)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal

from tests.test_phase2 import _register_verify_login, _setup_business_with_warehouse


def test_purchases_po_receive_stock_bill_and_payment_reconciles_gl(client):
    h, biz_id, _, wh_id = _setup_business_with_warehouse(client, "p5_purch@test.com", "PurchBiz")

    prod = client.post(
        "/v1/catalogue/products",
        headers=h,
        json={"name": "Cooking Oil 5L", "sale_price": "2500", "cost_price": "2000", "track_stock": True},
    ).json()["data"]
    sup = client.post(
        "/v1/purchases/suppliers",
        headers=h,
        json={"name": "Al-Noor Wholesalers", "phone": "03009998888", "payment_terms_days": 15},
    )
    assert sup.status_code == 201
    sup_id = sup.json()["data"]["id"]

    # Create PO
    po_res = client.post(
        "/v1/purchases/orders",
        headers=h,
        json={
            "supplier_id": sup_id,
            "warehouse_id": wh_id,
            "lines": [{"product_id": prod["id"], "quantity_ordered": "10", "unit_cost": "2000"}],
        },
    )
    assert po_res.status_code == 201
    po_id = po_res.json()["data"]["id"]
    assert Decimal(po_res.json()["data"]["total"]) == Decimal("20000")

    # Unified approvals inbox sees draft PO
    approvals = client.get("/v1/approvals", headers=h).json()["data"]
    assert any(a["entity_type"] == "purchase_order" and a["entity_id"] == po_id for a in approvals)

    # Approve + Partial Receive (4) + Full Receive (6) -> Stock balance == 10
    assert client.post(f"/v1/purchases/orders/{po_id}/approve", headers=h).json()["data"]["status"] == "approved"
    line_id = po_res.json()["data"]["lines"][0]["id"]
    r1 = client.post(
        f"/v1/purchases/orders/{po_id}/receive",
        headers=h,
        json={"items": [{"line_id": line_id, "quantity_received": "4"}]},
    )
    assert r1.status_code == 200
    assert r1.json()["data"]["status"] == "partially_received"

    r2 = client.post(f"/v1/purchases/orders/{po_id}/receive", headers=h)
    assert r2.status_code == 200
    assert r2.json()["data"]["status"] == "received"

    bals = client.get("/v1/inventory/stock", headers=h).json()["data"]
    assert Decimal(bals[0]["quantity"]) == Decimal("10")

    # Supplier Bill + Payment -> GL balanced and Payables 0
    bill = client.post(
        "/v1/purchases/bills",
        headers=h,
        json={"supplier_id": sup_id, "po_id": po_id, "total": "20000"},
    ).json()["data"]
    payables_before = client.get("/v1/purchases/payables", headers=h).json()["data"]
    assert Decimal(payables_before["total_payable"]) == Decimal("20000")

    paid = client.post(
        f"/v1/purchases/bills/{bill['id']}/payments",
        headers=h,
        json={"amount": "20000", "method": "cash"},
    )
    assert paid.status_code == 200
    assert paid.json()["data"]["status"] == "paid"
    payables_after = client.get("/v1/purchases/payables", headers=h).json()["data"]
    assert Decimal(payables_after["total_payable"]) == Decimal("0")


def test_crm_leads_conversion_and_customer_timeline(client):
    h, _, _, _ = _setup_business_with_warehouse(client, "p5_crm@test.com", "CRMBiz")

    lead = client.post(
        "/v1/crm/leads",
        headers=h,
        json={
            "title": "Karachi Mart Monthly Supply",
            "contact_name": "Bilal Ahmed",
            "phone": "03112223334",
            "expected_value": "75000",
        },
    ).json()["data"]

    upd = client.patch(f"/v1/crm/leads/{lead['id']}", headers=h, json={"stage": "proposal"})
    assert upd.status_code == 200
    assert upd.json()["data"]["stage"] == "proposal"

    conv = client.post(f"/v1/crm/leads/{lead['id']}/convert", headers=h)
    assert conv.status_code == 200
    cust_id = conv.json()["data"]["customer_id"]
    assert cust_id is not None
    assert conv.json()["data"]["stage"] == "won"

    inter = client.post(
        "/v1/crm/interactions",
        headers=h,
        json={"customer_id": cust_id, "interaction_type": "call", "summary": "Confirmed delivery schedule"},
    )
    assert inter.status_code == 201

    timeline = client.get(f"/v1/crm/customers/{cust_id}/timeline", headers=h).json()["data"]
    assert len(timeline) == 1
    assert "Confirmed delivery schedule" in timeline[0]["subtitle"]


def test_hr_payroll_maker_checker_and_leave_workflow(client):
    h_owner, biz_id, _, _ = _setup_business_with_warehouse(client, "p5_hrowner@test.com", "HRBiz")

    # Turn on maker-checker in settings
    st = client.put(f"/v1/businesses/{biz_id}/settings", headers=h_owner, json={"finance_maker_checker": "true"})
    assert st.status_code == 200

    # Invite HR manager
    tok_hr = _register_verify_login(client, "p5_hrmanager@test.com", "HR Manager")
    inv = client.post(
        f"/v1/businesses/{biz_id}/members",
        headers=h_owner,
        json={"email": "p5_hrmanager@test.com", "role_key": "hr_manager"},
    )
    assert inv.status_code == 201
    h_hr = {"Authorization": f"Bearer {tok_hr}", "X-Business-ID": biz_id}
    client.post(f"/v1/businesses/{biz_id}/members/accept", headers={"Authorization": f"Bearer {tok_hr}"})

    # Create employee + attendance + leave
    emp = client.post(
        "/v1/hr/employees",
        headers=h_hr,
        json={
            "full_name": "Usman Tariq",
            "job_role": "Store Manager",
            "base_salary": "50000",
            "overtime_hourly_rate": "500",
            "default_deduction": "2000",
        },
    ).json()["data"]

    today = date.today()
    client.post(
        "/v1/hr/attendance",
        headers=h_hr,
        json={"employee_id": emp["id"], "work_date": today.isoformat(), "status": "present", "overtime_hours": "4"},
    )
    leave = client.post(
        "/v1/hr/leaves",
        headers=h_hr,
        json={"employee_id": emp["id"], "start_date": today.isoformat(), "end_date": today.isoformat(), "reason": "Family"},
    ).json()["data"]
    assert client.post(
        f"/v1/hr/leaves/{leave['id']}/decide",
        headers=h_owner,
        json={"decision": "approved"},
    ).json()["data"]["status"] == "approved"

    # Prepare payroll by HR manager: 50000 + (4*500) - 2000 = 50000 net
    run = client.post(
        "/v1/hr/payroll",
        headers=h_hr,
        json={"period_label": "2026-12", "period_start": today.replace(day=1).isoformat(), "period_end": today.isoformat()},
    )
    assert run.status_code == 201
    run_id = run.json()["data"]["id"]
    assert Decimal(run.json()["data"]["total_net"]) == Decimal("50000")

    # Preparer CANNOT approve own payroll when maker-checker enabled (§4.8)
    self_app = client.post(f"/v1/hr/payroll/{run_id}/approve", headers=h_hr)
    assert self_app.status_code == 403

    # Owner approves and pays -> GL balanced P&L records salary expense
    assert client.post(f"/v1/hr/payroll/{run_id}/approve", headers=h_owner).json()["data"]["status"] == "approved"
    paid = client.post(f"/v1/hr/payroll/{run_id}/pay", headers=h_owner, json={"method": "bank"})
    assert paid.status_code == 200
    assert paid.json()["data"]["status"] == "paid"

    pnl = client.get("/v1/finance/reports/pnl", headers=h_owner).json()["data"]
    assert Decimal(pnl["total_expenses"]) == Decimal("50000")


def test_tasks_global_search_business_settings_toggles_and_ai_phase5(client):
    h, biz_id, _, _ = _setup_business_with_warehouse(client, "p5_tasks@test.com", "OpsBiz")

    # Feature settings defaults + toggling a module off/on
    s1 = client.get(f"/v1/businesses/{biz_id}/settings", headers=h).json()["data"]
    smap = {x["key"]: x["value"] for x in s1}
    assert smap["feature_purchases"] == "true"
    assert smap["feature_hr"] == "true"

    s2 = client.put(f"/v1/businesses/{biz_id}/settings", headers=h, json={"feature_hr": "false"}).json()["data"]
    assert {x["key"]: x["value"] for x in s2}["feature_hr"] == "false"

    # Business profile update
    upd = client.patch(f"/v1/businesses/{biz_id}", headers=h, json={"name": "OpsBiz Updated"})
    assert upd.status_code == 200
    assert upd.json()["data"]["name"] == "OpsBiz Updated"

    # Project + Task + Global Search
    proj = client.post("/v1/tasks/projects", headers=h, json={"name": "Warehouse Solar Setup", "budget": "150000"}).json()["data"]
    task = client.post(
        "/v1/tasks/items",
        headers=h,
        json={"project_id": proj["id"], "title": "Inspect generator oil", "priority": "high"},
    ).json()["data"]
    done_t = client.patch(f"/v1/tasks/items/{task['id']}", headers=h, json={"status": "done"})
    assert done_t.json()["data"]["status"] == "done"

    hits = client.get("/v1/search?q=generator", headers=h).json()["data"]
    assert any(hit["kind"] == "task" and hit["id"] == task["id"] for hit in hits)

    # AI Phase 5: create supplier via Roman Urdu chat
    ai_sup = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "supplier add kro Metro Traders naam ka", "language": "roman_ur"},
    )
    assert ai_sup.status_code == 200
    draft = ai_sup.json()["data"]["assistant_message"]["draft"]
    assert draft["action_type"] == "create_supplier"
    assert draft["payload"]["name"] == "Metro Traders"
    conf = client.post(f"/v1/ai/drafts/{draft['id']}/confirm", headers={**h, "Idempotency-Key": "ai-sup-1"})
    assert conf.status_code == 200
    assert conf.json()["data"]["result_entity_type"] == "supplier"
