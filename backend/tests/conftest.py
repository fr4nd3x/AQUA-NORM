from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# La configuración se evalúa al importar la aplicación. Por eso las variables
# de entorno deben existir antes de importar app.main.
_TEST_DIR = Path(tempfile.mkdtemp(prefix="aquanorm-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TEST_DIR / 'test.db').as_posix()}"
os.environ["UPLOAD_DIR"] = str(_TEST_DIR / "uploads")
os.environ["EXPORT_DIR"] = str(_TEST_DIR / "exports")
os.environ["SECRET_KEY"] = "clave-solo-para-pruebas-automatizadas"
os.environ["ENVIRONMENT"] = "test"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def admin_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": "admin@aquanorm.pe", "password": "Admin123!"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def analyst_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/auth/login",
        json={"email": "analista@aquanorm.pe", "password": "Analista123!"},
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture(scope="session")
def normatives(client: TestClient, admin_headers: dict[str, str]) -> dict[str, dict]:
    response = client.get("/api/normatives", headers=admin_headers)
    assert response.status_code == 200, response.text
    return {item["code"]: item for item in response.json()}


CSV_SAMPLE = (
    "Parametro,Resultado,Unidad,Metodo\n"
    "pH,7.4,Unidad de pH,SM 4500-H B\n"
    "Turbiedad,2.5,UNT,SM 2130 B\n"
    "Nitratos,12,mg/L,SM 4500-NO3 E\n"
    "Escherichia coli,0,NMP/100 mL,SM 9223 B\n"
    "Plomo,0.02,mg/L,EPA 200.8\n"
    "Arsenico,0.05,mg/L,EPA 200.8\n"
)


@pytest.fixture()
def uploaded_report(client: TestClient, admin_headers: dict[str, str]) -> dict:
    response = client.post(
        "/api/reports/upload",
        headers=admin_headers,
        files={"file": ("informe_prueba.csv", CSV_SAMPLE.encode("utf-8"), "text/csv")},
    )
    assert response.status_code == 200, response.text
    parsed = response.json()
    assert parsed["results"], "La extracción CSV no devolvió resultados"

    payload = {
        "sample_code": f"TEST-{os.urandom(3).hex().upper()}",
        "report_name": "Informe de prueba automatizada",
        "laboratory": "Laboratorio de pruebas",
        "sample_date": "2026-11-04",
        "source_filename": parsed["filename"],
        "file_token": parsed["file_token"],
        "file_type": parsed["file_type"],
        "results": parsed["results"],
    }
    created = client.post("/api/reports", headers=admin_headers, json=payload)
    assert created.status_code == 201, created.text
    return created.json()
