"""Lectura y reconocimiento de la estructura de documentos de laboratorio.

Formatos soportados: PDF (texto y escaneado con OCR opcional), XLSX/XLSM,
CSV e imágenes. Para PDF se detectan las tablas con la estrategia geométrica
de PyMuPDF y se extraen sus celdas como texto; la detección neuronal de
diseño se desactiva porque es mucho más lenta y no aporta precisión en los
informes de laboratorio con cuadrícula.

La extracción nunca completa valores ausentes: cuando una fila, unidad o
nombre no puede interpretarse con seguridad, se conserva el texto original y
se marca para revisión humana.
"""

from __future__ import annotations

import csv
import io
import math
import re
import time
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from statistics import median
from typing import Any, Iterable

from openpyxl import load_workbook

from ...config import settings
from ..normalizer import normalize_text, normalize_unit, parse_value, split_value_unit, unit_dimension
from ..parsers import _extract_metadata, _is_placeholder, _line_value, _parse_date, _parse_text_line
from .learning import LearningProfile
from .ocr import (
    ocr_available,
    ocr_engine_name,
    ocr_pixmap_result,
    ocr_unavailable_reason,
)
from .types import DocumentContent, RawItem

try:  # pragma: no cover - PyMuPDF está en requirements
    import pymupdf
except Exception:  # noqa: BLE001
    try:
        import fitz as pymupdf  # type: ignore[no-redef]
    except Exception:  # noqa: BLE001
        pymupdf = None  # type: ignore[assignment]

SUPPORTED_AI_EXTENSIONS = {
    ".pdf",
    ".xlsx",
    ".xlsm",
    ".csv",
    ".png",
    ".jpg",
    ".jpeg",
    ".tif",
    ".tiff",
    ".bmp",
    ".webp",
}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

_PARAMETER_HEADERS = (
    "parametro",
    "parametros",
    "analito",
    "analitos",
    "ensayo",
    "ensayos",
    "analisis",
    "determinacion",
    "determinaciones",
    "descripcion",
    "descripcion del parametro",
    "prueba",
    "prueba de laboratorio",
    "nombre",
    "nombre del parametro",
    "nombre del ensayo",
)
_VALUE_HEADERS = (
    "resultado",
    "resultados",
    "resultado obtenido",
    "resultado del analisis",
    "resultado del ensayo",
    "resultado medido",
    "valor",
    "valores",
    "valor obtenido",
    "valor encontrado",
    "valor medido",
    "concentracion",
    "concentracion medida",
    "medida",
    "lectura",
    "cuantificacion",
    "nivel",
)
_UNIT_HEADERS = (
    "unidad",
    "unidades",
    "unidad de medida",
    "unidad de medicion",
    "u.m",
    "u. de m.",
    "um",
    "expresion",
    "expresado en",
)
_METHOD_HEADERS = (
    "metodo",
    "metodo de ensayo",
    "metodo de analisis",
    "metodo analitico",
    "tecnica",
    "tecnica analitica",
    "procedimiento",
    "metodologia",
)
_SAMPLE_HEADERS = (
    "muestra",
    "muestras",
    "codigo de muestra",
    "codigo de la muestra",
    "codigo",
    "sample id",
    "identificacion de la muestra",
    "id muestra",
    "id de muestra",
    "muestra n",
    "muestra no",
)
_DETECTION_HEADERS = (
    "limite de deteccion",
    "limite deteccion",
    "limite de deteccion del metodo",
    "limite de cuantificacion",
    "limite de cuantificacion del metodo",
    "ld",
    "l.d.",
    "lod",
    "lc",
    "loq",
    "detection limit",
)
_CODE_HEADERS = ("cod", "cod.", "codigo", "código", "code", "item", "nro", "n°")
_SAMPLE_BLOCK_LABELS = {
    "codigo de cliente": "client_code",
    "codigo de muestra": "sample_code",
    "codigo de laboratorio": "lab_code",
    "sample id": "sample_code",
    "muestra": "sample_code",
    "punto de muestreo": "site",
    "procedencia": "site",
}
_WIDE_META = {
    "muestras",
    "ensayos",
    "n",
    "nro",
    "codigo de servicio",
    "ensayo",
    "unidad",
    "limite de deteccion ld",
    "fecha",
    "tipo",
    "tipo de muestra",
}


def _headers(role: str, learning: LearningProfile | None) -> tuple[str, ...]:
    """Encabezados base del rol más los sinónimos aprendidos."""
    if learning is None:
        return {
            "parameter": _PARAMETER_HEADERS,
            "value": _VALUE_HEADERS,
            "unit": _UNIT_HEADERS,
            "method": _METHOD_HEADERS,
            "sample": _SAMPLE_HEADERS,
            "detection": _DETECTION_HEADERS,
        }[role]
    return learning.header_tuple(role)


def _wide_meta(learning: LearningProfile | None) -> set[str]:
    if learning is None:
        return set(_WIDE_META)
    return {*_WIDE_META, *learning.wide_headers}


def _is_parameter_header(cell: str, learning: LearningProfile | None) -> bool:
    text = normalize_text(cell)
    if not text:
        return False
    return any(word in text for word in _headers("parameter", learning))


def _header_role(cell: str, learning: LearningProfile | None) -> str | None:
    """Clasifica una celda de encabezado por su rol de columna.

    Se exige coincidencia completa o por prefijo (``MUESTRA 1``), no una
    subcadena arbitraria: así un nombre de parámetro como ``Consumo`` no se
    confunde con la unidad ``um``.
    """
    text = normalize_text(cell)
    if not text:
        return None
    groups: tuple[tuple[str, tuple[str, ...]], ...] = (
        ("parameter", _headers("parameter", learning)),
        ("code", tuple(normalize_text(word) for word in _CODE_HEADERS)),
        ("value", _headers("value", learning)),
        ("unit", _headers("unit", learning)),
        ("method", _headers("method", learning)),
        ("detection", _headers("detection", learning)),
        ("sample", _headers("sample", learning)),
    )
    for role, words in groups:
        for word in words:
            if word and (text == word or text.startswith(f"{word} ")):
                return role
    return None


# Filas de encabezado o de tablas auxiliares que no son resultados analíticos.
_NON_RESULT_LABELS = {
    "grupo",
    "helmintos",
    "taxonomia",
    "taxonomia (1)",
    "familia",
    "genero",
    "especie",
    "phylum",
    "clase",
    "orden",
    "estadio",
    "densidad",
    "fitoplancton",
    "fitoplancton (algas)",
    "zooplancton",
    "codigo de muestra",
    "numero de estaciones de muestreo",
    "descripcion",
    "denominacion",
    "cod serv",
    "codigo de servicio",
    "norma o referencia",
    "metodo",
    "metodos de ensayo",
    "nor",
    "est",
    "altitud",
    "nota",
    "notas",
    "observacion",
    "observaciones",
}

_METHOD_TABLE_MARKERS = (
    "descripcion",
    "denominacion",
    "cod serv",
    "codigo de servicio",
    "norma o referencia",
    "metodos de ensayo",
)

# Tablas de composición taxonómica (fitoplancton, zooplancton): listan especies
# y estadíos, no resultados de parámetros normativos.
_TAXONOMY_MARKERS = (
    "familia",
    "genero",
    "especie",
    "phylum",
    "clase",
    "orden",
    "estadio",
    "taxonomia",
)


def _is_non_result_parameter(text: str | None) -> bool:
    normalized = normalize_text(text)
    if not normalized:
        return True
    if normalized in _NON_RESULT_LABELS:
        return True
    if normalized.startswith(
        (
            "grupo de",
            "familia /",
            "phylum /",
            "taxonomia",
            "numero de estaciones",
            "metodos de ensayo",
            "total huevos de helmintos",
            "total larvas de helmintos",
            "n organismos",
            "n° organismos",
            "n organismos / l",
            "n°organismos / l",
        )
    ):
        return True
    if normalized.endswith(" nota") or " nota " in normalized:
        return True
    # Fechas y horas fragmentadas por la extracción de texto nunca son
    # parámetros analíticos (por ejemplo «2023-07-13 15» = «00»).
    if re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}(?:\s+\d{1,2}(?::\d{2})?)?", normalized):
        return True
    if re.fullmatch(r"\d{1,2}[:.]\d{2}(?:\s*[ap]\.?\s*m\.?)?", normalized):
        return True
    return False


def _is_methods_matrix(matrix: list[list[str]]) -> bool:
    """True sólo para tablas de métodos, no para resultados con una columna
    llamada «Descripción» o «Método».

    La versión anterior contaba cualquier celda que contuviera una palabra
    clave; un informe con «DESCRIPCIÓN» como encabezado y una nota al pie
    «Descripción del método…» se descartaba completo. Ahora se exige que la
    fila de encabezado sea de métodos y que no exista un par
    parámetro/resultado reconocible.
    """
    if not matrix:
        return False
    for row in matrix[:40]:
        cells = [normalize_text(cell) for cell in row if _clean_cell(cell)]
        if not cells:
            continue
        has_parameter = any(any(word in cell for word in _PARAMETER_HEADERS) for cell in cells)
        has_value = any(any(word in cell for word in _VALUE_HEADERS) for cell in cells)
        if has_parameter and has_value:
            return False
        markers = {
            marker
            for marker in _METHOD_TABLE_MARKERS
            if any(marker in cell for cell in cells)
        }
        if len(markers) >= 2:
            return True
        if "metodos de ensayo" in " ".join(cells):
            return True
    return False


def _is_taxonomy_matrix(matrix: list[list[str]]) -> bool:
    """True si la tabla lista familias/especies en lugar de parámetros.

    Se exige una estructura taxonómica clara (al menos tres marcadores
    distintos o el título «taxonomía») y que no exista un encabezado
    parámetro/resultado, para no descartar tablas de resultados que usen
    «Orden» como numeración.
    """
    if not matrix:
        return False
    hits: set[str] = set()
    for row in matrix[:8]:
        cells = [normalize_text(cell) for cell in row if _clean_cell(cell)]
        if not cells:
            continue
        if any(any(word in cell for word in _PARAMETER_HEADERS) for cell in cells) and any(
            any(word in cell for word in _VALUE_HEADERS) for cell in cells
        ):
            return False
        if any("taxonomia" in cell for cell in cells):
            return True
        for cell in cells:
            for marker in _TAXONOMY_MARKERS:
                if marker in cell:
                    hits.add(marker)
    return len(hits) >= 3



def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return ("%.10g" % value).strip()
    return re.sub(r"\s+", " ", str(value)).strip()


def _clean_cell(value: str) -> str:
    text = re.sub(r"[ \t\r\f\v]+", " ", str(value or ""))
    text = re.sub(r"\s*\n\s*", " ", text)
    return text.strip()


def _looks_like_value(text: str | None) -> bool:
    if text is None:
        return False
    value = str(text).strip()
    if not value:
        return False
    parsed = parse_value(value)
    if (
        parsed.numeric is not None
        or parsed.is_range
        or parsed.is_absence
        or parsed.is_presence
        or parsed.qualitative
        or parsed.uncertainty
    ):
        return True
    # Notación científica aunque el exponente no se haya reconocido: se
    # conserva el valor original para revisión en lugar de descartar la fila.
    if re.search(r"\d+(?:[.,]\d+)?\s*[x×]\s*10\s*\^?\s*[+\-]?\d*", value):
        return True
    return bool(re.fullmatch(r"[<>≤≥]?\s*\d+(?:[.,]\d+)?\s*[A-Za-z%µ/°0-9 .-]*", value))


def _unit_from_header(text: str | None) -> str | None:
    """Extrae una unidad entre paréntesis o corchetes de un encabezado.

    Ejemplos: ``RESULTADO (mg/L)``, ``CONCENTRACIÓN [µg/L]``,
    ``pH (Unidad de pH)``. Sólo devuelve unidades reconocibles.
    """
    if not text:
        return None
    match = re.search(r"[\(\[]\s*([^)\]]{1,40})\s*[\)\]]", str(text))
    if not match:
        return None
    candidate = match.group(1).strip()
    canonical = normalize_unit(candidate)
    if canonical and normalize_unit(candidate) and canonical not in {"", candidate.lower()}:
        return canonical
    if canonical and canonical in {
        "mg/L", "µg/L", "ng/L", "g/L", "mg/kg", "µg/kg", "NMP/100 mL", "UFC/100 mL",
        "UFC/mL", "UNT", "UCV", "µS/cm", "mS/cm", "µmho/cm", "Unidad de pH", "°C",
        "Bq/L", "mSv/año", "mg/L CaCO3",
    }:
        return canonical
    return None


def _row_header_roles(
    row: list[str], learning: LearningProfile | None = None
) -> set[str]:
    """Roles de columna reconocidos en una fila de encabezado.

    Se usan coincidencias de rol (``PARÁMETRO``, ``RESULTADO``, ``UNIDAD``…)
    en lugar de subcadenas arbitrarias. Así un título como
    ``RESULTADOS DE ANÁLISIS FISICO QUIMICO`` no se confunde con una fila de
    encabezado sólo porque contiene la palabra «resultados».
    """
    roles: set[str] = set()
    for cell in row:
        if not _clean_cell(cell):
            continue
        role = _header_role(cell, learning)
        if role:
            roles.add(role)
    return roles


def _is_header_row(row: list[str], learning: LearningProfile | None = None) -> bool:
    """True si la fila describe columnas de una tabla de resultados."""
    roles = _row_header_roles(row, learning)
    non_empty = sum(1 for cell in row if _clean_cell(cell))
    if "parameter" not in roles:
        return False
    return bool(roles & {"value", "unit", "method", "detection"}) or non_empty >= 3


def _find_header_index(
    matrix: list[list[str]], learning: LearningProfile | None = None
) -> int | None:
    """Localiza la fila de encabezado de una tabla larga."""
    for index, row in enumerate(matrix[:40]):
        if _is_header_row(row, learning):
            return index
    return None


def _section_title_from_text(text: str | None) -> str | None:
    """Reconoce un título de sección a partir de una celda o línea aislada.

    Los informes separan bloques con títulos como ``RESULTADOS DE ANÁLISIS
    FISICO QUIMICO`` o ``METALES PESADOS``. Estas filas suelen ocupar una sola
    celda porque están combinadas, por lo que no deben descartarse ni
    interpretarse como un parámetro con valor vacío.
    """
    cleaned = _clean_cell(text)
    if not cleaned or len(cleaned) < 3 or len(cleaned) > 120:
        return None
    if _looks_like_value(cleaned) or _looks_like_code(cleaned):
        return None
    normalized = normalize_text(cleaned)
    if not normalized:
        return None
    # El título del informe y la identificación del laboratorio no son
    # secciones de resultados.
    if normalized.startswith(("informe", "reporte", "laboratorio", "universidad", "facultad")):
        return None

    keywords = (
        "resultado",
        "analisis",
        "fisicoquimic",
        "microbiolog",
        "parasitolog",
        "metales",
        "organico",
        "inorganico",
        "ensayo",
        "determinacion",
        "seccion",
    )
    if any(keyword in normalized for keyword in keywords):
        return cleaned

    # Títulos cortos en mayúsculas, sin datos numéricos ni puntuación de frase.
    words = cleaned.split()
    if (
        cleaned.isupper()
        and 2 <= len(words) <= 8
        and not cleaned.endswith((".", ":", ";"))
        and not re.search(r"\d", cleaned)
    ):
        return cleaned
    return None


def _looks_like_code(text: str | None) -> bool:
    """True para códigos internos de parámetro (``SM13``, ``FQ03``, ``AP15``)."""
    value = _clean_cell(text or "")
    if not value or len(value) > 24 or " " in value:
        return False
    if re.fullmatch(r"\d{1,4}", value):
        return True
    # Abreviaturas internas en mayúsculas («SM», «FQ», «AP») sin dígitos.
    if value.isupper() and value.isalpha() and 2 <= len(value) <= 8:
        return True
    # Un nombre corto como «pH» no es un código: se exige al menos un dígito.
    if not re.search(r"\d", value):
        return False
    return bool(re.fullmatch(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{1,8}[-_.]?\d{1,6}[A-Za-z]?", value))


# ---------------------------------------------------------------------------
# Reconstrucción de tablas por coordenadas (PDF digital o imagen OCR)
# ---------------------------------------------------------------------------
def _words_to_matrix(page: Any, gap_threshold: float | None = None) -> list[list[str]]:
    """Reconstruye una tabla a partir de las coordenadas de las palabras.

    Es la alternativa cuando PyMuPDF no detecta una cuadrícula completa. Une
    palabras de la misma línea y separa celdas por el hueco horizontal; luego
    alinea las celdas en columnas usando sus posiciones. Funciona con tablas
    sin líneas, con líneas parciales y con tablas partidas entre páginas.
    """
    try:
        words = page.get_text("words") or []
    except Exception:  # noqa: BLE001
        return []
    if not words:
        return []

    heights = [max(1.0, float(word[3]) - float(word[1])) for word in words if len(word) >= 5]
    median_height = median(heights) if heights else 8.0
    y_tolerance = max(2.0, median_height * 0.55)
    gap = gap_threshold if gap_threshold is not None else max(8.0, median_height * 1.15)

    lines: list[dict[str, Any]] = []
    for word in sorted(words, key=lambda item: (float(item[1]), float(item[0]))):
        try:
            x0, y0, x1, y1, text = float(word[0]), float(word[1]), float(word[2]), float(word[3]), str(word[4])
        except (IndexError, TypeError, ValueError):
            continue
        if not text.strip():
            continue
        center = (y0 + y1) / 2
        target = None
        for line in lines:
            if abs(line["y"] - center) <= y_tolerance:
                target = line
                break
        if target is None:
            target = {"y": center, "cells": []}
            lines.append(target)
        target["cells"].append((x0, x1, text))
    lines.sort(key=lambda item: item["y"])

    raw_rows: list[list[tuple[float, float, str]]] = []
    for line in lines:
        ordered = sorted(line["cells"], key=lambda item: item[0])
        cells: list[list[tuple[float, float, str]]] = []
        current: list[tuple[float, float, str]] = []
        previous_x1: float | None = None
        for x0, x1, text in ordered:
            if previous_x1 is not None and x0 - previous_x1 > gap:
                cells.append(current)
                current = []
            current.append((x0, x1, text))
            previous_x1 = x1
        if current:
            cells.append(current)
        row = [
            (min(item[0] for item in cell), max(item[1] for item in cell), " ".join(item[2] for item in cell).strip())
            for cell in cells
        ]
        if any(item[2] for item in row):
            raw_rows.append([item for item in row if item[2]])

    if not raw_rows:
        return []

    # Anclas de columna: agrupa las posiciones iniciales de todas las celdas.
    starts = sorted(item[0] for row in raw_rows for item in row)
    tolerance = max(10.0, median_height * 1.6)
    anchors: list[float] = []
    for position in starts:
        if anchors and position - anchors[-1] <= tolerance:
            anchors[-1] = (anchors[-1] + position) / 2
        else:
            anchors.append(position)
    if not anchors:
        return []

    width = len(anchors)
    matrix: list[list[str]] = []
    for row in raw_rows:
        values = [""] * width
        for x0, x1, text in row:
            index = min(range(width), key=lambda position: abs(anchors[position] - x0))
            if abs(anchors[index] - x0) > tolerance * 2:
                index = min(range(width), key=lambda position: abs(anchors[position] - x1))
            if values[index]:
                values[index] = f"{values[index]} {text}".strip()
            else:
                values[index] = text
        matrix.append(values)
    return matrix


# ---------------------------------------------------------------------------
# Segmentación de varios informes dentro de un mismo PDF
# ---------------------------------------------------------------------------
_REPORT_TITLE = re.compile(
    r"(?i)\b(?:informe|reporte)\s+(?:de\s+|del\s+)?(?:ensayo|laboratorio|an[aá]lisis|resultados)\b",
)
_REPORT_NUMBER = re.compile(
    r"\b(?:N[°º.]?|NRO\.?|NO\.?|C[OÓ]DIGO)?\s*[:\-]?\s*"
    r"([A-Z]{1,8}\s*[-–]?\s*\d{2,}(?:\s*[-/]\s*\d{1,6})*)\b",
    re.IGNORECASE,
)


def _report_info(text: str) -> dict[str, str] | None:
    """Extrae título, número y clave de una línea de encabezado de informe."""
    cleaned = _clean_cell(text)
    if not cleaned or not _REPORT_TITLE.search(cleaned):
        return None
    match = _REPORT_NUMBER.search(cleaned)
    number = re.sub(r"\s+", "", match.group(1)).upper() if match else ""
    key = normalize_text(number or cleaned)[:120]
    return {"title": cleaned[:200], "number": number or "", "key": key or ""}


def _report_from_matrix_row(row: list[str]) -> dict[str, str] | None:
    text = " ".join(cell for cell in row if _clean_cell(cell))
    return _report_info(text)


def _report_from_page_text(text: str) -> dict[str, str] | None:
    for line in (text or "").splitlines()[:20]:
        info = _report_info(line)
        if info:
            return info
    return None


def _split_report_segments(
    matrix: list[list[str]],
) -> list[tuple[dict[str, str] | None, list[list[str]]]]:
    """Divide una página en informes independientes.

    Muchos PDF combinan varios informes (o una página de portada seguida de
    otro informe). Se corta en cada fila que contenga un título de informe y
    se conservan las filas anteriores como segmento sin título.
    """
    if not matrix:
        return []
    boundaries: list[tuple[int, dict[str, str]]] = []
    for index, row in enumerate(matrix):
        info = _report_from_matrix_row(row)
        if info:
            boundaries.append((index, info))
    if not boundaries:
        return [(None, matrix)]

    segments: list[tuple[dict[str, str] | None, list[list[str]]]] = []
    if boundaries[0][0] > 0:
        segments.append((None, matrix[: boundaries[0][0]]))
    for position, (index, info) in enumerate(boundaries):
        end = boundaries[position + 1][0] if position + 1 < len(boundaries) else len(matrix)
        segments.append((info, matrix[index:end]))
    return [(info, segment) for info, segment in segments if segment]


def _prepend_context(
    matrix: list[list[str]],
    context: list[list[str]] | None,
) -> list[list[str]]:
    """Añade el encabezado de la página anterior a una tabla continuación."""
    if not context or _find_header_index(matrix) is not None:
        return matrix
    return [list(row) for row in context] + [list(row) for row in matrix]


# ---------------------------------------------------------------------------
# Tablas con parámetros en filas y muestras en columnas
# ---------------------------------------------------------------------------
def _transposed_layout(
    matrix: list[list[str]],
    learning: LearningProfile | None = None,
) -> tuple[int, list[int]] | None:
    """Detecta una tabla ``PARÁMETRO | M-01 | M-02`` (parámetros en filas).

    Se exige que la primera columna sea el encabezado de parámetro y que al
    menos dos columnas contengan identificadores de muestra (no encabezados de
    resultado/unidad/método) y datos numéricos debajo. Una tabla larga
    ``PARÁMETRO | RESULTADO | UNIDAD`` no cumple esta condición.
    """
    header_index = _find_header_index(matrix, learning)
    if header_index is None:
        return None
    header = matrix[header_index]
    if not header:
        return None
    first_role = _header_role(header[0], learning)
    if first_role != "parameter":
        return None
    sample_columns: list[int] = []
    for index in range(1, len(header)):
        cell = _clean_cell(header[index])
        if not cell:
            continue
        role = _header_role(cell, learning)
        if role in {"parameter", "value", "unit", "method", "detection"}:
            continue
        if _looks_like_value(cell):
            continue
        sample_columns.append(index)
    if len(sample_columns) < 2:
        return None

    data_rows = 0
    for row in matrix[header_index + 1 :]:
        parameter = _clean_cell(row[0]) if row else ""
        if not parameter or _is_non_result_parameter(parameter) or _looks_like_code(parameter):
            continue
        numeric = sum(
            1
            for index in sample_columns
            if index < len(row) and _looks_like_value(row[index])
        )
        if numeric >= 2:
            data_rows += 1
    if data_rows < 2:
        return None
    return header_index, sample_columns


def _extract_transposed(
    matrix: list[list[str]],
    header_index: int,
    sample_columns: list[int],
    page: int | None = None,
    table_index: int | None = None,
    sheet: str | None = None,
    learning: LearningProfile | None = None,
) -> list[RawItem]:
    """Extrae resultados de una tabla con una columna por muestra."""
    header = matrix[header_index]
    items: list[RawItem] = []
    section: str | None = None
    location_prefix = f"hoja {sheet}, " if sheet else ""
    for row_index in range(header_index + 1, len(matrix)):
        row = matrix[row_index]
        if not row or not any(_clean_cell(cell) for cell in row):
            continue
        parameter = _clean_cell(row[0])
        non_empty = [cell for cell in row[1:] if _clean_cell(cell)]
        if parameter and not non_empty:
            if not _is_non_result_parameter(parameter) and not _looks_like_code(parameter):
                section = parameter
            continue
        if not parameter or _is_non_result_parameter(parameter) or _looks_like_code(parameter):
            continue
        if normalize_text(parameter) in _PARAMETER_HEADERS:
            continue
        inline_unit = _unit_from_header(parameter)
        clean_parameter = re.sub(r"\s*[\(\[]\s*[^)\]]{1,40}\s*[\)\]]\s*$", "", parameter).strip() or parameter
        for column in sample_columns:
            if column >= len(row):
                continue
            raw_value = _clean_cell(row[column])
            value, value_unit = split_value_unit(raw_value)
            if not value or not _looks_like_value(value):
                continue
            sample = _clean_cell(header[column]) if column < len(header) else ""
            unit = value_unit or inline_unit
            items.append(
                RawItem(
                    raw_parameter=clean_parameter,
                    value_text=value,
                    unit_raw=unit or None,
                    raw_value=raw_value,
                    page=page,
                    location=(
                        f"{location_prefix}página {page}, tabla {((table_index or 0) + 1)}, "
                        f"fila {row_index + 1}, columna {column + 1}"
                    ),
                    table_index=table_index,
                    row_index=row_index,
                    column_index=column,
                    sample_code=sample or None,
                    parameter_code=None,
                    column_header=parameter,
                    column_headers={"parameter": header[0] if header else "PARÁMETRO"},
                    section=section,
                    unit_detected_from_value=bool(value_unit),
                )
            )
    return items


def _page_native_dpi(page: Any) -> int | None:
    """Resolución nativa de la imagen escaneada que cubre la página.

    Renderizar a 300 DPI una imagen incrustada de 200 DPI no añade
    información: la interpola y engorda los trazos finos, lo que degrada los
    decimales y las líneas de la tabla. Se usa la resolución real cuando la
    página es un escaneo de página completa y se deja la configuración para
    páginas vectoriales o con imágenes parciales.
    """
    try:
        page_area = float(page.rect.width * page.rect.height) or 1.0
        best = 0.0
        for info in page.get_image_info() or []:
            bbox = info.get("bbox")
            width = float(info.get("width") or 0)
            height = float(info.get("height") or 0)
            if not bbox or width <= 0 or height <= 0:
                continue
            x0, y0, x1, y1 = (float(value) for value in bbox)
            displayed_width = max(1.0, x1 - x0)
            displayed_height = max(1.0, y1 - y0)
            coverage = (displayed_width * displayed_height) / page_area
            if coverage < 0.5:
                continue
            native = max(
                width / (displayed_width / 72.0),
                height / (displayed_height / 72.0),
            )
            best = max(best, native)
        if best:
            return max(72, min(600, int(round(best))))
    except Exception:  # noqa: BLE001
        pass
    return None


def _page_image_coverage(page: Any) -> float:
    """Proporción aproximada de la página cubierta por imágenes."""
    try:
        page_area = float(page.rect.width * page.rect.height) or 1.0
        covered = 0.0
        for info in page.get_image_info() or []:
            bbox = info.get("bbox")
            if not bbox:
                continue
            x0, y0, x1, y1 = bbox
            covered += max(0.0, x1 - x0) * max(0.0, y1 - y0)
        return min(1.0, covered / page_area)
    except Exception:  # noqa: BLE001
        try:
            return 1.0 if page.get_images() else 0.0
        except Exception:  # noqa: BLE001
            return 0.0


def render_page_images(
    path: Path,
    max_pages: int = 3,
    dpi: int = 150,
    max_side: int = 1800,
) -> list[bytes]:
    """Renderiza páginas como JPEG para el análisis multimodal opcional.

    Se usa una resolución moderada para no enviar archivos enormes; el texto
    OCR completo viaja aparte. Si la página es una imagen escaneada, se
    respeta su contenido sin reescalar más de lo necesario.
    """
    from PIL import Image

    suffix = path.suffix.lower()
    buffers: list[bytes] = []
    try:
        if suffix == ".pdf" and pymupdf is not None:
            document = pymupdf.open(path)
            try:
                for page_index in range(min(max_pages, document.page_count)):
                    page = document[page_index]
                    pixmap = page.get_pixmap(dpi=max(96, int(dpi)))
                    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                    buffers.append(_jpeg_bytes(image, max_side))
            finally:
                document.close()
            return buffers
        if suffix in IMAGE_EXTENSIONS:
            with Image.open(path) as image:
                buffers.append(_jpeg_bytes(image, max_side))
    except Exception:  # noqa: BLE001 - el complemento visual nunca rompe el análisis
        return buffers
    return buffers


def _jpeg_bytes(image: Any, max_side: int) -> bytes:
    from PIL import Image

    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    if max_side and max(image.size) > max_side:
        image = image.copy()
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.convert("RGB").save(buffer, format="JPEG", quality=82, optimize=True)
    return buffer.getvalue()


def _is_wide_table(matrix: list[list[str]], learning: LearningProfile | None = None) -> bool:
    # Una fila cuyos encabezados son todos roles (parámetro, unidad, método,
    # límite de detección, muestra) describe una tabla larga: cada fila es un
    # resultado. Este es el caso de CÓD. | PARÁMETRO | UNIDAD DE MEDIDA |
    # MÉTODO | LÍMITE DE DETECCIÓN | MUESTRA. Si en cambio hay varias columnas
    # de muestra o columnas con nombres de parámetros, la tabla es ancha.
    for index, row in enumerate(matrix):
        non_empty = [
            (column, _clean_cell(cell))
            for column, cell in enumerate(row)
            if _clean_cell(cell)
        ]
        if len(non_empty) < 2:
            continue
        roles = {column: _header_role(cell, learning) for column, cell in non_empty}
        role_values = list(roles.values())
        if "parameter" not in role_values:
            continue
        if not any(role in {"value", "unit", "method", "detection"} for role in role_values):
            continue
        if role_values.count("sample") > 1:
            continue
        role_columns = {column for column, role in roles.items() if role}
        data = matrix[index + 1 :]
        width = max((len(data_row) for data_row in data), default=0)
        value_columns = 0
        for column in range(width):
            if column in role_columns:
                continue
            hits = sum(
                1
                for data_row in data
                if column < len(data_row) and _looks_like_value(data_row[column])
            )
            if hits >= 2:
                value_columns += 1
        if value_columns <= 1:
            return False
    normalized = [[normalize_text(cell) for cell in row] for row in matrix]
    wide_meta = _wide_meta(learning)
    has_ensayo = any(
        any(cell in {"ensayo", "parametro", "parametros", *wide_meta} for cell in row[:3])
        for row in normalized
    )
    has_unit = any(any(cell in {"unidad", "unidades"} for cell in row[:4]) for row in normalized)
    has_detection = any(any("limite de deteccion" in cell for cell in row) for row in normalized)
    max_columns = max((sum(1 for cell in row if cell) for row in matrix), default=0)
    return has_ensayo and max_columns >= 4 and (has_unit or has_detection)


def _wide_sample_code(row: list[str], param_start: int) -> str:
    """Localiza el código de muestra en las columnas de metadatos de una fila."""
    candidates: list[tuple[int, str]] = []
    for index in range(min(param_start, len(row))):
        text = _clean_cell(row[index])
        if not text:
            continue
        normalized = normalize_text(text)
        if normalized in _WIDE_META:
            continue
        if re.fullmatch(r"\d{1,4}[.)]?", text):
            continue
        if re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}.*", text):
            continue
        if re.fullmatch(r"[\d.,\s-]+", text):
            continue
        if len(text) > 60:
            continue
        candidates.append((index, text))
    # En los informes peruanos el código de muestra suele estar en la segunda
    # columna; se prefiere ésta antes que fechas, coordenadas o tipo de agua.
    for index, text in candidates:
        if index == 1:
            return text
    for _index, text in candidates:
        normalized = normalize_text(text)
        if normalized.startswith(("agua ", "tipo ", "fecha ")):
            continue
        if re.search(r"[A-Za-z]", text):
            return text
    return candidates[0][1] if candidates else ""


def _find_wide_header(matrix: list[list[str]], learning: LearningProfile | None = None) -> int | None:
    best: tuple[int, int] | None = None
    parameter_headers = _headers("parameter", learning)
    wide_meta = _wide_meta(learning)
    for index, row in enumerate(matrix):
        normalized = [normalize_text(cell) for cell in row]
        if not any(
            cell in {"ensayo", "parametro", "parametros", *wide_meta}
            or any(word in cell for word in parameter_headers)
            for cell in normalized[:3]
        ):
            continue
        non_empty = sum(1 for cell in row if cell)
        if non_empty >= 3 and (best is None or non_empty > best[1]):
            best = (index, non_empty)
    return best[0] if best else None


def _find_row_with(matrix: list[list[str]], needles: tuple[str, ...], start: int = 0) -> int | None:
    for index in range(start, len(matrix)):
        normalized = [normalize_text(cell) for cell in matrix[index]]
        if any(any(needle in cell for cell in normalized[:4]) for needle in needles):
            return index
    return None


def _forward_fill(row: list[str]) -> list[str]:
    result: list[str] = []
    current = ""
    for cell in row:
        text = _clean_cell(cell)
        if text:
            current = text
        result.append(current)
    return result


_SPLIT_HEADER_FRAGMENT = re.compile(r"^[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,}$")


def _merge_split_headers(
    header: list[str], *aligned_rows: list[str]
) -> tuple[list[str], list[list[str]], set[int]]:
    """Une encabezados cortados por el borde de una columna.

    Algunos PDF separan un mismo título en dos celdas contiguas, por ejemplo
    «Orga» + «nismos de Vida Libre ( Nemátodos)». La primera celda contiene el
    valor y la segunda la unidad o el límite de detección, por lo que se une el
    título y se traslada el dato auxiliar a la columna que conserva el valor.
    """
    labels = list(header)
    rows = [list(row) for row in aligned_rows]
    merged_columns: set[int] = set()
    index = 0
    while index < len(labels) - 1:
        left = _clean_cell(labels[index])
        right = _clean_cell(labels[index + 1])
        left_core = left.replace(" ", "")
        if (
            left_core
            and right
            and _SPLIT_HEADER_FRAGMENT.fullmatch(left_core)
            and right[0].islower()
            and normalize_text(left_core) not in _WIDE_META
        ):
            # El borde de la columna puede duplicar la letra de corte
            # («Orga n» + «nismos…»): se elimina la repetición.
            continuation = right[1:] if right[0].lower() == left_core[-1].lower() else right
            labels[index] = f"{left_core}{continuation}"
            for row in rows:
                if index + 1 < len(row):
                    if not _clean_cell(row[index]) and _clean_cell(row[index + 1]):
                        row[index] = row[index + 1]
            merged_columns.add(index + 1)
            index += 2
            continue
        index += 1
    return labels, rows, merged_columns


def _extract_wide(
    matrix: list[list[str]],
    page: int | None,
    table_index: int | None,
    learning: LearningProfile | None = None,
) -> list[RawItem]:
    header_index = _find_wide_header(matrix, learning)
    if header_index is None:
        return []
    wide_meta = _wide_meta(learning)
    header = _forward_fill(matrix[header_index])
    unit_index = _find_row_with(matrix, _headers("unit", learning), header_index + 1)
    unit_row = _forward_fill(matrix[unit_index]) if unit_index is not None else [""] * len(header)
    detection_index = _find_row_with(matrix, _headers("detection", learning), header_index + 1)
    detection_row = (
        _forward_fill(matrix[detection_index]) if detection_index is not None else [""] * len(header)
    )
    header, (unit_row, detection_row), merged_columns = _merge_split_headers(
        header, unit_row, detection_row
    )
    # En una columna unida, la unidad y el límite de detección pueden estar en
    # la celda contigua; se prefieren esos valores sobre el relleno heredado.
    for skipped in merged_columns:
        value_col = skipped - 1
        for source_index, target_row in (
            (unit_index, unit_row),
            (detection_index, detection_row),
        ):
            if source_index is None or skipped >= len(matrix[source_index]):
                continue
            raw_current = _clean_cell(matrix[source_index][value_col])
            raw_next = _clean_cell(matrix[source_index][skipped])
            if not raw_current and raw_next:
                target_row[value_col] = raw_next

    # Primera columna que contiene un nombre de parámetro.
    param_start = None
    for index, cell in enumerate(header):
        normalized = normalize_text(cell)
        if normalized and normalized not in wide_meta:
            param_start = index
            break
    if param_start is None:
        return []

    data_start = max(
        filter(
            lambda value: value is not None,
            [header_index + 1, (unit_index + 1) if unit_index is not None else None, (detection_index + 1) if detection_index is not None else None],
        )
    )
    items: list[RawItem] = []
    for row_index in range(data_start, len(matrix)):
        row = matrix[row_index]
        if not row or not any(cell for cell in row):
            continue
        normalized_row = [normalize_text(cell) for cell in row]
        if any(cell in wide_meta for cell in normalized_row[:2] if cell):
            continue
        if any("limite de deteccion" in cell for cell in normalized_row):
            continue
        if not any(_looks_like_value(row[col]) for col in range(param_start, len(row))):
            continue

        sample_code = _wide_sample_code(row, param_start)

        for col in range(param_start, len(row)):
            if col in merged_columns:
                continue
            parameter = _clean_cell(header[col] if col < len(header) else "")
            raw_value = _clean_cell(row[col])
            value, inline_unit = split_value_unit(raw_value)
            if not parameter or not value:
                continue
            if normalize_text(parameter) in wide_meta:
                continue
            # Un encabezado de rol (UNIDAD, MÉTODO, LÍMITE DE DETECCIÓN,
            # MUESTRA, CÓD.) nunca es el nombre de un parámetro. Evita que una
            # tabla larga interpretada como ancha genere resultados falsos.
            if _header_role(parameter, learning) is not None:
                continue
            if _is_non_result_parameter(parameter):
                continue
            if not _looks_like_value(value):
                continue
            column_unit = _clean_cell(unit_row[col] if col < len(unit_row) else "")
            unit_from_value = False
            if inline_unit:
                if not column_unit:
                    unit = inline_unit
                    unit_from_value = True
                elif normalize_unit(inline_unit) == normalize_unit(column_unit):
                    unit = column_unit
                else:
                    # Unidad distinta entre celda y columna: se conserva el
                    # texto original para que la validación lo advierta.
                    value = raw_value
                    unit = column_unit
            else:
                unit = column_unit
            detection = _clean_cell(detection_row[col] if col < len(detection_row) else "")
            location = (
                f"página {page}, tabla {((table_index or 0) + 1)}, "
                f"fila {row_index + 1}, columna {col + 1}"
            )
            items.append(
                RawItem(
                    raw_parameter=parameter,
                    value_text=value,
                    unit_raw=unit or None,
                    raw_value=raw_value or None,
                    page=page,
                    location=location,
                    table_index=table_index,
                    row_index=row_index,
                    column_index=col,
                    sample_code=sample_code or None,
                    detection_limit=detection or None,
                    column_header=parameter,
                    column_headers={"parameter": parameter},
                    unit_detected_from_value=unit_from_value,
                )
            )
    return items


def _detect_long_columns(
    header: list[str],
    learning: LearningProfile | None = None,
    data: list[list[str]] | None = None,
) -> dict[str, int]:
    mapping: dict[str, int] = {}
    parameter_headers = _headers("parameter", learning)
    unit_headers = _headers("unit", learning)
    method_headers = _headers("method", learning)
    sample_headers = _headers("sample", learning)
    detection_headers = _headers("detection", learning)
    value_headers = _headers("value", learning)
    code_headers = tuple(normalize_text(word) for word in _CODE_HEADERS)
    for index, cell in enumerate(header):
        text = normalize_text(cell)
        if not text:
            continue
        if "parameter" not in mapping and any(word in text for word in parameter_headers):
            mapping["parameter"] = index
        elif "code" not in mapping and text in code_headers:
            mapping["code"] = index
        elif "unit" not in mapping and any(word in text for word in unit_headers):
            mapping["unit"] = index
        elif "method" not in mapping and any(word in text for word in method_headers):
            mapping["method"] = index
        elif "sample" not in mapping and any(word in text for word in sample_headers):
            mapping["sample"] = index
        elif "detection" not in mapping and any(word in text for word in detection_headers):
            mapping["detection"] = index
        elif "value" not in mapping and any(word in text for word in value_headers):
            mapping["value"] = index
    if "method" not in mapping:
        # «Referencia» / «Norma o referencia» se usa como método cuando el
        # informe no tiene una columna «Método» explícita (p. ej. LIM).
        for index, cell in enumerate(header):
            text = normalize_text(cell)
            if text in {
                "referencia",
                "norma o referencia",
                "norma de referencia",
                "referencia metodologica",
                "referencia del metodo",
            } and index not in mapping.values():
                mapping["method"] = index
                break
    if "parameter" not in mapping:
        mapping["parameter"] = 0
    if "value" not in mapping:
        # Sin encabezado explícito de resultado (por ejemplo «MUESTRA» en el
        # bloque superior), se elige la columna cuyos datos parecen valores.
        # En los informes con CÓD. | PARÁMETRO | UNIDAD | MÉTODO | LD | MUESTRA
        # el resultado está en la última columna y el código en la primera.
        used = set(mapping.values())
        width = max([len(header), *[len(row) for row in (data or [])]])
        candidates = [i for i in range(width) if i not in used]
        if candidates:
            scored = [
                (
                    sum(
                        1
                        for row in (data or [])
                        if index < len(row) and _looks_like_value(row[index])
                    ),
                    index,
                )
                for index in candidates
            ]
            best = max(scored, key=lambda pair: (pair[0], pair[1]))
            mapping["value"] = best[1] if best[0] > 0 else candidates[0]
        else:
            mapping["value"] = 1
    if "unit" not in mapping:
        width = max([len(header), *[len(row) for row in (data or [])]])
        for index in range(width):
            if index in mapping.values():
                continue
            # No se asigna como unidad una columna de muestra, fecha o método
            # sin encabezado: sólo si sus valores parecen unidades.
            candidate_values = [
                _clean_cell(row[index])
                for row in (data or [])[:12]
                if index < len(row) and _clean_cell(row[index])
            ]
            if candidate_values and any(
                unit_dimension(value) is not None for value in candidate_values
            ):
                mapping["unit"] = index
                break
    return mapping


def _table_sample_context(
    matrix: list[list[str]],
    header_index: int | None,
    columns: dict[str, int],
) -> str:
    """Extrae el código de muestra del bloque de metadatos de la cabecera.

    Algunos informes ponen la muestra una sola vez, en un bloque de varias
    filas (``Código de cliente``, ``Fecha de muestreo``, ``Código de
    laboratorio``), y dejan la columna de resultados vacía por fila. El bloque
    puede estar antes o después del encabezado según el diseño del informe.
    """
    if not matrix:
        return ""
    if header_index is None:
        indexes = range(0, min(len(matrix), 15))
    else:
        start = max(0, header_index - 12)
        end = min(len(matrix), header_index + 12)
        indexes = [index for index in range(start, end) if index != header_index]
    found: dict[str, str] = {}
    for row_index in indexes:
        row = matrix[row_index]
        for index, cell in enumerate(row):
            text = _clean_cell(cell)
            if not text:
                continue
            for label, role in _SAMPLE_BLOCK_LABELS.items():
                matched, inline = _sample_label_and_value(text, label)
                if not matched:
                    continue
                value = inline
                if not value:
                    for next_index in range(index + 1, len(row)):
                        candidate = _clean_cell(row[next_index])
                        if candidate:
                            value = candidate
                            break
                if value:
                    found.setdefault(role, value)
                break
    return found.get("client_code") or found.get("sample_code") or found.get("lab_code") or ""


def _sample_label_and_value(text: str, label: str) -> tuple[bool, str]:
    """Separa una etiqueta de muestra de su valor cuando comparten celda.

    PDFs con celdas combinadas suelen entregar ``Código de cliente:
    MANANTIAL N° 09`` en una sola celda. También se admite la etiqueta sin
    dos puntos seguida del valor en la misma celda.
    """
    normalized = normalize_text(text)
    if normalized == label:
        return True, ""
    if not normalized.startswith(label):
        return False, ""
    if ":" in text:
        return True, text.split(":", 1)[1].strip()
    label_words = len(label.split())
    words = text.split()
    if len(words) > label_words:
        return True, " ".join(words[label_words:]).strip(" :")
    return True, ""


def _section_title_from_row(row: list[str], columns: dict[str, int]) -> str | None:
    """Reconoce filas de título de sección y evita confundirlas con resultados.

    Los informes suelen separar los resultados con filas como
    ``SM | SERVICIOS DE MUESTREO Y MEDICIÓN`` o con el título combinado en
    varias celdas. Una fila sólo es sección si no contiene un valor de
    resultado y si el resto de celdas está vacío, repetido por combinación o
    corresponde al código interno.
    """
    parameter_index = columns.get("parameter", 0)
    code_index = columns.get("code")
    data_indices = {
        columns[role]
        for role in ("unit", "method", "detection", "value", "sample")
        if role in columns
    }
    non_empty = [
        (index, _clean_cell(cell))
        for index, cell in enumerate(row)
        if _clean_cell(cell)
    ]
    if len(non_empty) < 2:
        # Título de sección combinado en una sola celda.
        return _section_title_from_text(non_empty[0][1]) if non_empty else None
    for index, text in non_empty:
        if index in data_indices and _looks_like_value(text):
            return None

    parameter_text = (
        _clean_cell(row[parameter_index]) if parameter_index < len(row) else ""
    )
    candidates: list[str] = []
    if parameter_text:
        candidates.append(parameter_text)
    for index, text in non_empty:
        if index == parameter_index:
            continue
        if index == code_index and _looks_like_code(text):
            continue
        if _looks_like_code(text):
            continue
        candidates.append(text)
    if not candidates:
        return None

    title = parameter_text or max(candidates, key=len)
    normalized = normalize_text(title)
    if len(normalized) < 3 or not re.search(r"[a-z]", normalized):
        return None
    if normalized in {
        *_PARAMETER_HEADERS,
        *_VALUE_HEADERS,
        *_UNIT_HEADERS,
        *_METHOD_HEADERS,
        *_SAMPLE_HEADERS,
        *_DETECTION_HEADERS,
    }:
        return None
    if _is_non_result_parameter(title):
        return None

    for index, text in non_empty:
        if index == parameter_index:
            continue
        if index == code_index and _looks_like_code(text):
            continue
        if normalize_text(text) == normalized:
            continue
        return None
    return title


def _extract_long(
    matrix: list[list[str]],
    page: int | None,
    table_index: int | None,
    sheet: str | None = None,
    learning: LearningProfile | None = None,
) -> list[RawItem]:
    if not matrix:
        return []
    header_index = _find_header_index(matrix, learning)
    if header_index is None:
        columns = {"parameter": 0, "value": 1, "unit": 2}
        data = matrix
        column_headers: dict[str, str] = {}
        header_units: dict[int, str] = {}
    else:
        data = matrix[header_index + 1 :]
        columns = _detect_long_columns(matrix[header_index], learning, data)
        column_headers = {
            role: _clean_cell(matrix[header_index][index])
            for role, index in columns.items()
            if index < len(matrix[header_index]) and _clean_cell(matrix[header_index][index])
        }
        header_units = {
            index: unit
            for index, cell in enumerate(matrix[header_index])
            if (unit := _unit_from_header(cell))
        }
    default_sample = _table_sample_context(matrix, header_index, columns)

    # El título de la primera sección suele estar inmediatamente antes del
    # encabezado y no forma parte de los datos. Se recupera para que los
    # resultados fisicoquímicos no queden sin sección.
    section: str | None = None
    if header_index is not None:
        for candidate_index in range(header_index - 1, max(-1, header_index - 7), -1):
            candidate = _section_title_from_text(
                " ".join(_clean_cell(cell) for cell in matrix[candidate_index] if _clean_cell(cell))
            )
            if candidate:
                section = candidate
                break

    items: list[RawItem] = []
    for row_index, row in enumerate(data, start=(header_index + 1 if header_index is not None else 0)):
        cells = list(row) + [""] * 8
        # Una nueva fila de encabezado dentro de la misma página indica otra
        # tabla. Se recalculan las columnas para no interpretar la segunda
        # tabla con el orden de columnas de la primera.
        if row_index != header_index and _is_header_row(row, learning):
            columns = _detect_long_columns(row, learning, matrix[row_index + 1 :])
            column_headers = {
                role: _clean_cell(row[index])
                for role, index in columns.items()
                if index < len(row) and _clean_cell(row[index])
            }
            header_units = {
                index: unit
                for index, cell in enumerate(row)
                if (unit := _unit_from_header(cell))
            }
            continue
        # Los informes separan los resultados con filas de título de sección
        # («SM | SERVICIOS DE MUESTREO Y MEDICIÓN»). Esas filas no son
        # resultados aunque tengan código y título en dos celdas.
        section_title = _section_title_from_row(row, columns)
        if section_title:
            section = section_title
            continue
        parameter = _clean_cell(cells[columns.get("parameter", 0)])
        code = _clean_cell(cells[columns["code"]]) if "code" in columns else ""
        raw_value = _clean_cell(cells[columns.get("value", 1)])
        value, inline_unit = split_value_unit(raw_value)
        unit = _clean_cell(cells[columns["unit"]]) if "unit" in columns else ""
        unit_from_value = False
        if inline_unit:
            if not unit:
                # La celda de resultado trae la unidad y la columna está vacía:
                # se reutiliza, conservando el texto original en ``raw_value``.
                unit = inline_unit
                unit_from_value = True
            elif normalize_unit(inline_unit) != normalize_unit(unit):
                # Unidad distinta entre celda y columna: se conserva el texto
                # completo para que la validación marque el conflicto.
                value = raw_value
        if not unit:
            # La unidad puede estar en el encabezado de la columna de resultado
            # («RESULTADO (mg/L)») o de la columna de unidad.
            unit = header_units.get(columns.get("unit", -1), "") or header_units.get(
                columns.get("value", -1), ""
            )
        method = _clean_cell(cells[columns["method"]]) if "method" in columns else ""
        sample = _clean_cell(cells[columns["sample"]]) if "sample" in columns else ""
        sample = sample or default_sample
        detection = _clean_cell(cells[columns["detection"]]) if "detection" in columns else ""
        if not parameter and not value:
            continue
        if not parameter or normalize_text(parameter) in _PARAMETER_HEADERS:
            continue
        if _is_non_result_parameter(parameter):
            continue
        if not value:
            inline = re.match(r"^(.{2,160}?)\s*[:=]\s*([<>≤≥]?\s*[\d.,].*)$", parameter)
            if inline:
                parameter, value = inline.group(1).strip(), inline.group(2).strip()
        if not value or not _looks_like_value(value):
            continue
        location_prefix = f"hoja {sheet}, " if sheet else ""
        items.append(
            RawItem(
                raw_parameter=parameter,
                value_text=value,
                unit_raw=unit or None,
                method=method or None,
                raw_value=raw_value or value,
                page=page,
                location=f"{location_prefix}tabla {((table_index or 0) + 1)}, fila {row_index + 1}",
                table_index=table_index,
                row_index=row_index,
                column_index=columns.get("value"),
                sample_code=sample or None,
                detection_limit=detection or None,
                parameter_code=code or None,
                column_headers=dict(column_headers),
                section=section,
                unit_detected_from_value=unit_from_value,
            )
        )
    return items


def _extract_from_matrix(
    matrix: list[list[str]],
    page: int | None = None,
    table_index: int | None = None,
    sheet: str | None = None,
    learning: LearningProfile | None = None,
) -> tuple[list[RawItem], str]:
    matrix = [[_clean_cell(cell) for cell in row] for row in matrix]
    matrix = [row for row in matrix if any(cell for cell in row)]
    if not matrix:
        return [], "desconocido"
    if _is_taxonomy_matrix(matrix):
        return [], "taxonomia"
    if _is_wide_table(matrix, learning):
        items = _extract_wide(matrix, page, table_index, learning=learning)
        if items:
            return items, "ancha"
    transposed = _transposed_layout(matrix, learning)
    if transposed is not None:
        header_index, sample_columns = transposed
        items = _extract_transposed(
            matrix,
            header_index,
            sample_columns,
            page,
            table_index,
            sheet=sheet,
            learning=learning,
        )
        if items:
            return items, "transpuesta"
    items = _extract_long(matrix, page, table_index, sheet=sheet, learning=learning)
    if items:
        return items, "larga"
    return [], "desconocido"


def _parse_text_lines(text: str, page: int | None = None) -> list[RawItem]:
    items: list[RawItem] = []
    for line_number, line in enumerate((text or "").splitlines(), start=1):
        parsed = _parse_text_line(line)
        if parsed is None:
            continue
        if _is_non_result_parameter(parsed.raw_parameter):
            continue
        items.append(
            RawItem(
                raw_parameter=parsed.raw_parameter,
                value_text=parsed.value_text,
                unit_raw=parsed.unit,
                method=parsed.method,
                raw_value=parsed.raw_value,
                page=page,
                location=f"página {page}, línea {line_number}" if page else f"línea {line_number}",
            )
        )
    return items


def _table_matrix(page: Any, table: Any, words: list[tuple] | None = None) -> list[list[str]]:
    """Convierte una tabla detectada en una matriz de texto.

    ``Table.extract`` es preciso y muy rápido cuando la detección se hace sin
    el analizador de diseño ONNX (``use_layout=False``). Si fallara, se
    reconstruye celda por celda con las palabras ya extraídas de la página y,
    como último recurso, con ``get_textbox``.
    """
    try:
        extracted = table.extract() or []
    except Exception:  # noqa: BLE001
        extracted = []
    if extracted:
        matrix = [
            [_clean_cell("" if cell is None else str(cell)) for cell in row]
            for row in extracted
        ]
        if any(any(cell for cell in row) for row in matrix):
            return matrix

    if words is None:
        try:
            words = page.get_text("words") or []
        except Exception:  # noqa: BLE001
            words = []
    matrix = []
    for row in table.rows:
        cells: list[str] = []
        for cell in row.cells:
            text = ""
            if cell is not None:
                x0, y0, x1, y1 = cell
                picked: list[tuple[float, float, str]] = []
                for word in words:
                    try:
                        wx0, wy0, wx1, wy1, value = word[0], word[1], word[2], word[3], word[4]
                    except (IndexError, TypeError):
                        continue
                    if wx0 >= x0 - 1 and wx1 <= x1 + 1 and wy0 >= y0 - 1 and wy1 <= y1 + 1:
                        picked.append((wy0, wx0, str(value)))
                picked.sort()
                text = " ".join(value for _y, _x, value in picked)
                if not text.strip():
                    try:
                        text = page.get_textbox(pymupdf.Rect(cell))
                    except Exception:  # noqa: BLE001
                        text = ""
            cells.append(_clean_cell(text))
        matrix.append(cells)
    return matrix


def _decode_bytes(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _read_csv(path: Path, learning: LearningProfile | None = None) -> DocumentContent:
    warnings: list[str] = []
    start = time.perf_counter()
    try:
        text = _decode_bytes(path.read_bytes())
        sample = text[:8192]
        delimiter = ","
        try:
            delimiter = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
        except csv.Error:
            counts = {candidate: sample.count(candidate) for candidate in (",", ";", "\t", "|")}
            delimiter = max(counts, key=counts.get) if any(counts.values()) else ","
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        matrix: list[list[str]] = []
        for row_number, row in enumerate(reader):
            if row_number >= settings.ai_max_rows:
                warnings.append(
                    f"El CSV supera {settings.ai_max_rows} filas; se procesaron sólo las primeras. "
                    "No se inventaron resultados omitidos."
                )
                break
            matrix.append([_clean_cell(cell) for cell in row])
        items, layout = _extract_from_matrix(matrix, learning=learning)
        if not items:
            items = _parse_text_lines(text)
            if items:
                layout = "texto"
    except Exception as exc:  # noqa: BLE001 - archivo ilegible o corrupto
        return DocumentContent(
            filename=path.name,
            file_type="csv",
            size_bytes=path.stat().st_size if path.exists() else 0,
            status="error",
            failure_reason=f"No se pudo leer el CSV: {exc}",
            warnings=[f"No se pudo leer el CSV: {exc}"],
            diagnostics=[{"page": 1, "method": None, "text_chars": 0, "tables": 0, "items": 0,
                          "ocr": False, "seconds": round(time.perf_counter() - start, 3),
                          "errors": [str(exc)], "notes": []}],
        )
    failure_reason = None
    if not items:
        failure_reason = (
            "Se leyó el CSV, pero no se reconoció una fila de encabezados ni resultados. "
            "Verifique que incluya columnas de parámetro, resultado y unidad."
        )
        warnings.append(failure_reason)
    return DocumentContent(
        filename=path.name,
        file_type="csv",
        text=text,
        items=items,
        pages=1,
        pages_processed=1,
        tables=1,
        layout=layout,
        size_bytes=path.stat().st_size,
        warnings=warnings,
        status="ok" if items else "sin_resultados",
        failure_reason=failure_reason,
        methods=["tabla-csv"] if items else [],
        diagnostics=[
            {
                "page": 1,
                "method": layout if items else None,
                "text_chars": len(text.strip()),
                "tables": 1,
                "items": len(items),
                "ocr": False,
                "seconds": round(time.perf_counter() - start, 3),
                "errors": [],
                "notes": [],
                "methods": [layout] if items else [],
            }
        ],
    )


def _read_excel(path: Path, learning: LearningProfile | None = None) -> DocumentContent:
    items: list[RawItem] = []
    text_parts: list[str] = []
    warnings: list[str] = []
    layouts: list[str] = []
    diagnostics: list[dict[str, Any]] = []
    start = time.perf_counter()
    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001 - archivo corrupto
        return DocumentContent(
            filename=path.name,
            file_type="xlsx",
            size_bytes=path.stat().st_size if path.exists() else 0,
            status="error",
            failure_reason=f"No se pudo abrir el Excel: {exc}",
            warnings=[f"No se pudo abrir el Excel: {exc}"],
            diagnostics=[{"page": None, "method": None, "text_chars": 0, "tables": 0, "items": 0,
                          "ocr": False, "seconds": round(time.perf_counter() - start, 3),
                          "errors": [str(exc)], "notes": []}],
        )
    sheet_count = len(workbook.worksheets)
    try:
        for sheet_index, sheet in enumerate(workbook.worksheets, start=1):
            sheet_start = time.perf_counter()
            matrix: list[list[str]] = []
            sheet_errors: list[str] = []
            for row_number, row in enumerate(sheet.iter_rows(values_only=True)):
                if row_number >= settings.ai_max_rows:
                    warnings.append(
                        f"La hoja «{sheet.title}» supera {settings.ai_max_rows} filas; se truncó. "
                        "Revise el archivo original si faltan resultados."
                    )
                    break
                matrix.append([_cell(value) for value in row])
            matrix = [row for row in matrix if any(cell for cell in row)]
            if not matrix:
                diagnostics.append({"page": sheet_index, "method": None, "text_chars": 0,
                                    "tables": 0, "items": 0, "ocr": False,
                                    "seconds": round(time.perf_counter() - sheet_start, 3),
                                    "errors": [], "notes": [f"La hoja «{sheet.title}» está vacía."]})
                continue
            text_parts.extend(" ".join(cell for cell in row if cell) for row in matrix[:40])
            try:
                sheet_items, layout = _extract_from_matrix(
                    matrix,
                    page=sheet_index,
                    table_index=sheet_index - 1,
                    sheet=sheet.title,
                    learning=learning,
                )
            except Exception as exc:  # noqa: BLE001 - hoja con estructura inválida
                sheet_items, layout = [], "desconocido"
                sheet_errors.append(str(exc))
            items.extend(sheet_items)
            layouts.append(layout)
            if not sheet_items:
                warnings.append(f"La hoja «{sheet.title}» no contenía una tabla de resultados reconocible.")
            diagnostics.append(
                {
                    "page": sheet_index,
                    "method": layout if sheet_items else None,
                    "text_chars": sum(len(cell) for row in matrix for cell in row if cell),
                    "tables": 1,
                    "items": len(sheet_items),
                    "ocr": False,
                    "seconds": round(time.perf_counter() - sheet_start, 3),
                    "errors": sheet_errors,
                    "notes": [] if sheet_items else [f"Sin resultados en la hoja «{sheet.title}»."],
                    "methods": [layout] if sheet_items else [],
                }
            )
    finally:
        workbook.close()
    if not items and text_parts:
        items = _parse_text_lines("\n".join(text_parts))
        layouts.append("texto")
    layout = Counter(layouts).most_common(1)[0][0] if layouts else "desconocido"
    failure_reason = None
    if not items:
        failure_reason = (
            "El Excel se abrió, pero ninguna hoja contenía una tabla de resultados reconocible. "
            "Verifique los encabezados o reintente con otro método."
        )
        warnings.append(failure_reason)
    return DocumentContent(
        filename=path.name,
        file_type="xlsx",
        text="\n".join(text_parts),
        items=items,
        pages=sheet_count,
        pages_processed=len(diagnostics),
        tables=sheet_count,
        layout=layout,
        size_bytes=path.stat().st_size,
        warnings=warnings,
        status="ok" if items else "sin_resultados",
        failure_reason=failure_reason,
        methods=list(dict.fromkeys(layouts)),
        diagnostics=diagnostics,
    )


def _normalize_method(method: str | None) -> str:
    value = (method or "auto").strip().lower()
    aliases = {
        "automatico": "auto",
        "automático": "auto",
        "text": "texto",
        "digital": "texto",
        "tablas": "texto",
        "tabla": "texto",
        "ocr": "ocr",
        "visual": "visual",
        "layout": "visual",
        "malla": "visual",
    }
    return aliases.get(value, value)


def _read_pdf(
    path: Path,
    learning: LearningProfile | None = None,
    method: str | None = None,
) -> DocumentContent:
    method = _normalize_method(method)
    if pymupdf is None:
        return DocumentContent(
            filename=path.name,
            file_type="pdf",
            warnings=["PyMuPDF no está disponible; no se pudo leer el PDF."],
            size_bytes=path.stat().st_size,
            status="error",
            failure_reason="PyMuPDF no está disponible en el servidor.",
            diagnostics=[
                {
                    "page": None,
                    "method": None,
                    "text_chars": 0,
                    "tables": 0,
                    "items": 0,
                    "ocr": False,
                    "errors": ["PyMuPDF no está instalado."],
                    "notes": [],
                }
            ],
        )

    start = time.perf_counter()
    deadline = start + max(1.0, float(settings.ai_max_seconds))
    warnings: list[str] = []
    layouts: list[str] = []
    diagnostics: list[dict[str, Any]] = []
    methods: list[str] = []
    text_parts: list[str] = []
    items: list[RawItem] = []
    table_count = 0
    taxonomy_skipped = 0
    methods_skipped = 0
    ocr_used = False
    ocr_pages = 0
    ocr_unavailable_pages = 0
    errors: list[str] = []
    truncated = False
    timed_out = False
    engine = ocr_engine_name()
    context_by_report: dict[str, list[list[str]]] = {}
    report_acc: dict[str, dict[str, Any]] = {}
    last_report: dict[str, str] | None = None
    source_file = str(path)

    try:
        document = pymupdf.open(path)
    except Exception as exc:  # noqa: BLE001 - archivo corrupto o no PDF
        return DocumentContent(
            filename=path.name,
            file_type="pdf",
            size_bytes=path.stat().st_size if path.exists() else 0,
            status="error",
            failure_reason=f"No se pudo abrir el PDF: {exc}",
            warnings=[f"No se pudo abrir el PDF: {exc}"],
            diagnostics=[
                {
                    "page": None,
                    "method": None,
                    "text_chars": 0,
                    "tables": 0,
                    "items": 0,
                    "ocr": False,
                    "errors": [str(exc)],
                    "notes": [],
                }
            ],
        )

    try:
        if getattr(document, "needs_pass", False):
            try:
                unlocked = document.authenticate("")
            except Exception:  # noqa: BLE001
                unlocked = False
            if not unlocked:
                return DocumentContent(
                    filename=path.name,
                    file_type="pdf",
                    pages=document.page_count,
                    size_bytes=path.stat().st_size,
                    status="error",
                    failure_reason=(
                        "El PDF está protegido con contraseña; no se puede extraer el texto. "
                        "Cargue una versión sin protección."
                    ),
                    warnings=["El PDF está protegido con contraseña."],
                    diagnostics=[
                        {
                            "page": None,
                            "method": None,
                            "text_chars": 0,
                            "tables": 0,
                            "items": 0,
                            "ocr": False,
                            "errors": ["PDF protegido con contraseña."],
                            "notes": [],
                        }
                    ],
                )

        total_pages = document.page_count
        max_pages = max(1, int(settings.ai_max_pages))
        page_limit = min(total_pages, max_pages)

        def register_report(info: dict[str, str] | None, page_number: int) -> dict[str, str] | None:
            nonlocal last_report
            if info:
                key = info.get("key") or f"informe-{page_number}"
                info = {**info, "key": key}
                acc = report_acc.setdefault(
                    key,
                    {
                        "key": key,
                        "title": info.get("title") or "",
                        "number": info.get("number") or "",
                        "pages": set(),
                    },
                )
                acc["pages"].add(page_number)
                last_report = info
                return info
            return last_report

        def process_matrix(
            matrix: list[list[str]],
            origin: str,
            table_index: int | None,
            page_number: int,
            page_report: dict[str, str] | None,
            diag: dict[str, Any],
        ) -> list[RawItem]:
            nonlocal taxonomy_skipped, methods_skipped, table_count
            if not matrix:
                return []
            found: list[RawItem] = []
            segments = _split_report_segments(matrix)
            for info, segment in segments:
                report = register_report(info, page_number) if info else page_report
                key = (report or {}).get("key") or f"pagina-{page_number}"
                context = context_by_report.get(key)
                if context is None and len(context_by_report) == 1:
                    context = next(iter(context_by_report.values()))
                prepared = _prepend_context(segment, context)
                extracted, layout = _extract_from_matrix(
                    prepared, page=page_number, table_index=table_index, learning=learning
                )
                if layout == "taxonomia":
                    taxonomy_skipped += 1
                    diag["notes"].append("Se omitió una tabla taxonómica (no son parámetros normativos).")
                    continue
                if not extracted:
                    continue
                # Cuenta las tablas efectivamente interpretadas. Una misma
                # página puede contener varias tablas (fisicoquímico,
                # microbiológico, metales) cada una con su encabezado.
                header_count = sum(
                    1 for row in prepared if _is_header_row(row, learning)
                )
                table_count += max(1, header_count)
                header_index = _find_header_index(prepared, learning)
                if header_index is not None:
                    context_by_report[key] = [list(row) for row in prepared[: header_index + 1]]
                for item in extracted:
                    if not item.report_key:
                        item.report_key = key
                    if not item.report_number and report:
                        item.report_number = report.get("number") or None
                found.extend(extracted)
                layouts.append(layout)
                diag["methods"].append(origin if origin != "malla" else "malla-palabras")
            return found

        for page_index in range(page_limit):
            if time.perf_counter() > deadline:
                timed_out = True
                warnings.append(
                    f"Se alcanzó el límite de {settings.ai_max_seconds:.0f} s de procesamiento. "
                    "Se conservaron las páginas ya procesadas y no se inventaron resultados."
                )
                break
            page_number = page_index + 1
            page_start = time.perf_counter()
            diag: dict[str, Any] = {
                "page": page_number,
                "method": None,
                "text_chars": 0,
                "tables": 0,
                "items": 0,
                "ocr": False,
                "seconds": 0.0,
                "errors": [],
                "notes": [],
                "methods": [],
                "report": None,
            }
            try:
                page = document[page_index]
                page_text = page.get_text("text") or ""
            except Exception as exc:  # noqa: BLE001 - página dañada
                diag["errors"].append(f"No se pudo leer la página: {exc}")
                diag["seconds"] = round(time.perf_counter() - page_start, 3)
                errors.append(f"Página {page_number}: {exc}")
                diagnostics.append(diag)
                continue

            text_parts.append(page_text)
            diag["text_chars"] = len(page_text.strip())
            page_report = register_report(_report_from_page_text(page_text), page_number)
            diag["report"] = (page_report or {}).get("number") or (page_report or {}).get("title")
            page_items: list[RawItem] = []
            page_text_chars = len(page_text.strip())
            coverage = _page_image_coverage(page)
            looks_scanned = page_text_chars < 400 and coverage >= settings.ai_ocr_image_coverage
            low_text = page_text_chars < max(0, int(settings.ai_ocr_min_chars))

            def digital_candidates() -> list[tuple[list[list[str]], str, int | None]]:
                nonlocal methods_skipped
                collected: list[tuple[list[list[str]], str, int | None]] = []
                if method == "visual":
                    return collected
                try:
                    try:
                        tables = page.find_tables(
                            strategy=settings.ai_pdf_table_strategy, use_layout=False
                        )
                    except TypeError:
                        try:
                            tables = page.find_tables(strategy=settings.ai_pdf_table_strategy)
                        except TypeError:
                            tables = page.find_tables()
                except Exception as exc:  # noqa: BLE001
                    diag["errors"].append(f"Detección de tablas: {exc}")
                    tables = None
                if tables is not None:
                    words = None
                    for table_index, table in enumerate(tables.tables):
                        try:
                            if words is None:
                                words = page.get_text("words") or []
                            matrix = _table_matrix(page, table, words)
                        except Exception as exc:  # noqa: BLE001
                            diag["errors"].append(f"Tabla {table_index + 1}: {exc}")
                            continue
                        diag["tables"] += 1
                        if _is_methods_matrix(matrix):
                            methods_skipped += 1
                            continue
                        collected.append((matrix, "tabla", table_index))
                return collected

            candidate_sets: list[list[tuple[list[list[str]], str, int | None]]] = []
            if method != "ocr":
                candidate_sets.append(digital_candidates())

            def consume(candidates: list[tuple[list[list[str]], str, int | None]]) -> None:
                nonlocal page_items
                for matrix, origin, table_index in candidates:
                    extracted = process_matrix(
                        matrix, origin, table_index, page_number, page_report, diag
                    )
                    if extracted:
                        page_items.extend(extracted)

            for candidates in candidate_sets:
                consume(candidates)

            # Sin cuadrícula completa: reconstruir por coordenadas de palabras.
            if (
                not page_items
                and method != "ocr"
                and (settings.ai_layout_reconstruction or method == "visual")
            ):
                word_matrix = _words_to_matrix(page)
                if word_matrix:
                    # No se cuentan como tabla detectada: es una reconstrucción
                    # de diseño que puede incluir títulos y metadatos.
                    consume([(word_matrix, "malla", None)])

            # Último recurso digital: estrategia de texto de PyMuPDF.
            if not page_items and method != "ocr":
                try:
                    try:
                        text_tables = page.find_tables(strategy="text", use_layout=False)
                    except TypeError:
                        text_tables = page.find_tables(strategy="text")
                except Exception as exc:  # noqa: BLE001
                    diag["errors"].append(f"Detección de tablas por texto: {exc}")
                    text_tables = None
                if text_tables is not None and text_tables.tables:
                    candidates = []
                    for table_index, table in enumerate(text_tables.tables):
                        try:
                            matrix = _table_matrix(page, table)
                        except Exception:  # noqa: BLE001
                            continue
                        diag["tables"] += 1
                        if _is_methods_matrix(matrix):
                            methods_skipped += 1
                            continue
                        candidates.append((matrix, "tabla-texto", table_index))
                    consume(candidates)

            if not page_items and page_text.strip() and method != "ocr":
                is_methods_page = bool(
                    re.search(
                        r"m[eé]todos?\s+de\s+ensayo|c[oó]digos?\s+de\s+servicio|norma\s+o\s+referencia",
                        page_text,
                        re.IGNORECASE,
                    )
                )
                if not is_methods_page:
                    page_items = _parse_text_lines(page_text, page=page_number)
                    if page_items:
                        layouts.append("texto")
                        diag["methods"].append("texto")

            allow_ocr = (
                settings.ai_ocr_enabled
                and method in {"auto", "ocr", "visual"}
                and ocr_pages < max(0, int(settings.ai_max_pages_ocr))
            )
            should_ocr = method == "ocr" or (
                not page_items
                and allow_ocr
                and (low_text or looks_scanned or not page_text.strip())
            )
            # En modo automático, una página con texto pero sin resultados sólo
            # se reintenta con OCR si además contiene imágenes que puedan ser
            # una tabla escaneada. No se aplica OCR indiscriminadamente a todas
            # las páginas de texto digital: es lento y añade ruido.
            if (
                method == "auto"
                and not page_items
                and allow_ocr
                and not should_ocr
                and coverage >= 0.05
            ):
                should_ocr = True

            if method == "ocr" and not allow_ocr:
                diag["notes"].append(
                    "Se solicitó OCR, pero no está disponible o se alcanzó el límite de páginas."
                )
            if method == "ocr" and allow_ocr and not page_items:
                should_ocr = True

            if should_ocr:
                if not ocr_available():
                    ocr_unavailable_pages += 1
                    diag["notes"].append(
                        "La página parece escaneada, pero el OCR no está disponible. "
                        + ocr_unavailable_reason()
                    )
                else:
                    configured_dpi = max(150, int(settings.ai_ocr_dpi))
                    native_dpi = _page_native_dpi(page)
                    render_dpi = native_dpi or configured_dpi
                    diag["ocr_dpi"] = render_dpi

                    def run_ocr(dpi: int) -> Any:
                        pixmap = page.get_pixmap(dpi=int(dpi))
                        return ocr_pixmap_result(pixmap, lang=settings.ai_ocr_lang)

                    try:
                        result = run_ocr(render_dpi)
                    except Exception as exc:  # noqa: BLE001
                        result = None
                        diag["errors"].append(f"OCR: {exc}")

                    if native_dpi:
                        diag["notes"].append(
                            f"OCR a {render_dpi} DPI, la resolución nativa de la imagen "
                            "escaneada (sin reescalar a 300 DPI)."
                        )

                    def is_poor(candidate: Any) -> bool:
                        if candidate is None or not (candidate.matrix or candidate.text.strip()):
                            return True
                        rows = sum(
                            1
                            for row in (candidate.matrix or [])
                            if sum(1 for cell in row if str(cell).strip()) >= 3
                        )
                        return rows < 3 and len(candidate.text.strip()) < 120

                    # Si la resolución nativa no bastó para reconstruir una
                    # tabla, se reintenta a la resolución configurada. Sólo se
                    # reemplaza el primer intento si aporta más estructura.
                    if (
                        is_poor(result)
                        and native_dpi is not None
                        and native_dpi < configured_dpi
                    ):
                        try:
                            retry = run_ocr(configured_dpi)
                        except Exception as exc:  # noqa: BLE001
                            retry = None
                            diag["errors"].append(f"OCR a {configured_dpi} DPI: {exc}")
                        if retry is not None and (retry.matrix or retry.text.strip()):
                            retry_rows = sum(
                                1
                                for row in (retry.matrix or [])
                                if sum(1 for cell in row if str(cell).strip()) >= 3
                            )
                            result_rows = sum(
                                1
                                for row in ((result.matrix if result else []) or [])
                                if sum(1 for cell in row if str(cell).strip()) >= 3
                            )
                            if retry_rows > result_rows or (
                                not result_rows
                                and len(retry.text.strip()) > len((result.text if result else "").strip())
                            ):
                                result = retry
                                diag["ocr_dpi"] = configured_dpi
                                diag["notes"].append(
                                    f"Se reintentó el OCR a {configured_dpi} DPI para "
                                    "mejorar el texto pequeño de la tabla."
                                )

                    if result is not None and (result.matrix or result.text.strip()):
                        ocr_pages += 1
                        ocr_used = True
                        diag["ocr"] = True
                        diag["notes"].extend(result.notes)
                        text_parts.append(result.text)
                        ocr_items: list[RawItem] = []
                        if result.matrix:
                            diag["tables"] += max(
                                1,
                                sum(
                                    1
                                    for row in result.matrix
                                    if _is_header_row(row, learning)
                                ),
                            )
                            ocr_items = process_matrix(
                                result.matrix, "ocr", None, page_number, page_report, diag
                            )
                        if not ocr_items and result.text.strip():
                            ocr_items = _parse_text_lines(result.text, page=page_number)
                            if ocr_items:
                                diag["methods"].append("ocr-texto")
                        if ocr_items:
                            page_items = ocr_items
                            layouts.append("ocr")
                        elif not result.text.strip():
                            diag["notes"].append("El OCR no devolvió texto legible en esta página.")
                    elif result is not None:
                        diag["notes"].extend(result.notes)
                        if page_text_chars == 0:
                            diag["notes"].append("El OCR no devolvió texto legible en esta página.")

            # Si el método fue OCR y no hubo resultados, se intenta el texto
            # digital como respaldo (nunca se descarta la página).
            if method == "ocr" and not page_items:
                consume(digital_candidates())
                if not page_items and settings.ai_layout_reconstruction:
                    word_matrix = _words_to_matrix(page)
                    if word_matrix:
                        consume([(word_matrix, "malla", None)])
                if not page_items and page_text.strip():
                    page_items = _parse_text_lines(page_text, page=page_number)
                    if page_items:
                        diag["methods"].append("texto-respaldo")

            items.extend(page_items)
            diag["items"] = len(page_items)
            diag["method"] = ", ".join(dict.fromkeys(diag["methods"])) or None
            diag["seconds"] = round(time.perf_counter() - page_start, 3)
            methods.extend(diag["methods"])
            diagnostics.append(diag)
    finally:
        document.close()

    pages_processed = len([diag for diag in diagnostics if diag.get("page")])
    if total_pages > page_limit:
        truncated = True
        warnings.append(
            f"El PDF tiene {total_pages} páginas; se procesaron las primeras {page_limit} "
            f"({settings.ai_max_pages} configurado). Cargue el resto por separado para no omitir resultados."
        )
    if taxonomy_skipped:
        warnings.append(
            f"Se omitieron {taxonomy_skipped} tabla(s) de composición taxonómica "
            "(familia/género/especie); no son resultados de parámetros normativos. "
            "Si el informe resume esos organismos como un parámetro, regístrelo manualmente."
        )
    if methods_skipped:
        warnings.append(
            f"Se omitieron {methods_skipped} tabla(s) de métodos de ensayo; "
            "no contienen resultados por muestra y no se usaron como parámetros."
        )
    if ocr_pages >= settings.ai_max_pages_ocr and settings.ai_ocr_enabled and ocr_available():
        warnings.append(
            f"Se alcanzó el límite de {settings.ai_max_pages_ocr} páginas con OCR. "
            "Las páginas escaneadas restantes no fueron procesadas; reintente con una parte del documento."
        )
    if ocr_unavailable_pages:
        warnings.append(
            f"{ocr_unavailable_pages} página(s) parecen escaneadas y no se procesaron "
            f"porque el OCR no está disponible. {ocr_unavailable_reason()}"
        )
    if not items:
        detail = ocr_unavailable_reason()
        warnings.append(
            "No se pudieron reconocer resultados en el PDF. "
            + (detail if detail else "Si es un documento escaneado, active el OCR e instale Tesseract.")
            + " También puede corregir los datos manualmente."
        )
    if any(layout == "texto" for layout in layouts):
        warnings.append(
            "Algunas páginas se procesaron por texto porque no tenían tablas legibles; "
            "revise nombres, unidades y valores."
        )

    reports = [
        {
            "key": value["key"],
            "title": value["title"],
            "number": value["number"],
            "pages": sorted(value["pages"]),
        }
        for value in report_acc.values()
    ]

    if items:
        status = "ok"
        failure_reason = None
        if truncated or timed_out or ocr_unavailable_pages or taxonomy_skipped or methods_skipped:
            status = "parcial"
    else:
        status = "sin_resultados"
        if errors and pages_processed == 0:
            status = "error"
        if pages_processed == 0:
            failure_reason = "No se pudo leer ninguna página del PDF."
        elif ocr_unavailable_pages and all(
            diag.get("text_chars", 0) < settings.ai_ocr_min_chars for diag in diagnostics if diag.get("page")
        ):
            failure_reason = (
                "El PDF parece escaneado (sin capa de texto útil) y el OCR no está disponible. "
                f"{ocr_unavailable_reason()} También puede cargar un PDF con texto "
                "seleccionable o corregir los datos manualmente."
            )
        elif any(diag.get("text_chars", 0) for diag in diagnostics):
            failure_reason = (
                "Se extrajo texto del PDF, pero no se reconoció una tabla de resultados. "
                "Puede reintentar con OCR o con reconocimiento visual, o corregir los datos manualmente."
            )
        else:
            ocr_detail = ocr_unavailable_reason()
            if ocr_detail:
                failure_reason = f"No se encontró texto ni tablas legibles en el PDF. {ocr_detail}"
            else:
                failure_reason = (
                    "No se encontró texto ni tablas legibles en el PDF. "
                    "El OCR está instalado, pero no reconoció la tabla; pruebe con "
                    "reconocimiento visual o corrija los datos manualmente."
                )
        if errors:
            failure_reason = f"{failure_reason} Detalle: {errors[0]}"

    if timed_out and status == "ok":
        status = "parcial"

    layout = Counter(layouts).most_common(1)[0][0] if layouts else "desconocido"
    return DocumentContent(
        filename=path.name,
        file_type="pdf",
        text="\n".join(text_parts),
        items=items,
        pages=total_pages,
        pages_processed=pages_processed,
        tables=table_count,
        ocr_used=ocr_used,
        ocr_engine=engine if ocr_used else None,
        layout=layout,
        size_bytes=path.stat().st_size,
        warnings=warnings,
        status=status,
        failure_reason=failure_reason,
        diagnostics=diagnostics,
        reports=reports,
        methods=list(dict.fromkeys(methods)),
    )


def _read_image(path: Path, method: str | None = None) -> DocumentContent:
    method = _normalize_method(method)
    if method == "texto":
        failure_reason = (
            "El método «sólo texto» no se aplica a imágenes: no tienen capa de texto. "
            "Use OCR o reconocimiento visual."
        )
        return DocumentContent(
            filename=path.name,
            file_type="imagen",
            pages=1,
            pages_processed=1,
            size_bytes=path.stat().st_size if path.exists() else 0,
            status="sin_resultados",
            failure_reason=failure_reason,
            warnings=[failure_reason],
            diagnostics=[
                {
                    "page": 1,
                    "method": None,
                    "text_chars": 0,
                    "tables": 0,
                    "items": 0,
                    "ocr": False,
                    "seconds": 0.0,
                    "errors": [],
                    "notes": [failure_reason],
                }
            ],
        )
    warnings: list[str] = []
    items: list[RawItem] = []
    text = ""
    diagnostics: list[dict[str, Any]] = []
    methods: list[str] = []
    notes: list[str] = []
    errors: list[str] = []
    ocr_used = False
    engine = ocr_engine_name()
    start = time.perf_counter()

    if not settings.ai_ocr_enabled:
        failure_reason = (
            "El OCR está desactivado en la configuración. Active AI_OCR_ENABLED e instale "
            "Tesseract para procesar fotografías e imágenes escaneadas."
        )
        warnings.append(failure_reason)
        return DocumentContent(
            filename=path.name,
            file_type="imagen",
            pages=1,
            pages_processed=0,
            size_bytes=path.stat().st_size if path.exists() else 0,
            status="error",
            failure_reason=failure_reason,
            warnings=warnings,
            diagnostics=[{"page": 1, "method": None, "text_chars": 0, "tables": 0, "items": 0,
                          "ocr": False, "seconds": 0.0, "errors": [], "notes": [failure_reason]}],
        )
    if not ocr_available():
        failure_reason = ocr_unavailable_reason()
        warnings.append(failure_reason)
        return DocumentContent(
            filename=path.name,
            file_type="imagen",
            pages=1,
            pages_processed=0,
            size_bytes=path.stat().st_size if path.exists() else 0,
            status="error",
            failure_reason=failure_reason,
            warnings=warnings,
            diagnostics=[{"page": 1, "method": None, "text_chars": 0, "tables": 0, "items": 0,
                          "ocr": False, "seconds": 0.0, "errors": [], "notes": [failure_reason]}],
        )

    try:
        from PIL import Image

        with Image.open(path) as image:
            from .ocr import ocr_image_result

            result = ocr_image_result(image, lang=settings.ai_ocr_lang)
            text = result.text
            notes.extend(result.notes)
            engine = result.engine or engine
            if result.matrix:
                extracted, layout = _extract_from_matrix(result.matrix, page=1, table_index=0)
                if extracted:
                    items = extracted
                    methods.append("ocr-malla" if layout != "desconocido" else "ocr")
                else:
                    items = _parse_text_lines(result.text, page=1)
                    if items:
                        methods.append("ocr-texto")
            else:
                items = _parse_text_lines(result.text, page=1)
                if items:
                    methods.append("ocr-texto")
            ocr_used = bool(result.text.strip() or result.matrix)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"No se pudo abrir o procesar la imagen: {exc}")

    if not items:
        warnings.append(
            "El OCR no reconoció una tabla de resultados legible en la imagen. "
            "Intente con una foto más nítida, sin inclinación y con la tabla completa."
        )
    if notes:
        warnings.extend(notes)
    if not ocr_used and not errors:
        errors.append("El OCR no devolvió texto legible.")

    status = "ok" if items else ("error" if errors else "sin_resultados")
    failure_reason = None
    if not items:
        failure_reason = (
            "No se reconocieron resultados en la imagen. "
            + (notes[0] if notes else "Verifique la nitidez, la orientación y que la tabla esté completa.")
        )
    seconds = round(time.perf_counter() - start, 3)
    diagnostics.append(
        {
            "page": 1,
            "method": ", ".join(dict.fromkeys(methods)) or None,
            "text_chars": len(text.strip()),
            "tables": 1 if items and "ocr-malla" in methods else 0,
            "items": len(items),
            "ocr": ocr_used,
            "seconds": seconds,
            "errors": errors,
            "notes": notes,
            "methods": methods,
        }
    )
    return DocumentContent(
        filename=path.name,
        file_type="imagen",
        text=text,
        items=items,
        pages=1,
        pages_processed=1,
        tables=1 if items and "ocr-malla" in methods else 0,
        ocr_used=ocr_used,
        ocr_engine=engine if ocr_used else None,
        layout="ocr" if items else "desconocido",
        size_bytes=path.stat().st_size,
        warnings=warnings,
        status=status,
        failure_reason=failure_reason,
        diagnostics=diagnostics,
        methods=list(dict.fromkeys(methods)),
    )


def extract_document(
    path: Path,
    original_filename: str | None = None,
    learning: LearningProfile | None = None,
    method: str | None = None,
) -> DocumentContent:
    """Lee un documento y devuelve su texto, tablas y resultados crudos.

    ``method`` permite forzar el reconocimiento: ``auto`` (por defecto),
    ``texto`` (sólo capa de texto digital), ``ocr`` (forzar OCR) o ``visual``
    (reconstrucción por malla de palabras). Se usa en el reintento cuando el
    primer intento no reconoció resultados.
    """
    start = time.perf_counter()
    extension = path.suffix.lower()
    method = _normalize_method(method)
    if extension == ".csv":
        content = _read_csv(path, learning=learning)
    elif extension in (".xlsx", ".xlsm"):
        content = _read_excel(path, learning=learning)
    elif extension == ".pdf":
        content = _read_pdf(path, learning=learning, method=method)
    elif extension in IMAGE_EXTENSIONS:
        content = _read_image(path, method=method)
    else:
        raise ValueError(
            f"Formato no soportado: {extension or 'sin extensión'}. "
            "Use PDF, XLSX, XLSM, CSV o una imagen (PNG, JPG, TIFF, BMP, WEBP)."
        )

    content.filename = original_filename or path.name
    content.extraction_seconds = time.perf_counter() - start
    content.metadata = extract_metadata(content.text, content.filename, content.items)
    # El método solicitado se conserva en el diagnóstico para que el reintento
    # sea trazable aunque el lector no lo use (CSV/Excel).
    if method and method != "auto":
        content.methods = list(dict.fromkeys([method, *content.methods]))
    if not content.items and content.status == "ok":
        content.status = "sin_resultados"
    if not content.pages_processed:
        content.pages_processed = content.pages
    return content


def _parse_spanish_date(value: str | None) -> date | None:
    if not value:
        return None
    numeric = _parse_date(value)
    if numeric:
        return numeric
    months = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
        "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
        "noviembre": 11, "diciembre": 12,
    }
    match = re.search(r"(\d{1,2})\s+de\s+([A-Za-zÁÉÍÓÚáéíóúñÑ]+)\s+de\s+(\d{4})", value)
    if match:
        month = months.get(match.group(2).lower())
        if month:
            try:
                return date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                return None
    return None


def _first_value(text: str, labels: Iterable[str], max_length: int = 160) -> str | None:
    return _line_value(text, tuple(labels), max_length)


def _date_before_label(
    text: str, labels: Iterable[str], look_behind: int = 3
) -> date | None:
    """Fecha escrita encima de su etiqueta.

    Algunos informes (LIM) ponen el valor y debajo la etiqueta:
    ``16-07-2024 17:23`` / ``Fecha Emisión Informe:``. Se revisan sólo las
    líneas inmediatamente anteriores para no tomar la fecha de otro campo.
    """
    lines = (text or "").splitlines()
    for label in labels:
        pattern = re.compile(
            rf"(?i)^[ \t]*{re.escape(label)}[ \t]*(?:[:;,\-]|[ \t]{{2,}})?[ \t]*$"
        )
        for index, raw in enumerate(lines):
            if not pattern.match(raw.strip()):
                continue
            for previous in reversed(lines[max(0, index - look_behind) : index]):
                candidate = re.sub(r"\s+", " ", previous).strip()
                if not candidate or _is_placeholder(candidate):
                    continue
                parsed = _parse_spanish_date(candidate)
                if parsed:
                    return parsed
    return None


def extract_metadata(text: str, filename: str, items: list[RawItem]) -> dict[str, Any]:
    """Extrae metadatos sin completar datos ausentes."""
    base = _extract_metadata(text or "", filename)
    sample_codes = [item.sample_code for item in items if item.sample_code]
    generic_codes = {"MUESTRA-SIN-CODIGO", "", None}
    if sample_codes:
        from collections import Counter

        most_common = Counter(sample_codes).most_common(1)[0][0]
        if base.get("sample_code") in generic_codes or normalize_text(base.get("sample_code")) in {
            "segun se indica",
            "segun se indica.",
            "segun se indica:",
        }:
            base["sample_code"] = most_common
        elif most_common and len(set(sample_codes)) == 1:
            base["sample_code"] = most_common

    matrix = _first_value(text, ("tipo de muestra", "matriz", "tipo de agua"), 120)
    if not matrix or not normalize_text(matrix).startswith("agua"):
        # Algunos informes separan la etiqueta y el valor en líneas distintas
        # y el primer valor puede ser un código de protocolo («IC-MON-016»).
        # Se prefiere una línea que describa explícitamente el tipo de agua.
        agua = re.search(r"(?im)^[ \t]*(agua[^\n]{0,90}?)[ \t]*$", text or "")
        if agua:
            candidate = re.split(r"\s{2,}|\s+\d{4,}.*", agua.group(1).strip())[0].strip(" :;.,-")
            if 2 <= len(candidate) <= 120:
                matrix = candidate
    if matrix and _is_placeholder(matrix):
        matrix = None
    if not base.get("sample_type") and matrix and normalize_text(matrix).startswith("agua"):
        # La matriz describe el tipo de muestra cuando el informe no trae una
        # etiqueta específica; se copia el texto del documento, sin inventarlo.
        base["sample_type"] = matrix[:160]
    report_date = _parse_spanish_date(
        _line_value(
            text,
            (
                "fecha de emision",
                "fecha de emisión",
                "fecha emision informe",
                "fecha emisión informe",
                "fecha de emisión del informe",
                "fecha de informe",
                "fecha de expedicion",
                "fecha de expedición",
            ),
            80,
            look_ahead=4,
        )
    )
    # Algunos informes escriben la fecha de emisión dentro de una frase
    # («Lima, 17 de Noviembre del 2014» o «Li.17.11.2014»). Se usa como
    # respaldo sólo cuando no hay una etiqueta explícita; nunca se toma una
    # fecha de muestreo.
    if report_date is None:
        lima_date = re.search(
            r"(?i)\b(?:lima|li\.)\s*[,.]?\s*(\d{1,2}[./-]\d{1,2}[./-]\d{4})",
            text or "",
        )
        if lima_date:
            report_date = _parse_spanish_date(lima_date.group(1))
    if report_date is None:
        # Valor encima de la etiqueta (LIM): se revisan sólo las líneas
        # inmediatamente anteriores.
        report_date = _date_before_label(
            text,
            (
                "fecha emision informe",
                "fecha emisión informe",
                "fecha de emisión del informe",
            ),
        )
    analysis_date = base.get("analysis_date") or _parse_spanish_date(
        _line_value(
            text,
            (
                "fecha de análisis",
                "fecha de analisis",
                "fecha de ensayo",
                "fecha de ejecución",
                "fecha de ejecucion",
                "fecha de procesamiento",
            ),
            80,
            look_ahead=4,
        )
    )
    notes = _first_value(text, ("observacion", "observación", "nota", "condicion de las muestras"), 300)
    base.update(
        {
            "report_date": report_date,
            "analysis_date": analysis_date,
            "matrix": matrix,
            "notes": notes,
        }
    )
    return base
