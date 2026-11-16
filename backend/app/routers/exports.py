from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, joinedload, selectinload
from starlette.background import BackgroundTask

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import Analysis, LaboratoryReport, User
from ..services.audit import log_action
from ..services.reports import (
    export_analysis_excel,
    export_analysis_pdf,
    export_consolidated_excel,
    export_consolidated_pdf,
    export_report_excel,
)

router = APIRouter(prefix="/exports", tags=["Reportes y exportaciones"])

PDF_MEDIA = "application/pdf"
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _safe_filename(value: str, fallback: str = "reporte") -> str:
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", value or "").strip("_")
    return text[:80] or fallback


def _check_access(user: User, owner_id: int | None) -> None:
    if user.role != "admin" and owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No tiene permisos para exportar este registro.",
        )


def _analysis_for_export(db: Session, analysis_id: int) -> Analysis:
    analysis = (
        db.query(Analysis)
        .options(
            selectinload(Analysis.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.analyses),
            joinedload(Analysis.owner),
        )
        .filter(Analysis.id == analysis_id)
        .first()
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Análisis no encontrado")
    return analysis


def _report_for_export(db: Session, report_id: int) -> LaboratoryReport:
    report = (
        db.query(LaboratoryReport)
        .options(selectinload(LaboratoryReport.results), joinedload(LaboratoryReport.owner))
        .filter(LaboratoryReport.id == report_id)
        .first()
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Informe no encontrado")
    return report


def _analyses_for_export(db: Session, ids: list[int]) -> list[Analysis]:
    if not ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Seleccione al menos un análisis para exportar.",
        )
    analyses = (
        db.query(Analysis)
        .options(
            selectinload(Analysis.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.analyses),
            joinedload(Analysis.owner),
        )
        .filter(Analysis.id.in_(ids))
        .all()
    )
    by_id = {analysis.id: analysis for analysis in analyses}
    ordered = [by_id[analysis_id] for analysis_id in ids if analysis_id in by_id]
    if len(ordered) != len(ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uno o más análisis no existen.")
    return ordered


def _parse_ids(raw: str) -> list[int]:
    values: list[int] = []
    for part in str(raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            value = int(part)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La lista de análisis debe contener identificadores numéricos.",
            ) from exc
        if value not in values:
            values.append(value)
    return values


# Las rutas consolidadas se declaran antes de /analyses/{analysis_id}/... para
# que "consolidated" no se interprete como un identificador numérico.
@router.get("/analyses/consolidated/pdf", summary="Exportar análisis seleccionados a PDF consolidado")
def consolidated_pdf(
    ids: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    analyses = _analyses_for_export(db, _parse_ids(ids))
    for analysis in analyses:
        _check_access(current_user, analysis.created_by_id)
    filename = f"AQUA_NORM_CONSOLIDADO_{uuid.uuid4().hex[:8]}.pdf"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_consolidated_pdf(analyses, path)
    log_action(db, current_user.id, "export_consolidated_pdf", "analysis", None, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=PDF_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/analyses/consolidated/xlsx", summary="Exportar análisis seleccionados a Excel consolidado")
def consolidated_xlsx(
    ids: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    analyses = _analyses_for_export(db, _parse_ids(ids))
    for analysis in analyses:
        _check_access(current_user, analysis.created_by_id)
    filename = f"AQUA_NORM_CONSOLIDADO_{uuid.uuid4().hex[:8]}.xlsx"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_consolidated_excel(analyses, path)
    log_action(db, current_user.id, "export_consolidated_xlsx", "analysis", None, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=XLSX_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/analyses/{analysis_id}/pdf", summary="Exportar análisis a PDF")
def analysis_pdf(
    analysis_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    analysis = _analysis_for_export(db, analysis_id)
    _check_access(current_user, analysis.created_by_id)
    filename = f"AQUA_NORM_{_safe_filename(analysis.report.sample_code)}_{analysis.id}.pdf"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_analysis_pdf(analysis, path)
    log_action(db, current_user.id, "export_pdf", "analysis", analysis.id, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=PDF_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/analyses/{analysis_id}/xlsx", summary="Exportar análisis a Excel")
def analysis_xlsx(
    analysis_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    analysis = _analysis_for_export(db, analysis_id)
    _check_access(current_user, analysis.created_by_id)
    filename = f"AQUA_NORM_{_safe_filename(analysis.report.sample_code)}_{analysis.id}.xlsx"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_analysis_excel(analysis, path)
    log_action(db, current_user.id, "export_xlsx", "analysis", analysis.id, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=XLSX_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


@router.get("/reports/{report_id}/xlsx", summary="Exportar resultados del informe a Excel")
def report_xlsx(
    report_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    report = _report_for_export(db, report_id)
    _check_access(current_user, report.created_by_id)
    filename = f"AQUA_NORM_INFORME_{_safe_filename(report.sample_code)}_{report.id}.xlsx"
    path = Path(settings.export_dir) / f"{uuid.uuid4().hex}_{filename}"
    export_report_excel(report, path)
    log_action(db, current_user.id, "export_report_xlsx", "report", report.id, filename)
    db.commit()
    return FileResponse(
        path,
        media_type=XLSX_MEDIA,
        filename=filename,
        background=BackgroundTask(path.unlink, missing_ok=True),
    )
