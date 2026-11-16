"""Construcción de resultados de laboratorio a partir de datos ingresados.

Se comparte entre el registro/edición de informes y el análisis manual para
garantizar que ambos usen exactamente la misma normalización y validación.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import LaboratoryReport, Parameter, ReportResult
from ..schemas import ReportResultInput
from .normalizer import infer_basis, normalize_parameter, normalize_unit, parse_value
from .parsers import load_catalog


def make_result(
    db: Session,
    item: ReportResultInput,
    index: int,
    catalog: list[tuple[str, list[str], str | None]],
    parameter_map: dict[str, Parameter],
) -> ReportResult:
    normalized = normalize_parameter(item.parameter_name or item.raw_parameter, catalog)
    parsed = parse_value(item.value_text)
    numeric = item.value_numeric if item.value_numeric is not None else parsed.numeric
    qualifier = item.qualifier or parsed.qualifier
    unit = normalize_unit(item.unit) if item.unit else None
    if unit == "—" and numeric is not None:
        unit = None
    basis = item.basis or infer_basis(item.raw_parameter or item.parameter_name or "", unit)
    parameter = parameter_map.get(normalized.parameter_key)

    notes: list[str] = []
    if item.notes:
        notes.append(item.notes)
    review = bool(item.review_required or normalized.review_required)
    if not normalized.matched:
        notes.append("Parámetro no reconocido en el catálogo; requiere revisión.")
    if numeric is None and not (parsed.is_absence or parsed.is_presence or parsed.qualitative):
        notes.append("No se pudo interpretar un valor numérico o cualitativo.")
        review = True
    if not unit and numeric is not None:
        notes.append("El resultado no indica unidad.")
        review = True

    value_text = item.value_text
    if value_text is None and numeric is not None:
        value_text = str(numeric)

    return ReportResult(
        parameter_id=parameter.id if parameter else None,
        raw_parameter=item.raw_parameter.strip(),
        parameter_name=normalized.canonical_name,
        parameter_key=normalized.parameter_key,
        value_text=value_text,
        value_numeric=numeric,
        qualifier=qualifier,
        unit=unit,
        basis=basis,
        method=item.method,
        raw_value=item.raw_value or item.value_text,
        page=item.page,
        row_order=index,
        review_required=review,
        notes="; ".join(dict.fromkeys(notes)) or None,
    )


def add_results(
    db: Session,
    report: LaboratoryReport,
    items: list[ReportResultInput],
) -> None:
    catalog = load_catalog(db)
    parameter_map = {parameter.parameter_key: parameter for parameter in db.query(Parameter).all()}
    for index, item in enumerate(items):
        report.results.append(make_result(db, item, index, catalog, parameter_map))
