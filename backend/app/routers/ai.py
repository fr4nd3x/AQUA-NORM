from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from ..config import settings
from ..database import SessionLocal, get_db
from ..deps import get_current_user
from ..models import AIExtraction, Analysis, LaboratoryReport, User
from ..schemas import (
    AIBatchStatusOut,
    AICapabilitiesOut,
    AIConfirmRequest,
    AIConfirmResponse,
    AIExtractionOut,
    AIExtractionSummary,
    AIExtractionUpdate,
)
from ..services.ai.document import SUPPORTED_AI_EXTENSIONS
from ..services.ai.learning import load_learning
from ..services.ai.llm import llm_available, llm_is_external, llm_provider, vision_available
from ..services.ai.ocr import (
    ocr_available,
    ocr_diagnostics,
    ocr_engine_name,
)
from ..services.ai.pipeline import analyze_document
from ..services.ai.reporting import export_ai_excel, export_ai_pdf
from ..services.ai.service import (
    AIConfirmationError,
    confirm_extraction,
    create_extraction,
    delete_extraction,
    get_extraction,
    list_extractions,
    save_ai_upload,
    serialize_extraction,
    update_extraction,
)
from ..services.audit import log_action
from ..services.parsers import load_catalog
from ..services.reports import export_consolidated_excel, export_consolidated_pdf
from ..services.serializers import analysis_out, report_out

router = APIRouter(prefix="/ai", tags=["Análisis inteligente (IA)"])

PDF_MEDIA = "application/pdf"
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _safe_filename(value: str, fallback: str = "analisis_ia") -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", value or "").strip("_")
    return text[:80] or fallback


def _check_access(user: User, extraction: AIExtraction) -> None:
    if user.role != "admin" and extraction.created_by_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tiene permisos para acceder a esta extracción.",
        )


def _get_or_404(db: Session, extraction_id: int, user: User) -> AIExtraction:
    extraction = get_extraction(db, extraction_id)
    if extraction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extracción no encontrada")
    _check_access(user, extraction)
    return extraction


# ---------------------------------------------------------------------------
# Procesamiento por lotes
# ---------------------------------------------------------------------------
BATCH_PENDING = "pendiente"
BATCH_PROCESSING = "procesando"
BATCH_FAILED = "error"
BATCH_COMPLETED = ("extraido", "revision", "confirmado")


def _batch_extractions(db: Session, batch_id: str) -> list[AIExtraction]:
    return (
        db.query(AIExtraction)
        .filter(AIExtraction.batch_id == batch_id)
        .order_by(AIExtraction.batch_index, AIExtraction.id)
        .all()
    )


def _batch_status(db: Session, batch_id: str) -> AIBatchStatusOut:
    extractions = _batch_extractions(db, batch_id)
    items: list[AIExtractionSummary] = []
    counts = {BATCH_PENDING: 0, BATCH_PROCESSING: 0, "completado": 0, BATCH_FAILED: 0}
    for extraction in extractions:
        summary = AIExtractionSummary.model_validate(extraction)
        summary.stats = dict(extraction.stats_json or {})
        items.append(summary)
        if extraction.status == BATCH_PENDING:
            counts[BATCH_PENDING] += 1
        elif extraction.status == BATCH_PROCESSING:
            counts[BATCH_PROCESSING] += 1
        elif extraction.status == BATCH_FAILED:
            counts[BATCH_FAILED] += 1
        else:
            counts["completado"] += 1
    return AIBatchStatusOut(
        batch_id=batch_id,
        total=len(extractions),
        pending=counts[BATCH_PENDING],
        processing=counts[BATCH_PROCESSING],
        completed=counts["completado"],
        failed=counts[BATCH_FAILED],
        items=items,
    )


def _batch_owner(extractions: list[AIExtraction], user: User) -> None:
    if not extractions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lote no encontrado")
    if user.role != "admin" and any(item.created_by_id != user.id for item in extractions):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tiene permisos para acceder a este lote.",
        )


def process_batch(batch_id: str) -> None:
    """Procesa cada documento del lote en su propia sesión y de forma aislada.

    Un error en un documento no detiene ni altera la extracción de los demás.
    """
    db = SessionLocal()
    try:
        for extraction in _batch_extractions(db, batch_id):
            if extraction.status != BATCH_PENDING:
                continue
            extraction.status = BATCH_PROCESSING
            extraction.provider = BATCH_PROCESSING
            db.commit()
            path = Path(extraction.source_file or "")
            try:
                if not path.is_file():
                    raise FileNotFoundError("El archivo cargado ya no está disponible.")
                catalog = load_catalog(db)
                learning = load_learning(db)
                bundle = analyze_document(path, extraction.filename, catalog, learning=learning)
                extraction.file_type = bundle.document.file_type
                extraction.status = "revision" if bundle.needs_review else "extraido"
                extraction.provider = bundle.provider
                extraction.ocr_used = bool(bundle.document.ocr_used)
                extraction.confidence = bundle.confidence
                extraction.needs_review = bundle.needs_review
                extraction.document_json = bundle.document.document_info()
                extraction.metadata_json = bundle.metadata
                extraction.items_json = bundle.items
                extraction.warnings_json = bundle.warnings
                extraction.stats_json = bundle.stats
                extraction.suggestions_json = bundle.suggestions
                log_action(
                    db,
                    extraction.created_by_id,
                    "ai_extract_batch",
                    "ai_extraction",
                    extraction.id,
                    f"{extraction.filename} · {len(bundle.items)} resultado(s)",
                )
                db.commit()
            except Exception as exc:  # noqa: BLE001 - se aísla el fallo por documento
                db.rollback()
                extraction = db.get(AIExtraction, extraction.id)
                if extraction is not None:
                    extraction.status = BATCH_FAILED
                    extraction.provider = BATCH_FAILED
                    extraction.warnings_json = [
                        *list(extraction.warnings_json or []),
                        f"No se pudo procesar el documento: {exc}",
                    ]
                    db.commit()
    finally:
        db.close()


def _batch_analyses(db: Session, batch_id: str) -> list[Analysis]:
    analysis_ids: list[int] = []
    for extraction in _batch_extractions(db, batch_id):
        stats = extraction.stats_json or {}
        for analysis_id in stats.get("analysis_ids") or []:
            if int(analysis_id) not in analysis_ids:
                analysis_ids.append(int(analysis_id))
        if extraction.analysis_id and extraction.analysis_id not in analysis_ids:
            analysis_ids.append(extraction.analysis_id)
    if not analysis_ids:
        return []
    analyses = (
        db.query(Analysis)
        .options(
            selectinload(Analysis.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.analyses),
        )
        .filter(Analysis.id.in_(analysis_ids))
        .order_by(Analysis.id)
        .all()
    )
    return analyses


@router.post(
    "/extract-batch",
    response_model=AIBatchStatusOut,
    status_code=status.HTTP_201_CREATED,
    summary="Analizar varios documentos con IA sin mezclar muestras",
)
async def extract_batch_endpoint(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIBatchStatusOut:
    if not settings.ai_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El módulo de análisis inteligente está desactivado en la configuración.",
        )
    if not files:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Seleccione al menos un documento para analizar.",
        )

    batch_id = uuid.uuid4().hex
    prepared: list[tuple[str, Path, str]] = []
    for position, file in enumerate(files):
        filename = file.filename or f"documento_{position + 1}"
        extension = Path(filename).suffix.lower()
        if extension not in SUPPORTED_AI_EXTENSIONS:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail=(
                    f"«{filename}» tiene un formato no soportado. Use PDF, XLSX, XLSM, CSV "
                    "o una imagen (PNG, JPG, TIFF, BMP, WEBP)."
                ),
            )
        content = await file.read()
        if not content:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"El archivo «{filename}» está vacío.",
            )
        if len(content) > settings.max_upload_mb * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"«{filename}» supera el límite de {settings.max_upload_mb} MB.",
            )
        try:
            path = save_ai_upload(filename, content)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)
            ) from exc
        prepared.append((filename, path, extension.lstrip(".")))

    total = len(prepared)
    for index, (filename, path, file_type) in enumerate(prepared):
        extraction = AIExtraction(
            created_by_id=current_user.id,
            source_file=str(path),
            filename=filename,
            file_type=file_type,
            status=BATCH_PENDING,
            provider=BATCH_PENDING,
            batch_id=batch_id,
            batch_index=index,
            batch_total=total,
            document_json={},
            metadata_json={},
            items_json=[],
            warnings_json=[],
            stats_json={},
            suggestions_json={},
        )
        db.add(extraction)
    log_action(
        db,
        current_user.id,
        "ai_extract_batch",
        "ai_batch",
        None,
        f"Lote {batch_id} · {total} documento(s)",
    )
    db.commit()
    background_tasks.add_task(process_batch, batch_id)
    return _batch_status(db, batch_id)


@router.get(
    "/batches/{batch_id}",
    response_model=AIBatchStatusOut,
    summary="Consultar el progreso de un lote de documentos",
)
def batch_status_endpoint(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIBatchStatusOut:
    extractions = _batch_extractions(db, batch_id)
    _batch_owner(extractions, current_user)
    return _batch_status(db, batch_id)


@router.get("/batches/{batch_id}/pdf", summary="Exportar un lote confirmado a PDF consolidado")
def export_batch_pdf(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    extractions = _batch_extractions(db, batch_id)
    _batch_owner(extractions, current_user)
    analyses = _batch_analyses(db, batch_id)
    if not analyses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El lote no tiene análisis confirmados para exportar.",
        )
    filename = f"AQUA_NORM_LOTE_{batch_id[:8]}.pdf"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_consolidated_pdf(analyses, path, title="Reporte consolidado del lote de análisis con IA")
    log_action(db, current_user.id, "ai_batch_export_pdf", "ai_batch", None, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=PDF_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/batches/{batch_id}/xlsx", summary="Exportar un lote confirmado a Excel consolidado")
def export_batch_xlsx(
    batch_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    extractions = _batch_extractions(db, batch_id)
    _batch_owner(extractions, current_user)
    analyses = _batch_analyses(db, batch_id)
    if not analyses:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El lote no tiene análisis confirmados para exportar.",
        )
    filename = f"AQUA_NORM_LOTE_{batch_id[:8]}.xlsx"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_consolidated_excel(analyses, path, title="Reporte consolidado del lote de análisis con IA")
    log_action(db, current_user.id, "ai_batch_export_xlsx", "ai_batch", None, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=XLSX_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


def _export_reports(db: Session, extraction: AIExtraction) -> list[LaboratoryReport]:
    stats = extraction.stats_json or {}
    ids = list(stats.get("report_ids") or [])
    if not ids and extraction.report_id:
        ids = [extraction.report_id]
    if not ids:
        return []
    reports = (
        db.query(LaboratoryReport)
        .options(
            selectinload(LaboratoryReport.results),
            selectinload(LaboratoryReport.analyses),
        )
        .filter(LaboratoryReport.id.in_(ids))
        .order_by(LaboratoryReport.id)
        .all()
    )
    return reports


def _export_analyses(db: Session, extraction: AIExtraction) -> list[Analysis]:
    stats = extraction.stats_json or {}
    ids = list(stats.get("analysis_ids") or [])
    if not ids and extraction.analysis_id:
        ids = [extraction.analysis_id]
    if not ids:
        return []
    return (
        db.query(Analysis)
        .options(
            selectinload(Analysis.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.results),
        )
        .filter(Analysis.id.in_(ids))
        .order_by(Analysis.id)
        .all()
    )


@router.get("/capabilities", response_model=AICapabilitiesOut, summary="Capacidades del módulo de IA")
def capabilities(_user: User = Depends(get_current_user)) -> AICapabilitiesOut:
    provider = llm_provider()
    return AICapabilitiesOut(
        enabled=settings.ai_enabled,
        ocr_available=ocr_available(),
        ocr_engine=ocr_engine_name(),
        llm_available=llm_available(),
        llm_provider=provider,
        llm_model=settings.ai_llm_model if provider != "none" else None,
        llm_external=llm_is_external(),
        external_allowed=bool(settings.ai_allow_external_documents),
        vision_available=vision_available(),
        vision_model=(
            settings.ai_vision_model
            if vision_available()
            else None
        ),
        supported_formats=sorted(SUPPORTED_AI_EXTENSIONS),
        max_upload_mb=settings.max_upload_mb,
        min_confidence=settings.ai_min_confidence,
        review_confidence=settings.ai_review_confidence,
        ocr=ocr_diagnostics(run_test=False),
    )


@router.get(
    "/diagnostics",
    summary="Diagnóstico del OCR (Tesseract, idiomas y PyMuPDF)",
)
def diagnostics(
    test: bool = Query(default=True, description="Ejecutar una prueba real de OCR"),
    _user: User = Depends(get_current_user),
) -> dict:
    """Comprueba cada componente del reconocimiento de documentos.

    Devuelve el estado del paquete ``pytesseract``, del binario de Tesseract,
    de los idiomas instalados, de PyMuPDF/Pillow/NumPy y, opcionalmente, el
    resultado de reconocer una imagen generada al vuelo.
    """
    return ocr_diagnostics(run_test=test)


@router.post(
    "/extract",
    response_model=AIExtractionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Analizar un documento con IA",
)
async def extract_document_endpoint(
    file: UploadFile = File(...),
    method: str = Query(default="auto", pattern="^(auto|texto|ocr|visual)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIExtractionOut:
    if not settings.ai_enabled:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="El módulo de análisis inteligente está desactivado en la configuración.",
        )
    filename = file.filename or "documento"
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_AI_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                "Formato no soportado. Use PDF, XLSX, XLSM, CSV o una imagen "
                "(PNG, JPG, TIFF, BMP, WEBP)."
            ),
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El archivo está vacío")
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"El archivo supera el límite de {settings.max_upload_mb} MB",
        )
    try:
        path = save_ai_upload(filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc

    catalog = load_catalog(db)
    learning = load_learning(db)
    try:
        # El análisis es intensivo en CPU (PyMuPDF/OCR): se ejecuta en un hilo
        # para no bloquear el bucle de eventos ni las demás peticiones.
        bundle = await run_in_threadpool(
            analyze_document, path, filename, catalog, learning=learning, method=method
        )
    except Exception as exc:  # noqa: BLE001 - se informa un error controlado
        path.unlink(missing_ok=True)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No se pudo analizar el documento: {exc}",
        ) from exc

    extraction = create_extraction(db, current_user, bundle, path, filename)
    return serialize_extraction(extraction)


@router.get("", summary="Listar extracciones inteligentes")
def list_extractions_endpoint(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    items, total = list_extractions(db, current_user, search=search, limit=limit, offset=offset)
    summaries = []
    for item in items:
        summary = AIExtractionSummary.model_validate(item)
        summary.stats = dict(item.stats_json or {})
        summaries.append(summary)
    return {
        "items": summaries,
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{extraction_id}", response_model=AIExtractionOut, summary="Obtener una extracción")
def get_extraction_endpoint(
    extraction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIExtractionOut:
    return serialize_extraction(_get_or_404(db, extraction_id, current_user))


@router.put("/{extraction_id}", response_model=AIExtractionOut, summary="Corregir una extracción")
def update_extraction_endpoint(
    extraction_id: int,
    payload: AIExtractionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIExtractionOut:
    extraction = _get_or_404(db, extraction_id, current_user)
    if extraction.status == "confirmado":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La extracción ya fue confirmada; cree un nuevo análisis para modificarla.",
        )
    extraction = update_extraction(db, extraction, payload, current_user)
    return serialize_extraction(extraction)


@router.post(
    "/{extraction_id}/retry",
    response_model=AIExtractionOut,
    summary="Reintentar la extracción con otro método de reconocimiento",
)
async def retry_extraction_endpoint(
    extraction_id: int,
    method: str = Query(
        default="auto",
        pattern="^(auto|texto|ocr|visual)$",
        description="auto | texto | ocr | visual",
    ),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIExtractionOut:
    """Vuelve a procesar el archivo original con el método indicado.

    El documento nunca se descarta: si el nuevo intento tampoco reconoce
    resultados, se conserva la extracción con su diagnóstico y el motivo del
    fallo para que el usuario pruebe otro método o corrija manualmente.
    """
    extraction = _get_or_404(db, extraction_id, current_user)
    if extraction.status == "confirmado":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La extracción ya fue confirmada; cree un nuevo análisis para reprocesarla.",
        )
    path = Path(extraction.source_file or "")
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="El archivo original ya no está disponible; vuelva a cargarlo.",
        )
    catalog = load_catalog(db)
    learning = load_learning(db)
    try:
        bundle = await run_in_threadpool(
            analyze_document,
            path,
            extraction.filename,
            catalog,
            learning=learning,
            method=method,
        )
    except Exception as exc:  # noqa: BLE001 - error controlado
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No se pudo reprocesar el documento: {exc}",
        ) from exc

    stats = dict(bundle.stats or {})
    stats["retry_method"] = method
    stats["retry_attempts"] = int((extraction.stats_json or {}).get("retry_attempts") or 0) + 1
    stats["previous_status"] = (extraction.document_json or {}).get("status")
    extraction.file_type = bundle.document.file_type
    extraction.status = "revision" if bundle.needs_review else "extraido"
    extraction.provider = bundle.provider
    extraction.ocr_used = bool(bundle.document.ocr_used)
    extraction.confidence = bundle.confidence
    extraction.needs_review = bundle.needs_review
    extraction.document_json = bundle.document.document_info()
    extraction.metadata_json = bundle.metadata
    extraction.items_json = bundle.items
    extraction.warnings_json = bundle.warnings
    extraction.stats_json = stats
    extraction.suggestions_json = bundle.suggestions
    log_action(
        db,
        current_user.id,
        "ai_retry",
        "ai_extraction",
        extraction.id,
        f"{extraction.filename} · método {method} · {len(bundle.items)} resultado(s)",
    )
    db.commit()
    db.refresh(extraction)
    return serialize_extraction(extraction)


@router.delete("/{extraction_id}", summary="Eliminar una extracción")
def delete_extraction_endpoint(
    extraction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    extraction = _get_or_404(db, extraction_id, current_user)
    delete_extraction(db, extraction, current_user)
    return {"message": "Extracción eliminada"}


@router.post(
    "/{extraction_id}/confirm",
    response_model=AIConfirmResponse,
    summary="Confirmar la vista previa y crear el informe",
)
def confirm_extraction_endpoint(
    extraction_id: int,
    payload: AIConfirmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIConfirmResponse:
    extraction = _get_or_404(db, extraction_id, current_user)
    try:
        reports, analyses, extraction = confirm_extraction(db, extraction, payload, current_user)
    except AIConfirmationError as exc:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No se pudo confirmar la extracción: {exc}",
        ) from exc

    reports = _export_reports(db, extraction)
    analyses = _export_analyses(db, extraction)
    return AIConfirmResponse(
        report=report_out(reports[0]) if reports else None,
        analysis=analysis_out(analyses[0]) if analyses else None,
        reports=[report_out(report) for report in reports],
        analyses=[analysis_out(analysis) for analysis in analyses],
        extraction=serialize_extraction(extraction),
    )


@router.get("/{extraction_id}/pdf", summary="Exportar análisis inteligente a PDF")
def export_extraction_pdf(
    extraction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    extraction = _get_or_404(db, extraction_id, current_user)
    reports = _export_reports(db, extraction)
    analyses = _export_analyses(db, extraction)
    filename = f"AQUA_NORM_IA_{_safe_filename(extraction.filename)}_{extraction.id}.pdf"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_ai_pdf(extraction, reports, analyses, path)
    log_action(db, current_user.id, "ai_export_pdf", "ai_extraction", extraction.id, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=PDF_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/{extraction_id}/xlsx", summary="Exportar análisis inteligente a Excel")
def export_extraction_xlsx(
    extraction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    extraction = _get_or_404(db, extraction_id, current_user)
    reports = _export_reports(db, extraction)
    analyses = _export_analyses(db, extraction)
    filename = f"AQUA_NORM_IA_{_safe_filename(extraction.filename)}_{extraction.id}.xlsx"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_ai_excel(extraction, reports, analyses, path)
    log_action(db, current_user.id, "ai_export_xlsx", "ai_extraction", extraction.id, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=XLSX_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )
