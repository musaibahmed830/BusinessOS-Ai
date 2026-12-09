"""Auth flow tests (SRS §15.2, §15.3 mandatory scenarios)."""
from __future__ import annotations


def _register(client, email="owner@test.com", password="StrongPass123!", name="Owner User"):
    return client.post(
        "/v1/auth/register",
        json={"email": email, "password": password, "full_name": name, "locale": "en"},
    )


def _verify(client, email="owner@test.com", code="123456", device_id="device-1"):
    return client.post(
        "/v1/auth/verify",
        json={"identifier": email, "code": code, "device_id": device_id},
    )


def test_register_returns_dev_otp(client):
    resp = _register(client)
    assert resp.status_code == 201
    body = resp.json()["data"]
    assert body["message"] == "Verification code sent"
    assert len(body["dev_otp"]) == 6


def test_duplicate_register_conflicts(client):
    _register(client)
    resp = _register(client, email="owner@test.com")
    assert resp.status_code == 409


def test_verify_activates_and_returns_tokens(client):
    reg = _register(client)
    otp = reg.json()["data"]["dev_otp"]
    resp = _verify(client, code=otp)
    assert resp.status_code == 200
    token = resp.json()["data"]["token"]
    assert token["access_token"]
    assert token["refresh_token"]
    assert token["token_type"] == "bearer"


def test_verify_with_wrong_code_rejected(client):
    _register(client)
    resp = _verify(client, code="000000")
    assert resp.status_code == 400


def test_login_after_verify(client):
    _register(client)
    otp = client.post(
        "/v1/auth/register", json={"email": "u@test.com", "password": "StrongPass123!", "full_name": "U"}
    ).json()["data"]["dev_otp"]
    client.post("/v1/auth/verify", json={"identifier": "u@test.com", "code": otp, "device_id": "dev-u1"})
    resp = client.post(
        "/v1/auth/login",
        json={"identifier": "u@test.com", "password": "StrongPass123!", "device_id": "dev-u1"},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["access_token"]


def test_login_wrong_password_rejected(client):
    _register(client)
    resp = client.post(
        "/v1/auth/login",
        json={"identifier": "owner@test.com", "password": "WrongPass1!", "device_id": "dev-o1"},
    )
    assert resp.status_code == 401


def test_refresh_rotation_invalidates_old_token(client):
    _register(client)
    otp = client.post(
        "/v1/auth/register", json={"email": "r@test.com", "password": "StrongPass123!", "full_name": "R"}
    ).json()["data"]["dev_otp"]
    token = client.post(
        "/v1/auth/verify", json={"identifier": "r@test.com", "code": otp, "device_id": "dev-r1"}
    ).json()["data"]["token"]

    # First refresh works
    r1 = client.post("/v1/auth/refresh", json={"refresh_token": token["refresh_token"]})
    assert r1.status_code == 200
    new_token = r1.json()["data"]["refresh_token"]

    # Old refresh token is now invalid (rotation)
    r2 = client.post("/v1/auth/refresh", json={"refresh_token": token["refresh_token"]})
    assert r2.status_code == 401

    # New refresh token works
    r3 = client.post("/v1/auth/refresh", json={"refresh_token": new_token})
    assert r3.status_code == 200


def test_protected_route_without_token_rejected(client):
    resp = client.get("/v1/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"
    assert resp.json()["error"]["message"] == "Not authenticated"


def test_duplicate_register_returns_error_envelope(client):
    _register(client)
    resp = _register(client, email="owner@test.com")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "CONFLICT"
    assert "already exists" in resp.json()["error"]["message"]
