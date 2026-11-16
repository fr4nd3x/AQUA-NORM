from __future__ import annotations

import io
import time
from pathlib import Path

import pdfplumber
import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook

from app.services.ai.matching import match_parameter, names_conflict, static_catalog
from app.services.normalizer import normalize_text, parse_value, split_value_unit

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"

AI_CSV = (
    "Parametro,Resultado,Unidad,Metodo\n"
    "pH,7.4,Unidad de pH,SM 4500-H B\n"
    "Turbiedad,2.5,UNT,SM 2130 B\n"
    "STD,500,mg/L,SM 2540 C\n"
    "Dureza total,300,mg/L CaCO3,SM 2340 C\n"
    "Dureza cálcica,200,mg/L CaCO3,SM 3500-Ca B\n"
    "Color aparente,15,UCV,SM 2120 B\n"
    "Conductividad,600,µmho/cm,SM 2510 B\n"
    "Nitratos,12 mg/L,,SM 4500-NO3 E\n"
    "Coliformes totales,0,NMP/100 mL,SM 9222 B\n"
    "Escherichia coli,0,NMP/100 mL,SM 9223 B\n"
)


def _subcategory(normative: dict, code: str) -> dict:
    for category in normative["categories"]:
        for subcategory in category.get("subcategories", []):
            if subcategory["code"] == code:
                return subcategory
    raise AssertionError(f"No se encontró la subcategoría {code}")


def _extract(client: TestClient, headers: dict[str, str], name: str, content: bytes, media: str) -> dict:
    response = client.post(
        "/api/ai/extract",
        headers=headers,
        files={"file": (name, content, media)},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _confirm(
    client: TestClient,
    headers: dict[str, str],
    extraction: dict,
    **overrides,
) -> dict:
    payload = {
        "metadata": extraction["metadata"],
        "items": extraction["items"],
        "normative_id": None,
        "run_comparison": False,
        **overrides,
    }
    response = client.post(
        f"/api/ai/{extraction['id']}/confirm",
        headers=headers,
        json=payload,
    )
    return response


def _by_parameter(items: list[dict], name: str) -> dict:
    match = next((item for item in items if item.get("parameter_name") == name), None)
    assert match is not None, f"No se encontró el parámetro {name}: {[i.get('parameter_name') for i in items]}"
    return match


# ---------------------------------------------------------------------------
# Reconocimiento semántico y de valores
# ---------------------------------------------------------------------------
def test_semantic_equivalences_and_protections() -> None:
    catalog = static_catalog()

    equivalents = {
        "Conductividad eléctrica": "Conductividad",
        "Turbidez": "Turbiedad",
        "TDS": "Sólidos totales disueltos",
        "Coliformes totales (NMP)": "Coliformes totales",
        "E. coli": "Escherichia coli",
    }
    for raw, expected in equivalents.items():
        result = match_parameter(raw, catalog)
        assert result.matched, raw
        assert result.canonical_name == expected, (raw, result.canonical_name)

    # Fracciones o indicadores distintos no deben colapsar entre sí.
    assert names_conflict("Sólidos totales disueltos", "Sólidos suspendidos totales")
    assert names_conflict("Cianuro libre", "Cianuro total")
    assert names_conflict("Coliformes totales", "Coliformes termotolerantes")
    assert names_conflict("Color aparente", "Color verdadero")
    assert match_parameter("Dureza cálcica", catalog).canonical_name != "Dureza total"
    assert match_parameter("Color aparente", catalog).canonical_name != "Color"


def test_value_parsing_is_conservative() -> None:
    less = parse_value("<0.001")
    assert less.numeric == 0.001 and less.qualifier == "<"

    comma = parse_value("1,25")
    assert comma.numeric == 1.25

    interval = parse_value("0.5 - 1.2")
    assert interval.is_range and interval.range_min == 0.5 and interval.range_max == 1.2

    absence = parse_value("No detectado")
    assert absence.is_absence and absence.qualitative


def test_split_inline_unit_only_when_recognized() -> None:
    value, unit = split_value_unit("12 mg/L")
    assert value == "12" and unit == "mg/L"

    value, unit = split_value_unit("<0.001 mg/L")
    assert value == "<0.001" and unit == "mg/L"

    # Texto que no es una unidad reconocida permanece intacto.
    value, unit = split_value_unit("Densidad (2)")
    assert value == "Densidad (2)" and unit is None

    value, unit = split_value_unit("Agua Superficial")
    assert value == "Agua Superficial" and unit is None


# ---------------------------------------------------------------------------
# Extracción por API
# ---------------------------------------------------------------------------
def test_ai_extract_csv_structures_and_flags(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    extraction = _extract(client, admin_headers, "ai_prueba.csv", AI_CSV.encode("utf-8"), "text/csv")

    assert extraction["document"]["file_type"] == "csv"
    assert extraction["metadata"]["sample_code"]
    assert extraction["metadata"]["report_name"]
    items = extraction["items"]
    assert len(items) == 10
    assert extraction["stats"]["recognized"] == 10

    calcium = _by_parameter(items, "Dureza cálcica")
    total = _by_parameter(items, "Dureza total")
    assert calcium["parameter_key"] != total["parameter_key"]

    apparent = _by_parameter(items, "Color aparente")
    assert apparent["parameter_key"] != "color"

    inline = next(item for item in items if item["raw_parameter"] == "Nitratos")
    assert inline["value_text"] == "12"
    assert inline["unit"] == "mg/L"
    assert inline["raw_value"] == "12 mg/L"
    assert inline["unit_detected_from_value"] is True

    # Los valores originales y la trazabilidad se conservan.
    ph = _by_parameter(items, "pH")
    assert ph["value_text"] == "7.4"
    assert ph["raw_value"] == "7.4"


def test_ai_extract_sample_formats(client: TestClient, admin_headers: dict[str, str]) -> None:
    for name, media in (
        ("informe_laboratorio.pdf", "application/pdf"),
        (
            "informe_laboratorio.xlsx",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        ("informe_laboratorio.csv", "text/csv"),
    ):
        path = SAMPLES_DIR / name
        assert path.exists(), path
        extraction = _extract(client, admin_headers, name, path.read_bytes(), media)
        assert len(extraction["items"]) == 12, (name, len(extraction["items"]))
        assert extraction["confidence"] >= 0.9
        ph = _by_parameter(extraction["items"], "pH")
        assert ph["value_text"] == "7.4"
        assert ph["unit"] == "Unidad de pH"


def test_ai_update_recalculates_stale_parameter_key(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    extraction = _extract(client, admin_headers, "ai_edicion.csv", AI_CSV.encode("utf-8"), "text/csv")
    items = [dict(item) for item in extraction["items"]]
    target = next(item for item in items if item["parameter_name"] == "pH")
    target["parameter_name"] = "Parámetro inventado XYZ"
    target["parameter_key"] = "ph"  # clave obsoleta de la coincidencia anterior

    response = client.put(
        f"/api/ai/{extraction['id']}",
        headers=admin_headers,
        json={"metadata": extraction["metadata"], "items": items},
    )
    assert response.status_code == 200, response.text
    updated = response.json()
    changed = next(item for item in updated["items"] if item["raw_parameter"] == "pH")
    assert changed["matched"] is False
    assert changed["parameter_key"] != "ph"
    assert changed["review_required"] is True


# ---------------------------------------------------------------------------
# Confirmación y comparación normativa
# ---------------------------------------------------------------------------
def test_ai_confirm_ds031_and_exports(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    extraction = _extract(client, admin_headers, "ai_ds031.csv", AI_CSV.encode("utf-8"), "text/csv")
    normative = normatives["DS031-2010-SA"]
    response = _confirm(
        client,
        admin_headers,
        extraction,
        normative_id=normative["id"],
        run_comparison=True,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    analysis = body["analysis"]
    assert analysis and analysis["results"]
    results = analysis["results"]

    # El D.S. 031 denomina «Bacterias coliformes totales»; el resultado del
    # informe es «Coliformes totales» y debe resolverse sin confundirlo con
    # termotolerantes.
    coliforms = _by_parameter(results, "Coliformes totales")
    assert coliforms["status"] == "CUMPLE"
    assert "presencia/ausencia" in (coliforms["observation"] or "").lower()

    # Dureza cálcica y color aparente no son equivalentes a dureza total ni a color.
    assert _by_parameter(results, "Dureza cálcica")["status"] == "NO EVALUABLE"
    assert _by_parameter(results, "Color aparente")["status"] == "NO EVALUABLE"

    # STD se resuelve contra el límite de sólidos totales disueltos.
    tds = _by_parameter(results, "Sólidos totales disueltos")
    assert tds["status"] == "CUMPLE"

    for kind, media in (("pdf", "application/pdf"), ("xlsx", "application/vnd.openxmlformats")):
        export = client.get(f"/api/ai/{extraction['id']}/{kind}", headers=admin_headers)
        assert export.status_code == 200, export.text
        assert len(export.content) > 1000
        assert export.headers["content-type"].startswith(media.split(";")[0])

    xlsx_export = client.get(f"/api/ai/{extraction['id']}/xlsx", headers=admin_headers)
    workbook = load_workbook(io.BytesIO(xlsx_export.content))
    comparison_sheets = [name for name in workbook.sheetnames if name.startswith("Comparativo")]
    assert comparison_sheets
    headers = next(
        row
        for row in workbook[comparison_sheets[0]].iter_rows(values_only=True)
        if row and row[0] == "N.°"
    )
    assert list(headers[:8]) == [
        "N.°",
        "Parámetro normativo",
        "Resultado del informe",
        "Unidad",
        "Límite normativo",
        "Estado",
        "Referencia normativa",
        "Observaciones",
    ]

    pdf_export = client.get(f"/api/ai/{extraction['id']}/pdf", headers=admin_headers)
    with pdfplumber.open(io.BytesIO(pdf_export.content)) as document:
        text = "\n".join(page.extract_text() or "" for page in document.pages)
    assert "Parámetro normativo" in text
    assert "NO SE ENCUENTRA EN EL INFORME" in text


def test_ai_confirm_ds004_requires_subcategory_and_uses_coliform_limit(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    extraction = _extract(client, admin_headers, "ai_ds004.csv", AI_CSV.encode("utf-8"), "text/csv")
    normative = normatives["DS004-2017-MINAM"]

    missing = _confirm(
        client,
        admin_headers,
        extraction,
        normative_id=normative["id"],
        run_comparison=True,
    )
    assert missing.status_code == 400
    assert "subcategor" in missing.json()["detail"].lower()

    subcategory = _subcategory(normative, "A1")
    response = _confirm(
        client,
        admin_headers,
        extraction,
        normative_id=normative["id"],
        subcategory_id=subcategory["id"],
        run_comparison=True,
    )
    assert response.status_code == 200, response.text
    results = response.json()["analysis"]["results"]
    coliforms = _by_parameter(results, "Coliformes totales")
    assert coliforms["status"] == "CUMPLE"


def test_ai_confirm_without_comparison_keeps_data(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    extraction = _extract(
        client, admin_headers, "ai_sin_comparacion.csv", AI_CSV.encode("utf-8"), "text/csv"
    )
    response = _confirm(client, admin_headers, extraction, run_comparison=False)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["report"] is not None
    assert body["report"]["results"]
    assert body["analysis"] is None
    assert body["extraction"]["status"] == "confirmado"

    # No se puede volver a editar una extracción confirmada.
    update = client.put(
        f"/api/ai/{extraction['id']}",
        headers=admin_headers,
        json={"metadata": extraction["metadata"], "items": extraction["items"]},
    )
    assert update.status_code == 400


def test_ai_rejects_unsupported_format(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post(
        "/api/ai/extract",
        headers=admin_headers,
        files={"file": ("informe.txt", b"texto plano", "text/plain")},
    )
    assert response.status_code == 415


@pytest.mark.parametrize("text", ["Sólidos disueltos totales", "Sólidos totales disueltos"])
def test_tds_names_normalize_to_same_concept(text: str) -> None:
    cleaned = normalize_text(text)
    assert "solidos" in cleaned and "disuelt" in cleaned and "total" in cleaned


# ---------------------------------------------------------------------------
# Procesamiento por lotes: aislamiento entre documentos
# ---------------------------------------------------------------------------
BATCH_A = (
    "Parametro,Resultado,Unidad,Metodo\n"
    "pH,7.4,Unidad de pH,SM 4500-H B\n"
    "Turbiedad,2.5,UNT,SM 2130 B\n"
    "Plomo,0.01,mg/L,EPA 200.8\n"
)

BATCH_B = (
    "Parametro,Resultado,Unidad,Metodo\n"
    "pH,6.1,Unidad de pH,SM 4500-H B\n"
    "Turbiedad,18,UNT,SM 2130 B\n"
    "Plomo,0.08,mg/L,EPA 200.8\n"
)


def test_ai_batch_keeps_documents_separate(
    client: TestClient,
    admin_headers: dict[str, str],
    normatives: dict,
) -> None:
    response = client.post(
        "/api/ai/extract-batch",
        headers=admin_headers,
        files=[
            ("files", ("lote_a.csv", BATCH_A.encode("utf-8"), "text/csv")),
            ("files", ("lote_b.csv", BATCH_B.encode("utf-8"), "text/csv")),
        ],
    )
    assert response.status_code == 201, response.text
    batch = response.json()
    batch_id = batch["batch_id"]
    assert batch["total"] == 2

    # TestClient puede devolver la respuesta antes de que el trabajo en
    # segundo plano termine; se consulta el estado hasta que finalice.
    for _ in range(100):
        status = client.get(f"/api/ai/batches/{batch_id}", headers=admin_headers)
        assert status.status_code == 200, status.text
        batch = status.json()
        if batch["pending"] + batch["processing"] == 0:
            break
        time.sleep(0.1)

    assert batch["pending"] == 0
    assert batch["processing"] == 0
    assert batch["completed"] == 2
    assert batch["failed"] == 0
    assert [item["filename"] for item in batch["items"]] == ["lote_a.csv", "lote_b.csv"]
    assert all(item["status"] in {"extraido", "revision", "confirmado"} for item in batch["items"])

    status = client.get(f"/api/ai/batches/{batch_id}", headers=admin_headers)
    assert status.status_code == 200, status.text
    assert status.json()["completed"] == 2

    # El lote aún no tiene análisis confirmados: no se puede exportar.
    early = client.get(f"/api/ai/batches/{batch_id}/pdf", headers=admin_headers)
    assert early.status_code == 400

    normative = normatives["DS031-2010-SA"]
    confirmed: list[dict] = []
    for item in batch["items"]:
        detail = client.get(f"/api/ai/{item['id']}", headers=admin_headers)
        assert detail.status_code == 200, detail.text
        extraction = detail.json()
        result = _confirm(
            client,
            admin_headers,
            extraction,
            normative_id=normative["id"],
            run_comparison=True,
        )
        assert result.status_code == 200, result.text
        confirmed.append(result.json()["analysis"])

    samples = [analysis["report"]["sample_code"] for analysis in confirmed]
    assert len(set(samples)) == 2, samples

    # Cada análisis conserva únicamente los resultados de su propio documento.
    first_ph = next(r for r in confirmed[0]["results"] if r["parameter_name"] == "pH")
    second_ph = next(r for r in confirmed[1]["results"] if r["parameter_name"] == "pH")
    assert first_ph["result_text"] == "7.4"
    assert second_ph["result_text"] == "6.1"
    assert first_ph["result_text"] != second_ph["result_text"]

    first_ids = {r["report_result_id"] for r in confirmed[0]["results"] if r["report_result_id"]}
    second_ids = {r["report_result_id"] for r in confirmed[1]["results"] if r["report_result_id"]}
    assert first_ids.isdisjoint(second_ids)

    for kind, prefix in (("pdf", b"%PDF"), ("xlsx", b"PK")):
        export = client.get(f"/api/ai/batches/{batch_id}/{kind}", headers=admin_headers)
        assert export.status_code == 200, export.text
        assert export.content.startswith(prefix)

    batch_xlsx = client.get(f"/api/ai/batches/{batch_id}/xlsx", headers=admin_headers)
    workbook = load_workbook(io.BytesIO(batch_xlsx.content))
    assert set(samples).issubset(set(workbook.sheetnames))


def test_ai_batch_requires_files(client: TestClient, admin_headers: dict[str, str]) -> None:
    response = client.post("/api/ai/extract-batch", headers=admin_headers)
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Informes con tabla larga, código de parámetro y bloque de muestra
# ---------------------------------------------------------------------------
IMAGE_STYLE_MATRIX = [
    [
        "CÓD.",
        "PARÁMETRO",
        "UNIDAD DE MEDIDA",
        "MÉTODO",
        "LÍMITE DE DETECCIÓN",
        "MUESTRA",
        "",
    ],
    ["", "", "", "", "", "Código de cliente", "MANANTIAL N° 09"],
    ["", "", "", "", "", "Fecha de muestreo", "26/03/2016"],
    ["", "", "", "", "", "Hora de muestreo", "13:40"],
    ["", "", "", "", "", "Código de laboratorio", "AG1609269"],
    ["SM", "SERVICIOS DE MUESTREO Y MEDICIÓN", "", "", "", "", ""],
    ["SM13", "pH", "Unidad pH", "APHA 1500-H (*) Versión 2012", "...", "", "7.2"],
    ["SM14", "Conductividad", "um cm-1", "APHA 2510-B: Versión 2012", "...", "", "21"],
    ["FQ", "ANÁLISIS FISICOQUÍMICOS", "", "", "", "", ""],
    ["FQ03", "Alcalinidad total", "mg/L CaCO3", "APHA 2320 B (*)", "1", "", "6"],
    ["FQ07", "Cianuro Total", "mg/L CN", "Acido barbiturico-piridincarboxilico (*)", "0.002", "", "<0.002"],
    ["UN", "ANÁLISIS DE NUTRIENTES", "", "", "", "", ""],
    ["NU04", "Nitratos", "mg/L NO3-", "Nitrofotocolor (*)", "1", "", "3.8"],
    ["MD", "METALES DISUELTOS", "", "", "", "", ""],
    ["MD01", "Aluminio disuelto", "mg/L Al", "Cromazurol (*)", "0.020", "", "0.23"],
    ["AP", "ANÁLISIS PARASITOLÓGICO", "", "", "", "", ""],
    ["AP15", "Huevos de Helmintos", "Huevos/l", "APHA 9810B; EPA1623 (*)", "Ausencia", "", "Ausencia"],
]


def _image_style_items() -> tuple[list, str]:
    from app.services.ai.document import _extract_from_matrix

    return _extract_from_matrix(IMAGE_STYLE_MATRIX, page=1, table_index=0)


def test_long_table_with_parameter_code_is_not_wide() -> None:
    from app.services.ai.document import _is_wide_table

    # La presencia de UNIDAD / MÉTODO / LÍMITE DE DETECCIÓN junto a PARÁMETRO
    # indica una tabla larga (una fila por resultado), no una tabla ancha.
    assert _is_wide_table(IMAGE_STYLE_MATRIX, None) is False

    items, layout = _image_style_items()
    assert layout == "larga"
    assert len(items) == 7

    by_code = {item.parameter_code: item for item in items}
    ph = by_code["SM13"]
    assert ph.raw_parameter == "pH"
    assert ph.value_text == "7.2"
    assert ph.unit_raw == "Unidad pH"
    assert ph.method and ph.method.startswith("APHA 1500-H")
    assert ph.detection_limit == "..."
    assert ph.section == "SERVICIOS DE MUESTREO Y MEDICIÓN"
    assert ph.sample_code == "MANANTIAL N° 09"
    assert ph.column_headers["code"] == "CÓD."
    assert ph.column_headers["parameter"] == "PARÁMETRO"
    assert ph.column_headers["unit"] == "UNIDAD DE MEDIDA"
    assert ph.column_headers["method"] == "MÉTODO"
    assert ph.column_headers["detection"] == "LÍMITE DE DETECCIÓN"
    assert ph.column_headers["sample"] == "MUESTRA"

    # El valor se toma de la última columna, que no tiene encabezado explícito.
    assert by_code["FQ07"].value_text == "<0.002"
    assert by_code["FQ07"].detection_limit == "0.002"
    assert by_code["FQ07"].section == "ANÁLISIS FISICOQUÍMICOS"
    assert by_code["NU04"].section == "ANÁLISIS DE NUTRIENTES"
    assert by_code["MD01"].section == "METALES DISUELTOS"
    assert by_code["AP15"].value_text == "Ausencia"
    assert all(item.sample_code == "MANANTIAL N° 09" for item in items)
    # Los títulos de sección no se confunden con resultados.
    assert all(item.raw_parameter not in {"SERVICIOS DE MUESTREO Y MEDICIÓN", "ANÁLISIS DE NUTRIENTES"} for item in items)


def test_wide_table_with_units_keeps_wide_layout() -> None:
    from app.services.ai.document import _extract_from_matrix, _is_wide_table

    # Una tabla ancha real conserva su clasificación aunque tenga filas de
    # unidad y límite de detección. La nueva detección de tablas largas no debe
    # absorberla.
    matrix = [
        ["ENSAYO", "pH", "Turbiedad", "DBO5"],
        ["UNIDAD", "Unidad pH", "UNT", "mg/L"],
        ["LÍMITE DE DETECCIÓN", "", "0.1", "1"],
        ["AG-001", "7.2", "2.5", "3.1"],
        ["AG-002", "7.4", "3.0", "4.2"],
    ]
    assert _is_wide_table(matrix, None) is True
    items, layout = _extract_from_matrix(matrix, page=1, table_index=0)
    assert layout == "ancha"
    assert len(items) == 6
    assert {item.raw_parameter for item in items} == {"pH", "Turbiedad", "DBO5"}
    assert {item.sample_code for item in items} == {"AG-001", "AG-002"}


def test_sample_block_accepts_label_and_value_in_same_cell() -> None:
    from app.services.ai.document import _extract_from_matrix

    matrix = [
        ["CÓD.", "PARÁMETRO", "UNIDAD", "MÉTODO", "LÍMITE DE DETECCIÓN", ""],
        ["", "", "", "", "", "Código de cliente: MANANTIAL N° 09"],
        ["SM13", "pH", "Unidad pH", "APHA 1500-H", "...", "7.2"],
    ]
    items, layout = _extract_from_matrix(matrix, page=1, table_index=0)
    assert layout == "larga"
    assert len(items) == 1
    assert items[0].parameter_code == "SM13"
    assert items[0].value_text == "7.2"
    assert items[0].sample_code == "MANANTIAL N° 09"


def test_xlsx_parameter_code_layout_end_to_end(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Informe"
    for row in IMAGE_STYLE_MATRIX:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)

    extraction = _extract(
        client,
        admin_headers,
        "informe_codigo_parametro.xlsx",
        buffer.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    assert extraction["document"]["layout"] == "larga"
    assert extraction["metadata"]["sample_code"] == "MANANTIAL N° 09"

    items = extraction["items"]
    assert len(items) == 7
    ph = _by_parameter(items, "pH")
    assert ph["parameter_code"] == "SM13"
    assert ph["value_text"] == "7.2"
    assert ph["unit_raw"] == "Unidad pH"
    assert ph["sample_code"] == "MANANTIAL N° 09"
    assert ph["detection_limit"] == "..."
    assert ph["section"] == "SERVICIOS DE MUESTREO Y MEDICIÓN"
    assert ph["column_headers"]["code"] == "CÓD."

    cianuro = _by_parameter(items, "Cianuro total")
    assert cianuro["value_text"] == "<0.002"
    assert cianuro["parameter_code"] == "FQ07"


UNI_STYLE_MATRIX = [
    ["UNIVERSIDAD NACIONAL DE INGENIERÍA", "", "", ""],
    ["FACULTAD DE INGENIERÍA AMBIENTAL", "", "", ""],
    ["LABORATORIO DE INVESTIGACION DEL AGUA", "", "", ""],
    ["INFORME DE ANÁLISIS N*157/2014/LIA/FIA/UNI", "", "", ""],
    ["RESULTADOS DE ANÁLISIS FISICO QUIMICO", "", "", ""],
    ["PARAMETRO", "UNIDAD", "RESULTADO", "METODO"],
    ["D.Q.O", "mg/L", "340", "Colorimétrico"],
    ["pH", "-", "6.90", "Electrodo"],
    ["DBO;", "mg/L", "340", "Winkler"],
    ["Sólidos Disueltos", "mg/L", "485", "Gravimétrico"],
    ["Sólidos Suspendidos", "mg/L", "212", "Gravimétrico"],
    ["RESULTADOS DE ANALISIS MICROBIOLOGICO", "", "", ""],
    ["PARAMETRO", "UNIDAD", "RESULTADO", "METODO"],
    ["Coliformes Fecales", "NMP/100 mL", "15 x10^6", "Tubos Múltiples"],
    ["Coliformes Totales", "NMP/100 mL", "11 x10^7", "Tubos Múltiples"],
]


def test_uni_style_table_keeps_sections_columns_and_scientific_values() -> None:
    from app.services.ai.document import _extract_from_matrix

    items, layout = _extract_from_matrix(UNI_STYLE_MATRIX, page=1, table_index=0)
    assert layout == "larga"
    assert len(items) == 7
    by_name = {item.raw_parameter: item for item in items}

    assert by_name["pH"].value_text == "6.90"
    assert by_name["pH"].method == "Electrodo"
    assert by_name["DBO;"].unit_raw == "mg/L"
    assert by_name["DBO;"].method == "Winkler"
    assert by_name["Coliformes Fecales"].value_text == "15 x10^6"
    assert by_name["Coliformes Totales"].value_text == "11 x10^7"
    assert by_name["Coliformes Totales"].unit_raw == "NMP/100 mL"

    # El título de la primera sección está antes del encabezado; no se pierde
    # ni se confunde con una fila de datos. La segunda tabla recalcula sus
    # columnas a partir de su propio encabezado.
    assert by_name["pH"].section == "RESULTADOS DE ANÁLISIS FISICO QUIMICO"
    assert (
        by_name["Coliformes Totales"].section
        == "RESULTADOS DE ANALISIS MICROBIOLOGICO"
    )
    assert by_name["pH"].column_headers["method"] == "METODO"
    assert by_name["Coliformes Totales"].column_headers["method"] == "METODO"


def test_metadata_recognizes_spanish_dates_and_general_data() -> None:
    from app.services.ai.document import extract_metadata
    from app.services.parsers import _parse_date

    assert _parse_date("11 de Noviembre de 2014").isoformat() == "2014-11-11"
    assert _parse_date("17 de Noviembre del 2014").isoformat() == "2014-11-17"

    text = (
        "UNIVERSIDAD NACIONAL DE INGENIERÍA\n"
        "LABORATORIO DE INVESTIGACION DEL AGUA\n"
        "INFORME DE ANÁLISIS N*157/2014/LIA/FIA/UNI\n"
        "Solicitante : CONSULTORES DE PROYECTOS DE INVERSION SAC\n"
        "Proyecto : Instalación del Sistema de Agua Potable\n"
        "de los anexos El Zaire, en el centro poblado Herbay Alto\n"
        "Tipo de muestra : Agua Residual\n"
        "Procedencia : Descarga del desagüe Herbay Alto Cañete\n"
        "Fecha de muestreo :11 de Noviembre de 2014\n"
        "Hora de muestreo :5:50 p.m.\n"
        "Fecha de recepción :12 de Noviembre de 2014\n"
        "Documento de consulta : Los análisis se han efectuado tomando los\n"
        "METODOS NORMALIZADOS Y RESIDUALES APHA-AWWA-WPCF 19 edición.\n"
        "Li.17.11.2014\n"
    )
    metadata = extract_metadata(text, "Analisis Lab. UNI-1.pdf", [])

    assert metadata["report_name"] == "INFORME DE ANÁLISIS"
    assert metadata["report_number"] == "157/2014/LIA/FIA/UNI"
    assert metadata["laboratory"] == "LABORATORIO DE INVESTIGACION DEL AGUA"
    assert metadata["applicant"] == "CONSULTORES DE PROYECTOS DE INVERSION SAC"
    assert "Instalación del Sistema de Agua Potable" in metadata["project"]
    assert metadata["sample_type"] == "Agua Residual"
    assert metadata["sample_origin"] == "Descarga del desagüe Herbay Alto Cañete"
    assert metadata["sample_date"].isoformat() == "2014-11-11"
    assert metadata["received_date"].isoformat() == "2014-11-12"
    assert metadata["sampling_time"].startswith("5:50")
    assert metadata["report_date"].isoformat() == "2014-11-17"
    assert "APHA-AWWA-WPCF" in metadata["reference_document"]


def test_dqo_with_dots_is_recognized() -> None:
    from app.services.ai.matching import match_parameter

    result = match_parameter("D.Q.O", static_catalog(), unit="mg/L")
    assert result.matched is True
    assert result.canonical_name.startswith("Demanda química de oxígeno")


def test_metadata_reads_labels_and_values_on_separate_lines() -> None:
    from app.services.ai.document import extract_metadata

    text = (
        "Informe de Análisis 395872/2024.0\n"
        "16-07-2024 17:23\n"
        "Fecha Emisión Informe:\n"
        "(FAP-009-01)\n"
        "LABORATORIO DE ENSAYO ACREDITADO POR\n"
        "Cliente: CONSORCIO MANANTIAL PASCO\n"
        "Término de muestreo: 04-07-2024 12:45\n"
        "Fecha de Recepción:\n"
        "05-07-2024 10:07\n"
        "Aguas naturales\n"
        "N° Muestra: 395872-1/2024.0 - Id: 1269648 - ANÁLISIS DE AGUA\n"
        "Matriz:\n"
        "Departamento:\n"
        "Pasco\n"
        "Punto de muestreo:\n"
        "CAP-02\n"
        "Dirección de muestreo:\n"
        "CC.PP Astobamba\n"
        "Proyecto:\n"
        "---\n"
        "Referencia\n"
        "Resultado\n"
        "SM 3030 F, 3120 B\n"
        "Raquel Rosales Torres\n"
        "Jefe de Laboratorio\n"
        "Laboratorio Hidrolab S.A.C declara exención de responsabilidad\n"
    )
    metadata = extract_metadata(text, "informe.pdf", [])

    assert metadata["sample_code"] == "395872-1/2024.0"
    assert metadata["report_name"] == "Informe de Análisis"
    assert metadata["report_number"] == "395872/2024.0"
    assert metadata["laboratory"] == "Laboratorio Hidrolab S.A.C"
    assert metadata["sample_type"] == "Aguas naturales"
    assert metadata["matrix"] == "Aguas naturales"
    assert metadata["sample_origin"] == "CC.PP Astobamba (CAP-02)"
    assert metadata["sampling_time"] == "12:45"
    assert metadata["sample_date"].isoformat() == "2024-07-04"
    assert metadata["received_date"].isoformat() == "2024-07-05"
    assert metadata["report_date"].isoformat() == "2024-07-16"
    # Un encabezado de tabla («Referencia») y un relleno («---») no se
    # convierten en documento de consulta ni en proyecto.
    assert metadata["reference_document"] is None
    assert metadata["project"] is None
    assert metadata["responsible"] == "Raquel Rosales Torres"


def test_metadata_skips_stacked_labels_and_protocol_codes() -> None:
    from app.services.parsers import _extract_metadata

    text = (
        "INFORME DE ENSAYO\n"
        "N° JUL1151-1.R23\n"
        "SOLICITANTE  : \n"
        "DOMICILIO LEGAL : \n"
        "SOLICITADO POR : \n"
        "SOLICITUD DE SERVICIO AMBIENTAL: \n"
        "CONSORCIO MANANTIAL PASCO \n"
        "FECHA DE MUESTREO : \n"
        "2023/07/13\n"
        "TIPO DE MUESTRA: \n"
        "IC-MON-016 \n"
        "Agua Superficial\n"
        "CERTIMIN  S.A.  Av. Las Vegas N° 845\n"
    )
    metadata = _extract_metadata(text, "informe.pdf")

    assert metadata["report_name"] == "INFORME DE ENSAYO"
    assert metadata["report_number"] == "JUL1151-1.R23"
    assert metadata["applicant"] == "CONSORCIO MANANTIAL PASCO"
    assert metadata["sample_date"].isoformat() == "2023-07-13"
    assert metadata["sample_type"] == "Agua Superficial"
    assert metadata["laboratory"] == "CERTIMIN S.A"


def test_report_title_splits_letter_prefixed_number() -> None:
    from app.services.parsers import _report_title_and_number

    title, number = _report_title_and_number("INFORME DE ENSAYO AG1609269")
    assert title == "INFORME DE ENSAYO"
    assert number == "AG1609269"


def test_applicant_strips_nested_label() -> None:
    from app.services.parsers import _extract_metadata

    metadata = _extract_metadata(
        "CLIENTE: Razón Social : Municipalidad Distrital de Yauya\n", "informe.pdf"
    )
    assert metadata["applicant"] == "Municipalidad Distrital de Yauya"


def test_laboratory_prefers_name_over_accreditation_legend() -> None:
    from app.services.parsers import _extract_metadata

    text = (
        "LABORATORIO DE ENSAYO ACREDITADO POR EL\n"
        "ORGANISMO PERUANO DE ACREDITACIÓN INACAL - DA\n"
        "CON REGISTRO N° LE-065\n"
        "INFORME DE ENSAYO AG1609269\n"
        "LABORATORIO Fecha de recepción :26 Setiembre 2016\n"
        "LABORATORIO DE CALIDAD AMBIENTAL\n"
        "FACULTAD DE CIENCIAS DEL AMBIENTE\n"
    )
    metadata = _extract_metadata(text, "informe.pdf")

    assert metadata["laboratory"] == "LABORATORIO DE CALIDAD AMBIENTAL"
    assert metadata["report_name"] == "INFORME DE ENSAYO"
    assert metadata["report_number"] == "AG1609269"


def test_reference_column_maps_to_method_when_method_is_absent() -> None:
    from app.services.ai.document import _detect_long_columns

    mapping = _detect_long_columns(
        ["Parámetro", "Resultado", "LD", "Referencia", "Fecha y Hora Análisis"],
        data=[["Aluminio", "0,305 mg Al/L", "0,02 mg Al/L", "SM 3030 F, 3120 B", "10-07-2024"]],
    )
    assert mapping["value"] == 1
    assert mapping["detection"] == 2
    assert mapping["method"] == 3


def test_vision_structure_rejects_prose_and_incomplete_rows(monkeypatch) -> None:
    from app.services.ai import llm

    monkeypatch.setattr(llm, "vision_available", lambda: True)
    monkeypatch.setattr(
        llm,
        "_vision_chat",
        lambda *args, **kwargs: (
            '{"metadata": {"laboratory": "LABORATORIO VISUAL"}, '
            '"items": ['
            '{"raw_parameter": "pH", "value_text": "7.1", "unit_raw": "Unidad pH"}, '
            '{"raw_parameter": "Turbiedad", "value_text": "no se pudo leer con claridad"}, '
            '{"raw_parameter": "", "value_text": "3"}'
            "]}"
        ),
    )
    result = llm.extract_structure_from_image(b"image", "texto OCR")
    assert result["metadata"]["laboratory"] == "LABORATORIO VISUAL"
    assert [item["raw_parameter"] for item in result["items"]] == ["pH"]
    assert result["items"][0]["value_text"] == "7.1"


