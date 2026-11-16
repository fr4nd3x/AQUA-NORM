"""Persistencia y validación de ejemplos de entrenamiento (sólo administradores).

Reglas de trazabilidad:

* ``original_json`` guarda exactamente lo que produjo el motor de IA y nunca se
  modifica al corregir.
* ``corrected_json`` guarda la versión revisada por el administrador.
* ``profile_json`` contiene únicamente reglas generales derivadas (alias,
  encabezados, firmas de columnas y secciones); no guarda resultados.
* La validación recalcula el perfil y lo deja disponible para futuros análisis.
"""

from __future__ import annotations

import copy
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from sqlalchemy.orm import Session

from ...config import settings
from ...models import AITrainingExample, User
from ...schemas import (
    AITrainingMetadata,
    AITrainingOut,
    AITrainingSummary,
    AITrainingUpdate,
)
from ..audit import log_action
from ..normalizer import slugify
from .document import SUPPORTED_AI_EXTENSIONS
from .learning import LearningProfile, derive_profile, load_learning
from .pipeline import analyze_document


class TrainingError(ValueError):
    """Error controlado del módulo de entrenamiento."""


def training_dir() -> Path:
    directory = Path(settings.upload_dir) / "training"
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def save_training_upload(filename: str, content: bytes) -> Path:
    """Guarda el archivo original con un identificador único, sin sobrescribirlo."""
    original = Path(filename or "documento")
    extension = original.suffix.lower()
    if extension not in SUPPORTED_AI_EXTENSIONS:
        raise TrainingError(
            f"Formato no soportado: {extension or 'sin extensión'}. "
            "Use PDF, XLSX, XLSM, CSV o una imagen."
        )
    safe = re.sub(r"[^A-Za-z0-9._\-áéíóúÁÉÍÓÚñÑ ]+", "_", original.name).strip()
    safe = safe or f"documento{extension}"
    unique = f"{datetime.now(timezone.utc):%Y%m%d%H%M%S}-{uuid.uuid4().hex[:12]}-{safe}"
    path = training_dir() / unique
    path.write_bytes(content)
    return path


def _bundle_payload(bundle) -> dict[str, Any]:
    return {
        "document": bundle.document.document_info(),
        "metadata": copy.deepcopy(bundle.metadata),
        "items": copy.deepcopy(bundle.items),
        "warnings": list(bundle.warnings),
        "stats": copy.deepcopy(bundle.stats),
        "suggestions": copy.deepcopy(bundle.suggestions),
        "confidence": bundle.confidence,
        "needs_review": bundle.needs_review,
        "provider": bundle.provider,
    }


def _clean(value: Any) -> str | None:
    text = str(value or "").strip()
    return text or None


def _structure_from(metadata: dict[str, Any], document: dict[str, Any]) -> str:
    layout = _clean(document.get("layout")) or "desconocida"
    return layout[:60]


def create_training_example(
    db: Session,
    user: User,
    path: Path,
    filename: str,
    bundle,
    *,
    laboratory: str | None = None,
    report_type: str | None = None,
    structure: str | None = None,
    notes: str | None = None,
) -> AITrainingExample:
    payload = _bundle_payload(bundle)
    original = copy.deepcopy(payload)
    corrected = copy.deepcopy(payload)
    resolved_laboratory = _clean(laboratory) or _clean(payload["metadata"].get("laboratory"))
    resolved_report_type = _clean(report_type) or _clean(payload["metadata"].get("sample_type"))
    resolved_structure = _clean(structure) or _structure_from(payload["metadata"], payload["document"])
    profile = derive_profile(
        original,
        corrected,
        laboratory=resolved_laboratory,
        report_type=resolved_report_type,
        structure=resolved_structure,
    )
    example = AITrainingExample(
        created_by_id=user.id,
        original_filename=filename,
        source_file=str(path),
        file_type=bundle.document.file_type,
        laboratory=resolved_laboratory,
        report_type=resolved_report_type,
        structure=resolved_structure,
        status="pendiente",
        is_active=True,
        notes=_clean(notes),
        original_json=original,
        corrected_json=corrected,
        profile_json=profile,
    )
    db.add(example)
    db.flush()
    log_action(
        db,
        user.id,
        "ai_training_upload",
        "ai_training_example",
        example.id,
        f"{filename} · {len(payload['items'])} resultado(s)",
    )
    db.commit()
    db.refresh(example)
    return example


def analyze_training_upload(
    path: Path,
    filename: str,
    catalog: list[tuple[str, list[str], str | None]],
    learning: LearningProfile | None = None,
):
    """Analiza el archivo de entrenamiento sin enviar datos a servicios externos."""
    return analyze_document(path, filename, catalog, use_llm=False, learning=learning)


def get_training_example(db: Session, example_id: int) -> AITrainingExample | None:
    return db.query(AITrainingExample).filter(AITrainingExample.id == example_id).first()


def list_training_examples(
    db: Session,
    *,
    search: str | None = None,
    status: str | None = None,
    laboratory: str | None = None,
    active: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[AITrainingExample], int]:
    query = db.query(AITrainingExample)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            (AITrainingExample.original_filename.ilike(pattern))
            | (AITrainingExample.laboratory.ilike(pattern))
            | (AITrainingExample.report_type.ilike(pattern))
        )
    if status:
        query = query.filter(AITrainingExample.status == status)
    if laboratory:
        query = query.filter(AITrainingExample.laboratory == laboratory)
    if active is not None:
        query = query.filter(AITrainingExample.is_active.is_(active))
    total = query.count()
    items = (
        query.order_by(AITrainingExample.created_at.desc()).offset(offset).limit(limit).all()
    )
    return items, total


def _profile_summary(profile: dict[str, Any]) -> dict[str, Any]:
    return {
        "parameter_aliases": len(profile.get("parameter_aliases") or {}),
        "unit_aliases": len(profile.get("unit_aliases") or {}),
        "headers": sum(len(values or []) for values in (profile.get("headers") or {}).values()),
        "wide_headers": len(profile.get("wide_headers") or []),
        "column_signatures": len(profile.get("column_signatures") or []),
        "sections": len(profile.get("sections") or []),
    }


def training_summary(example: AITrainingExample) -> AITrainingSummary:
    original = example.original_json or {}
    corrected = example.corrected_json or {}
    return AITrainingSummary(
        id=example.id,
        original_filename=example.original_filename,
        file_type=example.file_type,
        laboratory=example.laboratory,
        report_type=example.report_type,
        structure=example.structure,
        status=example.status,
        is_active=bool(example.is_active),
        notes=example.notes,
        item_count=len(original.get("items") or []),
        corrected_item_count=len(corrected.get("items") or []),
        profile_summary=_profile_summary(example.profile_json or {}),
        created_at=example.created_at,
        updated_at=example.updated_at,
        validated_at=example.validated_at,
    )


def serialize_training(example: AITrainingExample) -> AITrainingOut:
    summary = training_summary(example)
    return AITrainingOut(
        **summary.model_dump(),
        original=copy.deepcopy(example.original_json or {}),
        corrected=copy.deepcopy(example.corrected_json or {}),
        profile=copy.deepcopy(example.profile_json or {}),
    )


def _normalize_metadata(
    base: dict[str, Any], metadata: AITrainingMetadata
) -> dict[str, Any]:
    merged = dict(base or {})
    merged.update(metadata.model_dump(mode="json", exclude_unset=True))
    for key in (
        "sample_code",
        "report_name",
        "laboratory",
        "report_number",
        "sample_type",
        "sample_origin",
        "applicant",
        "project",
        "sampling_time",
        "analysis_date",
        "reference_document",
        "responsible",
        "report_date",
    ):
        value = _clean(merged.get(key))
        merged[key] = value
    return merged


def _normalize_item(item: dict[str, Any], original_by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    previous = copy.deepcopy(original_by_id.get(item.get("id")) or {})
    previous_name = _clean(previous.get("parameter_name"))
    previous_matched = bool(previous.get("matched"))
    base = copy.deepcopy(previous)
    base.update(item)
    item_id = _clean(base.get("id"))
    if not item_id:
        item_id = f"manual-{uuid.uuid4().hex[:12]}"
    base["id"] = item_id
    base["raw_parameter"] = _clean(base.get("raw_parameter")) or "Parámetro sin nombre"
    base["parameter_name"] = _clean(base.get("parameter_name"))
    base["value_text"] = _clean(base.get("value_text"))
    base["unit"] = _clean(base.get("unit"))
    base["unit_raw"] = _clean(base.get("unit_raw"))
    base["method"] = _clean(base.get("method"))
    base["section"] = _clean(base.get("section"))
    base["sample_code"] = _clean(base.get("sample_code"))
    base["parameter_code"] = _clean(base.get("parameter_code"))
    base["column_header"] = _clean(base.get("column_header"))
    base["column_headers"] = {
        str(role): str(value)
        for role, value in (base.get("column_headers") or {}).items()
        if _clean(value)
    }
    # La interfaz envía sólo los campos editables. Si el administrador asigna
    # un nombre canónico distinto del que propuso la IA, la fila pasa a estar
    # reconocida aunque el payload no incluya ``matched``; de lo contrario el
    # alias corregido nunca se aprendería.
    if item.get("matched") is not None:
        base["matched"] = bool(item.get("matched"))
    elif base["parameter_name"]:
        base["matched"] = previous_matched or base["parameter_name"] != previous_name
    else:
        base["matched"] = False
    if base["matched"]:
        base["parameter_key"] = slugify(base["parameter_name"])
    else:
        base["parameter_key"] = _clean(base.get("parameter_key")) or slugify(base["parameter_name"] or base["raw_parameter"])
    return base


def update_training_example(
    db: Session,
    example: AITrainingExample,
    payload: AITrainingUpdate,
    user: User,
) -> AITrainingExample:
    corrected = copy.deepcopy(example.corrected_json or {})
    original_items = {
        str(item.get("id")): item
        for item in (example.original_json or {}).get("items") or []
        if isinstance(item, dict)
    }
    corrected_items = {
        str(item.get("id")): item
        for item in corrected.get("items") or []
        if isinstance(item, dict)
    }
    base_items = {**original_items, **corrected_items}

    if payload.laboratory is not None:
        example.laboratory = _clean(payload.laboratory)
    if payload.report_type is not None:
        example.report_type = _clean(payload.report_type)
    if payload.structure is not None:
        example.structure = _clean(payload.structure)
    if payload.notes is not None:
        example.notes = _clean(payload.notes)
    if payload.metadata is not None:
        corrected["metadata"] = _normalize_metadata(corrected.get("metadata") or {}, payload.metadata)
    if payload.items is not None:
        merged: list[dict[str, Any]] = []
        for item in payload.items:
            # ``exclude_unset`` evita que los valores por defecto del esquema
            # borren campos no editados (por ejemplo ``column_headers`` o
            # ``confidence``) de la versión corregida anterior.
            incoming = item.model_dump(mode="json", exclude_unset=True)
            key = _clean(incoming.get("id"))
            normalized = _normalize_item(incoming, base_items if key else {})
            merged.append(normalized)
        corrected["items"] = merged

    example.corrected_json = corrected
    example.profile_json = derive_profile(
        example.original_json or {},
        corrected,
        laboratory=example.laboratory,
        report_type=example.report_type,
        structure=example.structure,
    )
    log_action(
        db,
        user.id,
        "ai_training_update",
        "ai_training_example",
        example.id,
        example.original_filename,
    )
    db.commit()
    db.refresh(example)
    return example


def validate_training_example(
    db: Session,
    example: AITrainingExample,
    user: User,
) -> AITrainingExample:
    corrected = example.corrected_json or {}
    if not (corrected.get("items") or []):
        raise TrainingError("El ejemplo no contiene resultados corregidos para validar.")
    example.profile_json = derive_profile(
        example.original_json or {},
        corrected,
        laboratory=example.laboratory,
        report_type=example.report_type,
        structure=example.structure,
    )
    example.status = "validado"
    example.is_active = True
    example.validated_at = datetime.now(timezone.utc)
    log_action(
        db,
        user.id,
        "ai_training_validate",
        "ai_training_example",
        example.id,
        f"{example.original_filename} · {len(corrected.get('items') or [])} resultado(s)",
    )
    db.commit()
    db.refresh(example)
    return example


def set_training_active(
    db: Session,
    example: AITrainingExample,
    user: User,
    active: bool,
) -> AITrainingExample:
    example.is_active = bool(active)
    log_action(
        db,
        user.id,
        "ai_training_activate" if active else "ai_training_deactivate",
        "ai_training_example",
        example.id,
        example.original_filename,
    )
    db.commit()
    db.refresh(example)
    return example


def delete_training_example(
    db: Session,
    example: AITrainingExample,
    user: User,
) -> None:
    source = Path(example.source_file) if example.source_file else None
    log_action(
        db,
        user.id,
        "ai_training_delete",
        "ai_training_example",
        example.id,
        example.original_filename,
    )
    db.delete(example)
    db.commit()
    if source and source.is_file():
        try:
            source.unlink()
        except OSError:
            # El registro ya se eliminó; un archivo huérfano no debe impedir la
            # operación ni afectar a otros ejemplos.
            pass


def reanalyze_training_example(
    db: Session,
    example: AITrainingExample,
    user: User,
    catalog: list[tuple[str, list[str], str | None]],
    learning: LearningProfile | None = None,
) -> AITrainingExample:
    """Vuelve a extraer el archivo conservando las versiones anteriores.

    La extracción previa se archiva dentro de ``original_json['previous_versions']``
    antes de reemplazarse, de modo que nada se pierde silenciosamente.
    """
    source = Path(example.source_file or "")
    if not source.is_file():
        raise TrainingError("El archivo original del ejemplo ya no está disponible.")
    bundle = analyze_training_upload(source, example.original_filename, catalog, learning=learning)
    payload = _bundle_payload(bundle)
    previous = copy.deepcopy(example.original_json or {})
    history = list(previous.pop("previous_versions", []) or [])
    history.append(
        {
            "archived_at": datetime.now(timezone.utc).isoformat(),
            "payload": previous,
        }
    )
    payload["previous_versions"] = history[-10:]
    example.original_json = payload
    example.file_type = bundle.document.file_type
    example.structure = _structure_from(bundle.metadata, payload["document"])
    if not example.laboratory:
        example.laboratory = _clean(bundle.metadata.get("laboratory"))
    example.profile_json = derive_profile(
        example.original_json,
        example.corrected_json or {},
        laboratory=example.laboratory,
        report_type=example.report_type,
        structure=example.structure,
    )
    if example.status == "validado":
        example.status = "pendiente"
    log_action(
        db,
        user.id,
        "ai_training_reanalyze",
        "ai_training_example",
        example.id,
        example.original_filename,
    )
    db.commit()
    db.refresh(example)
    return example


def training_rules(db: Session) -> LearningProfile:
    return load_learning(db)


def training_stats(db: Session) -> dict[str, Any]:
    examples = db.query(AITrainingExample).all()
    return {
        "total": len(examples),
        "pending": sum(1 for item in examples if item.status == "pendiente"),
        "validated": sum(1 for item in examples if item.status == "validado"),
        "inactive": sum(1 for item in examples if not item.is_active),
        "laboratories": sorted({item.laboratory for item in examples if item.laboratory}),
        "report_types": sorted({item.report_type for item in examples if item.report_type}),
        "structures": sorted({item.structure for item in examples if item.structure}),
    }


def export_training_dataset(
    examples: Iterable[AITrainingExample],
    *,
    include_inactive: bool = False,
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for example in examples:
        if not include_inactive and not example.is_active:
            continue
        rows.append(
            {
                "id": example.id,
                "original_filename": example.original_filename,
                "file_type": example.file_type,
                "laboratory": example.laboratory,
                "report_type": example.report_type,
                "structure": example.structure,
                "status": example.status,
                "is_active": bool(example.is_active),
                "validated_at": example.validated_at.isoformat() if example.validated_at else None,
                "original": example.original_json or {},
                "corrected": example.corrected_json or {},
                "profile": example.profile_json or {},
            }
        )
    return {
        "format": "aquanorm-training-dataset",
        "version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "examples": rows,
    }


def dataset_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2)
