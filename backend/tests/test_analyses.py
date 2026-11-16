from __future__ import annotations

import io
import os

import pdfplumber
from fastapi.testclient import TestClient
from openpyxl import load_workbook


def _subcategory(normative: dict, code: str) -> dict:
    for category in normative["categories"]:
        for subcategory in category.get("subcategories", []):
            if subcategory["code"] == code:
                return subcategory
    raise AssertionError(f"No se encontró la subcategoría {code}")


def _create_analysis(
    client: TestClient,
    headers: dict[str, str],
    report_id: int,
    normative_id: int,
    subcategory_id: int | None = None,
    context: dict | None = None,
) -> dict:
    payload = {
        "report_id": report_id,
        "normative_id": normative_id,
        "subcategory_id": subcategory_id,
        "context": context or {},
    }
    response = client.post("/api/analyses", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_ds031_analysis(
    client: TestClient,
    admin_headers: dict[str, str],
    uploaded_report: dict,
    normatives: dict,
) -> None:
    normative = normatives["DS031-2010-SA"]
    analysis = _create_analysis(client, admin_headers, uploaded_report["id"], normative["id"])

    assert analysis["standard_version"] == normative["version"]
    assert analysis["normative_label"] == normative["short_name"]
    assert analysis["total_evaluated"] == (
        analysis["compliant"] + analysis["non_compliant"] + analysis["not_evaluable"]
    )
    assert analysis["total_evaluated"] > 0
    assert 0 <= analysis["compliance_percentage"] <= 100
    assert analysis["status"] == "completado"
    assert analysis["results"]

    statuses = {item["status"] for item in analysis["results"]}
    assert statuses <= {"CUMPLE", "NO CUMPLE", "NO EVALUABLE", "NO SE ENCUENTRA EN EL INFORME"}
    assert any(item["parameter_name"] == "pH" for item in analysis["results"])
    missing = [item for item in analysis["results"] if item["status"] == "NO SE ENCUENTRA EN EL INFORME"]
    assert missing, "La comparación debe incluir los parámetros normativos ausentes del informe"
    assert all(item["report_result_id"] is None for item in missing)
    assert all(item["result_value"] is None and item["result_text"] is None for item in missing)
    assert all(item["norm_value_text"] and item["norm_reference"] for item in missing)
    assert analysis["total_applicable"] == analysis["found"] + analysis["not_found"]
    assert analysis["total_evaluated"] == len(
        [item for item in analysis["results"] if item["report_result_id"] is not None]
    )
    denominator = analysis["compliant"] + analysis["non_compliant"]
    expected = round(analysis["compliant"] / denominator * 100, 2) if denominator else 0.0
    assert analysis["compliance_percentage"] == expected


def test_ds004_requires_subcategory(
    client: TestClient,
    admin_headers: dict[str, str],
    uploaded_report: dict,
    normatives: dict,
) -> None:
    response = client.post(
        "/api/analyses",
        headers=admin_headers,
        json={
            "report_id": uploaded_report["id"],
            "normative_id": normatives["DS004-2017-MINAM"]["id"],
        },
    )
    assert response.status_code == 400
    assert "subcategor" in response.json()["detail"].lower()


def test_ds004_analysis_with_subcategory(
    client: TestClient,
    admin_headers: dict[str, str],
    uploaded_report: dict,
    normatives: dict,
) -> None:
    normative = normatives["DS004-2017-MINAM"]
    subcategory = _subcategory(normative, "A1")
    analysis = _create_analysis(
        client,
        admin_headers,
        uploaded_report["id"],
        normative["id"],
        subcategory["id"],
    )
    assert analysis["subcategory_id"] == subcategory["id"]
    assert analysis["subcategory_label"] == subcategory["name"]
    assert analysis["total_evaluated"] > 0


def test_analysis_filters_recalculate_and_delete(
    client: TestClient,
    admin_headers: dict[str, str],
    uploaded_report: dict,
    normatives: dict,
) -> None:
    normative = normatives["DS031-2010-SA"]
    analysis = _create_analysis(client, admin_headers, uploaded_report["id"], normative["id"])

    listed = client.get(
        f"/api/analyses?report_id={uploaded_report['id']}&limit=200",
        headers=admin_headers,
    )
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1

    filtered = client.get(
        f"/api/analyses?status={analysis['status']}&limit=200",
        headers=admin_headers,
    )
    assert filtered.status_code == 200
    assert all(item["status"] == analysis["status"] for item in filtered.json()["items"])

    recalculated = client.post(
        f"/api/analyses/{analysis['id']}/recalculate",
        headers=admin_headers,
    )
    assert recalculated.status_code == 201, recalculated.text
    assert recalculated.json()["id"] != analysis["id"]
    assert recalculated.json()["total_evaluated"] == analysis["total_evaluated"]

    deleted = client.delete(
        f"/api/analyses/{recalculated.json()['id']}",
        headers=admin_headers,
    )
    assert deleted.status_code == 200
    assert client.get(
        f"/api/analyses/{recalculated.json()['id']}",
        headers=admin_headers,
    ).status_code == 404


def _create_manual_report(
    client: TestClient,
    headers: dict[str, str],
    results: list[dict],
) -> dict:
    response = client.post(
        "/api/reports",
        headers=headers,
        json={
            "sample_code": f"ESP-{os.urandom(3).hex().upper()}",
            "report_name": "Informe para reglas especiales",
            "file_type": "manual",
            "results": results,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _run_analysis(
    client: TestClient,
    headers: dict[str, str],
    report_id: int,
    normative_id: int,
    subcategory_id: int | None = None,
    condition: str | None = None,
    context: dict | None = None,
) -> dict:
    response = client.post(
        "/api/analyses",
        headers=headers,
        json={
            "report_id": report_id,
            "normative_id": normative_id,
            "subcategory_id": subcategory_id,
            "condition": condition,
            "context": context or {},
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_ds031_nitrite_conditions(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    report = _create_manual_report(
        client,
        admin_headers,
        [{"raw_parameter": "Nitritos", "value_text": "0.5", "unit": "mg/L"}],
    )
    normative = normatives["DS031-2010-SA"]

    short = _run_analysis(
        client,
        admin_headers,
        report["id"],
        normative["id"],
        condition="Exposición corta",
    )
    assert short["results"][0]["status"] == "CUMPLE"

    long = _run_analysis(
        client,
        admin_headers,
        report["id"],
        normative["id"],
        condition="Exposición larga",
    )
    assert long["results"][0]["status"] == "NO CUMPLE"

    without_condition = _run_analysis(client, admin_headers, report["id"], normative["id"])
    assert without_condition["results"][0]["status"] == "NO EVALUABLE"
    assert "condici" in without_condition["results"][0]["observation"].lower()


def test_ds004_ammonia_requires_context_and_interpolates(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    normative = normatives["DS004-2017-MINAM"]
    subcategory = _subcategory(normative, "E1")
    report = _create_manual_report(
        client,
        admin_headers,
        [{"raw_parameter": "Amonio", "value_text": "1.0", "unit": "mg/L"}],
    )

    missing = _run_analysis(
        client,
        admin_headers,
        report["id"],
        normative["id"],
        subcategory["id"],
    )
    assert missing["results"][0]["status"] == "NO EVALUABLE"
    assert "ph" in missing["results"][0]["observation"].lower()

    evaluated = _run_analysis(
        client,
        admin_headers,
        report["id"],
        normative["id"],
        subcategory["id"],
        context={"ph": 7.0, "temperatura": 20.0},
    )
    result = evaluated["results"][0]
    assert result["status"] in {"CUMPLE", "NO CUMPLE"}
    assert "tabla" in result["observation"].lower()
    assert result["converted_unit"] == "mg NH3/L"


def test_analysis_exports(
    client: TestClient,
    admin_headers: dict[str, str],
    uploaded_report: dict,
    normatives: dict,
) -> None:
    analysis = _create_analysis(
        client,
        admin_headers,
        uploaded_report["id"],
        normatives["DS031-2010-SA"]["id"],
    )

    pdf = client.get(f"/api/exports/analyses/{analysis['id']}/pdf", headers=admin_headers)
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF")

    xlsx = client.get(f"/api/exports/analyses/{analysis['id']}/xlsx", headers=admin_headers)
    assert xlsx.status_code == 200
    assert xlsx.content.startswith(b"PK")

    report_xlsx = client.get(
        f"/api/exports/reports/{uploaded_report['id']}/xlsx",
        headers=admin_headers,
    )
    assert report_xlsx.status_code == 200
    assert report_xlsx.content.startswith(b"PK")


def _manual_payload(normative_id: int, **overrides) -> dict:
    payload = {
        "normative_id": normative_id,
        "sample_code": f"MAN-{os.urandom(3).hex().upper()}",
        "report_name": "Informe ingresado manualmente",
        "laboratory": "Laboratorio de pruebas",
        "results": [
            {"raw_parameter": "pH", "value_text": "7.2", "unit": "pH"},
            {"raw_parameter": "Turbiedad", "value_text": "3.5", "unit": "NTU"},
            {"raw_parameter": "Plomo total", "value_text": "0.02", "unit": "mg/L"},
        ],
    }
    payload.update(overrides)
    return payload


def test_manual_analysis_creates_report_and_compares(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    normative = normatives["DS031-2010-SA"]
    response = client.post(
        "/api/analyses/manual",
        headers=admin_headers,
        json=_manual_payload(normative["id"]),
    )
    assert response.status_code == 201, response.text
    analysis = response.json()
    assert analysis["report"]["file_type"] == "manual"
    assert analysis["report"]["sample_code"].startswith("MAN-")
    assert analysis["normative_label"] == normative["short_name"]
    assert analysis["total_applicable"] == analysis["found"] + analysis["not_found"]
    assert analysis["total_evaluated"] == analysis["compliant"] + analysis["non_compliant"] + analysis["not_evaluable"]
    assert analysis["found"] == 3

    missing = [item for item in analysis["results"] if item["status"] == "NO SE ENCUENTRA EN EL INFORME"]
    assert missing
    assert all(item["report_result_id"] is None for item in missing)
    assert all(item["result_value"] is None for item in missing)
    assert all(item["norm_value_text"] and item["norm_reference"] for item in missing)

    ph = next(item for item in analysis["results"] if item["parameter_name"] == "pH")
    assert ph["status"] in {"CUMPLE", "NO CUMPLE", "NO EVALUABLE"}
    assert ph["norm_parameter_name"]


def test_manual_analysis_requires_ds004_subcategory(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    response = client.post(
        "/api/analyses/manual",
        headers=admin_headers,
        json=_manual_payload(normatives["DS004-2017-MINAM"]["id"]),
    )
    assert response.status_code == 400
    assert "subcategor" in response.json()["detail"].lower()


def test_manual_analysis_validates_sample_code(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    response = client.post(
        "/api/analyses/manual",
        headers=admin_headers,
        json=_manual_payload(normatives["DS031-2010-SA"]["id"], sample_code=""),
    )
    assert response.status_code == 422


def test_manual_analysis_does_not_invent_values(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    normative = normatives["DS031-2010-SA"]
    response = client.post(
        "/api/analyses/manual",
        headers=admin_headers,
        json=_manual_payload(
            normative["id"],
            results=[{"raw_parameter": "Arsénico total", "value_text": "0.008", "unit": "mg/L"}],
        ),
    )
    assert response.status_code == 201, response.text
    analysis = response.json()
    arsenic = next(item for item in analysis["results"] if item["result_text"] == "0.008")
    assert arsenic["result_value"] == 0.008
    assert "ars" in (arsenic["norm_parameter_name"] or "").lower()
    for item in analysis["results"]:
        if item["report_result_id"] is None:
            assert item["result_value"] is None
            assert item["result_text"] is None
            assert item["status"] == "NO SE ENCUENTRA EN EL INFORME"


def test_consolidated_exports_keep_samples_separate(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    normative = normatives["DS031-2010-SA"]
    first = client.post(
        "/api/analyses/manual",
        headers=admin_headers,
        json=_manual_payload(normative["id"], sample_code="CONS-A"),
    )
    second = client.post(
        "/api/analyses/manual",
        headers=admin_headers,
        json=_manual_payload(normative["id"], sample_code="CONS-B"),
    )
    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    ids = f"{first.json()['id']},{second.json()['id']}"

    pdf = client.get(
        f"/api/exports/analyses/consolidated/pdf?ids={ids}",
        headers=admin_headers,
    )
    assert pdf.status_code == 200, pdf.text
    assert pdf.content.startswith(b"%PDF")

    xlsx = client.get(
        f"/api/exports/analyses/consolidated/xlsx?ids={ids}",
        headers=admin_headers,
    )
    assert xlsx.status_code == 200, xlsx.text
    assert xlsx.content.startswith(b"PK")

    workbook = load_workbook(io.BytesIO(xlsx.content))
    sample_sheets = [name for name in workbook.sheetnames if name.startswith("CONS-")]
    assert set(sample_sheets) == {"CONS-A", "CONS-B"}
    for sheet_name in sample_sheets:
        sheet = workbook[sheet_name]
        header_row = next(
            row
            for row in sheet.iter_rows(values_only=True)
            if row and row[0] == "N.°"
        )
        assert list(header_row[:8]) == [
            "N.°",
            "Parámetro normativo",
            "Resultado del informe",
            "Unidad",
            "Límite normativo",
            "Estado",
            "Referencia normativa",
            "Observaciones",
        ]
        statuses = {
            row[5]
            for row in sheet.iter_rows(values_only=True)
            if row and len(row) > 5 and row[5]
        }
        assert "NO SE ENCUENTRA EN EL INFORME" in statuses

    with pdfplumber.open(io.BytesIO(pdf.content)) as document:
        text = "\n".join(page.extract_text() or "" for page in document.pages)
    assert "CONS-A" in text and "CONS-B" in text
    assert "Parámetro normativo" in text
    assert "NO SE ENCUENTRA EN EL INFORME" in text
