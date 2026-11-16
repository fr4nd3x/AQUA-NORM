"""Persistencia y confirmación de sesiones de análisis inteligente."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy.orm import Session, selectinload

from ...config import settings
from ...models import (
    AIExtraction,
    Analysis,
    LaboratoryReport,
    Normative,
    NormSubcategory,
    Parameter,
    ReportResult,
    User,
)
from ...schemas import (
    AIConfirmRequest,
    AIDocumentOut,
    AIExtractionOut,
    AIItemPayload,
    AIMetadata,
)
from ..audit import log_action
from ..comparison import run_comparison
from ..normalizer import (
    infer_basis,
    normalize_parameter,
    normalize_text,
    normalize_unit,
    parse_value,
    split_value_unit,
)
from ..parsers import load_catalog
from .document import SUPPORTED_AI_EXTENSIONS
from .types import ExtractionBundle
from .validation import _sample_type


class AIConfirmationError(ValueError):
    """Error controlado al confirmar una extracción."""


# ---------------------------------------------------------------------------
# Archivos y serialización
# ---------------------------------------------------------------------------
def save_ai_upload(filename: str, content: bytes) -> Path:
    original = Path(filename or "documento").name
    extension = Path(original).suffix.lower()
    if extension not in SUPPORTED_AI_EXTENSIONS:
        raise ValueError(
            f"Formato no soportado: {extension or 'sin extensión'}. "
            "Use PDF, XLSX, XLSM, CSV o una imagen (PNG, JPG, TIFF, BMP, WEBP)."
        )
    safe_name = re.sub(r"[^A-Za-z0-9._\-áéíóúÁÉÍÓÚñÑ ]+", "_", original).strip() or f"documento{extension}"
    token = uuid.uuid4().hex
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    path = upload_dir / f"ai_{token}_{safe_name}"
    path.write_bytes(content)
    return path


def _document_out(extraction: AIExtraction) -> AIDocumentOut:
    data = dict(extraction.document_json or {})
    data.setdefault("filename", extraction.filename)
    data.setdefault("file_type", extraction.file_type or "")
    allowed = set(AIDocumentOut.model_fields)
    return AIDocumentOut(**{key: value for key, value in data.items() if key in allowed})


def serialize_extraction(extraction: AIExtraction) -> AIExtractionOut:
    metadata = dict(extraction.metadata_json or {})
    metadata.setdefault("sample_code", "MUESTRA-SIN-CODIGO")
    metadata.setdefault("report_name", extraction.filename or "Informe de laboratorio")
    items: list[AIItemPayload] = []
    for raw in extraction.items_json or []:
        data = dict(raw)
        if not str(data.get("raw_parameter") or "").strip():
            data["raw_parameter"] = "Parámetro sin nombre"
        items.append(AIItemPayload(**data))
    return AIExtractionOut(
        id=extraction.id,
        filename=extraction.filename,
        file_type=extraction.file_type,
        status=extraction.status,
        provider=extraction.provider,
        ocr_used=bool(extraction.ocr_used),
        confidence=float(extraction.confidence or 0.0),
        needs_review=bool(extraction.needs_review),
        report_id=extraction.report_id,
        analysis_id=extraction.analysis_id,
        created_at=extraction.created_at,
        updated_at=extraction.updated_at,
        document=_document_out(extraction),
        metadata=AIMetadata(**metadata),
        items=items,
        warnings=list(extraction.warnings_json or []),
        stats=dict(extraction.stats_json or {}),
        suggestions=dict(extraction.suggestions_json or {}),
    )


# ---------------------------------------------------------------------------
# Creación, consulta y edición
# ---------------------------------------------------------------------------
def create_extraction(
    db: Session,
    user: User,
    bundle: ExtractionBundle,
    path: Path,
    filename: str,
) -> AIExtraction:
    extraction = AIExtraction(
        created_by_id=user.id,
        source_file=str(path),
        filename=filename,
        file_type=bundle.document.file_type,
        status="revision" if bundle.needs_review else "extraido",
        provider=bundle.provider,
        ocr_used=bool(bundle.document.ocr_used),
        confidence=bundle.confidence,
        needs_review=bundle.needs_review,
        document_json=bundle.document.document_info(),
        metadata_json=bundle.metadata,
        items_json=bundle.items,
        warnings_json=bundle.warnings,
        stats_json=bundle.stats,
        suggestions_json=bundle.suggestions,
    )
    db.add(extraction)
    db.flush()
    log_action(
        db,
        user.id,
        "ai_extract",
        "ai_extraction",
        extraction.id,
        f"{filename} · {len(bundle.items)} resultado(s)",
    )
    db.commit()
    db.refresh(extraction)
    return extraction


def get_extraction(db: Session, extraction_id: int) -> AIExtraction | None:
    return (
        db.query(AIExtraction)
        .options(
            selectinload(AIExtraction.report),
            selectinload(AIExtraction.analysis),
        )
        .filter(AIExtraction.id == extraction_id)
        .first()
    )


def list_extractions(
    db: Session,
    user: User,
    search: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AIExtraction], int]:
    query = db.query(AIExtraction)
    if user.role != "admin":
        query = query.filter(AIExtraction.created_by_id == user.id)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(AIExtraction.filename.ilike(pattern))
    total = query.count()
    items = query.order_by(AIExtraction.created_at.desc()).offset(offset).limit(limit).all()
    return items, total


def _confidence(stats: dict[str, Any], needs_review: bool) -> float:
    if not stats.get("total_items"):
        return 0.0
    average = float(stats.get("average_confidence") or 0.0)
    matched = float(stats.get("matched_percentage") or 0.0) / 100.0
    score = (average * 0.7) + (matched * 0.3)
    if needs_review:
        score = min(score, 0.85)
    return round(max(0.0, min(1.0, score)), 3)


def _revalidate_item(
    item: dict[str, Any],
    catalog: list[tuple[str, list[str], str | None]],
) -> dict[str, Any]:
    data = dict(item)
    raw = str(data.get("raw_parameter") or "").strip() or "Parámetro sin nombre"
    data["raw_parameter"] = raw
    data["raw_value"] = data.get("raw_value") or data.get("value_text")
    name = str(data.get("parameter_name") or raw).strip() or raw
    normalized = normalize_parameter(name, catalog)
    if normalized.matched:
        data["parameter_name"] = normalized.canonical_name
        data["parameter_key"] = normalized.parameter_key
        data["matched"] = True
        data["match_method"] = data.get("match_method") or "normalizador"
        data["confidence"] = max(float(data.get("confidence") or 0.0), normalized.confidence)
    else:
        data["parameter_name"] = name
        # La clave se recalcula siempre: si el usuario cambió el nombre por uno
        # no reconocido, no debe conservarse la clave de la coincidencia anterior.
        data["parameter_key"] = normalized.parameter_key
        data["matched"] = False

    value_text = data.get("value_text")
    if (value_text is None or not str(value_text).strip()) and data.get("value_numeric") is not None:
        value_text = str(data["value_numeric"])
        data["value_text"] = value_text
    if not data.get("unit") and value_text:
        inline_value, inline_unit = split_value_unit(value_text)
        if inline_unit:
            data["value_text"] = inline_value
            value_text = inline_value
            data["unit"] = inline_unit
            data["unit_raw"] = data.get("unit_raw") or inline_unit
            data["unit_detected_from_value"] = True
            message = (
                f"La unidad «{inline_unit}» se detectó dentro del resultado y se separó "
                "para la comparación; el texto original se conserva en «Valor original»."
            )
            issues_hint = list(dict.fromkeys([*(data.get("issues") or []), message]))
            data["issues"] = issues_hint
    parsed = parse_value(value_text)
    if parsed.numeric is not None:
        data["value_numeric"] = parsed.numeric
    data["qualifier"] = parsed.qualifier or data.get("qualifier")
    data["uncertainty"] = parsed.uncertainty
    data["is_range"] = parsed.is_range
    data["range_min"] = parsed.range_min
    data["range_max"] = parsed.range_max

    unit = normalize_unit(data.get("unit")) if data.get("unit") else None
    if unit == "—" and parsed.numeric is not None:
        unit = None
    data["unit"] = unit
    data["basis"] = data.get("basis") or infer_basis(raw, unit)
    if not data.get("sample_type"):
        data["sample_type"] = _sample_type(data.get("sample_code"))

    issues = list(dict.fromkeys(data.get("issues") or []))
    if not normalized.matched:
        message = "No se reconoció el parámetro en el catálogo; se conserva el texto original."
        if message not in issues:
            issues.append(message)
    if value_text is None or not str(value_text).strip():
        message = "La fila no contiene un resultado; no se completa ningún valor."
        if message not in issues:
            issues.append(message)
    elif parsed.numeric is None and not parsed.is_range and not (parsed.is_absence or parsed.is_presence or parsed.qualitative):
        message = "No se pudo interpretar el resultado como valor numérico, intervalo o cualitativo."
        if message not in issues:
            issues.append(message)
    data["issues"] = issues
    confidence = float(data.get("confidence") or 0.0)
    data["review_required"] = bool(
        data.get("review_required") or issues or confidence < settings.ai_review_confidence
    )
    return data


def _collect_warnings(items: Iterable[dict[str, Any]]) -> list[str]:
    warnings: list[str] = []
    seen: set[str] = set()
    for item in items:
        label = item.get("parameter_name") or item.get("raw_parameter") or "Parámetro"
        for issue in item.get("issues") or []:
            message = f"{label}: {issue}"
            if message not in seen:
                warnings.append(message)
                seen.add(message)
    return warnings[:120]


def _refresh_extraction(
    extraction: AIExtraction,
    catalog: list[tuple[str, list[str], str | None]],
    items: list[dict[str, Any]],
    warnings: list[str] | None = None,
) -> None:
    items = [_revalidate_item(item, catalog) for item in items]
    extraction.items_json = items
    extraction.warnings_json = warnings if warnings is not None else _collect_warnings(items)
    recognized = sum(1 for item in items if item.get("matched"))
    review_count = sum(1 for item in items if item.get("review_required"))
    average = sum(float(item.get("confidence") or 0.0) for item in items) / len(items) if items else 0.0
    conflicts = sum(
        1 for item in items if any("más de un valor" in issue for issue in item.get("issues") or [])
    )
    stats = dict(extraction.stats_json or {})
    stats.update(
        {
            "total_items": len(items),
            "recognized": recognized,
            "unrecognized": len(items) - recognized,
            "needs_review": review_count,
            "conflicts": conflicts,
            "average_confidence": round(average, 3),
            "matched_percentage": round((recognized / len(items) * 100) if items else 0.0, 1),
            "samples": sorted({item.get("sample_code") for item in items if item.get("sample_code")}),
            "control_samples": sorted(
                {item.get("sample_code") for item in items if item.get("sample_type") == "control"}
            ),
            "environmental_samples": sorted(
                {
                    item.get("sample_code")
                    for item in items
                    if item.get("sample_type") != "control" and item.get("sample_code")
                }
            ),
            "categories": {
                "Reconocido": recognized,
                "Sin clasificar": len(items) - recognized,
            },
        }
    )
    extraction.stats_json = stats
    suggestions = dict(extraction.suggestions_json or {})
    suggestions["unrecognized_parameters"] = list(
        dict.fromkeys(
            item.get("raw_parameter")
            for item in items
            if not item.get("matched") and item.get("raw_parameter")
        )
    )[:80]
    suggestions["review_items"] = [
        {
            "id": item.get("id"),
            "parameter": item.get("parameter_name") or item.get("raw_parameter"),
            "page": item.get("page"),
            "issues": item.get("issues", []),
        }
        for item in items
        if item.get("review_required")
    ][:200]
    suggestions["samples"] = stats["samples"]
    suggestions["control_samples"] = stats.get("control_samples", [])
    suggestions["environmental_samples"] = stats.get("environmental_samples", [])
    extraction.suggestions_json = suggestions
    extraction.needs_review = bool(review_count or conflicts or not items)
    extraction.confidence = _confidence(stats, extraction.needs_review)
    if extraction.status != "confirmado":
        extraction.status = "revision" if extraction.needs_review else "extraido"


def update_extraction(
    db: Session,
    extraction: AIExtraction,
    payload: Any,
    user: User,
) -> AIExtraction:
    catalog = load_catalog(db)
    metadata = dict(extraction.metadata_json or {})
    if payload.metadata is not None:
        metadata.update(payload.metadata.model_dump(mode="json", exclude_unset=True))
        metadata["sample_code"] = str(metadata.get("sample_code") or "MUESTRA-SIN-CODIGO")[:160]
        metadata["report_name"] = str(metadata.get("report_name") or extraction.filename or "Informe")[:255]
        extraction.metadata_json = metadata
    if payload.items is not None:
        existing = {item.get("id"): item for item in extraction.items_json or []}
        merged: list[dict[str, Any]] = []
        for item in payload.items:
            incoming = item.model_dump(mode="json")
            base = dict(existing.get(incoming.get("id")) or {})
            base.update(incoming)
            merged.append(base)
        _refresh_extraction(extraction, catalog, merged)
    else:
        _refresh_extraction(extraction, catalog, list(extraction.items_json or []))
    log_action(db, user.id, "ai_update", "ai_extraction", extraction.id, extraction.filename)
    db.commit()
    db.refresh(extraction)
    return extraction


def delete_extraction(db: Session, extraction: AIExtraction, user: User) -> None:
    log_action(db, user.id, "ai_delete", "ai_extraction", extraction.id, extraction.filename)
    db.delete(extraction)
    db.commit()


# ---------------------------------------------------------------------------
# Confirmación y creación del informe
# ---------------------------------------------------------------------------
def _as_date(value: Any) -> date | None:
    if value is None or isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _metadata_for_confirmation(extraction: AIExtraction, payload: AIConfirmRequest) -> dict[str, Any]:
    metadata = dict(extraction.metadata_json or {})
    if payload.metadata is not None:
        metadata.update(payload.metadata.model_dump(mode="json", exclude_unset=True))
    metadata["sample_code"] = str(metadata.get("sample_code") or "MUESTRA-SIN-CODIGO")[:160]
    metadata["report_name"] = str(metadata.get("report_name") or extraction.filename or "Informe de laboratorio")[:255]
    return metadata


def _items_for_confirmation(
    extraction: AIExtraction,
    payload: AIConfirmRequest,
    catalog: list[tuple[str, list[str], str | None]],
    metadata: dict[str, Any],
) -> list[dict[str, Any]]:
    if payload.items is not None:
        existing = {item.get("id"): item for item in extraction.items_json or []}
        merged: list[dict[str, Any]] = []
        for item in payload.items:
            incoming = item.model_dump(mode="json")
            base = dict(existing.get(incoming.get("id")) or {})
            base.update(incoming)
            merged.append(base)
        source = merged
    else:
        source = list(extraction.items_json or [])
    items = [_revalidate_item(item, catalog) for item in source]
    for item in items:
        if not item.get("sample_code"):
            item["sample_code"] = metadata["sample_code"]
        if not item.get("sample_type"):
            item["sample_type"] = _sample_type(item.get("sample_code"))
    return items


def _make_result(
    item: dict[str, Any],
    index: int,
    catalog: list[tuple[str, list[str], str | None]],
    parameter_map: dict[str, Parameter],
    report_sample_code: str,
) -> ReportResult:
    name = item.get("parameter_name") or item.get("raw_parameter") or "Parámetro sin nombre"
    normalized = normalize_parameter(name, catalog)
    value_text = item.get("value_text")
    parsed = parse_value(value_text)
    numeric = parsed.numeric if parsed.numeric is not None else item.get("value_numeric")
    qualifier = parsed.qualifier or item.get("qualifier")
    unit = normalize_unit(item.get("unit")) if item.get("unit") else None
    if unit == "—" and numeric is not None:
        unit = None
    basis = item.get("basis") or infer_basis(item.get("raw_parameter") or name, unit)
    parameter = parameter_map.get(normalized.parameter_key)
    notes = list(dict.fromkeys([*(item.get("issues") or [])]))
    if item.get("notes"):
        notes.append(str(item["notes"]))
    if item.get("uncertainty"):
        notes.append(f"Incertidumbre declarada por el laboratorio: ± {item['uncertainty']}.")
    if item.get("location"):
        notes.append(f"Ubicación en el documento: {item['location']}.")
    item_sample = item.get("sample_code")
    if item_sample and item_sample != report_sample_code:
        notes.append(f"Muestra de origen: {item_sample}.")
    review = bool(item.get("review_required") or normalized.review_required)
    if not normalized.matched:
        notes.append("Parámetro no reconocido en el catálogo; requiere revisión.")
    if value_text is None and numeric is None:
        notes.append("El resultado no contiene un valor informado.")
        review = True
    if not unit and numeric is not None and normalize_text(normalized.canonical_name) != "ph":
        notes.append("El resultado no indica unidad.")
        review = True
    if value_text is None and numeric is not None:
        value_text = str(numeric)
    return ReportResult(
        parameter_id=parameter.id if parameter else None,
        raw_parameter=str(item.get("raw_parameter") or name)[:500],
        parameter_name=normalized.canonical_name if normalized.matched else name[:255],
        parameter_key=normalized.parameter_key if normalized.matched else str(item.get("parameter_key") or normalized.parameter_key)[:120],
        value_text=value_text,
        value_numeric=numeric,
        qualifier=qualifier,
        unit=unit,
        basis=basis,
        method=item.get("method"),
        raw_value=item.get("raw_value") or item.get("value_text"),
        page=item.get("page"),
        row_order=index,
        review_required=review,
        notes="; ".join(dict.fromkeys(note for note in notes if note)) or None,
    )


def _group_items(
    items: list[dict[str, Any]], fallback: str
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Agrupa por (informe, muestra).

    Dos informes distintos pueden repetir el mismo código de muestra. Agrupar
    sólo por código los fusionaría en un único informe con valores mezclados.
    """
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in items:
        code = str(item.get("sample_code") or fallback or "MUESTRA-SIN-CODIGO").strip()
        report = str(item.get("report_key") or "").strip()
        groups.setdefault((report, code), []).append(item)
    return groups


def _normative_for_confirmation(
    db: Session,
    normative_id: int,
    subcategory_id: int | None,
) -> tuple[Normative, NormSubcategory | None]:
    normative = db.get(Normative, normative_id)
    if normative is None:
        raise AIConfirmationError("Normativa no encontrada")
    if not normative.is_active:
        raise AIConfirmationError("La normativa está inactiva")
    subcategory: NormSubcategory | None = None
    if subcategory_id is not None:
        subcategory = db.get(NormSubcategory, subcategory_id)
        if subcategory is None:
            raise AIConfirmationError("Subcategoría no encontrada")
        if subcategory.category.normative_id != normative.id:
            raise AIConfirmationError("La subcategoría no pertenece a la normativa seleccionada.")
    elif normative.code.upper().startswith("DS004"):
        raise AIConfirmationError(
            "Para el D.S. 004-2017-MINAM debe seleccionar una subcategoría (A1, A2, A3, B1, B2, "
            "C1-C4, D1, D2 o E1-E3), porque los ECA dependen del tipo de cuerpo de agua."
        )
    return normative, subcategory


def _existing_confirmation(
    db: Session,
    extraction: AIExtraction,
) -> tuple[list[LaboratoryReport], list[Analysis], AIExtraction]:
    report = (
        db.query(LaboratoryReport)
        .options(selectinload(LaboratoryReport.results), selectinload(LaboratoryReport.analyses))
        .filter(LaboratoryReport.id == extraction.report_id)
        .first()
    )
    if report is None:
        raise AIConfirmationError("La extracción ya fue confirmada, pero el informe asociado no existe.")
    reports = [report]
    analyses: list[Analysis] = []
    if extraction.analysis_id:
        analysis = (
            db.query(Analysis)
            .options(selectinload(Analysis.results), selectinload(Analysis.report))
            .filter(Analysis.id == extraction.analysis_id)
            .first()
        )
        if analysis is not None:
            analyses.append(analysis)
    return reports, analyses, extraction


def confirm_extraction(
    db: Session,
    extraction: AIExtraction,
    payload: AIConfirmRequest,
    user: User,
) -> tuple[list[LaboratoryReport], list[Analysis], AIExtraction]:
    """Crea uno o más informes normales y, opcionalmente, su comparación."""
    if extraction.report_id:
        return _existing_confirmation(db, extraction)

    catalog = load_catalog(db)
    metadata = _metadata_for_confirmation(extraction, payload)
    items = _items_for_confirmation(extraction, payload, catalog, metadata)
    excluded_controls = 0
    if not payload.include_control_samples:
        environmental = [item for item in items if item.get("sample_type") != "control"]
        if environmental:
            excluded_controls = len(items) - len(environmental)
            items = environmental
    if not items:
        raise AIConfirmationError("No hay resultados para confirmar. Corrija o agregue al menos una fila.")

    groups = _group_items(items, metadata["sample_code"])
    multiple = len(groups) > 1
    report_numbers = {
        report_key: next(
            (
                str(item.get("report_number"))
                for item in group
                if item.get("report_number")
            ),
            None,
        )
        for (report_key, _sample), group in groups.items()
    }
    parameter_map = {parameter.parameter_key: parameter for parameter in db.query(Parameter).all()}
    review_count = sum(1 for item in items if item.get("review_required"))
    review_note = (
        f"Hay {review_count} resultado(s) marcados para revisión humana; se conservaron "
        "sus valores originales y la advertencia en cada fila."
    ) if review_count else None
    notes_parts = [
        part
        for part in (
            metadata.get("notes"),
            payload.notes,
            f"Generado por Análisis Inteligente (IA) a partir de «{extraction.filename}».",
            f"Confianza de extracción: {float(extraction.confidence or 0.0):.0%}.",
            review_note,
            (
                f"Se excluyeron {excluded_controls} resultado(s) de muestras de control/QC; "
                "permanecen disponibles en la extracción original."
            )
            if excluded_controls
            else None,
        )
        if part
    ]
    base_notes = " ".join(str(part).strip() for part in notes_parts)

    reports: list[LaboratoryReport] = []
    for (report_key, sample_code), group in groups.items():
        report_name = metadata["report_name"]
        report_number = report_numbers.get(report_key) or metadata.get("report_number")
        if multiple:
            suffix = f" · Muestra {sample_code}"
            if report_number:
                suffix = f" · Informe {report_number}{suffix}"
            elif report_key and report_key not in {"", f"pagina-1"}:
                suffix = f" · {report_key}{suffix}"
            report_name = f"{report_name}{suffix}"[:255]
        report = LaboratoryReport(
            sample_code=str(sample_code)[:160],
            report_name=report_name[:255],
            laboratory=metadata.get("laboratory"),
            sample_date=_as_date(metadata.get("sample_date")),
            received_date=_as_date(metadata.get("received_date")),
            source_file=extraction.source_file,
            file_type=extraction.file_type or "manual",
            status="procesado",
            notes=base_notes,
            metadata_json={
                "ai_extraction_id": extraction.id,
                "source_filename": extraction.filename,
                "matrix": metadata.get("matrix"),
                "report_date": metadata.get("report_date"),
                "report_number": report_number,
                "report_key": report_key or None,
                "ai_confidence": extraction.confidence,
                "ai_provider": extraction.provider,
                "samples": sorted({code for _key, code in groups}),
                "traceability": "Resultados extraídos automáticamente y confirmados por el usuario.",
            },
            created_by_id=user.id,
        )
        db.add(report)
        db.flush()
        for index, item in enumerate(group):
            report.results.append(
                _make_result(item, index, catalog, parameter_map, report.sample_code)
            )
        reports.append(report)

    db.flush()
    analyses: list[Analysis] = []
    if payload.run_comparison and payload.normative_id is not None:
        normative, subcategory = _normative_for_confirmation(
            db, payload.normative_id, payload.subcategory_id
        )
        for report in reports:
            analysis = run_comparison(
                db=db,
                report=report,
                normative=normative,
                subcategory=subcategory,
                condition=payload.condition,
                context=payload.context,
                created_by_id=user.id,
            )
            analysis.notes = " ".join(
                part for part in (analysis.notes, review_note, payload.notes) if part
            ) or None
            db.add(analysis)
            db.flush()
            analyses.append(analysis)
            log_action(
                db,
                user.id,
                "ai_compare",
                "analysis",
                analysis.id,
                f"{report.sample_code} · {normative.short_name}",
            )

    extraction.report_id = reports[0].id
    extraction.analysis_id = analyses[0].id if analyses else None
    extraction.status = "confirmado"
    extraction.metadata_json = metadata
    extraction.items_json = items
    extraction.stats_json = {
        **(extraction.stats_json or {}),
        "confirmed_items": len(items),
        "confirmed_reports": len(reports),
        "confirmed_analyses": len(analyses),
        "report_ids": [report.id for report in reports],
        "analysis_ids": [analysis.id for analysis in analyses],
    }
    log_action(
        db,
        user.id,
        "ai_confirm",
        "ai_extraction",
        extraction.id,
        f"{len(reports)} informe(s), {len(analyses)} análisis",
    )
    db.commit()
    for report in reports:
        db.refresh(report)
    for analysis in analyses:
        db.refresh(analysis)
    db.refresh(extraction)
    return reports, analyses, extraction
