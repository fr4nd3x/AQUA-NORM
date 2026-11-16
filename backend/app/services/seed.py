from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.orm import Session

from ..config import DATA_DIR, settings
from ..models import (
    NormCategory,
    Normative,
    NormLimit,
    NormSubcategory,
    Parameter,
    User,
)
from ..security import hash_password
from .normalizer import (
    DEFAULT_UNITS,
    PARAMETER_ALIASES,
    PARAMETER_CATEGORIES,
    normalize_parameter,
    slugify,
)

STANDARD_FILES = ("ds031.json", "ds004.json")


def _iter_limits(payload: dict):
    for category in payload.get("categories", []):
        for subcategory in category.get("subcategories", []):
            for group in subcategory.get("groups", []):
                for limit in group.get("limits", []):
                    yield category, subcategory, group, limit


def _seed_parameters(db: Session, payloads: list[dict]) -> None:
    """Construye el catálogo de parámetros a partir de los alias y las normas."""
    catalog: dict[str, dict] = {}

    def add(canonical: str, aliases: list[str], unit: str | None, category: str) -> None:
        key = slugify(canonical)
        entry = catalog.setdefault(
            key,
            {"canonical_name": canonical, "aliases": [], "default_unit": unit, "category": category},
        )
        if unit and not entry["default_unit"]:
            entry["default_unit"] = unit
        for alias in aliases:
            alias = alias.strip()
            if alias and alias.lower() != canonical.lower() and alias not in entry["aliases"]:
                entry["aliases"].append(alias)

    for canonical, aliases in PARAMETER_ALIASES.items():
        add(canonical, aliases, DEFAULT_UNITS.get(canonical), PARAMETER_CATEGORIES.get(canonical, "General"))

    for payload in payloads:
        for _cat, _sub, group, limit in _iter_limits(payload):
            raw_name = limit["parameter"]
            normalized = normalize_parameter(raw_name)
            canonical = normalized.canonical_name if normalized.matched else raw_name
            aliases = list(PARAMETER_ALIASES.get(canonical, []))
            if raw_name.lower() != canonical.lower():
                aliases.append(raw_name)
            add(
                canonical,
                aliases,
                DEFAULT_UNITS.get(canonical) or limit.get("unit"),
                PARAMETER_CATEGORIES.get(canonical) or group.get("parameter_type") or "General",
            )

    for key, data in catalog.items():
        existing = db.query(Parameter).filter(Parameter.parameter_key == key).first()
        if existing:
            existing.canonical_name = data["canonical_name"]
            existing.category = data["category"]
            existing.default_unit = data["default_unit"]
            existing.aliases = data["aliases"]
        else:
            db.add(
                Parameter(
                    canonical_name=data["canonical_name"],
                    parameter_key=key,
                    category=data["category"],
                    default_unit=data["default_unit"],
                    aliases=data["aliases"],
                )
            )


def _seed_normative(db: Session, payload: dict, force: bool = False) -> Normative:
    normative = db.query(Normative).filter(Normative.code == payload["code"]).first()
    if normative and not force:
        return normative
    if normative and force:
        db.delete(normative)
        db.flush()

    normative = Normative(
        code=payload["code"],
        name=payload["name"],
        short_name=payload["short_name"],
        authority=payload["authority"],
        version=payload["version"],
        scope=payload["scope"],
        source_url=payload.get("source_url"),
        notes=payload.get("notes"),
        is_active=True,
    )
    db.add(normative)
    db.flush()

    for cat_order, category in enumerate(payload.get("categories", [])):
        norm_category = NormCategory(
            normative_id=normative.id,
            code=category["code"],
            name=category["name"],
            description=category.get("description"),
            order=cat_order,
        )
        db.add(norm_category)
        db.flush()

        for sub_order, subcategory in enumerate(category.get("subcategories", [])):
            norm_sub = NormSubcategory(
                category_id=norm_category.id,
                code=subcategory["code"],
                name=subcategory["name"],
                description=subcategory.get("description"),
                order=sub_order,
            )
            db.add(norm_sub)
            db.flush()

            for group in subcategory.get("groups", []):
                for limit in group.get("limits", []):
                    operator = limit.get("operator", "lte")
                    if operator == "na":
                        continue
                    limit_max = limit.get("max")
                    limit_min = limit.get("min")
                    if operator == "lt":
                        limit_max = limit.get("max")
                    if operator == "gt":
                        limit_min = limit.get("min")
                    db.add(
                        NormLimit(
                            normative_id=normative.id,
                            subcategory_id=norm_sub.id,
                            parameter_key=slugify(limit["parameter"]),
                            parameter_name=limit["parameter"],
                            parameter_type=group.get("parameter_type") or limit.get("parameter_type") or "General",
                            operator=operator,
                            limit_min=limit_min,
                            limit_max=limit_max,
                            unit=limit.get("unit"),
                            basis=limit.get("basis"),
                            value_text=limit.get("value_text"),
                            condition=limit.get("condition"),
                            annex=limit.get("annex"),
                            notes=limit.get("notes"),
                            special_rule=limit.get("special_rule"),
                            is_active=True,
                        )
                    )
    db.flush()
    return normative


def _seed_users(db: Session) -> None:
    users = [
        ("Administrador AQUA NORM", settings.demo_admin_email, settings.demo_admin_password, "admin"),
        ("Analista AQUA NORM", settings.demo_analyst_email, settings.demo_analyst_password, "analyst"),
    ]
    for full_name, email, password, role in users:
        if not db.query(User).filter(User.email == email).first():
            db.add(
                User(
                    full_name=full_name,
                    email=email,
                    hashed_password=hash_password(password),
                    role=role,
                    is_active=True,
                )
            )


def seed_database(db: Session, force: bool = False) -> dict:
    payloads: list[dict] = []
    for filename in STANDARD_FILES:
        path: Path = DATA_DIR / filename
        if not path.exists():
            continue
        payloads.append(json.loads(path.read_text(encoding="utf-8")))

    _seed_users(db)
    _seed_parameters(db, payloads)
    db.flush()

    for payload in payloads:
        _seed_normative(db, payload, force=force)

    db.commit()
    return {
        "normatives": db.query(Normative).count(),
        "limits": db.query(NormLimit).count(),
        "parameters": db.query(Parameter).count(),
        "users": db.query(User).count(),
    }
