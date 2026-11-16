"""Regresiones de reconocimiento de informes de laboratorio.

Los documentos se generan en memoria con reportlab para cubrir los diseños que
fallaban: tablas sin cuadrícula, tablas partidas entre páginas, tablas con
parámetros en filas y varios informes dentro de un mismo PDF.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.services.ai.document import extract_document
from app.services.ai.matching import static_catalog
from app.services.ai.pipeline import analyze_document
from app.services.ai.validation import standardize_items
from app.services.normalizer import parse_value

PDF_MEDIA = "application/pdf"


def _pdf(builder) -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    builder(pdf)
    pdf.save()
    return buffer.getvalue()


def _write(tmp_path: Path, name: str, content: bytes) -> Path:
    path = tmp_path / name
    path.write_bytes(content)
    return path


def _borderless(pdf: canvas.Canvas) -> None:
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(60, 790, "INFORME DE ENSAYO IE-2026-100")
    pdf.setFont("Helvetica", 7)
    pdf.drawString(60, 760, "Laboratorio: LABORATORIO DE AGUAS DEL SUR")
    pdf.drawString(60, 748, "Codigo de muestra: M-2026-777")
    pdf.drawString(60, 736, "Matriz: Agua de consumo humano")
    headers = ["PARAMETRO", "RESULTADO", "UNIDAD", "METODO"]
    xs = [60, 300, 390, 480]
    y = 710
    pdf.setFont("Helvetica-Bold", 8)
    for x, header in zip(xs, headers):
        pdf.drawString(x, y, header)
    rows = [
        ("pH", "7.35", "Unidad de pH", "SM 4500-H B"),
        ("Turbiedad", "12.5", "UNT", "SM 2130 B"),
        ("Conductividad", "850", "uS/cm", "SM 2510 B"),
        ("Nitratos", "15.2", "mg/L", "SM 4500-NO3 E"),
        ("Plomo", "0.025", "mg/L", "EPA 200.8"),
        ("Arsenico", "0.031", "mg/L", "EPA 200.8"),
        ("Coliformes totales", "0", "NMP/100 mL", "SM 9222 B"),
    ]
    pdf.setFont("Helvetica", 8)
    y -= 18
    for row in rows:
        for x, value in zip(xs, row):
            pdf.drawString(x, y, value)
        y -= 16
    pdf.showPage()


def _split_table(pdf: canvas.Canvas) -> None:
    headers = ["CÓD.", "PARÁMETRO", "UNIDAD", "MÉTODO", "RESULTADO"]
    xs = [50, 100, 280, 360, 500]

    def header(page_title: str) -> None:
        pdf.setFont("Helvetica-Bold", 11)
        pdf.drawString(50, 800, page_title)
        pdf.setFont("Helvetica-Bold", 7)
        for x, value in zip(xs, headers):
            pdf.drawString(x, 760, value)

    def rows(items, start=742) -> None:
        pdf.setFont("Helvetica", 7)
        y = start
        for row in items:
            for x, value in zip(xs, row):
                pdf.drawString(x, y, value)
            y -= 15

    header("INFORME DE ENSAYO IE-2026-101 · pagina 1")
    rows([
        ("FQ01", "pH", "Unidad de pH", "SM 4500-H B", "7.1"),
        ("FQ02", "Turbiedad", "UNT", "SM 2130 B", "4.2"),
        ("FQ03", "Conductividad", "uS/cm", "SM 2510 B", "620"),
        ("FQ04", "Nitratos", "mg/L", "SM 4500-NO3 E", "8.4"),
    ])
    pdf.showPage()
    header("INFORME DE ENSAYO IE-2026-101 · pagina 2")
    rows([
        ("MT01", "Plomo", "mg/L", "EPA 200.8", "0.018"),
        ("MT02", "Arsenico", "mg/L", "EPA 200.8", "0.012"),
        ("MB01", "Coliformes totales", "NMP/100 mL", "SM 9222 B", "0"),
    ])
    pdf.showPage()


def _transposed(pdf: canvas.Canvas) -> None:
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(50, 800, "INFORME DE ENSAYO IE-2026-102")
    pdf.setFont("Helvetica", 8)
    pdf.drawString(50, 780, "Laboratorio: LABORATORIO COSTERO")
    pdf.drawString(50, 768, "Matriz: Agua de mar")
    headers = ["PARAMETRO", "M-01", "M-02", "M-03"]
    xs = [50, 220, 330, 440]
    pdf.setFont("Helvetica-Bold", 8)
    for x, value in zip(xs, headers):
        pdf.drawString(x, 735, value)
    rows = [
        ("pH", "8.05", "8.12", "7.98"),
        ("Oxigeno disuelto", "6.2", "5.8", "6.5"),
        ("Nitratos", "0.45", "0.52", "0.39"),
        ("Plomo", "<0.001", "0.002", "<0.001"),
    ]
    pdf.setFont("Helvetica", 8)
    y = 715
    for row in rows:
        for x, value in zip(xs, row):
            pdf.drawString(x, y, value)
        y -= 16
    pdf.showPage()


def _description_column(pdf: canvas.Canvas) -> None:
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(50, 800, "INFORME DE ENSAYO IE-2026-103")
    headers = ["N°", "DESCRIPCIÓN", "RESULTADO", "UNIDAD"]
    xs = [50, 100, 330, 430]
    pdf.setFont("Helvetica-Bold", 8)
    for x, value in zip(xs, headers):
        pdf.drawString(x, 760, value)
    rows = [
        ("1", "pH", "7.8", "Unidad de pH"),
        ("2", "Turbiedad", "3.1", "UNT"),
        ("3", "Conductividad", "540", "uS/cm"),
    ]
    pdf.setFont("Helvetica", 8)
    y = 742
    for row in rows:
        for x, value in zip(xs, row):
            pdf.drawString(x, y, value)
        y -= 16
    pdf.setFont("Helvetica-Oblique", 7)
    pdf.drawString(50, 650, "Descripción del método: ensayo interno del laboratorio.")
    pdf.showPage()


def _multi_report(pdf: canvas.Canvas) -> None:
    def report(title: str, sample: str, rows) -> None:
        pdf.setFont("Helvetica-Bold", 12)
        pdf.drawString(50, 800, title)
        pdf.setFont("Helvetica", 8)
        pdf.drawString(50, 780, f"Codigo de muestra: {sample}")
        pdf.drawString(50, 768, "Matriz: Agua de consumo humano")
        headers = ["PARAMETRO", "RESULTADO", "UNIDAD", "METODO"]
        xs = [50, 280, 360, 460]
        pdf.setFont("Helvetica-Bold", 8)
        for x, value in zip(xs, headers):
            pdf.drawString(x, 740, value)
        pdf.setFont("Helvetica", 8)
        y = 722
        for row in rows:
            for x, value in zip(xs, row):
                pdf.drawString(x, y, value)
            y -= 16
        pdf.showPage()

    report("INFORME DE ENSAYO IE-2026-201", "M-01", [
        ("pH", "7.0", "Unidad de pH", "SM 4500-H B"),
        ("Turbiedad", "9.9", "UNT", "SM 2130 B"),
    ])
    report("INFORME DE ENSAYO IE-2026-202", "M-01", [
        ("pH", "8.2", "Unidad de pH", "SM 4500-H B"),
        ("Turbiedad", "1.1", "UNT", "SM 2130 B"),
    ])


def _empty(pdf: canvas.Canvas) -> None:
    pdf.setFont("Helvetica-Bold", 12)
    pdf.drawString(50, 800, "INFORME DE ENSAYO IE-2026-999")
    pdf.setFont("Helvetica", 8)
    pdf.drawString(50, 780, "Documento sin tabla de resultados.")
    pdf.showPage()


CASES = {
    "borderless.pdf": (_borderless, 7),
    "split_table.pdf": (_split_table, 7),
    "transposed.pdf": (_transposed, 12),
    "description_column.pdf": (_description_column, 3),
    "multi_report.pdf": (_multi_report, 4),
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_pdf_layouts_are_recognized(tmp_path: Path, name: str) -> None:
    builder, expected = CASES[name]
    path = _write(tmp_path, name, _pdf(builder))
    content = extract_document(path, name)

    assert content.status == "ok", content.failure_reason
    assert len(content.items) == expected
    assert content.pages_processed >= 1
    assert content.tables >= 1
    assert content.failure_reason is None
    assert content.diagnostics
    # Los valores originales se conservan tal como aparecen en el documento.
    assert all(item.value_text for item in content.items)


def test_borderless_pdf_extracts_metadata_and_units(tmp_path: Path) -> None:
    path = _write(tmp_path, "borderless.pdf", _pdf(_borderless))
    content = extract_document(path, "borderless.pdf")
    by_name = {item.raw_parameter: item for item in content.items}

    assert content.metadata["sample_code"] == "M-2026-777"
    assert by_name["pH"].value_text == "7.35"
    assert by_name["pH"].unit_raw == "Unidad de pH"
    assert by_name["Plomo"].method == "EPA 200.8"
    assert by_name["Nitratos"].unit_raw == "mg/L"
    assert all(item.sample_code == "M-2026-777" for item in content.items)


def test_split_table_keeps_continuation_on_second_page(tmp_path: Path) -> None:
    path = _write(tmp_path, "split_table.pdf", _pdf(_split_table))
    content = extract_document(path, "split_table.pdf")
    by_name = {item.raw_parameter: item for item in content.items}

    assert by_name["pH"].page == 1
    assert by_name["Plomo"].page == 2
    assert by_name["Coliformes totales"].page == 2
    assert by_name["Coliformes totales"].unit_raw == "NMP/100 mL"


def test_transposed_table_assigns_each_sample_column(tmp_path: Path) -> None:
    path = _write(tmp_path, "transposed.pdf", _pdf(_transposed))
    content = extract_document(path, "transposed.pdf")
    assert content.layout == "transpuesta"
    samples = {item.sample_code for item in content.items}
    assert samples == {"M-01", "M-02", "M-03"}
    ph_values = {
        item.sample_code: item.value_text
        for item in content.items
        if item.raw_parameter == "pH"
    }
    assert ph_values == {"M-01": "8.05", "M-02": "8.12", "M-03": "7.98"}
    lead = [item for item in content.items if item.raw_parameter == "Plomo"]
    assert {item.value_text for item in lead} == {"<0.001", "0.002"}


def test_description_column_is_a_parameter_not_a_method_table(tmp_path: Path) -> None:
    path = _write(tmp_path, "description_column.pdf", _pdf(_description_column))
    content = extract_document(path, "description_column.pdf")
    names = {item.raw_parameter for item in content.items}
    assert names == {"pH", "Turbiedad", "Conductividad"}
    assert content.status == "ok"


def test_multiple_reports_with_same_sample_are_not_merged(tmp_path: Path) -> None:
    path = _write(tmp_path, "multi_report.pdf", _pdf(_multi_report))
    content = extract_document(path, "multi_report.pdf")
    assert len(content.items) == 4
    assert len({item.report_key for item in content.items}) == 2

    items, warnings, stats = standardize_items(content.items, static_catalog())
    assert len(items) == 4
    # No se marca conflicto: son dos informes distintos, no dos valores del
    # mismo informe.
    assert stats["conflicts"] == 0
    assert not any("misma unidad" in warning for warning in warnings)


def test_document_without_results_reports_reason(tmp_path: Path) -> None:
    path = _write(tmp_path, "empty.pdf", _pdf(_empty))
    content = extract_document(path, "empty.pdf")
    assert content.items == []
    assert content.status == "sin_resultados"
    assert content.failure_reason
    assert content.diagnostics


def test_uncertainty_is_preserved_without_altering_value() -> None:
    parsed = parse_value("0.50 ± 0.05")
    assert parsed.numeric == 0.5
    assert parsed.uncertainty == "0.05"
    assert parsed.text == "0.50 ± 0.05"

    scientific = parse_value("1.2 × 10⁻³")
    assert scientific.numeric == pytest.approx(0.0012)


def test_retry_endpoint_reprocesses_the_same_upload(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/ai/extract",
        headers=admin_headers,
        files={"file": ("borderless.pdf", _pdf(_borderless), PDF_MEDIA)},
    )
    assert response.status_code == 201, response.text
    extraction = response.json()
    assert len(extraction["items"]) == 7
    assert extraction["document"]["status"] == "ok"
    assert extraction["document"]["diagnostics"]

    retry = client.post(
        f"/api/ai/{extraction['id']}/retry?method=visual",
        headers=admin_headers,
    )
    assert retry.status_code == 200, retry.text
    updated = retry.json()
    assert len(updated["items"]) == 7
    assert updated["stats"]["retry_method"] == "visual"
    assert updated["stats"]["retry_attempts"] == 1

    invalid = client.post(
        f"/api/ai/{extraction['id']}/retry?method=inventado",
        headers=admin_headers,
    )
    assert invalid.status_code == 422


def test_retry_keeps_document_without_results(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    response = client.post(
        "/api/ai/extract",
        headers=admin_headers,
        files={"file": ("empty.pdf", _pdf(_empty), PDF_MEDIA)},
    )
    assert response.status_code == 201, response.text
    extraction = response.json()
    assert extraction["items"] == []
    assert extraction["document"]["status"] == "sin_resultados"
    assert extraction["document"]["failure_reason"]

    # Un reintento fallido no descarta la extracción: se conserva con su
    # diagnóstico y el motivo actualizado.
    retry = client.post(
        f"/api/ai/{extraction['id']}/retry?method=texto",
        headers=admin_headers,
    )
    assert retry.status_code == 200, retry.text
    updated = retry.json()
    assert updated["items"] == []
    assert updated["document"]["failure_reason"]
    assert updated["stats"]["retry_attempts"] == 1


def test_confirmation_creates_one_report_per_detected_report(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    upload = client.post(
        "/api/ai/extract",
        headers=admin_headers,
        files={"file": ("multi_report.pdf", _pdf(_multi_report), PDF_MEDIA)},
    )
    assert upload.status_code == 201, upload.text
    extraction = upload.json()

    response = client.post(
        f"/api/ai/{extraction['id']}/confirm",
        headers=admin_headers,
        json={"run_comparison": False},
    )
    assert response.status_code == 200, response.text
    reports = response.json()["reports"]
    # Aunque ambas muestras se llaman M-01, son dos informes distintos: no se
    # fusionan ni se pierde ninguno de los valores.
    assert len(reports) == 2
    names = " ".join(report["report_name"] for report in reports)
    assert "IE-2026-201" in names and "IE-2026-202" in names
    assert sorted(report["sample_code"] for report in reports) == ["M-01", "M-01"]


def test_forced_ocr_falls_back_to_text_when_unavailable(
    client: TestClient,
    admin_headers: dict[str, str],
) -> None:
    from app.services.ai.ocr import ocr_available

    if ocr_available():
        pytest.skip("El entorno tiene Tesseract; la prueba simula su ausencia.")

    response = client.post(
        "/api/ai/extract?method=ocr",
        headers=admin_headers,
        files={"file": ("borderless.pdf", _pdf(_borderless), PDF_MEDIA)},
    )
    assert response.status_code == 201, response.text
    extraction = response.json()
    # Aunque el OCR no esté instalado, no se descarta la página: se usa el texto
    # digital como respaldo y el diagnóstico lo explica.
    assert len(extraction["items"]) == 7
    notes = " ".join(
        note
        for row in extraction["document"]["diagnostics"]
        for note in (row.get("notes") or [])
    )
    assert "OCR" in notes


def test_text_method_does_not_apply_ocr_to_an_image(tmp_path: Path) -> None:
    from PIL import Image

    image_path = tmp_path / "informe.png"
    Image.new("RGB", (320, 160), "white").save(image_path)

    content = extract_document(image_path, "informe.png", method="texto")
    assert content.items == []
    assert content.status == "sin_resultados"
    assert content.failure_reason and "sólo texto" in content.failure_reason


def test_skew_estimation_corrects_small_rotations() -> None:
    from PIL import Image, ImageDraw

    from app.services.ai.ocr import _estimate_skew

    image = Image.new("L", (900, 1200), 255)
    draw = ImageDraw.Draw(image)
    for y in range(100, 1100, 30):
        draw.line((80, y, 820, y), fill=0, width=3)

    for applied in (3, 4, -5):
        tilted = image.rotate(applied, fillcolor=255, expand=False)
        estimated = _estimate_skew(tilted)
        assert estimated == pytest.approx(-applied, abs=1.0)

    # Una imagen ya alineada no se gira.
    assert _estimate_skew(image) == 0.0


def test_uni_scanned_report_regression() -> None:
    """Regresión con el informe UNI real (escaneo sin capa de texto).

    Se omite si el archivo no está disponible o si Tesseract no está
    instalado. Comprueba la estructura completa: dos secciones, cuatro
    columnas, siete resultados, unidades, métodos, decimales y exponentes.
    """
    from app.services.ai.ocr import ocr_available

    path = (
        Path(__file__).resolve().parents[2]
        / "storage"
        / "uploads"
        / "ai_30322ab9d732439489d78f82e5666b33_Analisis Lab. UNI-1.pdf"
    )
    if not path.exists():
        pytest.skip("El informe UNI de prueba no está disponible.")
    if not ocr_available():
        pytest.skip("Tesseract no está instalado.")

    content = extract_document(path, path.name)
    assert content.status == "ok"
    assert len(content.items) == 7
    by_name = {item.raw_parameter: item for item in content.items}

    assert by_name["pH"].value_text == "6.90"
    assert by_name["D.Q.O"].value_text == "340"
    assert by_name["D.Q.O"].unit_raw == "mg/L"
    assert by_name["D.Q.O"].method == "Colorimétrico"
    assert by_name["DBO;"].method == "Winkler"
    assert by_name["Coliformes Fecales"].value_text == "15 x10^6"
    assert by_name["Coliformes Totales"].value_text == "11 x10^7"
    assert by_name["Coliformes Totales"].unit_raw == "NMP/100 mL"
    assert {item.section for item in content.items} == {
        "RESULTADOS DE ANÁLISIS FISICO QUIMICO",
        "RESULTADOS DE ANALISIS MICROBIOLOGICO",
    }

    metadata = content.metadata
    assert metadata["report_number"] == "157/2014/LIA/FIA/UNI"
    assert metadata["laboratory"] == "LABORATORIO DE INVESTIGACION DEL AGUA"
    assert metadata["sample_date"].isoformat() == "2014-11-11"
    assert metadata["received_date"].isoformat() == "2014-11-12"
    assert metadata["report_date"].isoformat() == "2014-11-17"
    assert metadata["sampling_time"].startswith("5:50")
    assert "CONSULTORES DE PROYECTOS DE INVERSION SAC" in metadata["applicant"]


def test_optional_vision_complements_empty_document_and_marks_review(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from app.services.ai import pipeline

    path = _write(tmp_path, "empty.pdf", _pdf(_empty))
    monkeypatch.setattr(pipeline, "vision_available", lambda: True)
    monkeypatch.setattr(
        pipeline, "render_page_images", lambda *args, **kwargs: [b"page-image"]
    )
    monkeypatch.setattr(
        pipeline,
        "extract_structure_from_image",
        lambda *args, **kwargs: {
            "metadata": {
                "laboratory": "LABORATORIO VISUAL",
                "sample_date": "02/01/2026",
            },
            "items": [
                {
                    "raw_parameter": "pH",
                    "value_text": "7.1",
                    "unit_raw": "Unidad pH",
                    "method": "Electrodo",
                    "section": "FISICOQUIMICO",
                    "page": 1,
                    "confidence": 0.9,
                }
            ],
        },
    )

    bundle = analyze_document(path, path.name, static_catalog(), use_llm=False)
    assert bundle.document.status == "parcial"
    assert bundle.document.failure_reason is None
    assert "vision-ia" in bundle.document.methods
    assert bundle.metadata["laboratory"] == "LABORATORIO VISUAL"
    assert bundle.metadata["sample_date"] == "2026-01-02"

    ph = next(item for item in bundle.items if item["raw_parameter"] == "pH")
    assert ph["value_text"] == "7.1"
    assert ph["review_required"] is True
    assert any("IA multimodal" in issue for issue in ph["issues"])
