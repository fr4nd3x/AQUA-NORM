"""Extracción de resultados desde informes de laboratorio.

Soporta CSV, XLSX y PDF. La extracción automática nunca completa datos que no
estén presentes en el archivo: cuando un valor, unidad o nombre de parámetro no
puede interpretarse con seguridad, la fila se marca para revisión humana.
"""

from __future__ import annotations

import csv
import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

import pdfplumber
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Parameter
from ..schemas import ReportResultInput
from .normalizer import (
    infer_basis,
    normalize_parameter,
    normalize_text,
    normalize_unit,
    parse_value,
    unit_dimension,
)

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xlsm", ".pdf"}
MAX_ROWS = 5000


# ---------------------------------------------------------------------------
# Estructuras
# ---------------------------------------------------------------------------
@dataclass
class ParsedRow:
    raw_parameter: str
    value_text: str | None = None
    unit: str | None = None
    method: str | None = None
    raw_value: str | None = None
    page: int | None = None
    notes: str | None = None
    review_required: bool = False
    normalized_name: str | None = None
    parameter_key: str | None = None
    basis: str | None = None
    value_numeric: float | None = None
    qualifier: str | None = None
    confidence: float = 0.0


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    sample_code: str | None = None
    report_name: str | None = None
    laboratory: str | None = None
    report_number: str | None = None
    sample_type: str | None = None
    sample_origin: str | None = None
    applicant: str | None = None
    project: str | None = None
    sampling_time: str | None = None
    sample_date: date | None = None
    received_date: date | None = None
    analysis_date: date | None = None
    reference_document: str | None = None
    responsible: str | None = None
    detected_text_preview: str | None = None
    file_type: str = "manual"


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------
_PARAM_HEADERS = (
    "parametro",
    "parametros",
    "ensayo",
    "analisis",
    "analisis realizado",
    "determinacion",
    "descripcion",
    "prueba",
    "nombre del parametro",
    "nombre del ensayo",
    "item",
)
_VALUE_HEADERS = (
    "resultado",
    "resultado obtenido",
    "valor",
    "valor obtenido",
    "valor encontrado",
    "concentracion",
    "medida",
    "lectura",
    "cuantificacion",
)
_UNIT_HEADERS = ("unidad", "unidades", "unidad de medida", "u.m", "um", "expresion")
_METHOD_HEADERS = ("metodo", "metodo de ensayo", "tecnica", "procedimiento", "metodologia")
_RAW_HEADERS = ("valor crudo", "raw", "resultado crudo", "lectura cruda", "valor medido")
_QUALIFIER_HEADERS = ("calificador", "cualificador", "signo", "condicion del valor")
_LIMIT_HEADERS = ("lmp", "limite", "limite maximo", "limite minimo", "valor maximo", "referencia")

_METADATA_WORDS = (
    "fecha",
    "pagina",
    "page",
    "informe",
    "reporte",
    "laboratorio",
    "metodo",
    "norma",
    "limite",
    "resultado",
    "unidad",
    "cliente",
    "muestra",
    "solicitud",
    "cadena de custodia",
)

_KNOWN_UNIT_PATTERN = re.compile(
    r"(?i)(?:mg\s*(?:NO3-N|NO2-N|NO3|NO2|NH3|N|CaCO3)?\s*/\s*[Ll]|"
    r"µg\s*/\s*[Ll]|ug\s*/\s*[Ll]|ng\s*/\s*[Ll]|g\s*/\s*[Ll]|"
    r"mg\s*/\s*kg|µg\s*/\s*kg|"
    r"NMP\s*/\s*100\s*m[lL]|UFC\s*/\s*(?:100\s*m[lL]|m[lL])|"
    r"UNT|UCV|µS\s*/\s*cm|uS\s*/\s*cm|mS\s*/\s*cm|µmho\s*/\s*cm|"
    r"Bq\s*/\s*[Ll]|mSv\s*/\s*a[ñn]o|"
    r"Unidad(?:es)?\s+de\s+pH|pH|°\s*C|"
    r"N[°º]\s*(?:org|organismo)s?\s*/\s*[Ll]|Huevo\s*/\s*[Ll]|"
    r"Presencia\s*/\s*100\s*m[lL])\s*$"
)


def _cell_to_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return ("%.10g" % value).replace(".", ".")
    return str(value).strip()


def _clean_parameter(value: str) -> str:
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    text = re.sub(r"^\s*(?:\d{1,3}[.)\-]|[•·*\-])\s+", "", text)
    text = text.strip(" :;|")
    return text


def _split_parameter_value(text: str) -> tuple[str, str | None]:
    """Separa 'pH: 7.2' o 'Nitratos = 12 mg/L' en parámetro y valor."""
    match = re.match(r"^(.{2,120}?)\s*[:=]\s*([<>≤≥]?\s*[\d.,]+.*)$", text)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return text, None


def _split_value_unit(text: str) -> tuple[str, str | None]:
    """Extrae una unidad reconocible al final de la celda de resultado."""
    if not text:
        return text, None
    match = _KNOWN_UNIT_PATTERN.search(text)
    if not match:
        return text, None
    unit = text[match.start() :].strip()
    value = text[: match.start()].strip(" ,;")
    if not value:
        return text, None
    return value, unit


def _looks_like_number(value: str | None) -> bool:
    if not value:
        return False
    parsed = parse_value(value)
    return parsed.numeric is not None or parsed.is_absence or parsed.is_presence


def _is_header_word(text: str) -> bool:
    normalized = normalize_text(text)
    return (
        normalized in _PARAM_HEADERS
        or normalized in _VALUE_HEADERS
        or normalized in _UNIT_HEADERS
        or normalized in _METHOD_HEADERS
    )


# ---------------------------------------------------------------------------
# Detección de columnas
# ---------------------------------------------------------------------------
def _find_header(matrix: list[list[str]]) -> int | None:
    for index, row in enumerate(matrix[:40]):
        cells = [normalize_text(cell) for cell in row if str(cell).strip()]
        if not cells:
            continue
        has_parameter = any(
            any(word in cell for word in _PARAM_HEADERS) for cell in cells
        )
        has_value = any(any(word in cell for word in _VALUE_HEADERS) for cell in cells)
        if has_parameter and (has_value or len(cells) >= 3):
            return index
    return None


def _detect_columns(header: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for index, cell in enumerate(header):
        text = normalize_text(cell)
        if not text:
            continue
        if "parameter" not in mapping and any(word in text for word in _PARAM_HEADERS):
            mapping["parameter"] = index
        elif "unit" not in mapping and any(word in text for word in _UNIT_HEADERS):
            mapping["unit"] = index
        elif "method" not in mapping and any(word in text for word in _METHOD_HEADERS):
            mapping["method"] = index
        elif "raw" not in mapping and any(word in text for word in _RAW_HEADERS):
            mapping["raw"] = index
        elif "qualifier" not in mapping and any(word in text for word in _QUALIFIER_HEADERS):
            mapping["qualifier"] = index
        elif "value" not in mapping and any(word in text for word in _VALUE_HEADERS):
            mapping["value"] = index
        elif "limit" not in mapping and any(word in text for word in _LIMIT_HEADERS):
            mapping["limit"] = index

    # La columna de valor no debe confundirse con la de límite normativo.
    if "parameter" not in mapping:
        mapping["parameter"] = 0
    if "value" not in mapping:
        candidates = [i for i in range(len(header)) if i != mapping["parameter"]]
        mapping["value"] = candidates[0] if candidates else 1
    if "unit" not in mapping:
        for i in range(len(header)):
            if i not in mapping.values() and i != mapping.get("limit"):
                mapping["unit"] = i
                break
    return mapping


# ---------------------------------------------------------------------------
# Conversión de matrices a filas
# ---------------------------------------------------------------------------
def _rows_from_matrix(
    matrix: list[list[str]],
    header_index: int | None,
    page: int | None = None,
) -> list[ParsedRow]:
    rows: list[ParsedRow] = []
    if not matrix:
        return rows

    if header_index is None:
        columns = {"parameter": 0, "value": 1, "unit": 2}
        data = matrix
    else:
        columns = _detect_columns(matrix[header_index])
        data = matrix[header_index + 1 :]

    for row in data:
        if not row:
            continue
        cells = list(row) + [""] * 8

        parameter = _clean_parameter(cells[columns.get("parameter", 0)])
        value = cells[columns.get("value", 1)].strip() if columns.get("value", 1) < len(cells) else ""
        unit = cells[columns.get("unit", 2)].strip() if "unit" in columns and columns["unit"] < len(cells) else ""
        method = cells[columns["method"]].strip() if "method" in columns and columns["method"] < len(cells) else ""
        raw_value = cells[columns["raw"]].strip() if "raw" in columns and columns["raw"] < len(cells) else ""

        if not parameter and not value:
            continue
        if not parameter:
            continue
        if _is_header_word(parameter):
            continue

        # Algunas tablas ponen "pH: 7.2" en una sola celda.
        inline_value: str | None = None
        if not value:
            parameter, inline_value = _split_parameter_value(parameter)
        if inline_value and not value:
            value = inline_value

        # Separar unidad embebida en el resultado.
        value, embedded_unit = _split_value_unit(value)
        if embedded_unit and not unit:
            unit = embedded_unit

        parameter = _clean_parameter(parameter)
        if not parameter or len(normalize_text(parameter)) < 2:
            continue

        notes = None
        review = False
        if not value:
            notes = "La fila no contiene un resultado."
            review = True
        elif not _looks_like_number(value):
            notes = "No se pudo interpretar el resultado como un valor numérico o cualitativo."
            review = True

        if not unit and not re.search(r"(?i)(olor|sabor|material flotante|aceptable|ausencia|presencia)", parameter):
            review = True
            notes = (notes + " " if notes else "") + "La fila no indica unidad."

        rows.append(
            ParsedRow(
                raw_parameter=parameter,
                value_text=value or None,
                unit=unit or None,
                method=method or None,
                raw_value=raw_value or value or None,
                page=page,
                notes=notes,
                review_required=review,
            )
        )
        if len(rows) >= MAX_ROWS:
            break
    return rows


# ---------------------------------------------------------------------------
# Lectores por formato
# ---------------------------------------------------------------------------
def _decode_bytes(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def _read_csv(path: Path) -> tuple[list[ParsedRow], list[str], str]:
    raw = path.read_bytes()
    text = _decode_bytes(raw)
    sample = text[:8192]
    delimiter = ","
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        counts = {candidate: sample.count(candidate) for candidate in (",", ";", "\t", "|")}
        delimiter = max(counts, key=counts.get) if any(counts.values()) else ","

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    matrix = [[_cell_to_text(cell).strip() for cell in row] for row in reader]
    matrix = [row for row in matrix if any(cell for cell in row)]
    header_index = _find_header(matrix)
    warnings: list[str] = []
    if header_index is None:
        warnings.append(
            "No se detectó una fila de encabezados. Se asumió el orden: parámetro, resultado, unidad."
        )
    rows = _rows_from_matrix(matrix, header_index)
    return rows, warnings, text


def _read_xlsx(path: Path) -> tuple[list[ParsedRow], list[str], str]:
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    text_parts: list[str] = []
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in workbook.worksheets:
            matrix: list[list[str]] = []
            for index, row in enumerate(sheet.iter_rows(values_only=True)):
                if index >= MAX_ROWS:
                    warnings.append(f"La hoja «{sheet.title}» supera {MAX_ROWS} filas; se truncó.")
                    break
                matrix.append([_cell_to_text(cell) for cell in row])
            matrix = [row for row in matrix if any(cell for cell in row)]
            if not matrix:
                continue
            # Conservar también el texto de las primeras filas para poder
            # extraer metadatos (código de muestra, laboratorio, fechas).
            text_parts.extend(
                " ".join(cell for cell in row if cell)
                for row in matrix[:40]
            )
            header_index = _find_header(matrix)
            sheet_rows = _rows_from_matrix(matrix, header_index)
            if sheet_rows:
                rows.extend(sheet_rows)
                text_parts.append(f"Hoja: {sheet.title}")
                if header_index is None:
                    warnings.append(
                        f"La hoja «{sheet.title}» no tenía encabezados reconocibles; "
                        "se asumió el orden parámetro, resultado, unidad."
                    )
    finally:
        workbook.close()
    return rows, warnings, "\n".join(text_parts)


def _parse_text_line(line: str) -> ParsedRow | None:
    text = re.sub(r"\s+", " ", str(line or "")).strip()
    if len(text) < 4:
        return None
    normalized = normalize_text(text)
    if any(word in normalized for word in _METADATA_WORDS):
        # No descartar parámetros reales que contengan "muestra" u otra
        # palabra clave: sólo se descartan líneas sin un valor reconocible.
        if not re.search(r"\d", text):
            return None

    # Formato "Parámetro: valor unidad" o "Parámetro = valor unidad".
    match = re.match(
        r"^(?P<parameter>[A-Za-zÁÉÍÓÚÜÑáéíóúüñµμ°0-9 ,.()/%+\-]{2,120}?)\s*[:=]\s*"
        r"(?P<value>[<>≤≥]?\s*[\d.,]+(?:[x×]\s*10\^?[+-]?\d+)?|[A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]+)\s*"
        r"(?P<unit>[^\s].*)?$",
        text,
    )
    if not match:
        # Formato de tabla con columnas separadas por dos o más espacios.
        match = re.match(
            r"^(?P<parameter>[A-Za-zÁÉÍÓÚÜÑáéíóúüñµμ°0-9 ,.()/%+\-]{2,120}?)\s{2,}"
            r"(?P<value>[<>≤≥]?\s*[\d.,]+(?:[x×]\s*10\^?[+-]?\d+)?|[A-Za-zÁÉÍÓÚÜÑáéíóúüñ ]+)\s*"
            r"(?P<unit>[^\s].*)?$",
            text,
        )
    if not match:
        return None

    parameter = _clean_parameter(match.group("parameter"))
    value = (match.group("value") or "").strip()
    unit = (match.group("unit") or "").strip()

    if not parameter or len(normalize_text(parameter)) < 3:
        return None
    if normalize_text(parameter) in _METADATA_WORDS:
        return None
    if not _looks_like_number(value):
        return None
    if unit and not _KNOWN_UNIT_PATTERN.search(unit):
        # Si la unidad no es reconocible, no se inventa: se conserva el texto
        # sólo cuando parece una unidad corta (mg/L, NTU, etc.).
        if len(unit) > 30 or re.search(r"\d{4}", unit):
            unit = ""

    return ParsedRow(
        raw_parameter=parameter,
        value_text=value,
        unit=unit or None,
        raw_value=value,
        review_required=not bool(unit),
        notes=None if unit else "La fila no indica unidad.",
    )


def _read_pdf(path: Path) -> tuple[list[ParsedRow], list[str], str]:
    rows: list[ParsedRow] = []
    warnings: list[str] = []
    text_parts: list[str] = []
    used_text_fallback = False
    with pdfplumber.open(path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            page_text = page.extract_text() or ""
            text_parts.append(page_text)
            page_rows: list[ParsedRow] = []
            try:
                tables = page.extract_tables() or []
            except Exception:  # noqa: BLE001 - pdfplumber puede fallar en tablas complejas
                tables = []
            for table in tables:
                matrix = [[_cell_to_text(cell).strip() for cell in row] for row in table]
                matrix = [row for row in matrix if any(cell for cell in row)]
                if not matrix:
                    continue
                header_index = _find_header(matrix)
                page_rows.extend(_rows_from_matrix(matrix, header_index, page=page_number))
            if not page_rows:
                for line in page_text.splitlines():
                    parsed = _parse_text_line(line)
                    if parsed:
                        parsed.page = page_number
                        page_rows.append(parsed)
                if page_rows:
                    used_text_fallback = True
            rows.extend(page_rows)

    if used_text_fallback:
        warnings.append(
            "El PDF no contenía tablas legibles en todas sus páginas; se aplicó extracción "
            "por texto. Revise especialmente nombres, unidades y valores."
        )
    if not rows:
        warnings.append(
            "No se pudieron extraer resultados del PDF. Puede deberse a un documento escaneado; "
            "cargue los resultados manualmente o use un PDF con texto seleccionable."
        )
    return rows, warnings, "\n".join(text_parts)


# ---------------------------------------------------------------------------
# Metadatos
# ---------------------------------------------------------------------------
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y", "%m/%d/%Y")

# Meses en español usados por los informes peruanos («11 de Noviembre de
# 2014», «17 de Noviembre del 2014»). Se normaliza a minúsculas y sin tilde
# antes de buscar, para aceptar «Setiembre» y variantes con o sin acento.
_MONTHS_ES = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    text = str(value)
    # Fecha numérica: se toleran conectores («a», «de», «del») alrededor.
    cleaned = re.sub(r"(?i)\b(?:a|al|de|del)\b", " ", text)
    match = re.search(r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}", cleaned)
    if match:
        candidate = match.group(0)
        for fmt in _DATE_FORMATS:
            try:
                return datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
    # Fecha escrita en español, con o sin «de»/«del».
    match = re.search(
        r"(?i)\b(\d{1,2})\s*(?:de|del|de\s+el)?\s*"
        r"([a-záéíóúüñ]{3,})\s*(?:de|del|de\s+el)?\s*(\d{4})\b",
        text,
    )
    if match:
        month = _MONTHS_ES.get(normalize_text(match.group(2)))
        if month:
            try:
                return date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                return None
    return None


def _is_placeholder(value: str | None) -> bool:
    """True para rellenos que no aportan información («---», «N/A»)."""
    text = normalize_text(value)
    if not text:
        return True
    compact = re.sub(r"[\s._\-—–/]+", "", text)
    if not compact:
        return True
    return compact in {
        "na",
        "noaplica",
        "sindato",
        "nodisponible",
        "none",
        "null",
        "vacio",
    }


def _looks_like_label_line(value: str) -> bool:
    """True si la línea es una etiqueta sin valor (termina en dos puntos)."""
    line = str(value or "").strip()
    if not line:
        return True
    if line.endswith(":"):
        return True
    if re.match(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][^:]{1,45}:\s*$", line):
        return True
    return normalize_text(line) in _METADATA_WORDS


def _line_value(
    text: str,
    labels: Iterable[str],
    max_length: int = 160,
    look_ahead: int = 0,
    skip_labels: bool = True,
) -> str | None:
    """Valor de una etiqueta, en la misma línea o en las líneas siguientes.

    Muchos informes digitales (LIM, CERTIMIN) apilan la etiqueta y el valor en
    líneas distintas. ``look_ahead`` permite recuperar el valor sin cruzar a
    otra sección: se detiene en la primera línea que también sea una etiqueta
    y, opcionalmente, la salta para bloques de etiquetas apiladas.
    """
    lines = (text or "").splitlines()
    for label in labels:
        escaped = re.escape(label)
        # Se exige un separador explícito o dos espacios para la misma línea.
        # Así «Código de Validación: …» no se confunde con «Código de muestra».
        separator = r"[ \t]*(?:[:;,\-]|[ \t]{2,})[ \t]*"
        if " " in label.strip():
            # Etiquetas de varias palabras también admiten un solo espacio.
            separator = r"(?:[ \t]*(?:[:;,\-]|[ \t]{2,})[ \t]*|[ \t]+)"
        pattern = re.compile(
            rf"(?im)^[ \t]*{escaped}(?:{separator}|[ \t]*$)([^\n]{{2,{max_length}}})"
        )
        for line in lines:
            match = pattern.search(line)
            if not match:
                continue
            value = re.split(r"\s{2,}|\s*\|\s*", match.group(1).strip())[0].strip(" :;.,-")
            if value and not _is_placeholder(value) and normalize_text(value) not in _METADATA_WORDS:
                return value
        if not look_ahead:
            continue
        label_pattern = re.compile(
            rf"(?i)^[ \t]*{escaped}[ \t]*(?:[:;,\-]|[ \t]{2,})?[ \t]*$"
        )
        for index, raw in enumerate(lines):
            if not label_pattern.match(raw):
                continue
            for following in lines[index + 1 : index + 1 + look_ahead]:
                raw_candidate = re.sub(r"\s+", " ", following).strip()
                if not raw_candidate:
                    continue
                if _looks_like_label_line(raw_candidate):
                    if skip_labels:
                        continue
                    break
                candidate = raw_candidate.strip(" :;.,-")
                if _is_placeholder(candidate) or normalize_text(candidate) in _METADATA_WORDS:
                    break
                return candidate[:max_length]
            break
    return None


def _whole_line_value(text: str, labels: Iterable[str], max_length: int = 220) -> str | None:
    """Devuelve una línea completa que empieza con la etiqueta.

    Los encabezados de laboratorio suelen ser líneas sueltas sin dos puntos
    («LABORATORIO DE INVESTIGACIÓN DEL AGUA»). ``_line_value`` devolvería sólo
    la parte posterior a la etiqueta y perdería el nombre del laboratorio.
    """
    for label in labels:
        pattern = re.compile(
            rf"(?im)^\s*({re.escape(label)}[^\n]{{0,{max_length}}})\s*$"
        )
        match = pattern.search(text)
        if not match:
            continue
        line = re.sub(r"\s+", " ", match.group(1)).strip(" :;.,-")
        if ":" in line:
            tail = line.split(":", 1)[1].strip(" :;.,-")
            if tail and normalize_text(tail) not in _METADATA_WORDS:
                return tail
        if line and normalize_text(line) not in _METADATA_WORDS:
            return line
    return None


def _looks_like_field_start(line: str) -> bool:
    """True si la línea inicia un nuevo campo o una sección del informe.

    Se usa para cortar un valor repartido en varias líneas (por ejemplo, el
    proyecto de la UNI ocupa cuatro líneas antes de «Tipo de muestra»).
    """
    candidate = str(line or "").strip()
    if not candidate:
        return True
    if _is_placeholder(candidate):
        return True
    if re.match(r"^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ][^:]{1,45}:\s*\S", candidate):
        return True
    normalized = normalize_text(candidate)
    if normalized in _METADATA_WORDS:
        return True
    if normalized.startswith(
        (
            "resultados",
            "parametro",
            "parametros",
            "informe",
            "laboratorio",
            "universidad",
            "facultad",
            "solicitante",
            "proyecto",
            "tipo de muestra",
            "procedencia",
            "fecha de",
            "hora de",
            "documento de",
            "muestreo",
        )
    ):
        return True
    return False


def _multiline_value(
    text: str, labels: Iterable[str], max_length: int = 400
) -> str | None:
    """Extrae un valor que puede continuar en líneas siguientes.

    Sólo se acumulan líneas que no parezcan un campo nuevo ni un título de
    sección. El valor nunca se completa con texto de otra sección.
    """
    lines = (text or "").splitlines()
    for label in labels:
        pattern = re.compile(
            rf"(?i)^\s*{re.escape(label)}\s*(?:[:;,\-]\s*)?(.*)$"
        )
        for index, raw in enumerate(lines):
            line = re.sub(r"\s+", " ", raw).strip()
            match = pattern.match(line)
            if not match:
                continue
            inline = match.group(1).strip()
            has_separator = bool(
                re.match(rf"(?i)^[ \t]*{re.escape(label)}[ \t]*[:;,\-]", line)
            )
            # «Referencia» o «Jefe de Laboratorio» sin dos puntos son encabezados
            # de tabla o cargos, no valores: no se acumulan las filas siguientes.
            if not has_separator and not inline:
                continue
            parts = [inline]
            for following in lines[index + 1 : index + 8]:
                candidate = re.sub(r"\s+", " ", following).strip()
                if not candidate:
                    if any(parts):
                        break
                    continue
                if _looks_like_field_start(candidate):
                    break
                parts.append(candidate)
                if sum(len(part) for part in parts) >= max_length:
                    break
            value = re.sub(r"\s+", " ", " ".join(part for part in parts if part))
            value = value.strip(" :;.,-")
            if value and not _is_placeholder(value) and normalize_text(value) not in _METADATA_WORDS:
                return value[:max_length]
    return None


def _report_title_and_number(text: str) -> tuple[str | None, str | None]:
    """Separa el título del informe de su número.

    Ejemplo UNI: ``INFORME DE ANÁLISIS N*157/2014/LIA/FIA/UNI`` produce el
    título ``INFORME DE ANÁLISIS`` y el número ``157/2014/LIA/FIA/UNI``. El
    OCR puede devolver ``N°``, ``N*``, ``N.``, ``N[`` o ``N]`` en lugar del
    símbolo de número.
    """
    for index, raw in enumerate((text or "").splitlines()):
        line = re.sub(r"\s+", " ", raw).strip()
        if not re.match(r"(?i)^informe\b", line):
            continue
        number_match = re.search(
            r"(?i)\bn\s*[°º*:.\[\]()\-]?\s*([0-9A-Z][0-9A-Za-z./\-]{2,70})",
            line,
        )
        number = number_match.group(1).strip(" .,-") if number_match else None
        marker = re.search(r"(?i)\s*\bn\s*[°º*:.\[\]()\-]", line)
        if marker:
            title = line[: marker.start()].strip(" :;.,-")
        else:
            # «Informe de Análisis 395872/2024.0» o «INFORME DE ENSAYO
            # AG1609269»: el número sigue al título sin el símbolo «N°». Se
            # exige un código con 3+ dígitos (o con barra) para no confundir
            # una fecha o un año con el número de informe.
            code_match = re.search(
                r"\b([A-Z]{1,4}\d{3,}[0-9A-Za-z./\-]*|\d{5,}(?:[/.\-]\d{1,6}){0,4}"
                r"|\d{3,}(?:[/.\-]\d{1,6}){1,4})\b",
                line,
            )
            if code_match:
                number = code_match.group(1).strip(" .,-")
                title = line[: code_match.start()].strip(" :;.,-")
            else:
                title = line.strip(" :;.,-")
        if number is None:
            # El número puede estar en la línea siguiente («INFORME DE ENSAYO»
            # y «N° JUL1151-1.R23»).
            for following in (text or "").splitlines()[index + 1 : index + 4]:
                candidate = re.sub(r"\s+", " ", following).strip()
                if not candidate:
                    continue
                next_number = re.match(
                    r"(?i)^n\s*[°º*:.\[\]()\-]?\s*([0-9A-Z][0-9A-Za-z./\-]{2,70})$",
                    candidate,
                )
                if next_number:
                    number = next_number.group(1).strip(" .,-")
                break
        if len(title) < 4:
            title = None
        return title, number
    return None, None


def _extract_metadata(text: str, filename: str) -> dict:
    sample_code = _line_value(
        text,
        (
            "n° muestra",
            "nº muestra",
            "n. muestra",
            "nro. muestra",
            "nro muestra",
            "número de muestra",
            "numero de muestra",
            "código de muestra",
            "codigo de muestra",
            "código de la muestra",
            "sample id",
            "muestra n°",
            "muestra nº",
            "muestra n",
            "código",
            "codigo",
        ),
        80,
        look_ahead=2,
    )
    if sample_code:
        # «395872-1/2024.0 - Id: 1269648 - ANÁLISIS…»: sólo el código.
        sample_code = re.split(
            r"(?i)\s+[-–—]\s+(?:id|identificaci[oó]n|muestra|c[oó]digo|an[aá]lisis)\b",
            sample_code,
        )[0].strip(" :;.,-")
    title, title_number = _report_title_and_number(text)
    report_name = title or _line_value(
        text,
        (
            "informe de ensayo",
            "informe de laboratorio",
            "informe de análisis",
            "informe de analisis",
            "nombre del informe",
            "reporte",
        ),
        160,
    )
    report_number = _line_value(
        text,
        (
            "número de informe",
            "numero de informe",
            "n° de informe",
            "n° informe",
            "nº informe",
            "nro de informe",
            "nro. de informe",
            "código de informe",
            "codigo de informe",
            "número de reporte",
            "numero de reporte",
            "report no",
            "informe n°",
            "informe nº",
            "informe nro",
            "informe n",
        ),
        120,
        look_ahead=2,
    ) or title_number
    laboratory = _line_value(
        text,
        ("laboratorio de ensayo", "laboratorio", "entidad de ensayo", "razón social"),
        160,
    )
    if laboratory and re.search(
        r"(?i)acreditad|organismo de acreditaci|con registro|inacal", laboratory
    ):
        # «LABORATORIO DE ENSAYO ACREDITADO POR…» es una leyenda, no el nombre.
        laboratory = None
    # Encabezado sin dos puntos («LABORATORIO DE INVESTIGACIÓN DEL AGUA») o
    # con el nombre en la misma línea.
    laboratory_header = None
    for raw in (text or "").splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        match = re.match(
            r"(?i)^laboratorio(?:\s+de\s+(?:ensayo|investigaci[oó]n|an[aá]lisis|control|servicios|aguas?))?\s*:\s*(.+)$",
            line,
        )
        if match and match.group(1).strip(" :;.,-"):
            laboratory = match.group(1).strip(" :;.,-")
            laboratory_header = None
            break
        if (
            laboratory_header is None
            and re.match(r"(?i)^laboratorio\b", line)
            and len(line) >= 12
            and ":" not in line
            and not re.search(r"\d{4}", line)
            and not re.search(r"(?i)acreditad", line)
        ):
            laboratory_header = line.strip(" :;.,-")
    if laboratory_header and (
        not laboratory or laboratory_header.lower().endswith((laboratory or "").lower())
    ):
        laboratory = laboratory_header
    # Si el encabezado sólo dice «LABORATORIO DE ENSAYO ACREDITADO POR…», es
    # una leyenda de acreditación o una frase, se busca la razón social con
    # sufijo legal (S.A., S.A.C., E.I.R.L., S.R.L.) en el membrete.
    if (
        not laboratory
        or len(laboratory) > 70
        or re.search(
            r"(?i)acreditad|organismo de acreditaci[oó]n|declara|se reserva",
            laboratory or "",
        )
    ):
        legal = re.search(
            r"(?im)^[ \t]*([A-Z0-9][A-Z0-9 .,&'\-]{2,60}?"
            r"(?:S\.A\.C\.?|S\.A\.|S\.R\.L\.?|E\.I\.R\.L\.?|\bSAC\b|\bSRL\b|\bEIRL\b))"
            r"(?=\s|$|,)",
            text or "",
        )
        if legal:
            candidate = re.sub(r"\s+", " ", legal.group(1)).strip(" :;.,-")
            if 3 <= len(candidate) <= 160 and not _is_placeholder(candidate):
                laboratory = candidate
    sample_type = _line_value(
        text,
        ("tipo de muestra", "tipo de agua", "matriz", "tipo de matriz"),
        120,
        look_ahead=4,
        skip_labels=False,
    )
    if sample_type and re.fullmatch(r"[A-Z0-9][A-Z0-9./\-]{3,}", sample_type):
        # Un código de protocolo («IC-MON-016») no describe el tipo de muestra.
        agua = re.search(r"(?im)^[ \t]*(agua[^\n]{0,90}?)[ \t]*$", text or "")
        if agua:
            sample_type = agua.group(1).strip(" :;.,-")
    sample_origin = _line_value(
        text,
        (
            "procedencia de la muestra",
            "procedencia",
            "origen de la muestra",
            "lugar de muestreo",
            "punto de muestreo",
            "dirección de muestreo",
            "direccion de muestreo",
            "ubicación de la muestra",
            "ubicacion de la muestra",
        ),
        200,
        look_ahead=3,
    )
    if sample_origin and re.fullmatch(r"[A-Z0-9][A-Z0-9./\-]{2,}", sample_origin):
        # El punto de muestreo es útil, pero la dirección describe mejor la
        # procedencia. Se conserva el código si no hay una dirección legible.
        address = _line_value(
            text,
            ("dirección de muestreo", "direccion de muestreo", "lugar de muestreo"),
            200,
            look_ahead=2,
        )
        if address:
            sample_origin = f"{address} ({sample_origin})"[:200]
    applicant = _line_value(
        text,
        ("solicitante", "cliente", "usuario", "solicitado por", "entidad solicitante"),
        220,
        look_ahead=6,
    )
    if applicant:
        # «CLIENTE: Razón Social : Municipalidad…»: se conserva sólo el nombre.
        applicant = re.sub(
            r"(?i)^(?:raz[oó]n social|cliente|solicitante|empresa|usuario)\s*[:;]\s*",
            "",
            applicant,
        ).strip(" :;.,-") or applicant
    project = _multiline_value(text, ("proyecto", "obra", "estudio"), 400)
    sampling_time = _line_value(
        text,
        ("hora de muestreo", "hora de toma de muestra", "hora de la toma", "hora"),
        40,
        look_ahead=2,
    )
    if not sampling_time:
        # «Término de muestreo: 04-07-2024 12:45»: se conserva sólo la hora.
        term = _line_value(
            text,
            ("término de muestreo", "termino de muestreo", "fecha y hora de muestreo"),
            80,
            look_ahead=2,
        )
        if term:
            clock = re.search(r"\b(\d{1,2}:\d{2})\b", term)
            if clock:
                sampling_time = clock.group(1)
    if sampling_time and re.fullmatch(r"(?i)\d{1,2}[:.]\d{2}\s*[ap]\.?m\.?", sampling_time):
        sampling_time = sampling_time.rstrip(".") + "."
    sample_date = _parse_date(
        _line_value(
            text,
            (
                "fecha de muestreo",
                "fecha y hora de muestreo",
                "fecha de toma de muestra",
                "fecha de muestreo/hora",
                "término de muestreo",
                "termino de muestreo",
            ),
            80,
            look_ahead=3,
        )
    )
    received_date = _parse_date(
        _line_value(
            text,
            ("fecha de recepción", "fecha de recepcion", "fecha de ingreso"),
            80,
            look_ahead=3,
        )
    )
    analysis_date = _parse_date(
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
            look_ahead=3,
        )
    )
    reference_document = _multiline_value(
        text,
        (
            "documento de consulta",
            "documento de referencia",
            "norma de referencia",
            "referencia",
            "metodología",
            "metodologia",
        ),
        400,
    )
    responsible = _multiline_value(
        text,
        (
            "responsable del laboratorio",
            "responsable",
            "jefe de laboratorio",
            "jefe del laboratorio",
            "jefe ambiental",
            "analista responsable",
            "elaborado por",
            "firmado por",
        ),
        200,
    )
    if not responsible:
        # En las firmas el nombre suele estar encima del cargo
        # («Raquel Rosales Torres» / «Jefe de Laboratorio»). Se toma sólo una
        # línea que parezca un nombre; nunca se usa un título ni un código.
        role_pattern = re.compile(
            r"(?i)^[ \t]*(?:jefe(?:\s+(?:de|del))?\s+(?:laboratorio|ambiental)|"
            r"responsable(?:\s+(?:del\s+)?(?:laboratorio|t[eé]cnico))?)[ \t]*[:;,\-]?[ \t]*$"
        )
        lines = (text or "").splitlines()
        for index, raw in enumerate(lines):
            if not role_pattern.match(raw.strip()):
                continue
            for following in reversed(lines[max(0, index - 3) : index]):
                candidate = re.sub(r"\s+", " ", following).strip(" :;.,-")
                if not candidate or _looks_like_label_line(candidate):
                    continue
                if re.search(r"\d", candidate):
                    break
                words = candidate.split()
                if (
                    1 < len(words) <= 6
                    and all(
                        re.fullmatch(r"[A-ZÁÉÍÓÚÜÑ][A-Za-zÁÉÍÓÚÜÑáéíóúüñ.]*", word)
                        for word in words
                    )
                ):
                    responsible = candidate[:200]
                break
            if responsible:
                break

    stem = Path(filename).stem.replace("_", " ").strip()
    if not report_name:
        report_name = stem or "Informe de laboratorio"
    if not sample_code:
        sample_code = stem[:80] or "MUESTRA-SIN-CODIGO"
    return {
        "sample_code": sample_code,
        "report_name": report_name,
        "laboratory": laboratory,
        "report_number": report_number,
        "sample_type": sample_type,
        "sample_origin": sample_origin,
        "applicant": applicant,
        "project": project,
        "sampling_time": sampling_time,
        "sample_date": sample_date,
        "received_date": received_date,
        "analysis_date": analysis_date,
        "reference_document": reference_document,
        "responsible": responsible,
    }


# ---------------------------------------------------------------------------
# API pública
# ---------------------------------------------------------------------------
def load_catalog(db: Session) -> list[tuple[str, list[str], str | None]]:
    catalog: list[tuple[str, list[str], str | None]] = []
    for parameter in db.query(Parameter).order_by(Parameter.id).all():
        catalog.append((parameter.canonical_name, list(parameter.aliases or []), parameter.default_unit))
    return catalog


def save_upload(filename: str, content: bytes) -> tuple[str, Path]:
    original = Path(filename).name
    extension = Path(original).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Formato no soportado: {extension or 'sin extensión'}. "
            "Use PDF, XLSX, XLSM o CSV."
        )
    safe_name = re.sub(r"[^A-Za-z0-9._\-áéíóúÁÉÍÓÚñÑ ]+", "_", original).strip() or f"informe{extension}"
    token = uuid.uuid4().hex
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"{token}_{safe_name}"
    path.write_bytes(content)
    return token, path


def find_upload(token: str | None) -> Path | None:
    if not token or not re.fullmatch(r"[a-f0-9]{32}", token):
        return None
    upload_dir = Path(settings.upload_dir)
    if not upload_dir.exists():
        return None
    matches = sorted(upload_dir.glob(f"{token}_*"))
    return matches[0] if matches else None


def parse_file(path: Path, original_filename: str, catalog: list[tuple[str, list[str], str | None]]) -> ParseResult:
    extension = path.suffix.lower()
    if extension == ".csv":
        rows, warnings, text = _read_csv(path)
        file_type = "csv"
    elif extension in (".xlsx", ".xlsm"):
        rows, warnings, text = _read_xlsx(path)
        file_type = "xlsx"
    elif extension == ".pdf":
        rows, warnings, text = _read_pdf(path)
        file_type = "pdf"
    else:
        raise ValueError(f"Formato no soportado: {extension}")

    metadata = _extract_metadata(text, original_filename)
    preview = re.sub(r"[ \t]+", " ", text).strip()[:1200] or None

    result = ParseResult(
        rows=rows,
        warnings=warnings,
        detected_text_preview=preview,
        file_type=file_type,
        **metadata,
    )
    _apply_normalization(result, catalog)
    return result


def _apply_normalization(result: ParseResult, catalog: list[tuple[str, list[str], str | None]]) -> None:
    warnings = list(result.warnings)
    seen_warnings: set[str] = set()
    for index, row in enumerate(result.rows, start=1):
        normalized = normalize_parameter(row.raw_parameter, catalog)
        parsed = parse_value(row.value_text)
        unit = normalize_unit(row.unit) if row.unit else None
        basis = infer_basis(row.raw_parameter, unit)

        notes: list[str] = []
        if row.notes:
            notes.append(row.notes)

        if not normalized.matched:
            note = (
                f"No se reconoció el parámetro «{row.raw_parameter}»; se conserva el texto "
                "original y se marca para revisión."
            )
            if note not in seen_warnings:
                warnings.append(note)
                seen_warnings.add(note)
            notes.append("Parámetro no reconocido en el catálogo.")
        elif normalized.review_required:
            notes.append(
                f"Coincidencia aproximada con «{normalized.canonical_name}» "
                f"(confianza {normalized.confidence:.0%})."
            )

        if unit == "—" and parsed.numeric is not None:
            unit = None
            notes.append("La unidad informada no aplica a un resultado numérico.")

        if not unit and parsed.numeric is not None:
            note = f"La fila {index} no indica unidad; se marca para revisión."
            if note not in seen_warnings:
                warnings.append(note)
                seen_warnings.add(note)

        if unit and unit_dimension(unit) is None and normalize_unit(unit) not in ("—", "Unidad de pH"):
            note = f"La unidad «{unit}» no es reconocible; verifique su equivalencia."
            if note not in seen_warnings:
                warnings.append(note)
                seen_warnings.add(note)
            notes.append(note)

        if parsed.numeric is None and not (parsed.is_absence or parsed.is_presence or parsed.qualitative):
            notes.append("No se pudo interpretar un valor numérico o cualitativo.")

        row.unit = unit
        row.review_required = bool(row.review_required or normalized.review_required or notes)
        if notes:
            row.notes = "; ".join(dict.fromkeys(notes))

        row.normalized_name = normalized.canonical_name
        row.parameter_key = normalized.parameter_key
        row.basis = basis
        row.value_numeric = parsed.numeric
        row.qualifier = parsed.qualifier
        row.confidence = normalized.confidence

    result.warnings = warnings[:40]


def build_results(result: ParseResult) -> list[ReportResultInput]:
    outputs: list[ReportResultInput] = []
    for row in result.rows:
        outputs.append(
            ReportResultInput(
                raw_parameter=row.raw_parameter,
                parameter_name=row.normalized_name or row.raw_parameter,
                value_text=row.value_text,
                value_numeric=row.value_numeric,
                qualifier=row.qualifier,
                unit=row.unit,
                basis=row.basis,
                method=row.method,
                raw_value=row.raw_value,
                page=row.page,
                review_required=row.review_required,
                notes=row.notes,
            )
        )
    return outputs
