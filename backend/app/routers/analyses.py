from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload, selectinload

from ..database import get_db
from ..deps import get_current_user
from ..models import Analysis, LaboratoryReport, NormCategory, Normative, NormSubcategory, User
from ..schemas import (
    AnalysisCreate,
    AnalysisOut,
    AnalysisResultOut,
    AnalysisSummary,
    ManualAnalysisCreate,
)
from ..services.audit import log_action
from ..services.comparison import run_comparison
from ..services.results import add_results
from ..services.serializers import analysis_out, analysis_summary

router = APIRouter(prefix="/analyses", tags=["Análisis y comparación"])

_REPORT_LOAD = (
    selectinload(Analysis.report).selectinload(LaboratoryReport.results),
    selectinload(Analysis.report).selectinload(LaboratoryReport.analyses),
)


def _get_analysis(db: Session, analysis_id: int) -> Analysis:
    analysis = (
        db.query(Analysis)
        .options(
            selectinload(Analysis.results),
            *_REPORT_LOAD,
            joinedload(Analysis.owner),
        )
        .filter(Analysis.id == analysis_id)
        .first()
    )
    if analysis is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Análisis no encontrado")
    return analysis


def _get_report(db: Session, report_id: int) -> LaboratoryReport:
    report = (
        db.query(LaboratoryReport)
        .options(selectinload(LaboratoryReport.results))
        .filter(LaboratoryReport.id == report_id)
        .first()
    )
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Informe no encontrado")
    if not report.results:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El informe no contiene resultados para comparar.",
        )
    return report


@router.post("", response_model=AnalysisOut, status_code=status.HTTP_201_CREATED, summary="Ejecutar comparación normativa")
def create_analysis(
    payload: AnalysisCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    report = _get_report(db, payload.report_id)
    normative = (
        db.query(Normative)
        .options(
            selectinload(Normative.categories)
            .selectinload(NormCategory.subcategories)
            .selectinload(NormSubcategory.limits)
        )
        .filter(Normative.id == payload.normative_id)
        .first()
    )
    if normative is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Normativa no encontrada")
    if not normative.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La normativa está inactiva")

    subcategory: NormSubcategory | None = None
    if payload.subcategory_id is not None:
        subcategory = db.get(NormSubcategory, payload.subcategory_id)
        if subcategory is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subcategoría no encontrada")
        if subcategory.category.normative_id != normative.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La subcategoría no pertenece a la normativa seleccionada.",
            )
    elif normative.code.upper().startswith("DS004"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Para el D.S. 004-2017-MINAM debe seleccionar una subcategoría (A1, A2, A3, B1, B2, "
                "C1-C4, D1, D2 o E1-E3), porque los ECA dependen del tipo de cuerpo de agua."
            ),
        )

    try:
        analysis = run_comparison(
            db=db,
            report=report,
            normative=normative,
            subcategory=subcategory,
            condition=payload.condition,
            context=payload.context,
            created_by_id=current_user.id,
        )
    except Exception as exc:  # noqa: BLE001 - se devuelve un error controlado
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No se pudo completar la comparación: {exc}",
        ) from exc

    analysis.notes = payload.notes or analysis.notes
    db.add(analysis)
    log_action(
        db,
        current_user.id,
        "create",
        "analysis",
        None,
        f"{report.sample_code} · {normative.short_name} · {subcategory.name if subcategory else 'Toda la norma'}",
    )
    db.commit()
    return analysis_out(_get_analysis(db, analysis.id))


def _get_normative_for_manual(db: Session, normative_id: int) -> Normative:
    normative = (
        db.query(Normative)
        .options(
            selectinload(Normative.categories)
            .selectinload(NormCategory.subcategories)
            .selectinload(NormSubcategory.limits)
        )
        .filter(Normative.id == normative_id)
        .first()
    )
    if normative is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Normativa no encontrada")
    if not normative.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La normativa está inactiva")
    return normative


@router.post(
    "/manual",
    response_model=AnalysisOut,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar análisis manual y comparar",
)
def create_manual_analysis(
    payload: ManualAnalysisCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    """Crea el informe con los datos ingresados a mano y ejecuta el motor común."""
    normative = _get_normative_for_manual(db, payload.normative_id)

    subcategory: NormSubcategory | None = None
    if payload.subcategory_id is not None:
        subcategory = db.get(NormSubcategory, payload.subcategory_id)
        if subcategory is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subcategoría no encontrada")
        if subcategory.category.normative_id != normative.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La subcategoría no pertenece a la normativa seleccionada.",
            )
    elif normative.code.upper().startswith("DS004"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Para el D.S. 004-2017-MINAM debe seleccionar una subcategoría (A1, A2, A3, B1, B2, "
                "C1-C4, D1, D2 o E1-E3), porque los ECA dependen del tipo de cuerpo de agua."
            ),
        )

    report = LaboratoryReport(
        sample_code=payload.sample_code.strip(),
        report_name=payload.report_name.strip(),
        laboratory=payload.laboratory,
        sample_date=payload.sample_date,
        received_date=payload.received_date,
        source_file=None,
        file_type="manual",
        status="procesado",
        notes=payload.report_notes,
        metadata_json={"source": "análisis manual"},
        created_by_id=current_user.id,
    )
    db.add(report)
    db.flush()
    add_results(db, report, payload.results)
    db.flush()

    try:
        analysis = run_comparison(
            db=db,
            report=report,
            normative=normative,
            subcategory=subcategory,
            condition=payload.condition,
            context=payload.context,
            created_by_id=current_user.id,
        )
    except Exception as exc:  # noqa: BLE001 - se devuelve un error controlado
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"No se pudo completar la comparación: {exc}",
        ) from exc

    analysis.notes = payload.notes or analysis.notes
    db.add(analysis)
    log_action(
        db,
        current_user.id,
        "create_manual",
        "analysis",
        None,
        f"{report.sample_code} · {normative.short_name} · {subcategory.name if subcategory else 'Toda la norma'}",
    )
    db.commit()
    return analysis_out(_get_analysis(db, analysis.id))


@router.get("", summary="Listar análisis")
def list_analyses(
    report_id: int | None = Query(default=None),
    normative_id: int | None = Query(default=None),
    analysis_status: str | None = Query(default=None, alias="status", max_length=40),
    search: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Analysis).options(*_REPORT_LOAD)
    if report_id is not None:
        query = query.filter(Analysis.report_id == report_id)
    if normative_id is not None:
        query = query.filter(Analysis.normative_id == normative_id)
    if analysis_status:
        query = query.filter(Analysis.status == analysis_status)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.join(LaboratoryReport).filter(
            or_(
                LaboratoryReport.sample_code.ilike(pattern),
                LaboratoryReport.report_name.ilike(pattern),
                Analysis.normative_label.ilike(pattern),
                Analysis.subcategory_label.ilike(pattern),
            )
        )
    total = query.count()
    analyses = query.order_by(Analysis.created_at.desc()).offset(offset).limit(limit).all()
    return {
        "items": [analysis_summary(analysis) for analysis in analyses],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.get("/{analysis_id}", response_model=AnalysisOut, summary="Obtener análisis")
def get_analysis(
    analysis_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    return analysis_out(_get_analysis(db, analysis_id))


@router.get("/{analysis_id}/results", response_model=list[AnalysisResultOut], summary="Resultados del análisis")
def get_analysis_results(
    analysis_id: int,
    analysis_status: str | None = Query(default=None, alias="status", max_length=30),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AnalysisResultOut]:
    analysis = _get_analysis(db, analysis_id)
    results = analysis.results
    if analysis_status:
        results = [result for result in results if result.status == analysis_status]
    return [AnalysisResultOut.model_validate(result) for result in results]


@router.post("/{analysis_id}/recalculate", response_model=AnalysisOut, status_code=status.HTTP_201_CREATED, summary="Recalcular análisis")
def recalculate_analysis(
    analysis_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalysisOut:
    original = _get_analysis(db, analysis_id)
    report = _get_report(db, original.report_id)
    normative = db.get(Normative, original.normative_id)
    if normative is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Normativa no encontrada")
    subcategory = db.get(NormSubcategory, original.subcategory_id) if original.subcategory_id else None
    new_analysis = run_comparison(
        db=db,
        report=report,
        normative=normative,
        subcategory=subcategory,
        condition=original.condition,
        context=original.context_json or {},
        created_by_id=current_user.id,
    )
    new_analysis.notes = f"Recalculado a partir del análisis #{original.id}." + (
        f" {new_analysis.notes}" if new_analysis.notes else ""
    )
    db.add(new_analysis)
    db.flush()
    log_action(db, current_user.id, "recalculate", "analysis", original.id, f"Nuevo análisis #{new_analysis.id}")
    db.commit()
    return analysis_out(_get_analysis(db, new_analysis.id))


@router.delete("/{analysis_id}", summary="Eliminar análisis")
def delete_analysis(
    analysis_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    analysis = _get_analysis(db, analysis_id)
    if current_user.role != "admin" and analysis.created_by_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="No puede eliminar este análisis")
    log_action(db, current_user.id, "delete", "analysis", analysis.id, analysis.normative_label)
    db.delete(analysis)
    db.commit()
    return {"message": "Análisis eliminado"}
