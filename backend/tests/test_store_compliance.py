"""Store approval compliance tests — Account deletion, export, password change, sessions, AI flag & legal URLs."""
from __future__ import annotations

from tests.test_phase2 import _setup_business_with_warehouse


def test_legal_public_pages(client):
    for path in ("/privacy", "/terms", "/account-deletion"):
        r = client.get(path)
        assert r.status_code == 200
        assert "BusinessOS AI" in r.text


def test_account_export_change_password_sessions_and_permanent_delete(client):
    h, biz_id, _, _ = _setup_business_with_warehouse(client, "store_user@test.com", "StoreBiz")

    # Export personal data
    exp = client.get("/v1/auth/export-data", headers=h)
    assert exp.status_code == 200
    assert exp.json()["data"]["user"]["email"] == "store_user@test.com"
    assert len(exp.json()["data"]["businesses"]) == 1

    # Sessions list
    sess = client.get("/v1/auth/sessions", headers=h)
    assert sess.status_code == 200
    assert len(sess.json()["data"]) >= 1

    # Change password
    cp = client.post(
        "/v1/auth/change-password",
        headers=h,
        json={"current_password": "StrongPass123!", "new_password": "NewStrongPass456!"},
    )
    assert cp.status_code == 200

    # Wrong password rejected on delete
    bad_del = client.post("/v1/auth/delete-account", headers=h, json={"password": "WrongPassword"})
    assert bad_del.status_code == 401

    # Valid delete anonymizes PII & blocks subsequent login
    ok_del = client.post(
        "/v1/auth/delete-account",
        headers=h,
        json={"password": "NewStrongPass456!", "reason": "No longer needed"},
    )
    assert ok_del.status_code == 200
    assert ok_del.json()["data"]["deleted"] is True

    login_after = client.post(
        "/v1/auth/login",
        json={"identifier": "store_user@test.com", "password": "NewStrongPass456!", "device_id": "test-device"},
    )
    assert login_after.status_code == 401


def test_ai_flag_message_logs_audit(client):
    h, biz_id, _, _ = _setup_business_with_warehouse(client, "ai_flag@test.com", "FlagBiz")
    res = client.post("/v1/ai/messages/msg-123/flag", headers=h, json={"reason": "inaccurate"})
    assert res.status_code == 200
    assert res.json()["data"]["flagged"] is True
