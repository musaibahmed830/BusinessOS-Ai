"""Phase 4 tests — AI Voice MVP, Roman Urdu parsing, Clarification, Idempotency & RBAC (SRS §5, §15.3)."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from tests.test_phase2 import _register_verify_login, _setup_business_with_warehouse


def test_roman_urdu_expense_draft_and_idempotent_confirm(client):
    h, _, _, _ = _setup_business_with_warehouse(client, "ai1@test.com", "AIBiz")

    # Command creates draft ONLY (does not post expense automatically)
    cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={
            "text": "Kal 3,500 rupay ka petrol expense add karo",
            "language": "roman_ur",
            "stt_provider": "android_speech",
        },
    )
    assert cmd.status_code == 200
    msg = cmd.json()["data"]["assistant_message"]
    assert msg["intent_class"] == "draft"
    draft = msg["draft"]
    assert draft["action_type"] == "create_expense"
    assert draft["status"] == "draft"
    assert Decimal(draft["payload"]["amount"]) == Decimal("3500")
    assert draft["payload"]["expense_date"] == (date.today() - timedelta(days=1)).isoformat()

    # No expense yet before confirm
    assert client.get("/v1/finance/expenses", headers=h).json()["data"] == []

    # Confirm twice with same Idempotency-Key -> only 1 expense created
    c1 = client.post(
        f"/v1/ai/drafts/{draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "ai-confirm-1"},
    )
    c2 = client.post(
        f"/v1/ai/drafts/{draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "ai-confirm-1"},
    )
    assert c1.status_code == 200
    assert c2.status_code == 200
    assert c1.json()["data"]["status"] == "confirmed"
    assert c1.json()["data"]["result_entity_id"] == c2.json()["data"]["result_entity_id"]

    exps = client.get("/v1/finance/expenses", headers=h).json()["data"]
    assert len(exps) == 1
    assert Decimal(exps[0]["amount"]) == Decimal("3500")


def test_ambiguous_customer_ali_and_ambiguous_intent_clarify(client):
    h, _, _, wh_id = _setup_business_with_warehouse(client, "ai2@test.com", "ClarifyBiz")

    # Create two customers named Ali (§15.3 mandatory QA scenario)
    c1_id = client.post("/v1/customers", headers=h, json={"name": "Ali Khan", "phone": "0300111"}).json()["data"]["id"]
    client.post("/v1/customers", headers=h, json={"name": "Ali Raza", "phone": "0300222"})

    prod_id = client.post(
        "/v1/catalogue/products",
        headers=h,
        json={"name": "Service Fee", "item_type": "service", "sale_price": "12000"},
    ).json()["data"]["id"]

    # Multiple Ali matches -> must ask clarification
    cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "Ali ko 12,000 ki invoice bana do", "language": "roman_ur"},
    )
    assert cmd.status_code == 200
    draft = cmd.json()["data"]["assistant_message"]["draft"]
    assert draft["status"] == "needs_clarification"
    assert len(draft["clarification_options"]) == 2

    # User clarifies customer_id + confirms
    upd = client.patch(
        f"/v1/ai/drafts/{draft['id']}",
        headers=h,
        json={"payload_updates": {"customer_id": c1_id, "product_id": prod_id}},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["status"] == "draft"

    conf = client.post(
        f"/v1/ai/drafts/{draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "ai-inv-1"},
    )
    assert conf.status_code == 200
    assert conf.json()["data"]["result_entity_type"] == "sales_invoice"

    # Generic "Ali ko 5 hazar add kar do" -> asks Sale vs Expense (§5.1)
    ambig = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "Ali ko 5 hazar add kar do", "language": "roman_ur"},
    )
    assert ambig.status_code == 200
    ambig_draft = ambig.json()["data"]["assistant_message"]["draft"]
    assert ambig_draft["status"] == "needs_clarification"
    assert Decimal(ambig_draft["payload"]["amount"]) == Decimal("5000")


def test_ai_blocks_disabled_integration_and_unauthorised_queries(client):
    h, biz_id, _, wh_id = _setup_business_with_warehouse(client, "ai3@test.com", "GuardBiz")

    # Disabled WhatsApp integration never claims message sent (§15.3)
    wa = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "Customer ko WhatsApp reminder bhejo", "language": "roman_ur"},
    )
    assert wa.status_code == 200
    assert wa.json()["data"]["assistant_message"]["intent_class"] == "blocked"
    assert "not configured" in wa.json()["data"]["assistant_message"]["content"].lower()

    # Inventory staff cannot read profit figures via AI (§15.3)
    inv_tok = _register_verify_login(client, "invstaff4@test.com", "Inv")
    client.post(
        f"/v1/businesses/{biz_id}/members",
        headers=h,
        json={"email": "invstaff4@test.com", "role_key": "inventory_staff"},
    )
    h_inv = {"Authorization": f"Bearer {inv_tok}", "X-Business-ID": biz_id}
    client.post(f"/v1/businesses/{biz_id}/members/accept", headers=h_inv)

    profit_q = client.post(
        "/v1/ai/command",
        headers=h_inv,
        json={"text": "Is mahine profit kitna hua?", "language": "roman_ur"},
    )
    assert profit_q.status_code == 200
    assert profit_q.json()["data"]["assistant_message"]["intent_class"] == "blocked"
    assert "permission denied" in profit_q.json()["data"]["assistant_message"]["content"].lower()

    # Owner querying today's sales returns gross vs net summary
    sales_q = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "Aaj meri total sale kitni hui?", "language": "roman_ur"},
    )
    assert sales_q.status_code == 200
    assert sales_q.json()["data"]["assistant_message"]["intent_class"] == "query"
    assert "Gross sales" in sales_q.json()["data"]["assistant_message"]["content"]
    assert "Net sales" in sales_q.json()["data"]["assistant_message"]["content"]

    # Tool executions audit log populated
    tools = client.get("/v1/ai/tool-executions", headers=h).json()["data"]
    assert len(tools) >= 3


def test_ai_chat_customer_product_followup_and_greetings(client):
    h, _, _, _ = _setup_business_with_warehouse(client, "ai4@test.com", "ChatBiz")

    # 1. Greeting returns conversational help instead of "No matching records found"
    hi = client.post("/v1/ai/command", headers=h, json={"text": "hi", "language": "en"})
    assert hi.status_code == 200
    assert hi.json()["data"]["assistant_message"]["intent_class"] == "chat"
    assert "No matching records" not in hi.json()["data"]["assistant_message"]["content"]

    # 2. Roman Urdu customer creation with "ali name ka" & "musaib nam ka"
    c_ali = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "ik customer add kro ali name ka", "language": "roman_ur"},
    )
    assert c_ali.status_code == 200
    draft_ali = c_ali.json()["data"]["assistant_message"]["draft"]
    assert draft_ali["action_type"] == "create_customer"
    assert draft_ali["status"] == "draft"
    assert draft_ali["payload"]["name"] == "Ali"

    conf_ali = client.post(
        f"/v1/ai/drafts/{draft_ali['id']}/confirm",
        headers={**h, "Idempotency-Key": "cust-ali-1"},
    )
    assert conf_ali.status_code == 200
    assert conf_ali.json()["data"]["result_entity_type"] == "customer"

    c_musaib = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "customer add kro musaib nam ka", "language": "roman_ur"},
    )
    assert c_musaib.json()["data"]["assistant_message"]["draft"]["payload"]["name"] == "Musaib"

    # 3. English & Roman Urdu product creation ("add product with name shampoo" / "product add kr do shampoo")
    p1 = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "add product with name shampoo 350", "language": "en"},
    )
    d1 = p1.json()["data"]["assistant_message"]["draft"]
    assert d1["action_type"] == "create_product"
    assert d1["payload"]["name"] == "Shampoo"
    assert Decimal(d1["payload"]["sale_price"]) == Decimal("350")
    conf_p1 = client.post(
        f"/v1/ai/drafts/{d1['id']}/confirm",
        headers={**h, "Idempotency-Key": "prod-shampoo-1"},
    )
    assert conf_p1.status_code == 200
    assert conf_p1.json()["data"]["result_entity_type"] == "product"

    p2 = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "product add kr do conditioner", "language": "roman_ur"},
    )
    assert p2.json()["data"]["assistant_message"]["draft"]["payload"]["name"] == "Conditioner"

    # 4. Missing customer name -> asks cleanly, and follow-up message resolves draft!
    c_no_name = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "ik customer add kr do", "language": "roman_ur"},
    )
    conv_id = c_no_name.json()["data"]["conversation_id"]
    d_pending = c_no_name.json()["data"]["assistant_message"]["draft"]
    assert d_pending["action_type"] == "create_customer"
    assert d_pending["status"] == "needs_clarification"

    follow = client.post(
        "/v1/ai/command",
        headers=h,
        json={"conversation_id": conv_id, "text": "Zain", "language": "roman_ur"},
    )
    d_resolved = follow.json()["data"]["assistant_message"]["draft"]
    assert d_resolved["id"] == d_pending["id"]
    assert d_resolved["status"] == "draft"
    assert d_resolved["payload"]["name"] == "Zain"

    # Verify DB records created
    customers = client.get("/v1/customers", headers=h).json()["data"]
    assert any(c["name"] == "Ali" for c in customers)
    products = client.get("/v1/catalogue/products", headers=h).json()["data"]
    assert any(p["name"] == "Shampoo" for p in products)


def test_ai_all_categories_and_sections(client: TestClient):
    """AI understands every app category & section in English and Roman Urdu."""
    h = _auth_headers(client, "+923007778899", "Omni Biz")

    # Seed a product first via AI so price lookup and PO creation have a real item
    prod_cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "add product Shampoo 420", "language": "en"},
    )
    prod_draft = prod_cmd.json()["data"]["assistant_message"]["draft"]
    assert client.post(
        f"/v1/ai/drafts/{prod_draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "omni-prod-1"},
    ).status_code == 200

    # Category draft -> confirm
    cat_cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "add category Hair Care", "language": "en"},
    )
    assert cat_cmd.status_code == 200
    cat_draft = cat_cmd.json()["data"]["assistant_message"]["draft"]
    assert cat_draft["action_type"] == "create_category"
    assert cat_draft["payload"]["name"] == "Hair Care"
    cat_conf = client.post(
        f"/v1/ai/drafts/{cat_draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "omni-cat-1"},
    )
    assert cat_conf.status_code == 200
    assert cat_conf.json()["data"]["result_entity_type"] == "category"

    # Noise-word stripped product lookup ("shampoo ki price kya hai")
    price_q = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "shampoo ki price kya hai", "language": "roman_ur"},
    )
    assert price_q.status_code == 200
    assert "Shampoo" in price_q.json()["data"]["assistant_message"]["content"]
    assert "420" in price_q.json()["data"]["assistant_message"]["content"]

    # Supplier + Purchase Order draft -> confirm
    sup_cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "add supplier Metro Cash", "language": "en"},
    )
    sup_draft = sup_cmd.json()["data"]["assistant_message"]["draft"]
    assert client.post(
        f"/v1/ai/drafts/{sup_draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "omni-sup-1"},
    ).status_code == 200

    po_cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "create purchase order 5 qty Shampoo", "language": "en"},
    )
    po_draft = po_cmd.json()["data"]["assistant_message"]["draft"]
    assert po_draft["action_type"] == "create_purchase_order"
    assert po_draft["status"] == "draft"
    po_conf = client.post(
        f"/v1/ai/drafts/{po_draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "omni-po-1"},
    )
    assert po_conf.status_code == 200
    assert po_conf.json()["data"]["result_entity_type"] == "purchase_order"

    # Employee draft -> confirm
    emp_cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "add employee Bilal 45000", "language": "en"},
    )
    emp_draft = emp_cmd.json()["data"]["assistant_message"]["draft"]
    assert emp_draft["action_type"] == "create_employee"
    assert emp_draft["payload"]["full_name"] == "Bilal"
    emp_conf = client.post(
        f"/v1/ai/drafts/{emp_draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "omni-emp-1"},
    )
    assert emp_conf.status_code == 200
    assert emp_conf.json()["data"]["result_entity_type"] == "employee"

    # Project draft -> confirm
    proj_cmd = client.post(
        "/v1/ai/command",
        headers=h,
        json={"text": "create project Mobile Rollout 80000", "language": "en"},
    )
    proj_draft = proj_cmd.json()["data"]["assistant_message"]["draft"]
    assert proj_draft["action_type"] == "create_project"
    proj_conf = client.post(
        f"/v1/ai/drafts/{proj_draft['id']}/confirm",
        headers={**h, "Idempotency-Key": "omni-proj-1"},
    )
    assert proj_conf.status_code == 200
    assert proj_conf.json()["data"]["result_entity_type"] == "project"

    # Query every single app section cleanly
    section_queries = [
        ("give me overall business briefing", "Omni Biz"),
        ("show categories", "Hair Care"),
        ("list all products", "Shampoo"),
        ("balance sheet dikhao", "Balance Sheet"),
        ("profit batao", "P&L"),
        ("cash balance kitna hai", "Cash & Bank"),
        ("udhar kitna lena hai", "Receivables"),
        ("show suppliers", "Metro Cash"),
        ("show purchase orders", "Purchase Orders"),
        ("supplier payable kitna hai", "Payables"),
        ("show crm leads", "Leads"),
        ("show employees", "Bilal"),
        ("aaj ki attendance", "Attendance"),
        ("pending leave requests", "Leaves"),
        ("payroll status", "Payroll"),
        ("show tasks and projects", "Mobile Rollout"),
        ("branches and warehouses", "Branches"),
        ("enabled features in settings", "Business & Settings"),
        ("pending approvals", "Pending Approvals"),
        ("recent audit activity", "Audit Activity"),
    ]
    for q, expected_snippet in section_queries:
        res = client.post(
            "/v1/ai/command",
            headers=h,
            json={"text": q, "language": "en"},
        )
        assert res.status_code == 200, f"Query failed: {q}"
        reply = res.json()["data"]["assistant_message"]["content"]
        assert expected_snippet.lower() in reply.lower(), f"Expected '{expected_snippet}' in reply for '{q}', got: {reply}"

