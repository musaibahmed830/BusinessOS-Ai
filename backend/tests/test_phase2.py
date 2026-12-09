"""Phase 2 tests — Catalogue, Customers, Inventory, Sales/POS, Idempotency & RBAC (SRS §15.3)."""
from __future__ import annotations

from decimal import Decimal


def _register_verify_login(client, email: str, name: str = "User"):
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPass123!", "full_name": name, "locale": "en"},
    )
    assert reg.status_code == 201
    otp = reg.json()["data"]["dev_otp"]
    ver = client.post(
        "/v1/auth/verify",
        json={"identifier": email, "code": otp, "device_id": f"dev-{email}"},
    )
    assert ver.status_code == 200
    return ver.json()["data"]["token"]["access_token"]


def _setup_business_with_warehouse(client, email: str = "owner2@test.com", biz_name: str = "Al-Noor Mart"):
    token = _register_verify_login(client, email, "Owner")
    headers = {"Authorization": f"Bearer {token}"}
    biz_resp = client.post(
        "/v1/businesses",
        headers=headers,
        json={
            "name": biz_name,
            "country": "PK",
            "currency_code": "PKR",
            "timezone": "Asia/Karachi",
            "language": "en",
            "industry_keys": ["retail"],
        },
    )
    assert biz_resp.status_code == 201
    biz_id = biz_resp.json()["data"]["id"]
    h = {**headers, "X-Business-ID": biz_id}

    branches = client.get(f"/v1/businesses/{biz_id}/branches", headers=h).json()["data"]
    branch_id = branches[0]["id"]
    warehouses = client.get(f"/v1/businesses/{biz_id}/warehouses", headers=h).json()["data"]
    if warehouses:
        warehouse_id = warehouses[0]["id"]
    else:
        wh_resp = client.post(
            f"/v1/businesses/{biz_id}/warehouses",
            headers=h,
            json={"branch_id": branch_id, "name": "Main Warehouse", "code": "WH1"},
        )
        assert wh_resp.status_code == 201
        warehouse_id = wh_resp.json()["data"]["id"]
    return h, biz_id, branch_id, warehouse_id


def test_e2e_catalogue_receive_sale_payment_and_dashboard_reconciles(client):
    h, _, branch_id, wh_id = _setup_business_with_warehouse(client)

    # Units auto-seeded
    units = client.get("/v1/catalogue/units", headers=h).json()["data"]
    assert len(units) >= 1
    pcs_id = next(u["id"] for u in units if u["symbol"] == "pcs")

    # Create product
    prod_resp = client.post(
        "/v1/catalogue/products",
        headers=h,
        json={
            "name": "Basmati Rice 5kg",
            "sku": "RICE-5KG",
            "unit_id": pcs_id,
            "cost_price": "1200.00",
            "sale_price": "1500.00",
            "tax_rate": "0",
            "reorder_level": "5",
        },
    )
    assert prod_resp.status_code == 201
    prod_id = prod_resp.json()["data"]["id"]

    # Receive 10 units
    rec_resp = client.post(
        "/v1/inventory/receiving",
        headers={**h, "Idempotency-Key": "rec-1"},
        json={
            "warehouse_id": wh_id,
            "items": [{"product_id": prod_id, "quantity": "10", "unit_cost": "1200"}],
            "notes": "Opening stock",
        },
    )
    assert rec_resp.status_code == 201

    # Create customer
    cust_resp = client.post(
        "/v1/customers",
        headers=h,
        json={"name": "Tariq Traders", "phone": "+923001112233", "credit_limit": "50000"},
    )
    assert cust_resp.status_code == 201
    cust_id = cust_resp.json()["data"]["id"]

    # Create POS sale for 3 units, partially paid (3000 cash out of 4500)
    sale_resp = client.post(
        "/v1/sales/invoices",
        headers={**h, "Idempotency-Key": "sale-1"},
        json={
            "branch_id": branch_id,
            "warehouse_id": wh_id,
            "customer_id": cust_id,
            "invoice_type": "pos_receipt",
            "lines": [{"product_id": prod_id, "quantity": "3"}],
            "payments": [{"method": "cash", "amount": "3000"}],
        },
    )
    assert sale_resp.status_code == 201
    inv = sale_resp.json()["data"]
    assert Decimal(inv["total_amount"]) == Decimal("4500")
    assert Decimal(inv["paid_amount"]) == Decimal("3000")
    assert inv["status"] == "partially_paid"

    # Collect remaining 1500
    pay_resp = client.post(
        f"/v1/sales/invoices/{inv['id']}/payments",
        headers={**h, "Idempotency-Key": "pay-1"},
        json={"method": "bank_transfer", "amount": "1500", "reference": "TXN-100"},
    )
    assert pay_resp.status_code == 200
    assert pay_resp.json()["data"]["status"] == "paid"
    assert Decimal(pay_resp.json()["data"]["paid_amount"]) == Decimal("4500")

    # Stock balance == 7 and ledger has 2 entries (+10, -3)
    stock = client.get(f"/v1/inventory/stock?warehouse_id={wh_id}", headers=h).json()["data"]
    assert len(stock) == 1
    assert Decimal(stock[0]["quantity"]) == Decimal("7")

    ledger = client.get(f"/v1/inventory/ledger?product_id={prod_id}", headers=h).json()["data"]
    assert len(ledger) == 2

    # Dashboard summary reconciles
    dash = client.get("/v1/dashboard/summary", headers=h).json()["data"]
    assert Decimal(dash["gross_sales"]) == Decimal("4500")
    assert Decimal(dash["net_sales"]) == Decimal("4500")
    assert Decimal(dash["collections"]) == Decimal("4500")
    assert dash["invoice_count"] == 1


def test_idempotency_prevents_duplicate_sales_and_payments(client):
    h, _, branch_id, wh_id = _setup_business_with_warehouse(client, "idem@test.com")
    prod_id = client.post(
        "/v1/catalogue/products",
        headers=h,
        json={"name": "Sugar 1kg", "sale_price": "200"},
    ).json()["data"]["id"]
    client.post(
        "/v1/inventory/receiving",
        headers=h,
        json={"warehouse_id": wh_id, "items": [{"product_id": prod_id, "quantity": "10"}]},
    )

    body = {
        "branch_id": branch_id,
        "warehouse_id": wh_id,
        "lines": [{"product_id": prod_id, "quantity": "2"}],
        "payments": [{"method": "cash", "amount": "200"}],
    }
    r1 = client.post("/v1/sales/invoices", headers={**h, "Idempotency-Key": "dup-sale-key"}, json=body)
    r2 = client.post("/v1/sales/invoices", headers={**h, "Idempotency-Key": "dup-sale-key"}, json=body)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["data"]["id"] == r2.json()["data"]["id"]

    # Stock only deducted once (10 - 2 = 8)
    stock = client.get(f"/v1/inventory/stock?warehouse_id={wh_id}", headers=h).json()["data"]
    assert Decimal(stock[0]["quantity"]) == Decimal("8")

    # Different payload with same Idempotency-Key rejected 409
    r_conflict = client.post(
        "/v1/sales/invoices",
        headers={**h, "Idempotency-Key": "dup-sale-key"},
        json={**body, "notes": "changed"},
    )
    assert r_conflict.status_code == 409

    # Payment idempotency
    inv_id = r1.json()["data"]["id"]
    p1 = client.post(
        f"/v1/sales/invoices/{inv_id}/payments",
        headers={**h, "Idempotency-Key": "dup-pay-key"},
        json={"method": "cash", "amount": "200"},
    )
    p2 = client.post(
        f"/v1/sales/invoices/{inv_id}/payments",
        headers={**h, "Idempotency-Key": "dup-pay-key"},
        json={"method": "cash", "amount": "200"},
    )
    assert p1.status_code == 200
    assert p2.status_code == 200
    assert Decimal(p2.json()["data"]["paid_amount"]) == Decimal("400")
    assert len(p2.json()["data"]["payments"]) == 2


def test_transfer_in_transit_and_return_limits(client):
    h, biz_id, branch_id, wh1_id = _setup_business_with_warehouse(client, "xfer@test.com")
    wh2_id = client.post(
        f"/v1/businesses/{biz_id}/warehouses",
        headers=h,
        json={"branch_id": branch_id, "name": "Secondary Store", "code": "WH2"},
    ).json()["data"]["id"]

    prod_id = client.post(
        "/v1/catalogue/products",
        headers=h,
        json={"name": "Cooking Oil 1L", "sale_price": "500"},
    ).json()["data"]["id"]
    client.post(
        "/v1/inventory/receiving",
        headers=h,
        json={"warehouse_id": wh1_id, "items": [{"product_id": prod_id, "quantity": "10"}]},
    )

    # Transfer 4 from WH1 -> WH2: WH1 becomes 6, WH2 stays absent/0 until receive!
    tr_resp = client.post(
        "/v1/inventory/transfers",
        headers=h,
        json={
            "from_warehouse_id": wh1_id,
            "to_warehouse_id": wh2_id,
            "lines": [{"product_id": prod_id, "quantity": "4"}],
        },
    )
    assert tr_resp.status_code == 201
    tr = tr_resp.json()["data"]
    assert tr["status"] == "in_transit"

    wh1_bal = client.get(f"/v1/inventory/stock?warehouse_id={wh1_id}", headers=h).json()["data"]
    wh2_bal = client.get(f"/v1/inventory/stock?warehouse_id={wh2_id}", headers=h).json()["data"]
    assert Decimal(wh1_bal[0]["quantity"]) == Decimal("6")
    assert wh2_bal == []

    # Receive transfer -> WH2 becomes 4
    rec = client.post(f"/v1/inventory/transfers/{tr['id']}/receive", headers=h)
    assert rec.status_code == 200
    assert rec.json()["data"]["status"] == "received"
    wh2_bal_after = client.get(f"/v1/inventory/stock?warehouse_id={wh2_id}", headers=h).json()["data"]
    assert Decimal(wh2_bal_after[0]["quantity"]) == Decimal("4")

    # Negative stock blocked on sale (> 6 available in WH1)
    too_much = client.post(
        "/v1/sales/invoices",
        headers=h,
        json={
            "branch_id": branch_id,
            "warehouse_id": wh1_id,
            "lines": [{"product_id": prod_id, "quantity": "9"}],
        },
    )
    assert too_much.status_code == 409

    # Valid sale of 3 units in WH1, paid 1500
    inv = client.post(
        "/v1/sales/invoices",
        headers=h,
        json={
            "branch_id": branch_id,
            "warehouse_id": wh1_id,
            "lines": [{"product_id": prod_id, "quantity": "3"}],
            "payments": [{"method": "cash", "amount": "1500"}],
        },
    ).json()["data"]
    line_id = inv["lines"][0]["id"]

    # Over-return (4 > 3) rejected
    bad_ret = client.post(
        f"/v1/sales/invoices/{inv['id']}/returns",
        headers=h,
        json={"reason_code": "damaged", "lines": [{"invoice_line_id": line_id, "quantity": "4"}]},
    )
    assert bad_ret.status_code == 400

    # Valid return of 2 units restocks WH1 (6 - 3 + 2 = 5) and refunds 1000
    good_ret = client.post(
        f"/v1/sales/invoices/{inv['id']}/returns",
        headers=h,
        json={
            "reason_code": "customer_changed_mind",
            "restock": True,
            "lines": [{"invoice_line_id": line_id, "quantity": "2"}],
        },
    )
    assert good_ret.status_code == 201
    assert Decimal(good_ret.json()["data"]["refund_amount"]) == Decimal("1000")

    wh1_final = client.get(f"/v1/inventory/stock?warehouse_id={wh1_id}", headers=h).json()["data"]
    assert Decimal(wh1_final[0]["quantity"]) == Decimal("5")


def test_phase2_permissions_and_tenant_isolation(client):
    h_a, biz_a, branch_a, wh_a = _setup_business_with_warehouse(client, "own_a@test.com", "Biz A")
    h_b, biz_b, _, _ = _setup_business_with_warehouse(client, "own_b@test.com", "Biz B")

    # Invite sales_staff and read_only_auditor to Biz A
    sales_tok = _register_verify_login(client, "cashier@test.com", "Cashier")
    auditor_tok = _register_verify_login(client, "auditor2@test.com", "Auditor")

    client.post(
        f"/v1/businesses/{biz_a}/members",
        headers=h_a,
        json={"email": "cashier@test.com", "role_key": "sales_staff"},
    )
    client.post(
        f"/v1/businesses/{biz_a}/members",
        headers=h_a,
        json={"email": "auditor2@test.com", "role_key": "read_only_auditor"},
    )

    h_sales = {"Authorization": f"Bearer {sales_tok}", "X-Business-ID": biz_a}
    h_auditor = {"Authorization": f"Bearer {auditor_tok}", "X-Business-ID": biz_a}
    client.post(f"/v1/businesses/{biz_a}/members/accept", headers=h_sales)
    client.post(f"/v1/businesses/{biz_a}/members/accept", headers=h_auditor)

    # Owner creates & receives a product in Biz A
    prod_id = client.post(
        "/v1/catalogue/products",
        headers=h_a,
        json={"name": "Tea Pack", "sale_price": "300"},
    ).json()["data"]["id"]
    client.post(
        "/v1/inventory/receiving",
        headers=h_a,
        json={"warehouse_id": wh_a, "items": [{"product_id": prod_id, "quantity": "5"}]},
    )

    # Read-only auditor cannot create products, customers, or invoices
    assert (
        client.post(
            "/v1/catalogue/products",
            headers=h_auditor,
            json={"name": "Hack", "sale_price": "10"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/v1/sales/invoices",
            headers=h_auditor,
            json={"lines": [{"product_id": prod_id, "quantity": "1"}]},
        ).status_code
        == 403
    )

    # Sales staff can list products & create invoice, but cannot create products, receive stock, or approve returns
    assert client.get("/v1/catalogue/products", headers=h_sales).status_code == 200
    assert (
        client.post(
            "/v1/catalogue/products",
            headers=h_sales,
            json={"name": "Blocked", "sale_price": "10"},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/v1/inventory/receiving",
            headers=h_sales,
            json={"warehouse_id": wh_a, "items": [{"product_id": prod_id, "quantity": "5"}]},
        ).status_code
        == 403
    )

    inv = client.post(
        "/v1/sales/invoices",
        headers=h_sales,
        json={
            "branch_id": branch_a,
            "warehouse_id": wh_a,
            "lines": [{"product_id": prod_id, "quantity": "1"}],
            "payments": [{"method": "cash", "amount": "300"}],
        },
    )
    assert inv.status_code == 201
    inv_id = inv.json()["data"]["id"]
    line_id = inv.json()["data"]["lines"][0]["id"]

    # Sales staff cannot approve refund/return
    assert (
        client.post(
            f"/v1/sales/invoices/{inv_id}/returns",
            headers=h_sales,
            json={"reason_code": "oops", "lines": [{"invoice_line_id": line_id, "quantity": "1"}]},
        ).status_code
        == 403
    )

    # Tenant isolation: Biz B owner cannot read Biz A product/invoice or pass Biz A X-Business-ID
    assert (
        client.get(
            "/v1/catalogue/products",
            headers={**h_b, "X-Business-ID": biz_a},
        ).status_code
        == 403
    )
    assert client.get(f"/v1/catalogue/products/{prod_id}", headers=h_b).status_code == 404
    assert client.get(f"/v1/sales/invoices/{inv_id}", headers=h_b).status_code == 404
