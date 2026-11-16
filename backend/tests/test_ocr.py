"""Pruebas del motor OCR: detección, idiomas, matriz y diagnóstico.

Las pruebas que requieren Tesseract real se omiten automáticamente en
entornos donde no está instalado; el resto usa datos sintéticos y mocks.
"""

from __future__ import annotations

import pytest

from app.services.ai import ocr
from app.services.ai.ocr import ocr_available


def _word_data(rows: list[tuple[int, list[tuple[int, int, str]]]]) -> dict[str, list]:
    """Construye un ``image_to_data`` sintético a partir de filas."""
    data: dict[str, list] = {
        "text": [],
        "conf": [],
        "left": [],
        "top": [],
        "width": [],
        "height": [],
    }
    for y, words in rows:
        for x, width, text in words:
            data["text"].append(text)
            data["conf"].append("96")
            data["left"].append(str(x))
            data["top"].append(str(y))
            data["width"].append(str(width))
            data["height"].append("12")
    return data


def test_matrix_reconstruction_keeps_columns_and_symbols() -> None:
    data = _word_data(
        [
            (5, [(10, 520, "INFORME DE ENSAYO")]),
            (
                40,
                [
                    (10, 90, "PARÁMETRO"),
                    (220, 80, "RESULTADO"),
                    (340, 60, "UNIDAD"),
                    (440, 100, "MÉTODO"),
                ],
            ),
            (
                70,
                [
                    (10, 20, "pH"),
                    (220, 25, "7.2"),
                    (340, 35, "mg/L"),
                    (440, 30, "SM"),
                    (478, 50, "4500-H"),
                ],
            ),
            (
                100,
                [
                    (10, 40, "Sólidos"),
                    (58, 45, "totales"),
                    (220, 18, "<5"),
                    (340, 35, "mg/L"),
                    (440, 70, "Gravimétrico"),
                ],
            ),
            (
                130,
                [
                    (10, 80, "Conductividad"),
                    (220, 20, "1.2"),
                    (245, 10, "x"),
                    (260, 40, "10-3"),
                    (340, 40, "µS/cm"),
                    (440, 30, "SM"),
                    (478, 40, "2510"),
                ],
            ),
        ]
    )

    matrix = ocr._matrix_from_ocr_data(data)

    assert matrix[0][0] == "INFORME DE ENSAYO"
    assert matrix[0][1:] == ["", "", ""]
    assert matrix[1] == ["PARÁMETRO", "RESULTADO", "UNIDAD", "MÉTODO"]
    assert matrix[2] == ["pH", "7.2", "mg/L", "SM 4500-H"]
    # El signo «<» se conserva y no se desplaza a la columna de unidad.
    assert matrix[3] == ["Sólidos totales", "<5", "mg/L", "Gravimétrico"]
    # La notación científica se mantiene unida en la columna de resultado.
    assert matrix[4][0] == "Conductividad"
    assert matrix[4][1] == "1.2 x 10-3"
    assert matrix[4][2] == "μS/cm"
    assert matrix[4][3] == "SM 2510"


def test_matrix_without_table_falls_back_to_text_cells() -> None:
    data = _word_data([(10, [(10, 40, "Resultado"), (70, 30, "7.2")])])
    matrix = ocr._matrix_from_ocr_data(data)
    assert matrix == [["Resultado", "7.2"]]


def test_normalize_ocr_text_preserves_inequalities_and_decimals() -> None:
    assert ocr._normalize_ocr_text("  ≦ 0.01 ") == "≤ 0.01"
    assert ocr._normalize_ocr_text("⩾ 1,2 x 10⁻³") == "≥ 1,2 x 10-3"
    assert ocr._normalize_ocr_text("| <0.005 |") == "<0.005"


def test_language_selection_supports_composite_and_fallback(monkeypatch) -> None:
    monkeypatch.setattr(ocr, "available_languages", lambda: {"eng", "osd", "spa"})

    language, notes = ocr._language("spa+eng")
    assert language == "spa+eng"
    assert notes == []

    language, notes = ocr._language("fra")
    assert language == "eng"
    assert any("no está instalado" in note for note in notes)


def test_unavailable_reason_names_missing_component(monkeypatch) -> None:
    monkeypatch.setattr(ocr, "tesseract_command", lambda: None)
    reason = ocr.ocr_unavailable_reason()
    assert "TESSERACT_CMD" in reason
    assert "OCR no disponible" in reason


def test_diagnostics_reports_each_component() -> None:
    diagnostics = ocr.ocr_diagnostics(run_test=False)

    names = {component["name"] for component in diagnostics["components"]}
    assert {"pytesseract", "tesseract", "languages", "pymupdf", "pillow", "numpy", "test"} <= names
    assert diagnostics["status"] in {"ok", "parcial", "no_disponible"}
    assert "message" in diagnostics
    assert diagnostics["test"] is None
    assert isinstance(diagnostics["languages"]["installed"], list)


def test_diagnostics_endpoint(client, admin_headers) -> None:
    response = client.get("/api/ai/diagnostics?test=false", headers=admin_headers)

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["status"] in {"ok", "parcial", "no_disponible"}
    assert payload["pymupdf"]["installed"] is True
    assert isinstance(payload["components"], list)


def test_capabilities_include_ocr_diagnostics(client, admin_headers) -> None:
    response = client.get("/api/ai/capabilities", headers=admin_headers)

    assert response.status_code == 200, response.text
    payload = response.json()
    assert isinstance(payload["ocr"], dict)
    assert "languages" in payload["ocr"]


def test_low_confidence_orientation_is_not_applied(monkeypatch) -> None:
    from PIL import Image

    monkeypatch.setattr(
        ocr.pytesseract,
        "image_to_osd",
        lambda image: (
            "Rotate: 180\nOrientation confidence: 0.05\nScript confidence: 3.33"
        ),
    )
    image = Image.new("L", (120, 60), 255)

    corrected, angle, _notes = ocr._correct_orientation(image)

    assert corrected is image
    assert angle == 0


def test_confident_orientation_is_applied(monkeypatch) -> None:
    from PIL import Image

    monkeypatch.setattr(
        ocr.pytesseract,
        "image_to_osd",
        lambda image: (
            "Rotate: 180\nOrientation confidence: 4.50\nScript confidence: 5.10"
        ),
    )
    image = Image.new("L", (120, 60), 255)

    corrected, angle, _notes = ocr._correct_orientation(image)

    assert angle == 180
    assert corrected.size != image.size or corrected is not image


def _reportlab_pdf_bytes() -> bytes:
    """Informe digital mínimo, usado como origen para simular un escaneo."""
    import io

    from reportlab.pdfgen import canvas as reportlab_canvas

    buffer = io.BytesIO()
    pdf = reportlab_canvas.Canvas(buffer, pagesize=(612, 792))
    pdf.setFont("Helvetica-Bold", 9)
    for x, header in ((50, "PARAMETRO"), (280, "RESULTADO"), (380, "UNIDAD"), (470, "METODO")):
        pdf.drawString(x, 700, header)
    pdf.setFont("Helvetica", 10)
    for y, row in (
        (670, ("pH", "7.2", "Unidad de pH", "SM 4500-H B")),
        (645, ("Turbiedad", "2.5", "UNT", "SM 2130 B")),
    ):
        for x, value in zip((50, 280, 380, 470), row):
            pdf.drawString(x, y, value)
    pdf.save()
    return buffer.getvalue()


@pytest.mark.skipif(not ocr_available(), reason="Tesseract no está instalado")
def test_scanned_pdf_upload_is_processed_with_ocr(client, admin_headers) -> None:
    import io

    import pymupdf

    digital = pymupdf.open(stream=_reportlab_pdf_bytes(), filetype="pdf")
    scanned = pymupdf.open()
    page = scanned.new_page(width=digital[0].rect.width, height=digital[0].rect.height)
    pixmap = digital[0].get_pixmap(dpi=220)
    page.insert_image(page.rect, stream=pixmap.tobytes("png"))
    buffer = io.BytesIO(scanned.tobytes())

    response = client.post(
        "/api/ai/extract",
        headers=admin_headers,
        files={"file": ("escaneado.pdf", buffer.getvalue(), "application/pdf")},
    )

    assert response.status_code == 201, response.text
    payload = response.json()
    assert payload["document"]["ocr_used"] is True
    assert payload["document"]["status"] in {"ok", "parcial"}
    items = payload["items"]
    assert len(items) >= 2
    ph = next((item for item in items if item["raw_parameter"].lower() == "ph"), None)
    assert ph is not None, items
    assert ph["value_text"] == "7.2"


@pytest.mark.skipif(not ocr_available(), reason="Tesseract no está instalado")
def test_mixed_pdf_uses_text_and_ocr_per_page(tmp_path) -> None:
    import pymupdf

    from app.services.ai.document import extract_document

    digital = pymupdf.open(stream=_reportlab_pdf_bytes(), filetype="pdf")

    mixed = pymupdf.open()
    mixed.insert_pdf(digital)
    pixmap = digital[0].get_pixmap(dpi=220)
    scanned_page = mixed.new_page(width=digital[0].rect.width, height=digital[0].rect.height)
    scanned_page.insert_image(scanned_page.rect, stream=pixmap.tobytes("png"))
    path = tmp_path / "mixto.pdf"
    mixed.save(path)

    content = extract_document(path, method="auto")

    assert content.status in {"ok", "parcial"}
    assert len(content.items) >= 4
    assert any(page["ocr"] for page in content.diagnostics)
    assert any(not page["ocr"] for page in content.diagnostics)
    assert "ocr" in content.methods


def test_scanned_pdf_without_ocr_reports_missing_component(tmp_path, monkeypatch) -> None:
    import pymupdf

    from app.services.ai import document as document_module
    from app.services.ai.document import extract_document

    digital = pymupdf.open(stream=_reportlab_pdf_bytes(), filetype="pdf")
    scanned = pymupdf.open()
    page = scanned.new_page(width=digital[0].rect.width, height=digital[0].rect.height)
    pixmap = digital[0].get_pixmap(dpi=200)
    page.insert_image(page.rect, stream=pixmap.tobytes("png"))
    path = tmp_path / "escaneado_sin_ocr.pdf"
    scanned.save(path)

    monkeypatch.setattr(document_module, "ocr_available", lambda: False)
    monkeypatch.setattr(
        document_module,
        "ocr_unavailable_reason",
        lambda: "OCR no disponible: falta el ejecutable de Tesseract.",
    )

    content = extract_document(path, method="auto")

    assert content.status == "sin_resultados"
    assert "falta el ejecutable de Tesseract" in (content.failure_reason or "")
    notes = " ".join(
        note for page_diag in content.diagnostics for note in (page_diag.get("notes") or [])
    )
    assert "falta el ejecutable de Tesseract" in notes


@pytest.mark.skipif(not ocr_available(), reason="Tesseract no está instalado")
def test_real_ocr_reads_numeric_result() -> None:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1500, 420), "white")
    draw = ImageDraw.Draw(image)
    try:
        font = ImageFont.load_default(size=34)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    draw.text((60, 60), "PARAMETRO   RESULTADO   UNIDAD", fill="black", font=font)
    draw.text((60, 160), "pH   7.2   mg/L", fill="black", font=font)
    draw.text((60, 260), "Sólidos totales   <5   mg/L", fill="black", font=font)

    result = ocr.ocr_image_result(image, lang="spa+eng")

    assert result.text.strip()
    assert "7.2" in result.text
    assert result.engine and "tesseract" in result.engine
    assert result.matrix


@pytest.mark.skipif(not ocr_available(), reason="Tesseract no está instalado")
def test_real_ocr_from_png_bytes() -> None:
    import io

    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (1200, 220), "white")
    try:
        font = ImageFont.load_default(size=40)
    except Exception:  # noqa: BLE001
        font = ImageFont.load_default()
    ImageDraw.Draw(image).text((40, 70), "AQUA NORM pH 7.2", fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    result = ocr.ocr_image_bytes_result(buffer.getvalue(), lang="eng")

    assert "7.2" in result.text
