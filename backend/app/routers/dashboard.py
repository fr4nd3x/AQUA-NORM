from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from ..config import settings
from ..database import get_db
from ..deps import get_current_user
from ..models import (
    Analysis,
    AnalysisResult,
    LaboratoryReport,
    Normative,
    Parameter,
    ReportResult,
    User,
)
from ..services.comparison import CUMPLE, NO_CUMPLE, NO_ENCONTRADO
from ..services.serializers import analysis_summary, report_summary

router = APIRouter(prefix="/dashboard", tags=["Panel principal"])


def _month_keys(count: int = 6) -> list[str]:
    today = datetime.now(timezone.utc).date().replace(day=1)
    keys: list[str] = []
    for offset in range(count - 1, -1, -1):
        year = today.year
        month = today.month - offset
        while month <= 0:
            month += 12
            year -= 1
        keys.append(f"{year:04d}-{month:02d}")
    return keys


@router.get("/summary", summary="Resumen del panel principal")
def summary(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    total_reports = db.query(func.count(LaboratoryReport.id)).scalar() or 0
    total_analyses = db.query(func.count(Analysis.id)).scalar() or 0
    total_parameters = db.query(func.count(Parameter.id)).scalar() or 0
    total_normatives = db.query(func.count(Normative.id)).scalar() or 0
    total_users = db.query(func.count(User.id)).scalar() or 0
    pending_review = db.query(func.count(ReportResult.id)).filter(ReportResult.review_required.is_(True)).scalar() or 0

    status_rows = (
        db.query(AnalysisResult.status, func.count(AnalysisResult.id))
        .group_by(AnalysisResult.status)
        .all()
    )
    status_counts = {CUMPLE: 0, NO_CUMPLE: 0, "NO EVALUABLE": 0, NO_ENCONTRADO: 0}
    for status_name, count in status_rows:
        status_counts[status_name] = count

    totals = db.query(
        func.coalesce(func.sum(Analysis.compliant), 0),
        func.coalesce(func.sum(Analysis.non_compliant), 0),
        func.coalesce(func.sum(Analysis.not_evaluable), 0),
        func.coalesce(func.sum(Analysis.total_evaluated), 0),
        func.coalesce(func.sum(Analysis.total_applicable), 0),
        func.coalesce(func.sum(Analysis.found), 0),
        func.coalesce(func.sum(Analysis.not_found), 0),
    ).first()
    (
        compliant_total,
        non_compliant_total,
        not_evaluable_total,
        evaluated_total,
        applicable_total,
        found_total,
        not_found_total,
    ) = totals
    denominator = compliant_total + non_compliant_total
    compliance_percentage = round(compliant_total / denominator * 100, 2) if denominator else 0.0

    recent_analyses = (
        db.query(Analysis)
        .options(
            selectinload(Analysis.report).selectinload(LaboratoryReport.results),
            selectinload(Analysis.report).selectinload(LaboratoryReport.analyses),
        )
        .order_by(Analysis.created_at.desc())
        .limit(5)
        .all()
    )
    recent_reports = (
        db.query(LaboratoryReport)
        .options(
            selectinload(LaboratoryReport.results),
            selectinload(LaboratoryReport.analyses),
        )
        .order_by(LaboratoryReport.created_at.desc())
        .limit(5)
        .all()
    )

    top_rows = (
        db.query(AnalysisResult.parameter_name, func.count(AnalysisResult.id).label("total"))
        .filter(AnalysisResult.status == NO_CUMPLE)
        .group_by(AnalysisResult.parameter_name)
        .order_by(func.count(AnalysisResult.id).desc())
        .limit(8)
        .all()
    )
    top_non_compliant = [{"parameter": name, "count": count} for name, count in top_rows]

    monthly_map = {key: {"month": key, "analyses": 0, "compliant": 0, "non_compliant": 0} for key in _month_keys(6)}
    for analysis in db.query(Analysis).all():
        key = analysis.created_at.strftime("%Y-%m") if analysis.created_at else None
        if key in monthly_map:
            monthly_map[key]["analyses"] += 1
            monthly_map[key]["compliant"] += analysis.compliant
            monthly_map[key]["non_compliant"] += analysis.non_compliant
    monthly_trend = []
    for entry in monthly_map.values():
        denominator_month = entry["compliant"] + entry["non_compliant"]
        monthly_trend.append(
            {
                "month": entry["month"],
                "analyses": entry["analyses"],
                "compliance": round(entry["compliant"] / denominator_month * 100, 2) if denominator_month else 0.0,
            }
        )

    standards = []
    for normative in db.query(Normative).order_by(Normative.id).all():
        standards.append(
            {
                "id": normative.id,
                "code": normative.code,
                "name": normative.name,
                "short_name": normative.short_name,
                "version": normative.version,
                "scope": normative.scope,
                "limits_count": len(normative.limits),
                "analyses_count": db.query(func.count(Analysis.id)).filter(Analysis.normative_id == normative.id).scalar() or 0,
            }
        )

    return {
        "counts": {
            "reports": total_reports,
            "analyses": total_analyses,
            "parameters": total_parameters,
            "normatives": total_normatives,
            "users": total_users,
            "pending_review": pending_review,
        },
        "compliance": {
            "compliant": compliant_total,
            "non_compliant": non_compliant_total,
            "not_evaluable": not_evaluable_total,
            "not_found": not_found_total,
            "evaluated": evaluated_total,
            "applicable": applicable_total,
            "found": found_total,
            "percentage": compliance_percentage,
        },
        "status_distribution": status_counts,
        "recent_analyses": [analysis_summary(analysis) for analysis in recent_analyses],
        "recent_reports": [report_summary(report) for report in recent_reports],
        "top_non_compliant": top_non_compliant,
        "monthly_trend": monthly_trend,
        "standards": standards,
        "system": {
            "app_name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "database": settings.database_url.split(":", 1)[0],
        },
    }
