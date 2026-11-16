from __future__ import annotations

import uuid

from fastapi.testclient import TestClient


def test_normative_tree(client: TestClient, admin_headers: dict[str, str], normatives: dict) -> None:
    assert set(normatives) == {"DS031-2010-SA", "DS004-2017-MINAM"}

    ds031 = normatives["DS031-2010-SA"]
    ds004 = normatives["DS004-2017-MINAM"]
    assert ds031["limits_count"] > 100
    assert ds004["limits_count"] > 600
    assert len(ds004["categories"]) >= 4
    subcategory_count = sum(len(category["subcategories"]) for category in ds004["categories"])
    assert subcategory_count == 17

    detail = client.get(f"/api/normatives/{ds004['id']}", headers=admin_headers)
    assert detail.status_code == 200
    assert detail.json()["code"] == "DS004-2017-MINAM"


def test_limit_search_and_conditions(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    normative = normatives["DS031-2010-SA"]
    response = client.get(
        f"/api/normatives/{normative['id']}/limits?search=nitrato&limit=100",
        headers=admin_headers,
    )
    assert response.status_code == 200
    limits = response.json()
    assert limits
    assert all("nitrato" in item["parameter_name"].lower() for item in limits)

    conditions = client.get(
        f"/api/normatives/{normative['id']}/conditions",
        headers=admin_headers,
    )
    assert conditions.status_code == 200
    assert "conditions" in conditions.json()


def test_admin_normative_crud(
    client: TestClient,
    admin_headers: dict[str, str],
    analyst_headers: dict[str, str],
    normatives: dict,
) -> None:
    normative = normatives["DS031-2010-SA"]
    suffix = uuid.uuid4().hex[:6].upper()

    forbidden = client.post(
        f"/api/normatives/{normative['id']}/categories",
        headers=analyst_headers,
        json={"code": f"T-{suffix}", "name": "Categoría de prueba"},
    )
    assert forbidden.status_code == 403

    category_response = client.post(
        f"/api/normatives/{normative['id']}/categories",
        headers=admin_headers,
        json={"code": f"T-{suffix}", "name": "Categoría de prueba"},
    )
    assert category_response.status_code == 201, category_response.text
    category = category_response.json()

    subcategory_response = client.post(
        f"/api/normatives/{normative['id']}/subcategories",
        headers=admin_headers,
        json={
            "category_id": category["id"],
            "code": f"S-{suffix}",
            "name": "Subcategoría de prueba",
        },
    )
    assert subcategory_response.status_code == 201, subcategory_response.text
    subcategory = subcategory_response.json()

    limit_response = client.post(
        f"/api/normatives/{normative['id']}/limits",
        headers=admin_headers,
        json={
            "subcategory_id": subcategory["id"],
            "parameter_name": "Parámetro de prueba",
            "operator": "lte",
            "limit_max": 1.5,
            "unit": "mg/L",
            "value_text": "1.5",
        },
    )
    assert limit_response.status_code == 201, limit_response.text
    limit = limit_response.json()

    updated_limit = client.put(
        f"/api/normatives/limits/{limit['id']}",
        headers=admin_headers,
        json={"limit_max": 2.0, "value_text": "2.0", "notes": "Actualizado en prueba"},
    )
    assert updated_limit.status_code == 200
    assert updated_limit.json()["limit_max"] == 2.0

    updated_subcategory = client.put(
        f"/api/normatives/subcategories/{subcategory['id']}",
        headers=admin_headers,
        json={"description": "Descripción actualizada"},
    )
    assert updated_subcategory.status_code == 200
    assert updated_subcategory.json()["description"] == "Descripción actualizada"

    deleted_limit = client.delete(
        f"/api/normatives/limits/{limit['id']}",
        headers=admin_headers,
    )
    assert deleted_limit.status_code == 200

    deleted_subcategory = client.delete(
        f"/api/normatives/subcategories/{subcategory['id']}",
        headers=admin_headers,
    )
    assert deleted_subcategory.status_code == 200

    deleted_category = client.delete(
        f"/api/normatives/categories/{category['id']}",
        headers=admin_headers,
    )
    assert deleted_category.status_code == 200


def test_limit_validation(client: TestClient, admin_headers: dict[str, str], normatives: dict) -> None:
    normative = normatives["DS031-2010-SA"]
    response = client.post(
        f"/api/normatives/{normative['id']}/limits",
        headers=admin_headers,
        json={
            "parameter_name": "Inválido",
            "operator": "range",
            "limit_min": 5,
        },
    )
    assert response.status_code == 400
