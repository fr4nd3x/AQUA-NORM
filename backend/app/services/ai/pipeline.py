"""Orquestación del análisis inteligente de un documento.

Flujo:

1. Lectura y reconocimiento de la estructura (``document.extract_document``).
2. Sugerencia opcional de nombres ambiguos mediante un LLM (sólo nombres).
3. Estandarización, validación, deduplicación y ordenamiento.
4. Construcción del paquete de vista previa con metadatos, estadísticas,
   alertas y nivel de confianza.

La evaluación numérica no se ejecuta aquí: se realiza con el motor
determinístico una vez que el usuario confirma la vista previa.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any

from ...config import settings
from ..normalizer import normalize_text
from ..parsers import _parse_date
from .document import extract_document, render_page_images
from .learning import LearningProfile
from .llm import (
    extract_structure_from_image,
    llm_available,
    llm_provider,
    suggest_parameter_matches,
    vision_available,
)
from .types import ExtractionBundle, RawItem
from .validation import standardize_items


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def _metadata_payload(content, items: list[dict[str, Any]]) -> dict[str, Any]:
    meta = dict(content.metadata or {})
    sample_codes = sorted({item.get("sample_code") for item in items if item.get("sample_code")})
    sample_code = meta.get("sample_code") or (sample_codes[0] if sample_codes else None)
    if not sample_code:
        sample_code = Path(content.filename).stem[:80] or "MUESTRA-SIN-CODIGO"
    report_name = meta.get("report_name") or Path(content.filename).stem or "Informe de laboratorio"
    notes = meta.get("notes")
    if len(sample_codes) > 1:
        extra = f"El documento contiene {len(sample_codes)} muestras: {', '.join(sample_codes[:20])}."
        notes = f"{notes} {extra}".strip() if notes else extra
    return {
        "sample_code": str(sample_code)[:160],
        "report_name": str(report_name)[:255],
        "laboratory": (str(meta.get("laboratory"))[:255] if meta.get("laboratory") else None),
        "report_number": (str(meta.get("report_number"))[:160] if meta.get("report_number") else None),
        "sample_type": (str(meta.get("sample_type"))[:160] if meta.get("sample_type") else None),
        "sample_origin": (str(meta.get("sample_origin"))[:255] if meta.get("sample_origin") else None),
        "applicant": (str(meta.get("applicant"))[:255] if meta.get("applicant") else None),
        "project": (str(meta.get("project"))[:400] if meta.get("project") else None),
        "sampling_time": (str(meta.get("sampling_time"))[:40] if meta.get("sampling_time") else None),
        "sample_date": _iso(meta.get("sample_date")),
        "received_date": _iso(meta.get("received_date")),
        "analysis_date": _iso(meta.get("analysis_date")),
        "report_date": _iso(meta.get("report_date")),
        "reference_document": (
            str(meta.get("reference_document"))[:400] if meta.get("reference_document") else None
        ),
        "responsible": (str(meta.get("responsible"))[:200] if meta.get("responsible") else None),
        "matrix": (str(meta.get("matrix"))[:160] if meta.get("matrix") else None),
        "notes": notes,
    }


def _recommended_normative(text: str, matrix: str | None) -> str | None:
    haystack = normalize_text(f"{text[:8000]} {matrix or ''}")
    potable_terms = (
        "consumo humano",
        "agua potable",
        "agua de mesa",
        "agua para consumo",
        "ds 031",
        "031-2010",
    )
    eca_terms = (
        "eca",
        "cuerpo de agua",
        "cuerpos de agua",
        "efluente",
        "vertimiento",
        "rio",
        "lago",
        "laguna",
        "mar ",
        "estuario",
        "004-2017",
    )
    if any(term in haystack for term in potable_terms):
        return "DS031-2010-SA"
    if any(term in haystack for term in eca_terms):
        return "DS004-2017-MINAM"
    return None


def _build_suggestions(
    content,
    metadata: dict[str, Any],
    items: list[dict[str, Any]],
    stats: dict[str, Any],
) -> dict[str, Any]:
    unrecognized = [
        item.get("raw_parameter")
        for item in items
        if not item.get("matched") and item.get("raw_parameter")
    ]
    review = [
        {
            "id": item.get("id"),
            "parameter": item.get("parameter_name") or item.get("raw_parameter"),
            "page": item.get("page"),
            "issues": item.get("issues", []),
        }
        for item in items
        if item.get("review_required")
    ]
    samples = stats.get("samples") or []
    control_samples = stats.get("control_samples") or []
    environmental_samples = stats.get("environmental_samples") or []
    recommended = _recommended_normative(content.text or "", metadata.get("matrix"))
    notes: list[str] = []
    if stats.get("unrecognized"):
        notes.append(
            f"{stats['unrecognized']} resultado(s) no se reconocieron en el catálogo; "
            "se conserva el texto original y se requiere revisión."
        )
    if stats.get("conflicts"):
        notes.append(
            f"Se detectaron {stats['conflicts']} posible(s) conflicto(s) de valores para el mismo "
            "parámetro, muestra y unidad; ambos valores se conservaron."
        )
    if control_samples:
        notes.append(
            f"Se detectaron {len(control_samples)} muestra(s) de control/QC "
            f"({', '.join(control_samples[:6])}). Por defecto no se incluyen en los informes de "
            "cumplimiento; puede incluirlas al confirmar."
        )
    if len(environmental_samples) > 1:
        notes.append(
            "El documento contiene varias muestras ambientales. Al confirmar se creará un informe "
            "por cada código de muestra para evitar mezclar resultados."
        )
    # Datos generales que el documento no permitió reconocer. Se avisa para que
    # el usuario los complete; nunca se rellenan con valores supuestos.
    metadata_labels = (
        ("report_number", "número de informe"),
        ("laboratory", "laboratorio"),
        ("sample_type", "tipo de muestra"),
        ("sample_origin", "procedencia"),
        ("sample_date", "fecha de muestreo"),
        ("applicant", "solicitante"),
        ("project", "proyecto"),
        ("reference_document", "documento de consulta"),
        ("responsible", "responsable"),
    )
    metadata_missing = [
        label for key, label in metadata_labels if not metadata.get(key)
    ]
    if metadata_missing:
        notes.append(
            "No se reconocieron estos datos generales: "
            + ", ".join(metadata_missing)
            + ". Complete los que aparezcan en el documento antes de confirmar."
        )
    return {
        "recommended_normative_code": recommended,
        "unrecognized_parameters": list(dict.fromkeys(unrecognized))[:80],
        "review_items": review[:200],
        "samples": samples,
        "control_samples": control_samples,
        "environmental_samples": environmental_samples,
        "metadata_missing": metadata_missing,
        "notes": notes,
    }


def _confidence(stats: dict[str, Any], needs_review: bool) -> float:
    average = float(stats.get("average_confidence") or 0.0)
    matched = float(stats.get("matched_percentage") or 0.0) / 100.0
    score = (average * 0.7) + (matched * 0.3)
    if not stats.get("total_items"):
        return 0.0
    if needs_review:
        score = min(score, 0.85)
    return round(max(0.0, min(1.0, score)), 3)


def _augment_with_vision(
    content,
    path: Path,
    catalog: list[tuple[str, list[str], str | None]],
) -> None:
    """Añade filas y metadatos que el OCR no pudo reconstruir.

    La IA multimodal es un complemento: sólo se invoca cuando hay pocas filas
    o el documento quedó sin resultados, y nunca reemplaza una fila ya
    extraída. Las filas nuevas se marcan para revisión en la validación y
    conservan el texto devuelto por el modelo, sin completar valores.
    """
    if not vision_available():
        return
    if content.status == "ok" and len(content.items) >= 3:
        return
    images = render_page_images(
        path,
        max_pages=max(1, int(settings.ai_vision_max_pages)),
        max_side=max(800, int(settings.ai_vision_max_side)),
    )
    if not images:
        return
    canonical = [entry[0] for entry in catalog]
    existing = {normalize_text(item.raw_parameter) for item in content.items}
    added = 0
    metadata_added: list[str] = []
    for page_index, image in enumerate(images, start=1):
        result = extract_structure_from_image(
            image,
            content.text,
            canonical,
            mime="image/jpeg",
            page=page_index,
        )
        for entry in result.get("items") or []:
            key = normalize_text(entry.get("raw_parameter"))
            if not key or key in existing:
                continue
            content.items.append(
                RawItem(
                    raw_parameter=str(entry["raw_parameter"])[:300],
                    value_text=str(entry["value_text"])[:80],
                    unit_raw=(str(entry["unit_raw"])[:60] if entry.get("unit_raw") else None),
                    method=(str(entry["method"])[:160] if entry.get("method") else None),
                    raw_value=str(entry["value_text"])[:80],
                    page=int(entry.get("page") or page_index),
                    location="vision-ia",
                    section=(str(entry["section"])[:160] if entry.get("section") else None),
                )
            )
            existing.add(key)
            added += 1
        for key, value in (result.get("metadata") or {}).items():
            if content.metadata.get(key):
                continue
            if key.endswith("_date"):
                parsed = _parse_date(value)
                if not parsed:
                    continue
                content.metadata[key] = parsed
            else:
                content.metadata[key] = value
            metadata_added.append(key)

    if not added and not metadata_added:
        return
    content.methods = list(dict.fromkeys([*content.methods, "vision-ia"]))
    content.warnings.append(
        "La IA multimodal se usó como complemento para completar la estructura. "
        "Las filas añadidas se marcan para revisión humana; no se inventaron "
        "valores ausentes."
    )
    if content.status == "sin_resultados" and added:
        content.status = "parcial"
        content.failure_reason = None
    content.diagnostics.append(
        {
            "page": None,
            "method": "vision-ia",
            "text_chars": len(content.text or ""),
            "tables": 0,
            "items": added,
            "ocr": content.ocr_used,
            "seconds": 0.0,
            "errors": [],
            "notes": [
                f"IA multimodal: {added} fila(s) y {len(metadata_added)} metadato(s) añadidos.",
            ],
        }
    )


def analyze_document(
    path: Path,
    original_filename: str | None,
    catalog: list[tuple[str, list[str], str | None]],
    use_llm: bool = True,
    learning: LearningProfile | None = None,
    method: str | None = None,
) -> ExtractionBundle:
    """Analiza un documento y devuelve la vista previa estructurada.

    ``method`` permite forzar ``auto``, ``texto``, ``ocr`` o ``visual`` en un
    reintento. El diagnóstico del documento (páginas procesadas, método usado,
    motivo del fallo y errores) se conserva siempre en ``bundle.document``.
    """
    content = extract_document(
        path, original_filename=original_filename, learning=learning, method=method
    )
    _augment_with_vision(content, path, catalog)
    if not content.items:
        warnings = list(content.warnings)
        if content.failure_reason:
            warnings.insert(0, content.failure_reason)
        if not warnings:
            warnings.append("No se localizaron resultados en el documento.")
        return ExtractionBundle(
            document=content,
            metadata=_metadata_payload(content, []),
            items=[],
            warnings=list(dict.fromkeys(warnings))[:120],
            stats={
                "total_items": 0,
                "raw_items": 0,
                "recognized": 0,
                "unrecognized": 0,
                "needs_review": 0,
                "duplicates_removed": 0,
                "conflicts": 0,
                "average_confidence": 0.0,
                "matched_percentage": 0.0,
                "samples": [],
                "categories": {},
                "document_status": content.status,
                "pages_processed": content.pages_processed,
                "methods": list(content.methods),
            },
            suggestions={
                "recommended_normative_code": _recommended_normative(content.text or "", content.metadata.get("matrix")),
                "unrecognized_parameters": [],
                "review_items": [],
                "samples": [],
                "notes": ["No se localizaron resultados; no se generó ningún valor."],
            },
            confidence=0.0,
            needs_review=True,
            provider="deterministico",
        )

    suggestions_by_name: dict[str, dict[str, Any]] = {}
    if use_llm and llm_available():
        raw_names = [item.raw_parameter for item in content.items if item.raw_parameter]
        canonical_names = [entry[0] for entry in catalog]
        suggestions_by_name = suggest_parameter_matches(raw_names, canonical_names)

    items, warnings, stats = standardize_items(
        content.items, catalog, suggestions_by_name, learning=learning
    )
    metadata = _metadata_payload(content, items)
    # La muestra puede venirse del nombre del archivo cuando el informe no la
    # declara. Se marca para que la vista previa lo indique y el usuario lo
    # confirme; nunca se presenta como dato leído del documento.
    if not content.metadata.get("sample_code"):
        stats["sample_inferred_from_filename"] = True
    stats["document_status"] = content.status
    stats["pages_processed"] = content.pages_processed
    stats["methods"] = list(content.methods)
    all_warnings = list(dict.fromkeys([*(content.warnings or []), *warnings]))[:120]
    needs_review = bool(
        stats.get("needs_review")
        or stats.get("conflicts")
        or not items
        or content.status in {"parcial", "sin_resultados", "error"}
    )
    provider = "deterministico"
    if content.ocr_used:
        provider += "+ocr"
    if suggestions_by_name:
        provider += "+llm"
    if learning is not None and learning.has_rules:
        provider += "+aprendizaje"

    suggestions = _build_suggestions(content, metadata, items, stats)
    if stats.get("sample_inferred_from_filename"):
        suggestions.setdefault("notes", []).append(
            "El código de muestra no se encontró en el documento: se infirió del nombre "
            "del archivo. Confírmelo o corríjalo antes de continuar."
        )
    return ExtractionBundle(
        document=content,
        metadata=metadata,
        items=items,
        warnings=all_warnings,
        stats=stats,
        suggestions=suggestions,
        confidence=_confidence(stats, needs_review),
        needs_review=needs_review,
        provider=provider,
    )
