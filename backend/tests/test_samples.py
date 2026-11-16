from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
MIME_TYPES = {
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pdf": "application/pdf",
}


@pytest.mark.parametrize("filename", ["informe_laboratorio.csv", "informe_laboratorio.xlsx", "informe_laboratorio.pdf"])
def test_sample_files_are_parseable(
    client: TestClient,
    admin_headers: dict[str, str],
    filename: str,
) -> None:
    path = SAMPLES_DIR / filename
    assert path.exists(), f"Falta el archivo de ejemplo {path}"

    response = client.post(
        "/api/reports/upload",
        headers=admin_headers,
        files={"file": (path.name, path.read_bytes(), MIME_TYPES[path.suffix])},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["results"]) == 12
    assert body["sample_code"] == "M-2026-001"
    assert body["sample_date"] == "2026-11-02"
    assert body["needs_review"] is False

    names = {item["parameter_name"] for item in body["results"]}
    assert {"pH", "Turbiedad", "Nitratos", "Plomo", "Escherichia coli"} <= names
