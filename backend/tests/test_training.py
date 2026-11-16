from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient


TRAINING_CSV = (
    "Analito,Concentracion,Unidades,Tecnica\n"
    "Indicador interno ZQ-42,15,mgr/l,SM 5210 B\n"
    "Turbiedad,2.5,UNT,SM 2130 B\n"
)


def _upload(
    client: TestClient,
    headers: dict[str, str],
    *,
    filename: str = "entrenamiento.csv",
    content: str = TRAINING_CSV,
    laboratory: str = "Laboratorio de entrenamiento",
    report_type: str = "Informe de ensayo",
) -> dict:
    response = client.post(
        "/api/training/upload",
        headers=headers,
        files={"files": (filename, content.encode("utf-8"), "text/csv")},
        data={"laboratory": laboratory, "report_type": report_type},
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["total"] == 1, payload
    return payload["items"][0]


def _cleanup(client: TestClient, headers: dict[str, str]) -> None:
    listing = client.get("/api/training", headers=headers, params={"limit": 200})
    if listing.status_code != 200:
        return
    for item in listing.json()["items"]:
        client.delete(f"/api/training/{item['id']}", headers=headers)


def test_training_requires_admin(client: TestClient, analyst_headers: dict[str, str]) -> None:
    for method, path in (
        ("get", "/api/training"),
        ("get", "/api/training/capabilities"),
        ("get", "/api/training/rules"),
        ("get", "/api/training/stats"),
        ("get", "/api/training/export"),
    ):
        response = getattr(client, method)(path, headers=analyst_headers)
        assert response.status_code == 403, (path, response.status_code, response.text)
        assert "administrador" in response.json()["detail"].lower()

    upload = client.post(
        "/api/training/upload",
        headers=analyst_headers,
        files={"files": ("x.csv", TRAINING_CSV.encode("utf-8"), "text/csv")},
    )
    assert upload.status_code == 403


def test_upload_preserves_original_and_corrected(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    _cleanup(client, admin_headers)
    example = _upload(client, admin_headers)
    try:
        assert example["status"] == "pendiente"
        assert example["is_active"] is True
        assert example["original"]["items"]
        assert example["corrected"]["items"]
        # Ambas versiones son independientes y conservan la extracción original.
        assert example["original"]["items"] == example["corrected"]["items"]
        original_item = next(
            item
            for item in example["original"]["items"]
            if "ZQ-42" in item.get("raw_parameter", "")
        )
        assert original_item["parameter_name"] != "Demanda bioquímica de oxígeno (DBO5)"
    finally:
        _cleanup(client, admin_headers)


def test_correction_validation_and_learning_generalizes(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    _cleanup(client, admin_headers)
    example = _upload(client, admin_headers)
    try:
        items = example["corrected"]["items"]
        target = next(item for item in items if "ZQ-42" in item.get("raw_parameter", ""))
        target.update(
            {
                "parameter_name": "Demanda bioquímica de oxígeno (DBO5)",
                "parameter_key": "demanda-bioquimica-de-oxigeno-dbo5",
                "matched": True,
                "unit": "mg/L",
                "unit_raw": "mgr/l",
                "section": "Parámetros fisicoquímicos",
                "column_header": "Analito",
                "column_headers": {
                    "parameter": "Analito",
                    "value": "Concentracion",
                    "unit": "Unidades",
                    "method": "Tecnica",
                },
            }
        )
        update = client.put(
            f"/api/training/{example['id']}",
            headers=admin_headers,
            json={
                "laboratory": "Laboratorio de entrenamiento",
                "report_type": "Informe de ensayo",
                "metadata": example["corrected"]["metadata"],
                "items": items,
            },
        )
        assert update.status_code == 200, update.text
        corrected = update.json()["corrected"]["items"]
        corrected_target = next(item for item in corrected if item["id"] == target["id"])
        assert corrected_target["parameter_name"] == "Demanda bioquímica de oxígeno (DBO5)"

        # El original no cambia al corregir.
        assert update.json()["original"]["items"] == example["original"]["items"]

        validate = client.post(f"/api/training/{example['id']}/validate", headers=admin_headers)
        assert validate.status_code == 200, validate.text
        validated = validate.json()
        assert validated["status"] == "validado"
        assert validated["validated_at"]
        assert validated["profile"]["parameter_aliases"]

        rules = client.get("/api/training/rules", headers=admin_headers)
        assert rules.status_code == 200, rules.text
        payload = rules.json()
        assert payload["parameter_aliases"].get("indicador interno zq-42") == (
            "Demanda bioquímica de oxígeno (DBO5)"
        )
        assert payload["unit_aliases"].get("mgr/l") == "mg/L"
        assert any(
            signature.get("headers", {}).get("parameter") == "analito"
            and signature.get("headers", {}).get("value") == "concentracion"
            for signature in payload["column_signatures"]
        )
        assert payload["example_count"] >= 1

        # Un informe nuevo con el mismo alias se reconoce con la regla aprendida.
        second = _upload(
            client,
            admin_headers,
            filename="nuevo.csv",
            content=TRAINING_CSV,
            laboratory="Laboratorio de entrenamiento",
        )
        try:
            learned_item = next(
                item
                for item in second["original"]["items"]
                if "ZQ-42" in item.get("raw_parameter", "")
            )
            assert learned_item["parameter_name"] == "Demanda bioquímica de oxígeno (DBO5)"
            assert learned_item["match_method"] == "aprendido"
            assert learned_item["unit"] == "mg/L"
        finally:
            client.delete(f"/api/training/{second['id']}", headers=admin_headers)
    finally:
        _cleanup(client, admin_headers)


def test_ui_partial_payload_learns_alias_without_explicit_flag(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """La interfaz envía sólo los campos editables, sin ``matched`` ni
    ``column_headers``. El backend debe inferir el reconocimiento y conservar
    la plantilla detectada para que el aprendizaje generalice."""
    _cleanup(client, admin_headers)
    example = _upload(client, admin_headers)
    try:
        items = [
            {
                "id": item["id"],
                "raw_parameter": item.get("raw_parameter") or "",
                "parameter_name": item.get("parameter_name") or "",
                "value_text": item.get("value_text") or "",
                "unit": item.get("unit") or "",
                "method": item.get("method") or "",
                "section": item.get("section") or "",
                "sample_code": item.get("sample_code") or "",
            }
            for item in example["corrected"]["items"]
        ]
        target = next(item for item in items if "ZQ-42" in item["raw_parameter"])
        target["parameter_name"] = "Demanda bioquímica de oxígeno (DBO5)"
        target["unit"] = "mg/L"

        update = client.put(
            f"/api/training/{example['id']}",
            headers=admin_headers,
            json={
                "metadata": example["corrected"]["metadata"],
                "items": items,
                "laboratory": "Laboratorio de entrenamiento",
                "report_type": "Informe de ensayo",
                "structure": example["structure"],
                "notes": None,
            },
        )
        assert update.status_code == 200, update.text
        corrected = update.json()["corrected"]
        corrected_target = next(item for item in corrected["items"] if item["id"] == target["id"])
        assert corrected_target["matched"] is True
        assert corrected_target["parameter_key"] == "demanda_bioquimica_de_oxigeno_dbo5"
        # El payload parcial no debe borrar los encabezados de la extracción.
        assert corrected_target["column_headers"]["parameter"] == "Analito"
        assert corrected_target["column_headers"]["value"] == "Concentracion"

        validate = client.post(f"/api/training/{example['id']}/validate", headers=admin_headers)
        assert validate.status_code == 200, validate.text
        rules = client.get("/api/training/rules", headers=admin_headers).json()
        assert rules["parameter_aliases"].get("indicador interno zq-42") == (
            "Demanda bioquímica de oxígeno (DBO5)"
        )
        assert rules["unit_aliases"].get("mgr/l") == "mg/L"
    finally:
        _cleanup(client, admin_headers)


def test_deactivate_excludes_rules_and_delete(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    _cleanup(client, admin_headers)
    example = _upload(client, admin_headers)
    try:
        validate = client.post(f"/api/training/{example['id']}/validate", headers=admin_headers)
        assert validate.status_code == 200, validate.text
        assert validate.json()["status"] == "validado"

        deactivate = client.post(
            f"/api/training/{example['id']}/deactivate", headers=admin_headers
        )
        assert deactivate.status_code == 200, deactivate.text
        assert deactivate.json()["is_active"] is False

        rules = client.get("/api/training/rules", headers=admin_headers)
        assert rules.status_code == 200
        assert "indicador interno zq-42" not in rules.json()["parameter_aliases"]

        activate = client.post(f"/api/training/{example['id']}/activate", headers=admin_headers)
        assert activate.status_code == 200
        assert activate.json()["is_active"] is True

        delete = client.delete(f"/api/training/{example['id']}", headers=admin_headers)
        assert delete.status_code == 204, delete.text
        missing = client.get(f"/api/training/{example['id']}", headers=admin_headers)
        assert missing.status_code == 404
    finally:
        _cleanup(client, admin_headers)


def test_export_dataset(client: TestClient, admin_headers: dict[str, str]) -> None:
    _cleanup(client, admin_headers)
    example = _upload(client, admin_headers)
    try:
        client.post(f"/api/training/{example['id']}/validate", headers=admin_headers)
        response = client.get("/api/training/export", headers=admin_headers)
        assert response.status_code == 200, response.text
        assert "attachment" in response.headers.get("content-disposition", "")
        payload = json.loads(response.text)
        assert payload["format"] == "aquanorm-training-dataset"
        assert any(row["id"] == example["id"] for row in payload["examples"])
        row = next(row for row in payload["examples"] if row["id"] == example["id"])
        assert row["original"] and row["corrected"] and row["profile"]
    finally:
        _cleanup(client, admin_headers)


def test_role_escalation_is_blocked(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    register = client.post(
        "/api/auth/register",
        json={
            "full_name": "Intento Admin",
            "email": "intento.admin@aquanorm.pe",
            "password": "ClaveSegura123!",
            "role": "admin",
        },
    )
    assert register.status_code == 422, register.text

    profile = client.put(
        "/api/settings/profile",
        headers=admin_headers,
        json={
            "full_name": "Administrador AQUA NORM",
            "email": "admin@aquanorm.pe",
            "role": "admin",
        },
    )
    assert profile.status_code == 422, profile.text
