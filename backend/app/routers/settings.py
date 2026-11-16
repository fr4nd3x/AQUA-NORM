from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from ..config import settings as app_settings
from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import (
    Analysis,
    AuditLog,
    LaboratoryReport,
    Normative,
    Parameter,
    ReportResult,
    User,
)
from ..schemas import ChangePasswordRequest, ProfileUpdate, UserOut
from ..security import create_access_token, hash_password, verify_password
from ..services.audit import log_action
from ..services.normalizer import infer_basis, normalize_parameter, parse_value
from ..services.serializers import report_summary, user_out

router = APIRouter(prefix="/settings", tags=["Configuración"])

_DEMO_RESULTS = [
    ("pH", "7.4", "Unidad de pH", "SM 4500-H B"),
    ("Turbiedad", "2.1", "UNT", "SM 2130 B"),
    ("Color", "8", "UCV", "SM 2120 C"),
    ("Conductividad", "520", "µS/cm", "SM 2510 B"),
    ("Nitratos", "12.5", "mg/L", "SM 4500-NO3 E"),
    ("Nitritos", "0.05", "mg/L", "SM 4500-NO2 B"),
    ("Plomo", "0.008", "mg/L", "EPA 200.8"),
    ("Arsénico", "0.004", "mg/L", "EPA 200.8"),
    ("Cloro residual libre", "0.8", "mg/L", "SM 4500-Cl G"),
    ("Bacterias coliformes totales", "0", "UFC/100 mL", "SM 9222 B"),
    ("Escherichia coli", "0", "UFC/100 mL", "SM 9222 B"),
    ("Dureza total", "180", "mg/L", "SM 2340 C"),
]


@router.get("", summary="Información y configuración del sistema")
def get_settings(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    normatives = db.query(Normative).order_by(Normative.id).all()
    return {
        "app": {
            "name": app_settings.app_name,
            "version": app_settings.app_version,
            "environment": app_settings.environment,
            "max_upload_mb": app_settings.max_upload_mb,
            "database": app_settings.database_url.split(":", 1)[0],
        },
        "counts": {
            "users": db.query(func.count(User.id)).scalar() or 0,
            "parameters": db.query(func.count(Parameter.id)).scalar() or 0,
            "reports": db.query(func.count(LaboratoryReport.id)).scalar() or 0,
            "analyses": db.query(func.count(Analysis.id)).scalar() or 0,
        },
        "standards": [
            {
                "id": normative.id,
                "code": normative.code,
                "name": normative.name,
                "short_name": normative.short_name,
                "authority": normative.authority,
                "version": normative.version,
                "scope": normative.scope,
                "source_url": normative.source_url,
                "limits_count": len(normative.limits),
                "is_active": normative.is_active,
            }
            for normative in normatives
        ],
    }


@router.put("/profile", summary="Actualizar perfil")
def update_profile(
    payload: ProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email, User.id != current_user.id).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El correo ya está registrado")
    current_user.full_name = payload.full_name.strip()
    current_user.email = email
    log_action(db, current_user.id, "update_profile", "user", current_user.id)
    db.commit()
    db.refresh(current_user)
    token = create_access_token(current_user.email, current_user.role)
    return {"user": user_out(current_user), "access_token": token}


@router.post("/change-password", summary="Cambiar contraseña")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if not verify_password(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La contraseña actual no es correcta")
    current_user.hashed_password = hash_password(payload.new_password)
    log_action(db, current_user.id, "change_password", "user", current_user.id)
    db.commit()
    return {"message": "Contraseña actualizada correctamente"}


@router.get("/audit-logs", summary="Registro de auditoría (admin)")
def audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(AuditLog).outerjoin(User, AuditLog.user_id == User.id)
    total = query.count()
    rows = (
        query.options(selectinload(AuditLog.user))
        .order_by(AuditLog.created_at.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "items": [
            {
                "id": row.id,
                "action": row.action,
                "entity": row.entity,
                "entity_id": row.entity_id,
                "detail": row.detail,
                "created_at": row.created_at,
                "user_email": row.user.email if row.user else None,
                "user_name": row.user.full_name if row.user else None,
            }
            for row in rows
        ],
        "total": total,
        "limit": limit,
        "offset": offset,
    }


@router.post("/demo-data", status_code=status.HTTP_201_CREATED, summary="Crear informe de demostración (admin)")
def create_demo_data(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    from ..services.parsers import load_catalog

    catalog = load_catalog(db)
    parameter_map = {parameter.parameter_key: parameter for parameter in db.query(Parameter).all()}
    report = LaboratoryReport(
        sample_code=f"DEMO-{date.today().strftime('%Y%m%d')}",
        report_name="DEMO · Informe de ejemplo",
        laboratory="Laboratorio de demostración",
        sample_date=date.today(),
        file_type="manual",
        status="procesado",
        notes="Informe de ejemplo creado desde Configuración. No corresponde a una muestra real.",
        metadata_json={"is_demo": True},
        created_by_id=admin.id,
    )
    db.add(report)
    db.flush()
    for index, (raw_name, value_text, unit, method) in enumerate(_DEMO_RESULTS):
        normalized = normalize_parameter(raw_name, catalog)
        parsed = parse_value(value_text)
        parameter = parameter_map.get(normalized.parameter_key)
        db.add(
            ReportResult(
                report_id=report.id,
                parameter_id=parameter.id if parameter else None,
                raw_parameter=raw_name,
                parameter_name=normalized.canonical_name,
                parameter_key=normalized.parameter_key,
                value_text=value_text,
                value_numeric=parsed.numeric,
                qualifier=parsed.qualifier,
                unit=unit,
                basis=infer_basis(raw_name, unit),
                method=method,
                raw_value=value_text,
                row_order=index,
                review_required=False,
            )
        )
    log_action(db, admin.id, "create_demo", "report", report.id, report.sample_code)
    db.commit()
    db.refresh(report)
    return {"message": "Informe de demostración creado", "report": report_summary(report)}
