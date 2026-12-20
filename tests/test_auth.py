from collections.abc import Callable

from fastapi.testclient import TestClient


def test_register_normalizes_email_and_rejects_duplicate(client: TestClient) -> None:
    payload = {"email": "  Alice@Example.COM ", "password": "password123"}
    resp1 = client.post("/api/v1/auth/register", json=payload)
    assert resp1.status_code == 201
    data = resp1.json()
    assert data["email"] == "alice@example.com"
    assert data["telegram_chat_id"] is None

    resp2 = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert resp2.status_code == 409


def test_login_success_and_wrong_password(client: TestClient) -> None:
    client.post(
        "/api/v1/auth/register",
        json={"email": "bob@example.com", "password": "secretpassword"},
    )

    ok_resp = client.post(
        "/api/v1/auth/login",
        data={"username": "BOB@example.com", "password": "secretpassword"},
    )
    assert ok_resp.status_code == 200
    body = ok_resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]

    bad_resp = client.post(
        "/api/v1/auth/login",
        data={"username": "bob@example.com", "password": "wrongpassword"},
    )
    assert bad_resp.status_code == 401


def test_me_requires_auth_and_updates_telegram_chat_id(
    client: TestClient,
    register_and_login: Callable[[str, str], dict[str, str]],
) -> None:
    unauth_resp = client.get("/api/v1/auth/me")
    assert unauth_resp.status_code == 401

    headers = register_and_login("me@example.com", "password123")
    me_resp = client.get("/api/v1/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "me@example.com"

    patch_resp = client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"telegram_chat_id": "987654321"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["telegram_chat_id"] == "987654321"
