"""Endpoints del módulo «Entrenamiento y mejora de IA» (sólo administradores).

Cada operación vuelve a comprobar el rol mediante ``require_admin``: aunque el
router ya está protegido, la comprobación por operación evita que un cambio
accidental en el montaje deje un endpoint expuesto. Todas las acciones quedan
registradas en la auditoría.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import require_admin
from ..models import AITrainingExample, User
from ..schemas import (
    AITrainingBatchOut,
    AITrainingCapabilitiesOut,
    AITrainingListOut,
    AITrainingOut,
    AITrainingRulesOut,
    AITrainingStatsOut,
    AITrainingUpdate,
)
from ..services.ai.document import SUPPORTED_AI_EXTENSIONS
from ..services.ai.learning import load_learning
from ..services.ai.training import (
    TrainingError,
    analyze_training_upload,
    create_training_example,
    dataset_json,
    delete_training_example,
    export_training_dataset,
    get_training_example,
    list_training_examples,
    reanalyze_training_example,
    save_training_upload,
    serialize_training,
    set_training_active,
    training_rules,
    training_stats,
    update_training_example,
    validate_training_example,
)
from ..services.parsers import load_catalog

router = APIRouter(
    prefix="/training",
    tags=["Entrenamiento de IA"],
    dependencies=[Depends(require_admin)],
)


def _get_or_404(db: Session, example_id: int) -> AITrainingExample:
    example = get_training_example(db, example_id)
    if example is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ejemplo no encontrado")
    return example


@router.get("/capabilities", response_model=AITrainingCapabilitiesOut, summary="Capacidades del entrenamiento")
def capabilities(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingCapabilitiesOut:
    stats = training_stats(db)
    return AITrainingCapabilitiesOut(
        enabled=True,
        supported_formats=sorted(SUPPORTED_AI_EXTENSIONS),
        max_upload_mb=settings.max_upload_mb,
        examples=stats["total"],
        validated_examples=stats["validated"],
    )


@router.get("/stats", response_model=AITrainingStatsOut, summary="Estadísticas de ejemplos")
def stats_endpoint(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingStatsOut:
    return AITrainingStatsOut(**training_stats(db))


@router.get("/rules", response_model=AITrainingRulesOut, summary="Reglas aprendidas activas")
def rules_endpoint(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingRulesOut:
    profile = training_rules(db)
    data = profile.to_dict()
    return AITrainingRulesOut(
        example_count=data["example_count"],
        parameter_aliases=data["parameter_aliases"],
        unit_aliases=data["unit_aliases"],
        headers=data["headers"],
        wide_headers=data["wide_headers"],
        column_signatures=data["column_signatures"],
        conflicts=data["conflicts"],
    )


@router.get("/export", summary="Exportar el conjunto de ejemplos validados")
def export_endpoint(
    include_inactive: bool = Query(default=False),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    examples = (
        db.query(AITrainingExample)
        .order_by(AITrainingExample.created_at.asc())
        .all()
    )
    payload = export_training_dataset(examples, include_inactive=include_inactive)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return Response(
        content=dataset_json(payload),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="aquanorm-entrenamiento-{stamp}.json"',
        },
    )


@router.get("", response_model=AITrainingListOut, summary="Listar ejemplos de entrenamiento")
def list_endpoint(
    search: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status", max_length=40),
    laboratory: str | None = Query(default=None, max_length=255),
    active: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingListOut:
    items, total = list_training_examples(
        db,
        search=search,
        status=status_filter,
        laboratory=laboratory,
        active=active,
        limit=limit,
        offset=offset,
    )
    return AITrainingListOut(
        items=[serialize_training(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/upload",
    response_model=AITrainingBatchOut,
    status_code=status.HTTP_201_CREATED,
    summary="Cargar y analizar ejemplos de entrenamiento",
)
def upload_endpoint(
    files: list[UploadFile] = File(...),
    laboratory: str | None = Form(default=None),
    report_type: str | None = Form(default=None),
    structure: str | None = Form(default=None),
    notes: str | None = Form(default=None),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingBatchOut:
    if not files:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Debe adjuntar al menos un archivo")
    catalog = load_catalog(db)
    learning = load_learning(db)
    created: list[AITrainingOut] = []
    errors: list[str] = []
    for upload in files:
        filename = Path(upload.filename or "documento").name
        extension = Path(filename).suffix.lower()
        if extension not in SUPPORTED_AI_EXTENSIONS:
            errors.append(f"{filename}: formato no soportado ({extension or 'sin extensión'}).")
            continue
        content = upload.file.read()
        if not content:
            errors.append(f"{filename}: el archivo está vacío.")
            continue
        if len(content) > settings.max_upload_mb * 1024 * 1024:
            errors.append(f"{filename}: supera el límite de {settings.max_upload_mb} MB.")
            continue
        try:
            path = save_training_upload(filename, content)
        except TrainingError as exc:
            errors.append(f"{filename}: {exc}")
            continue
        try:
            bundle = analyze_training_upload(path, filename, catalog, learning=learning)
            example = create_training_example(
                db,
                current_user,
                path,
                filename,
                bundle,
                laboratory=laboratory,
                report_type=report_type,
                structure=structure,
                notes=notes,
            )
            created.append(serialize_training(example))
        except Exception as exc:  # noqa: BLE001 - un archivo no invalida el lote
            path.unlink(missing_ok=True)
            errors.append(f"{filename}: no se pudo analizar ({exc}).")
    return AITrainingBatchOut(items=created, errors=errors, total=len(created))


@router.get("/{example_id}", response_model=AITrainingOut, summary="Consultar un ejemplo")
def get_endpoint(
    example_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingOut:
    return serialize_training(_get_or_404(db, example_id))


@router.put("/{example_id}", response_model=AITrainingOut, summary="Corregir un ejemplo")
def update_endpoint(
    example_id: int,
    payload: AITrainingUpdate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingOut:
    example = _get_or_404(db, example_id)
    try:
        updated = update_training_example(db, example, payload, current_user)
    except TrainingError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return serialize_training(updated)


@router.post("/{example_id}/validate", response_model=AITrainingOut, summary="Validar y aprender del ejemplo")
def validate_endpoint(
    example_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingOut:
    example = _get_or_404(db, example_id)
    try:
        validated = validate_training_example(db, example, current_user)
    except TrainingError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return serialize_training(validated)


@router.post("/{example_id}/activate", response_model=AITrainingOut, summary="Activar un ejemplo")
def activate_endpoint(
    example_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingOut:
    example = _get_or_404(db, example_id)
    return serialize_training(set_training_active(db, example, current_user, True))


@router.post("/{example_id}/deactivate", response_model=AITrainingOut, summary="Desactivar un ejemplo")
def deactivate_endpoint(
    example_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingOut:
    example = _get_or_404(db, example_id)
    return serialize_training(set_training_active(db, example, current_user, False))


@router.post("/{example_id}/reanalyze", response_model=AITrainingOut, summary="Volver a extraer conservando el historial")
def reanalyze_endpoint(
    example_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AITrainingOut:
    example = _get_or_404(db, example_id)
    catalog = load_catalog(db)
    learning = load_learning(db)
    try:
        updated = reanalyze_training_example(db, example, current_user, catalog, learning)
    except TrainingError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return serialize_training(updated)


@router.get("/{example_id}/file", summary="Descargar el archivo original del ejemplo")
def file_endpoint(
    example_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> FileResponse:
    example = _get_or_404(db, example_id)
    path = Path(example.source_file or "")
    if not path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El archivo original no está disponible")
    return FileResponse(path, filename=example.original_filename)


@router.delete("/{example_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Eliminar un ejemplo")
def delete_endpoint(
    example_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Response:
    example = _get_or_404(db, example_id)
    delete_training_example(db, example, current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
