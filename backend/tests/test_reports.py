from __future__ import annotations

import io
import os

from fastapi.testclient import TestClient
from openpyxl import Workbook


def test_upload_csv_and_parse(client: TestClient, admin_headers: dict[str, str]) -> None:
    csv_content = (
        "Parametro,Resultado,Unidad\n"
        "pH,7.4,Unidad de pH\n"
        "Turbiedad,2.5,UNT\n"
        "Nitratos,12,mg/L\n"
        "Escherichia coli,0,NMP/100 mL\n"
        "Parametro inexistente,5,mg/L\n"
    )
    response = client.post(
        "/api/reports/upload",
        headers=admin_headers,
        files={"file": ("muestra.csv", csv_content.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file_type"] == "csv"
    assert body["file_token"]
    assert len(body["results"]) == 5
    names = {item["parameter_name"] for item in body["results"]}
    assert "pH" in names
    assert "Nitratos" in names
    unknown = next(item for item in body["results"] if "inexistente" in item["raw_parameter"])
    assert unknown["review_required"] is True
    assert body["needs_review"] is True


def test_upload_xlsx(client: TestClient, admin_headers: dict[str, str]) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["Parametro", "Resultado", "Unidad", "Metodo"])
    sheet.append(["pH", 7.2, "Unidad de pH", "SM 4500-H B"])
    sheet.append(["Turbiedad", 1.8, "UNT", "SM 2130 B"])
    sheet.append(["Plomo", 0.01, "mg/L", "EPA 200.8"])
    buffer = io.BytesIO()
    workbook.save(buffer)

    response = client.post(
        "/api/reports/upload",
        headers=admin_headers,
        files={
            "file": (
                "muestra.xlsx",
                buffer.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["file_type"] == "xlsx"
    assert len(body["results"]) == 3
    assert all(item["unit"] for item in body["results"])


def test_upload_rejects_unsupported_extension(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post(
        "/api/reports/upload",
        headers=admin_headers,
        files={"file": ("muestra.txt", b"contenido", "text/plain")},
    )
    assert response.status_code == 415


def test_create_get_update_and_list_report(
    client: TestClient,
    admin_headers: dict[str, str],
    uploaded_report: dict,
) -> None:
    report_id = uploaded_report["id"]
    assert uploaded_report["results_count"] >= 5

    fetched = client.get(f"/api/reports/{report_id}", headers=admin_headers)
    assert fetched.status_code == 200
    assert fetched.json()["sample_code"] == uploaded_report["sample_code"]

    updated = client.put(
        f"/api/reports/{report_id}",
        headers=admin_headers,
        json={"notes": "Nota actualizada por la prueba automatizada"},
    )
    assert updated.status_code == 200
    assert updated.json()["notes"] == "Nota actualizada por la prueba automatizada"
    assert updated.json()["results_count"] == uploaded_report["results_count"]

    listed = client.get("/api/reports?limit=200", headers=admin_headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1
    assert any(item["id"] == report_id for item in listed.json()["items"])

    searched = client.get(
        f"/api/reports?search={uploaded_report['sample_code']}",
        headers=admin_headers,
    )
    assert searched.status_code == 200
    assert searched.json()["total"] == 1


def test_manual_report_keeps_qualifier_and_review_flags(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    payload = {
        "sample_code": f"MANUAL-{os.urandom(3).hex().upper()}",
        "report_name": "Informe manual de prueba",
        "file_type": "manual",
        "results": [
            {
                "raw_parameter": "Plomo",
                "value_text": "<0.01",
                "unit": "mg/L",
            },
            {
                "raw_parameter": "Parametro no catalogado",
                "value_text": "3.5",
                "unit": "mg/L",
            },
        ],
    }
    response = client.post("/api/reports", headers=admin_headers, json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    lead = next(item for item in body["results"] if item["raw_parameter"] == "Plomo")
    assert lead["qualifier"] == "<"
    assert lead["value_numeric"] == 0.01
    unknown = next(item for item in body["results"] if item["raw_parameter"].startswith("Parametro no"))
    assert unknown["review_required"] is True


def test_create_report_requires_results(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post(
        "/api/reports",
        headers=admin_headers,
        json={"sample_code": "VACIO", "report_name": "Sin resultados", "results": []},
    )
    assert response.status_code == 400


def test_delete_report(client: TestClient, admin_headers: dict[str, str]) -> None:
    created = client.post(
        "/api/reports",
        headers=admin_headers,
        json={
            "sample_code": f"DELETE-{os.urandom(3).hex().upper()}",
            "report_name": "Informe para eliminar",
            "results": [{"raw_parameter": "pH", "value_text": "7.1", "unit": "Unidad de pH"}],
        },
    )
    assert created.status_code == 201, created.text
    report_id = created.json()["id"]

    deleted = client.delete(f"/api/reports/{report_id}", headers=admin_headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/reports/{report_id}", headers=admin_headers).status_code == 404
