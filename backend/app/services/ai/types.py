"""Estructuras internas del motor de análisis inteligente."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class RawItem:
    """Resultado tal como fue localizado en el documento, sin interpretar."""

    raw_parameter: str
    value_text: str | None = None
    unit_raw: str | None = None
    method: str | None = None
    raw_value: str | None = None
    page: int | None = None
    location: str | None = None
    table_index: int | None = None
    row_index: int | None = None
    column_index: int | None = None
    sample_code: str | None = None
    detection_limit: str | None = None
    # Código interno del parámetro en el informe (por ejemplo ``SM13`` o
    # ``FQ03``). Se conserva para trazabilidad y no se confunde con el nombre.
    parameter_code: str | None = None
    # Encabezado de la columna que contenía el nombre del parámetro (tablas
    # anchas) y encabezados por rol (tablas largas). Se usan para aprender
    # plantillas de informes sin memorizar valores.
    column_header: str | None = None
    column_headers: dict[str, str] = field(default_factory=dict)
    section: str | None = None
    # True cuando la unidad se separó del texto del resultado porque la celda
    # de unidad estaba vacía; se conserva para mostrarlo en la vista previa.
    unit_detected_from_value: bool = False
    # Informe al que pertenece el resultado cuando el PDF contiene varios
    # informes independientes. Evita mezclar muestras con el mismo código.
    report_key: str | None = None
    report_number: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_parameter": self.raw_parameter,
            "value_text": self.value_text,
            "unit_raw": self.unit_raw,
            "method": self.method,
            "raw_value": self.raw_value,
            "page": self.page,
            "location": self.location,
            "table_index": self.table_index,
            "row_index": self.row_index,
            "column_index": self.column_index,
            "sample_code": self.sample_code,
            "detection_limit": self.detection_limit,
            "parameter_code": self.parameter_code,
            "column_header": self.column_header,
            "column_headers": dict(self.column_headers or {}),
            "section": self.section,
            "unit_detected_from_value": self.unit_detected_from_value,
            "report_key": self.report_key,
            "report_number": self.report_number,
        }


@dataclass
class DocumentContent:
    filename: str
    file_type: str
    text: str = ""
    items: list[RawItem] = field(default_factory=list)
    pages: int = 0
    pages_processed: int = 0
    tables: int = 0
    ocr_used: bool = False
    ocr_engine: str | None = None
    layout: str = "desconocido"
    extraction_seconds: float = 0.0
    size_bytes: int = 0
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    # ok | parcial | sin_resultados | error. Un documento nunca se descarta
    # en silencio: el motivo queda en ``failure_reason`` y en ``diagnostics``.
    status: str = "ok"
    failure_reason: str | None = None
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    reports: list[dict[str, Any]] = field(default_factory=list)
    methods: list[str] = field(default_factory=list)

    def document_info(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "file_type": self.file_type,
            "pages": self.pages,
            "pages_processed": self.pages_processed or self.pages,
            "text_chars": len(self.text or ""),
            "text_preview": (self.text or "")[:800],
            "tables": self.tables,
            "parameters_found": len(self.items),
            "ocr_used": self.ocr_used,
            "ocr_engine": self.ocr_engine,
            "layout": self.layout,
            "methods": list(dict.fromkeys(self.methods)),
            "extraction_seconds": round(self.extraction_seconds, 3),
            "size_bytes": self.size_bytes,
            "status": self.status,
            "failure_reason": self.failure_reason,
            "diagnostics": list(self.diagnostics),
            "reports": list(self.reports),
        }


@dataclass
class MatchResult:
    matched: bool
    canonical_name: str
    parameter_key: str
    confidence: float
    method: str
    review_required: bool = False
    alternatives: list[dict[str, Any]] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)


@dataclass
class ExtractionBundle:
    document: DocumentContent
    metadata: dict[str, Any]
    items: list[dict[str, Any]]
    warnings: list[str]
    stats: dict[str, Any]
    suggestions: dict[str, Any]
    confidence: float
    needs_review: bool
    provider: str = "deterministico"
