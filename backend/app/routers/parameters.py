from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import Parameter, ReportResult, User
from ..schemas import ParameterCreate, ParameterOut, ParameterUpdate
from ..services.audit import log_action
from ..services.normalizer import normalize_text, slugify
from ..services.serializers import parameter_out

router = APIRouter(prefix="/parameters", tags=["Parámetros"])


def _serialize(parameter: Parameter) -> ParameterOut:
    return parameter_out(parameter)


@router.get("", response_model=list[ParameterOut], summary="Catálogo de parámetros")
def list_parameters(
    search: str | None = Query(default=None, max_length=120),
    category: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=500, ge=1, le=2000),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ParameterOut]:
    parameters = db.query(Parameter).order_by(Parameter.canonical_name).all()
    if category:
        category_norm = normalize_text(category)
        parameters = [p for p in parameters if normalize_text(p.category) == category_norm]
    if search:
        needle = normalize_text(search)
        filtered: list[Parameter] = []
        for parameter in parameters:
            haystack = " ".join(
                [parameter.canonical_name, parameter.parameter_key, parameter.category, *(parameter.aliases or [])]
            )
            if needle in normalize_text(haystack):
                filtered.append(parameter)
        parameters = filtered
    return [_serialize(parameter) for parameter in parameters[:limit]]


@router.get("/categories", response_model=list[str], summary="Categorías de parámetros")
def list_categories(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[str]:
    rows = db.query(Parameter.category).distinct().order_by(Parameter.category).all()
    return [row[0] for row in rows if row[0]]


@router.post("", response_model=ParameterOut, status_code=status.HTTP_201_CREATED, summary="Crear parámetro (admin)")
def create_parameter(
    payload: ParameterCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ParameterOut:
    key = slugify(payload.canonical_name)
    if db.query(Parameter).filter(Parameter.parameter_key == key).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ya existe un parámetro con esa clave")
    parameter = Parameter(
        canonical_name=payload.canonical_name.strip(),
        parameter_key=key,
        category=payload.category.strip() or "General",
        default_unit=payload.default_unit,
        aliases=[alias.strip() for alias in payload.aliases if alias.strip()],
        description=payload.description,
    )
    db.add(parameter)
    db.flush()
    log_action(db, admin.id, "create", "parameter", parameter.id, parameter.canonical_name)
    db.commit()
    db.refresh(parameter)
    return _serialize(parameter)


@router.put("/{parameter_id}", response_model=ParameterOut, summary="Editar parámetro (admin)")
def update_parameter(
    parameter_id: int,
    payload: ParameterUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> ParameterOut:
    parameter = db.get(Parameter, parameter_id)
    if parameter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parámetro no encontrado")
    if payload.canonical_name is not None:
        parameter.canonical_name = payload.canonical_name.strip()
        parameter.parameter_key = slugify(parameter.canonical_name)
    if payload.category is not None:
        parameter.category = payload.category.strip() or "General"
    if payload.default_unit is not None:
        parameter.default_unit = payload.default_unit or None
    if payload.aliases is not None:
        parameter.aliases = [alias.strip() for alias in payload.aliases if alias.strip()]
    if payload.description is not None:
        parameter.description = payload.description
    log_action(db, admin.id, "update", "parameter", parameter.id, parameter.canonical_name)
    db.commit()
    db.refresh(parameter)
    return _serialize(parameter)


@router.delete("/{parameter_id}", summary="Eliminar parámetro (admin)")
def delete_parameter(
    parameter_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    parameter = db.get(Parameter, parameter_id)
    if parameter is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parámetro no encontrado")
    in_use = db.query(ReportResult).filter(ReportResult.parameter_id == parameter.id).count()
    if in_use:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"No se puede eliminar: el parámetro está asociado a {in_use} resultado(s) de informes.",
        )
    log_action(db, admin.id, "delete", "parameter", parameter.id, parameter.canonical_name)
    db.delete(parameter)
    db.commit()
    return {"message": "Parámetro eliminado"}
