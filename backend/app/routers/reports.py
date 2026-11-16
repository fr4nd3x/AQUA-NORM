from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import LaboratoryReport, User
from ..schemas import (
    ParseResponse,
    ReportCreate,
    ReportOut,
    ReportResultInput,
    ReportSummary,
    ReportUpdate,
)
from ..services.audit import log_action
from ..services.parsers import build_results, find_upload, load_catalog, parse_file, save_upload
from ..services.results import add_results as _add_results
from ..services.serializers import report_out, report_summary

router = APIRouter(prefix="/reports", tags=["Informes de laboratorio"])


def _catalog(db: Session) -> list[tuple[str, list[str], str | None]]:
    return load_catalog(db)


@router.post("/upload", response_model=ParseResponse, summary="Cargar y extraer un informe")
async def upload_report(
    file: UploadFile = File(...),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ParseResponse:
    filename = file.filename or "informe"
    extension = Path(filename).suffix.lower()
    if extension not in {".pdf", ".xlsx", ".xlsm", ".csv"}:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Formato no soportado. Use PDF, XLSX, XLSM o CSV.",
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
        token, path = save_upload(filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, detail=str(exc)) from exc

    try:
        parsed = parse_file(path, filename, _catalog(db))
    except Exception as exc:  # noqa: BLE001 - se informa un error controlado al usuario
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No se pudo interpretar el archivo: {exc}",
        ) from exc

    results = build_results(parsed)
    return ParseResponse(
        file_token=token,
        filename=filename,
        file_type=parsed.file_type,
        sample_code=parsed.sample_code,
        report_name=parsed.report_name,
        laboratory=parsed.laboratory,
        sample_date=parsed.sample_date,
        results=results,
        warnings=parsed.warnings,
        needs_review=any(result.review_required for result in results),
        detected_text_preview=parsed.detected_text_preview,
    )


@router.post("", response_model=ReportOut, status_code=status.HTTP_201_CREATED, summary="Registrar informe")
def create_report(
    payload: ReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    if not payload.results:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El informe debe contener al menos un resultado.",
        )
    source_file = payload.source_filename
    upload_path = find_upload(payload.file_token)
    if upload_path is not None:
        source_file = str(upload_path)
    report = LaboratoryReport(
        sample_code=payload.sample_code.strip(),
        report_name=payload.report_name.strip(),
        laboratory=payload.laboratory,
        sample_date=payload.sample_date,
        received_date=payload.received_date,
        source_file=source_file,
        file_type=payload.file_type or "manual",
        status="procesado",
        notes=payload.notes,
        metadata_json={"source_filename": payload.source_filename or (upload_path.name if upload_path else None)},
        created_by_id=current_user.id,
    )
    db.add(report)
    db.flush()
    _add_results(db, report, payload.results)
    log_action(db, current_user.id, "create", "report", report.id, report.sample_code)
    db.commit()
    db.refresh(report)
    return report_out(report)


@router.get("", summary="Listar informes")
def list_reports(
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(LaboratoryReport).options(
        selectinload(LaboratoryReport.results),
        selectinload(LaboratoryReport.analyses),
    )
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            or_(
                LaboratoryReport.sample_code.ilike(pattern),
                LaboratoryReport.report_name.ilike(pattern),
                LaboratoryReport.laboratory.ilike(pattern),
            )
        )
    total = query.count()
    reports = query.order_by(LaboratoryReport.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "items": [report_summary(report) for report in reports],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


def _get_report(db: Session, report_id: int) -> LaboratoryReport:
    report = (
        db.query(LaboratoryReport)
        .options(
            selectinload(LaboratoryReport.results),
            selectinload(LaboratoryReport.analyses),
        )
        .filter(LaboratoryReport.id == report_id)
        .first()
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Informe no encontrado")
    return report


@router.get("/{report_id}", response_model=ReportOut, summary="Obtener informe")
def get_report(
    report_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    return report_out(_get_report(db, report_id))


@router.put("/{report_id}", response_model=ReportOut, summary="Editar informe")
def update_report(
    report_id: int,
    payload: ReportUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    report = _get_report(db, report_id)
    if current_user.role != "admin" and report.created_by_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No puede editar este informe")
    data = payload.model_dump(exclude_unset=True)
    for field in ("sample_code", "report_name", "laboratory", "sample_date", "received_date", "notes"):
        if field in data:
            setattr(report, field, data[field])
    if payload.results is not None:
        report.results.clear()
        db.flush()
        _add_results(db, report, payload.results)
    log_action(db, current_user.id, "update", "report", report.id, report.sample_code)
    db.commit()
    db.refresh(report)
    return report_out(report)


@router.delete("/{report_id}", summary="Eliminar informe")
def delete_report(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = _get_report(db, report_id)
    if current_user.role != "admin" and report.created_by_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No puede eliminar este informe")
    log_action(db, current_user.id, "delete", "report", report.id, report.sample_code)
    db.delete(report)
    db.commit()
    return {"message": "Informe eliminado"}
