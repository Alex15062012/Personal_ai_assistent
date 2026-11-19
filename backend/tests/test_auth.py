"""Tests for authentication (Task 3)."""

import pytest

from app.config import settings as app_settings
from app.services.auth_service import AuthError, auth_service


# --- Unit: hashing + JWT --- #

def test_password_hash_and_verify():
    h = auth_service.hash_password("secret123")
    assert h != "secret123"
    assert auth_service.verify_password("secret123", h) is True
    assert auth_service.verify_password("wrong", h) is False


def test_jwt_roundtrip():
    token = auth_service.create_access_token({"sub": 1, "username": "admin", "role": "admin"})
    payload = auth_service.decode_token(token, "access")
    assert payload["username"] == "admin"
    assert payload["type"] == "access"


def test_decode_wrong_token_type_rejected():
    refresh = auth_service.create_refresh_token({"sub": 1, "username": "admin"})
    with pytest.raises(AuthError):
        auth_service.decode_token(refresh, "access")


def test_authenticate_user_success_and_failure(admin_password):
    user = auth_service.authenticate_user("admin", admin_password)
    assert user["role"] == "admin"
    with pytest.raises(AuthError):
        auth_service.authenticate_user("admin", "wrong-password")
    with pytest.raises(AuthError):
        auth_service.authenticate_user("intruder", admin_password)


# --- Endpoint: login + protection --- #

@pytest.mark.asyncio
async def test_login_returns_tokens(client, admin_password):
    resp = await client.post(
        "/api/auth/login", json={"username": "admin", "password": admin_password}
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["username"] == "admin"


@pytest.mark.asyncio
async def test_login_bad_password_401(client):
    resp = await client.post(
        "/api/auth/login", json={"username": "admin", "password": "nope"}
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_requires_token(client):
    resp = await client.get("/api/conversations/")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_with_token(client, auth_headers):
    resp = await client.get("/api/conversations/", headers=auth_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_me_endpoint(client, auth_headers):
    resp = await client.get("/api/auth/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["username"] == "admin"


@pytest.mark.asyncio
async def test_health_is_public(client):
    resp = await client.get("/api/health")
    assert resp.status_code == 200


# --- Download protection + token-in-query for working links --- #

@pytest.mark.asyncio
async def test_download_requires_auth(client):
    (app_settings.UPLOAD_DIR / "secret.txt").write_text("data", encoding="utf-8")
    resp = await client.get("/uploads/secret.txt")
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_download_with_header(client, auth_headers):
    (app_settings.UPLOAD_DIR / "ok.txt").write_text("data", encoding="utf-8")
    resp = await client.get("/uploads/ok.txt", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.content == b"data"


@pytest.mark.asyncio
async def test_download_with_query_token(client, auth_token):
    (app_settings.UPLOAD_DIR / "link.txt").write_text("linked", encoding="utf-8")
    resp = await client.get(f"/uploads/link.txt?token={auth_token}")
    assert resp.status_code == 200
    assert resp.content == b"linked"


@pytest.mark.asyncio
async def test_download_path_traversal_blocked(client, auth_headers):
    resp = await client.get("/uploads/..%2f..%2fconfig.py", headers=auth_headers)
    assert resp.status_code in (400, 404)


# --- Change password --- #

@pytest.mark.asyncio
async def test_change_password_flow(client, auth_headers, admin_password):
    resp = await client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={"current_password": admin_password, "new_password": "brand-new-pass-9"},
    )
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # New password now works, old one fails.
    ok = await client.post(
        "/api/auth/login", json={"username": "admin", "password": "brand-new-pass-9"}
    )
    assert ok.status_code == 200
    old = await client.post(
        "/api/auth/login", json={"username": "admin", "password": admin_password}
    )
    assert old.status_code == 401


@pytest.mark.asyncio
async def test_auth_status_registered(client):
    # conftest configures an admin hash -> registered.
    resp = await client.get("/api/auth/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["registered"] is True
    assert body["auth_enabled"] is True


@pytest.mark.asyncio
async def test_register_first_run(client, monkeypatch):
    # Clear any configured admin so this is a genuine first run.
    monkeypatch.setattr(app_settings, "AUTH_ADMIN_PASSWORD_HASH", "")
    auth_service._state_file.unlink(missing_ok=True)

    status = await client.get("/api/auth/status")
    assert status.json()["registered"] is False

    reg = await client.post(
        "/api/auth/register", json={"username": "owner", "password": "first-pass-123"}
    )
    assert reg.status_code == 201
    assert reg.json()["access_token"]
    assert reg.json()["username"] == "owner"

    # Now registered; login with the new credentials works.
    assert (await client.get("/api/auth/status")).json()["registered"] is True
    login = await client.post(
        "/api/auth/login", json={"username": "owner", "password": "first-pass-123"}
    )
    assert login.status_code == 200


@pytest.mark.asyncio
async def test_register_conflict_when_already_registered(client):
    # conftest already configured an admin -> registration must be rejected.
    resp = await client.post(
        "/api/auth/register", json={"username": "someone", "password": "another-pass-1"}
    )
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_change_password_wrong_current(client, auth_headers):
    resp = await client.post(
        "/api/auth/change-password",
        headers=auth_headers,
        json={"current_password": "incorrect", "new_password": "whatever-12"},
    )
    assert resp.status_code == 400
