from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def test_login_and_me(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.get("/api/auth/me", headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["email"] == "admin@aquanorm.pe"
    assert body["role"] == "admin"


def test_login_rejects_bad_password(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@aquanorm.pe", "password": "incorrecta"},
    )
    assert response.status_code == 401


def test_protected_route_requires_token(client: TestClient) -> None:
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_analyst_cannot_access_admin_users(client: TestClient, analyst_headers: dict[str, str]) -> None:
    response = client.get("/api/auth/users", headers=analyst_headers)
    assert response.status_code == 403


def test_register_and_change_password(client: TestClient) -> None:
    email = f"nuevo-{uuid.uuid4().hex[:8]}@aquanorm.pe"
    registered = client.post(
        "/api/auth/register",
        json={
            "full_name": "Usuario de Prueba",
            "email": email,
            "password": "ClaveInicial123!",
        },
    )
    assert registered.status_code == 201, registered.text
    assert registered.json()["role"] == "analyst"

    duplicate = client.post(
        "/api/auth/register",
        json={
            "full_name": "Usuario de Prueba",
            "email": email,
            "password": "ClaveInicial123!",
        },
    )
    assert duplicate.status_code == 409

    login = client.post(
        "/api/auth/login",
        json={"email": email, "password": "ClaveInicial123!"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "ClaveInicial123!", "new_password": "ClaveNueva123!"},
    )
    assert changed.status_code == 200

    assert (
        client.post(
            "/api/auth/login",
            json={"email": email, "password": "ClaveInicial123!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/auth/login",
            json={"email": email, "password": "ClaveNueva123!"},
        ).status_code
        == 200
    )
