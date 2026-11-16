from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import Analysis, NormCategory, Normative, NormLimit, NormSubcategory, User
from ..schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    NormLimitCreate,
    NormLimitOut,
    NormLimitUpdate,
    NormativeOut,
    SubcategoryCreate,
    SubcategoryOut,
    SubcategoryUpdate,
)
from ..services.audit import log_action
from ..services.normalizer import normalize_parameter, slugify
from ..services.serializers import category_out, limit_out, normative_out, subcategory_out

router = APIRouter(prefix="/normatives", tags=["Base normativa"])

_LIMIT_LOAD = (
    selectinload(Normative.categories)
    .selectinload(NormCategory.subcategories)
    .selectinload(NormSubcategory.limits),
    selectinload(Normative.limits),
)


def _get_normative(db: Session, normative_id: int) -> Normative:
    normative = (
        db.query(Normative)
        .options(*_LIMIT_LOAD)
        .filter(Normative.id == normative_id)
        .first()
    )
    if normative is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Normativa no encontrada")
    return normative


def _get_limit(db: Session, limit_id: int) -> NormLimit:
    limit = db.get(NormLimit, limit_id)
    if limit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Límite normativo no encontrado")
    return limit


def _validate_operator(operator: str, minimum: float | None, maximum: float | None, value_text: str | None) -> None:
    if operator in ("lte", "lt") and maximum is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El operador requiere un valor máximo")
    if operator in ("gte", "gt") and minimum is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El operador requiere un valor mínimo")
    if operator == "range" and (minimum is None or maximum is None):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El rango requiere valor mínimo y máximo")
    if operator == "eq" and maximum is None and not value_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El operador requiere un valor o texto normativo")
    if operator == "variation" and maximum is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La variación requiere un valor máximo")
    if minimum is not None and maximum is not None and minimum > maximum:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El mínimo no puede superar al máximo")


# ---------------------------------------------------------------------------
# Rutas estáticas primero (evitan conflictos con /{normative_id})
# ---------------------------------------------------------------------------
@router.put("/limits/{limit_id}", response_model=NormLimitOut, summary="Editar límite normativo (admin)")
def update_limit(
    limit_id: int,
    payload: NormLimitUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> NormLimitOut:
    limit = _get_limit(db, limit_id)
    data = payload.model_dump(exclude_unset=True)
    if "parameter_name" in data and data["parameter_name"]:
        limit.parameter_name = data["parameter_name"].strip()
        normalized = normalize_parameter(limit.parameter_name)
        limit.parameter_key = normalized.parameter_key if normalized.matched else slugify(limit.parameter_name)
    for field in (
        "parameter_type",
        "operator",
        "limit_min",
        "limit_max",
        "unit",
        "basis",
        "value_text",
        "condition",
        "annex",
        "notes",
        "special_rule",
        "is_active",
    ):
        if field in data:
            setattr(limit, field, data[field])
    _validate_operator(limit.operator, limit.limit_min, limit.limit_max, limit.value_text)
    log_action(db, admin.id, "update", "norm_limit", limit.id, limit.parameter_name)
    db.commit()
    db.refresh(limit)
    return limit_out(limit)


@router.delete("/limits/{limit_id}", summary="Eliminar límite normativo (admin)")
def delete_limit(
    limit_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    limit = _get_limit(db, limit_id)
    log_action(db, admin.id, "delete", "norm_limit", limit.id, limit.parameter_name)
    db.delete(limit)
    db.commit()
    return {"message": "Límite eliminado"}


@router.put("/categories/{category_id}", response_model=CategoryOut, summary="Editar categoría (admin)")
def update_category(
    category_id: int,
    payload: CategoryUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CategoryOut:
    category = db.get(NormCategory, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada")
    data = payload.model_dump(exclude_unset=True)
    if "code" in data and data["code"]:
        exists = (
            db.query(NormCategory)
            .filter(
                NormCategory.normative_id == category.normative_id,
                NormCategory.code == data["code"],
                NormCategory.id != category.id,
            )
            .first()
        )
        if exists:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El código de categoría ya existe")
    for field, value in data.items():
        setattr(category, field, value)
    log_action(db, admin.id, "update", "norm_category", category.id, category.code)
    db.commit()
    db.refresh(category)
    return category_out(category)


@router.delete("/categories/{category_id}", summary="Eliminar categoría (admin)")
def delete_category(
    category_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    category = db.get(NormCategory, category_id)
    if category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada")
    subcategory_ids = [sub.id for sub in category.subcategories]
    if subcategory_ids:
        used = db.query(Analysis).filter(Analysis.subcategory_id.in_(subcategory_ids)).count()
        if used:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="No se puede eliminar: existen análisis históricos asociados a esta categoría.",
            )
        db.query(NormLimit).filter(NormLimit.subcategory_id.in_(subcategory_ids)).delete(synchronize_session=False)
    db.query(NormLimit).filter(
        NormLimit.normative_id == category.normative_id,
        NormLimit.subcategory_id.is_(None),
    ).delete(synchronize_session=False)
    log_action(db, admin.id, "delete", "norm_category", category.id, category.code)
    db.delete(category)
    db.commit()
    return {"message": "Categoría eliminada"}


@router.put("/subcategories/{subcategory_id}", response_model=SubcategoryOut, summary="Editar subcategoría (admin)")
def update_subcategory(
    subcategory_id: int,
    payload: SubcategoryUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SubcategoryOut:
    subcategory = db.get(NormSubcategory, subcategory_id)
    if subcategory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subcategoría no encontrada")
    data = payload.model_dump(exclude_unset=True)
    if "code" in data and data["code"]:
        exists = (
            db.query(NormSubcategory)
            .filter(
                NormSubcategory.category_id == subcategory.category_id,
                NormSubcategory.code == data["code"],
                NormSubcategory.id != subcategory.id,
            )
            .first()
        )
        if exists:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El código de subcategoría ya existe")
    for field, value in data.items():
        setattr(subcategory, field, value)
    log_action(db, admin.id, "update", "norm_subcategory", subcategory.id, subcategory.code)
    db.commit()
    db.refresh(subcategory)
    return subcategory_out(subcategory)


@router.delete("/subcategories/{subcategory_id}", summary="Eliminar subcategoría (admin)")
def delete_subcategory(
    subcategory_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict:
    subcategory = db.get(NormSubcategory, subcategory_id)
    if subcategory is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subcategoría no encontrada")
    used = db.query(Analysis).filter(Analysis.subcategory_id == subcategory.id).count()
    if used:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No se puede eliminar: existen análisis históricos asociados a esta subcategoría.",
        )
    db.query(NormLimit).filter(NormLimit.subcategory_id == subcategory.id).delete(synchronize_session=False)
    log_action(db, admin.id, "delete", "norm_subcategory", subcategory.id, subcategory.code)
    db.delete(subcategory)
    db.commit()
    return {"message": "Subcategoría eliminada"}


# ---------------------------------------------------------------------------
# Normativas
# ---------------------------------------------------------------------------
@router.get("", response_model=list[NormativeOut], summary="Listar normativas")
def list_normatives(
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NormativeOut]:
    normatives = db.query(Normative).options(*_LIMIT_LOAD).order_by(Normative.id).all()
    return [normative_out(normative) for normative in normatives]


@router.get("/{normative_id}", response_model=NormativeOut, summary="Obtener normativa con su árbol")
def get_normative(
    normative_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NormativeOut:
    return normative_out(_get_normative(db, normative_id))


@router.get("/{normative_id}/limits", response_model=list[NormLimitOut], summary="Listar límites normativos")
def list_limits(
    normative_id: int,
    subcategory_id: int | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    condition: str | None = Query(default=None, max_length=255),
    limit: int = Query(default=1000, ge=1, le=2000),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NormLimitOut]:
    _get_normative(db, normative_id)
    query = db.query(NormLimit).filter(NormLimit.normative_id == normative_id)
    if subcategory_id is not None:
        subcategory = db.get(NormSubcategory, subcategory_id)
        if subcategory is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subcategoría no encontrada")
        query = query.filter(NormLimit.subcategory_id == subcategory_id)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            (NormLimit.parameter_name.ilike(pattern)) | (NormLimit.parameter_key.ilike(pattern))
        )
    if condition:
        query = query.filter(NormLimit.condition == condition)
    limits = (
        query.order_by(NormLimit.subcategory_id, NormLimit.parameter_name, NormLimit.id)
        .limit(limit)
        .all()
    )
    return [limit_out(item) for item in limits]


@router.get("/{normative_id}/conditions", summary="Condiciones normativas disponibles")
def list_conditions(
    normative_id: int,
    subcategory_id: int | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _get_normative(db, normative_id)
    query = db.query(NormLimit).filter(
        NormLimit.normative_id == normative_id,
        NormLimit.condition.is_not(None),
    )
    if subcategory_id is not None:
        query = query.filter(NormLimit.subcategory_id == subcategory_id)
    limits = query.all()
    conditions = sorted({item.condition for item in limits if item.condition})
    by_parameter: dict[str, list[str]] = {}
    for item in limits:
        if item.condition:
            by_parameter.setdefault(item.parameter_name, [])
            if item.condition not in by_parameter[item.parameter_name]:
                by_parameter[item.parameter_name].append(item.condition)
    return {"conditions": conditions, "by_parameter": by_parameter}


@router.post("/{normative_id}/limits", response_model=NormLimitOut, status_code=status.HTTP_201_CREATED, summary="Crear límite normativo (admin)")
def create_limit(
    normative_id: int,
    payload: NormLimitCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> NormLimitOut:
    normative = _get_normative(db, normative_id)
    subcategory_id = payload.subcategory_id
    if subcategory_id is not None:
        subcategory = db.get(NormSubcategory, subcategory_id)
        if subcategory is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subcategoría no encontrada")
        if subcategory.category.normative_id != normative.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="La subcategoría no pertenece a la normativa indicada",
            )
    _validate_operator(payload.operator, payload.limit_min, payload.limit_max, payload.value_text)
    normalized = normalize_parameter(payload.parameter_name)
    value_text = payload.value_text
    if payload.operator == "absence" and not value_text:
        value_text = "Ausencia"
    if payload.operator == "presence" and not value_text:
        value_text = "Presencia"
    limit = NormLimit(
        normative_id=normative.id,
        subcategory_id=subcategory_id,
        parameter_key=normalized.parameter_key if normalized.matched else slugify(payload.parameter_name),
        parameter_name=payload.parameter_name.strip(),
        parameter_type=payload.parameter_type or "General",
        operator=payload.operator,
        limit_min=payload.limit_min,
        limit_max=payload.limit_max,
        unit=payload.unit,
        basis=payload.basis,
        value_text=value_text,
        condition=payload.condition,
        annex=payload.annex,
        notes=payload.notes,
        special_rule=payload.special_rule,
        is_active=True,
    )
    db.add(limit)
    db.flush()
    log_action(db, admin.id, "create", "norm_limit", limit.id, f"{normative.code}: {limit.parameter_name}")
    db.commit()
    db.refresh(limit)
    return limit_out(limit)


@router.post("/{normative_id}/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED, summary="Crear categoría (admin)")
def create_category(
    normative_id: int,
    payload: CategoryCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> CategoryOut:
    normative = _get_normative(db, normative_id)
    exists = (
        db.query(NormCategory)
        .filter(NormCategory.normative_id == normative.id, NormCategory.code == payload.code)
        .first()
    )
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El código de categoría ya existe")
    max_order = db.query(func.max(NormCategory.order)).filter(NormCategory.normative_id == normative.id).scalar()
    category = NormCategory(
        normative_id=normative.id,
        code=payload.code.strip(),
        name=payload.name.strip(),
        description=payload.description,
        order=(max_order or 0) + 1,
    )
    db.add(category)
    db.flush()
    log_action(db, admin.id, "create", "norm_category", category.id, category.code)
    db.commit()
    db.refresh(category)
    return category_out(category)


@router.post("/{normative_id}/subcategories", response_model=SubcategoryOut, status_code=status.HTTP_201_CREATED, summary="Crear subcategoría (admin)")
def create_subcategory(
    normative_id: int,
    payload: SubcategoryCreate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> SubcategoryOut:
    _get_normative(db, normative_id)
    category = db.get(NormCategory, payload.category_id)
    if category is None or category.normative_id != normative_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La categoría no pertenece a la normativa indicada",
        )
    exists = (
        db.query(NormSubcategory)
        .filter(NormSubcategory.category_id == category.id, NormSubcategory.code == payload.code)
        .first()
    )
    if exists:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El código de subcategoría ya existe")
    max_order = db.query(func.max(NormSubcategory.order)).filter(NormSubcategory.category_id == category.id).scalar()
    subcategory = NormSubcategory(
        category_id=category.id,
        code=payload.code.strip(),
        name=payload.name.strip(),
        description=payload.description,
        order=(max_order or 0) + 1,
    )
    db.add(subcategory)
    db.flush()
    log_action(db, admin.id, "create", "norm_subcategory", subcategory.id, subcategory.code)
    db.commit()
    db.refresh(subcategory)
    return subcategory_out(subcategory)
