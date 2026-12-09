"""Tenancy + permission tests (SRS §15.3 mandatory scenarios)."""
from __future__ import annotations


def _register_and_verify(client, email, device="dev-owner"):
    reg = client.post(
        "/v1/auth/register",
        json={"email": email, "password": "StrongPass123!", "full_name": "Owner", "locale": "en"},
    ).json()["data"]
    otp = reg["dev_otp"]
    token = client.post(
        "/v1/auth/verify", json={"identifier": email, "code": otp, "device_id": device}
    ).json()["data"]["token"]
    return token


def _auth(token):
    access = token["access_token"] if isinstance(token, dict) else token
    return {"Authorization": f"Bearer {access}"}


def _biz(token, business_id):
    """Headers with both auth and tenant scope (X-Business-ID, SRS §8.2)."""
    h = _auth(token)
    h["X-Business-ID"] = business_id
    return h


def _create_business(client, token, name="My Store", industry=None):
    payload = {
        "name": name,
        "country": "PK",
        "currency_code": "PKR",
        "timezone": "Asia/Karachi",
        "language": "en",
        "industry_keys": industry or ["retail"],
    }
    resp = client.post("/v1/businesses", json=payload, headers=_auth(token))
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]


# ---------------------------------------------------------------------------
# Business creation validation (UC-01)
# ---------------------------------------------------------------------------

def test_create_business_validates_currency(client):
    token = _register_and_verify(client, "a@test.com")
    resp = client.post(
        "/v1/businesses",
        json={"name": "X", "country": "PK", "currency_code": "XXX", "timezone": "Asia/Karachi"},
        headers=_auth(token),
    )
    assert resp.status_code == 422  # unsupported currency


def test_create_business_validates_language(client):
    token = _register_and_verify(client, "a2@test.com")
    resp = client.post(
        "/v1/businesses",
        json={"name": "X", "country": "PK", "currency_code": "PKR", "timezone": "Asia/Karachi", "language": "xx"},
        headers=_auth(token),
    )
    assert resp.status_code == 422


def test_create_business_and_list(client):
    token = _register_and_verify(client, "b@test.com")
    biz = _create_business(client, token)
    assert biz["country"] == "PK"
    assert biz["currency_code"] == "PKR"

    listed = client.get("/v1/businesses", headers=_auth(token)).json()["data"]
    assert len(listed) == 1
    assert listed[0]["id"] == biz["id"]


def test_head_office_branch_created(client):
    token = _register_and_verify(client, "ho@test.com")
    biz = _create_business(client, token)
    branches = client.get(f"/v1/businesses/{biz['id']}/branches", headers=_biz(token, biz["id"])).json()["data"]
    assert len(branches) == 1
    assert branches[0]["is_head_office"] is True


# ---------------------------------------------------------------------------
# Tenant isolation (SRS §15.3: "A cashier from Business A must never read
# Business B records by changing an ID in an API request")
# ---------------------------------------------------------------------------

def test_tenant_isolation_two_businesses(client):
    token_a = _register_and_verify(client, "a3@test.com")
    biz_a = _create_business(client, token_a, name="Store A")

    token_b = _register_and_verify(client, "b3@test.com")
    biz_b = _create_business(client, token_b, name="Store B")

    # User A tries to read B's branches (header swapped)
    resp = client.get(f"/v1/businesses/{biz_b['id']}/branches", headers=_biz(token_a, biz_b["id"]))
    assert resp.status_code == 403

    # User B cannot create a branch in A's business
    resp = client.post(
        f"/v1/businesses/{biz_a['id']}/branches",
        json={"name": "Intruder Branch"},
        headers=_biz(token_b, biz_a["id"]),
    )
    assert resp.status_code == 403


def test_missing_business_header_rejected(client):
    token = _register_and_verify(client, "nh@test.com")
    biz = _create_business(client, token)
    resp = client.get(f"/v1/businesses/{biz['id']}/branches", headers=_auth(token))
    assert resp.status_code == 400  # X-Business-ID required


# ---------------------------------------------------------------------------
# View-only role cannot mutate via API (SRS §15.3)
# ---------------------------------------------------------------------------

def test_view_only_role_cannot_mutate(client):
    owner_token = _register_and_verify(client, "own1@test.com")
    biz = _create_business(client, owner_token, name="Shop")

    auditor = _register_and_verify(client, "aud1@test.com")
    invite = client.post(
        f"/v1/businesses/{biz['id']}/members",
        json={"email": "aud1@test.com", "role_key": "read_only_auditor"},
        headers=_biz(owner_token, biz["id"]),
    )
    assert invite.status_code == 201, invite.text

    accept = client.post(f"/v1/businesses/{biz['id']}/members/accept", headers=_auth(auditor))
    assert accept.status_code == 200

    # Auditor can view branches (read permission)
    view = client.get(f"/v1/businesses/{biz['id']}/branches", headers=_biz(auditor, biz["id"]))
    assert view.status_code == 200

    # Auditor cannot create a branch
    create = client.post(
        f"/v1/businesses/{biz['id']}/branches",
        json={"name": "Hack Branch"},
        headers=_biz(auditor, biz["id"]),
    )
    assert create.status_code == 403

    # Auditor cannot invite members
    invite2 = client.post(
        f"/v1/businesses/{biz['id']}/members",
        json={"email": "victim@test.com", "role_key": "sales_staff"},
        headers=_biz(auditor, biz["id"]),
    )
    assert invite2.status_code == 403


# ---------------------------------------------------------------------------
# Invite / accept flow (UC-02)
# ---------------------------------------------------------------------------

def test_invite_and_accept_flow(client):
    owner_token = _register_and_verify(client, "inv-owner@test.com")
    biz = _create_business(client, owner_token, name="Biz")

    staff = _register_and_verify(client, "inv-staff@test.com")

    invite = client.post(
        f"/v1/businesses/{biz['id']}/members",
        json={"email": "inv-staff@test.com", "role_key": "sales_staff"},
        headers=_biz(owner_token, biz["id"]),
    )
    assert invite.status_code == 201, invite.text
    assert invite.json()["data"]["status"] == "pending"

    accept = client.post(f"/v1/businesses/{biz['id']}/members/accept", headers=_auth(staff))
    assert accept.status_code == 200
    assert accept.json()["data"]["status"] == "active"

    listed = client.get("/v1/businesses", headers=_auth(staff)).json()["data"]
    assert any(b["id"] == biz["id"] for b in listed)


def test_membership_pending_blocks_access(client):
    owner_token = _register_and_verify(client, "p1@test.com")
    biz = _create_business(client, owner_token, name="PendingBiz")
    staff = _register_and_verify(client, "p2@test.com")

    client.post(
        f"/v1/businesses/{biz['id']}/members",
        json={"email": "p2@test.com", "role_key": "sales_staff"},
        headers=_biz(owner_token, biz["id"]),
    )

    # Before accepting, staff should not see the business
    listed = client.get("/v1/businesses", headers=_auth(staff)).json()["data"]
    assert all(b["id"] != biz["id"] for b in listed)

    # And cannot access its branches
    resp = client.get(f"/v1/businesses/{biz['id']}/branches", headers=_biz(staff, biz["id"]))
    assert resp.status_code == 403


def test_non_owner_cannot_invite(client):
    owner_token = _register_and_verify(client, "n1@test.com")
    biz = _create_business(client, owner_token, name="NBiz")
    staff = _register_and_verify(client, "n2@test.com")
    client.post(
        f"/v1/businesses/{biz['id']}/members",
        json={"email": "n2@test.com", "role_key": "sales_staff"},
        headers=_biz(owner_token, biz["id"]),
    )
    client.post(f"/v1/businesses/{biz['id']}/members/accept", headers=_auth(staff))

    resp = client.post(
        f"/v1/businesses/{biz['id']}/members",
        json={"email": "n3@test.com", "role_key": "admin"},
        headers=_biz(staff, biz["id"]),
    )
    assert resp.status_code == 403


# ---------------------------------------------------------------------------
# Branches & warehouses
# ---------------------------------------------------------------------------

def test_branches_and_warehouses(client):
    token = _register_and_verify(client, "bw@test.com")
    biz = _create_business(client, token, name="Main")

    branch = client.post(
        f"/v1/businesses/{biz['id']}/branches",
        json={"name": "Branch 2", "code": "B2"},
        headers=_biz(token, biz["id"]),
    ).json()["data"]

    wh = client.post(
        f"/v1/businesses/{biz['id']}/warehouses",
        json={"branch_id": branch["id"], "name": "WH-A", "code": "WHA"},
        headers=_biz(token, biz["id"]),
    ).json()["data"]
    assert wh["branch_id"] == branch["id"]

    warehouses = client.get(f"/v1/businesses/{biz['id']}/warehouses", headers=_biz(token, biz["id"])).json()["data"]
    assert len(warehouses) == 1


def test_warehouse_wrong_branch_rejected(client):
    token = _register_and_verify(client, "wb@test.com")
    biz = _create_business(client, token, name="WBiz")
    resp = client.post(
        f"/v1/businesses/{biz['id']}/warehouses",
        json={"branch_id": "not-a-branch", "name": "WH-X"},
        headers=_biz(token, biz["id"]),
    )
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Audit trail (SRS §3.1)
# ---------------------------------------------------------------------------

def test_audit_trail_written(client):
    token = _register_and_verify(client, "aud2@test.com")
    biz = _create_business(client, token, name="Audited")

    events = client.get(f"/v1/businesses/{biz['id']}/audit", headers=_biz(token, biz["id"])).json()["data"]
    actions = [e["action"] for e in events]
    assert "business.create" in actions


# ---------------------------------------------------------------------------
# Roles & permissions catalogue (role-filtered navigation, SRS §3)
# ---------------------------------------------------------------------------

def test_roles_catalogue(client):
    token = _register_and_verify(client, "r1@test.com")
    biz = _create_business(client, token)
    roles = client.get("/v1/roles", headers=_biz(token, biz["id"])).json()["data"]
    keys = {r["key"] for r in roles}
    assert {"owner", "business_admin", "branch_manager", "accountant", "sales_staff", "inventory_staff", "hr_manager", "read_only_auditor"} <= keys


def test_me_businesses_with_permissions(client):
    owner = _register_and_verify(client, "mb@test.com")
    biz = _create_business(client, owner, name="PermCheck")
    data = client.get("/v1/me/businesses", headers=_auth(owner)).json()["data"]
    assert len(data) == 1
    assert data[0]["role_key"] == "owner"
    assert "sales.create" in data[0]["permissions"]
    assert "business.view" in data[0]["permissions"]
