"""Aprendizaje asistido a partir de ejemplos validados por un administrador.

El módulo no memoriza documentos: deriva reglas reutilizables (alias de
parámetros, alias de unidades, sinónimos de encabezados, firmas de columnas y
títulos de sección) que después se aplican a informes con estructura similar.

Seguridad:

* Sólo se usan ejemplos en estado ``validado`` y activos.
* Cuando dos ejemplos proponen destinos distintos para el mismo alias, la
  regla se descarta y se registra como conflicto. Nunca se adivina.
* El aprendizaje afecta únicamente al reconocimiento y la estandarización; no
  altera límites normativos, conversiones ni estados de cumplimiento.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Iterable

from sqlalchemy.orm import Session

from ...models import AITrainingExample
from ..normalizer import normalize_text

HEADER_ROLES: tuple[str, ...] = (
    "parameter",
    "value",
    "unit",
    "method",
    "sample",
    "detection",
)

# Encabezados que ya reconoce el motor. Se excluyen del aprendizaje para no
# inflar el perfil con sinónimos redundantes.
BASE_HEADERS: dict[str, tuple[str, ...]] = {
    "parameter": (
        "parametro",
        "parametros",
        "analito",
        "analitos",
        "ensayo",
        "analisis",
        "determinacion",
        "descripcion",
        "prueba",
        "nombre del parametro",
        "nombre del ensayo",
    ),
    "value": (
        "resultado",
        "resultado obtenido",
        "valor",
        "valor obtenido",
        "concentracion",
        "medida",
        "lectura",
        "cuantificacion",
    ),
    "unit": ("unidad", "unidades", "unidad de medida", "u.m", "um", "expresion"),
    "method": ("metodo", "metodo de ensayo", "tecnica", "procedimiento", "metodologia"),
    "sample": (
        "muestra",
        "codigo de muestra",
        "codigo",
        "sample id",
        "identificacion de la muestra",
        "id muestra",
    ),
    "detection": ("limite de deteccion", "limite deteccion", "ld", "l.d.", "detection limit"),
}


@dataclass
class LearningProfile:
    """Reglas reutilizables agregadas de todos los ejemplos validados."""

    example_count: int = 0
    parameter_aliases: dict[str, str] = field(default_factory=dict)
    unit_aliases: dict[str, str] = field(default_factory=dict)
    headers: dict[str, list[str]] = field(default_factory=dict)
    wide_headers: list[str] = field(default_factory=list)
    column_signatures: list[dict[str, Any]] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)

    @property
    def has_rules(self) -> bool:
        return bool(
            self.parameter_aliases
            or self.unit_aliases
            or self.headers
            or self.wide_headers
            or self.column_signatures
        )

    def header_tuple(self, role: str) -> tuple[str, ...]:
        """Encabezados base del rol más los sinónimos aprendidos."""
        base = BASE_HEADERS.get(role, ())
        learned = self.headers.get(role, [])
        seen = set(base)
        extra = [value for value in learned if value not in seen]
        return tuple((*base, *extra))

    def to_dict(self) -> dict[str, Any]:
        return {
            "example_count": self.example_count,
            "parameter_aliases": dict(sorted(self.parameter_aliases.items())),
            "unit_aliases": dict(sorted(self.unit_aliases.items())),
            "headers": {role: list(values) for role, values in sorted(self.headers.items())},
            "wide_headers": list(self.wide_headers),
            "column_signatures": list(self.column_signatures),
            "sections": list(self.sections),
            "conflicts": list(self.conflicts),
        }

    def summary(self) -> dict[str, Any]:
        return {
            "parameter_aliases": len(self.parameter_aliases),
            "unit_aliases": len(self.unit_aliases),
            "headers": sum(len(values) for values in self.headers.values()),
            "wide_headers": len(self.wide_headers),
            "column_signatures": len(self.column_signatures),
            "sections": len(self.sections),
            "conflicts": len(self.conflicts),
        }


def _clean(value: Any) -> str:
    return str(value or "").strip()


def _alias_key(value: Any) -> str:
    return normalize_text(_clean(value))


def _item_canonical(item: dict[str, Any]) -> str | None:
    name = _clean(item.get("parameter_name"))
    if not name:
        return None
    if not item.get("matched"):
        return None
    return name


def _headers_from_item(item: dict[str, Any]) -> dict[str, list[str]]:
    headers: dict[str, list[str]] = defaultdict(list)
    column_headers = item.get("column_headers")
    if isinstance(column_headers, dict):
        for role, value in column_headers.items():
            text = _clean(value)
            if role in HEADER_ROLES and text:
                headers[role].append(text)
    column_header = _clean(item.get("column_header"))
    if column_header:
        headers["parameter"].append(column_header)
    return dict(headers)


def derive_profile(
    original: dict[str, Any],
    corrected: dict[str, Any],
    *,
    laboratory: str | None = None,
    report_type: str | None = None,
    structure: str | None = None,
) -> dict[str, Any]:
    """Deriva un perfil reutilizable comparando la IA original con la corregida.

    ``original`` nunca se modifica. El perfil sólo contiene reglas generales:
    no guarda valores, fechas ni resultados del documento.
    """
    original_items = {
        str(item.get("id")): item
        for item in (original.get("items") or [])
        if isinstance(item, dict)
    }
    corrected_items = [item for item in (corrected.get("items") or []) if isinstance(item, dict)]

    parameter_votes: dict[str, set[str]] = defaultdict(set)
    unit_votes: dict[str, set[str]] = defaultdict(set)
    header_votes: dict[str, set[str]] = defaultdict(set)
    wide_votes: set[str] = set()
    section_votes: set[str] = set()
    signatures: dict[str, dict[str, Any]] = {}

    for item in corrected_items:
        canonical = _item_canonical(item)
        raw_parameter = _clean(item.get("raw_parameter"))
        raw_key = _alias_key(raw_parameter)
        if canonical and raw_key and raw_key != _alias_key(canonical):
            parameter_votes[raw_key].add(canonical)

        unit_raw = _clean(item.get("unit_raw"))
        unit = _clean(item.get("unit"))
        if unit and unit_raw and _alias_key(unit_raw) != _alias_key(unit):
            unit_votes[_alias_key(unit_raw)].add(unit)

        for role, values in _headers_from_item(item).items():
            for value in values:
                key = _alias_key(value)
                if not key or key in BASE_HEADERS.get(role, ()):
                    continue
                header_votes[role].add(key)
                if role == "parameter" and item.get("column_header"):
                    wide_votes.add(key)

        section = _clean(item.get("section"))
        if section:
            section_votes.add(_alias_key(section))

        # Firma de columnas: qué encabezado ocupaba cada rol en esta tabla.
        signature_headers = {
            role: _alias_key(value)
            for role, value in (item.get("column_headers") or {}).items()
            if _alias_key(value)
        }
        if signature_headers:
            layout = _clean(corrected.get("document", {}).get("layout")) or "desconocida"
            signature_key = f"{layout}:{sorted(signature_headers.items())}"
            signatures.setdefault(
                signature_key,
                {
                    "layout": layout,
                    "headers": signature_headers,
                    "parameter_header": _alias_key(item.get("column_header")) or None,
                },
            )

    # El original también aporta los encabezados detectados, incluso si el
    # administrador no cambió la fila. Así el perfil aprende la plantilla.
    for item in original_items.values():
        for role, values in _headers_from_item(item).items():
            for value in values:
                key = _alias_key(value)
                if not key or key in BASE_HEADERS.get(role, ()):
                    continue
                header_votes[role].add(key)
                if role == "parameter" and item.get("column_header"):
                    wide_votes.add(key)

    return {
        "laboratory": _clean(laboratory) or None,
        "report_type": _clean(report_type) or None,
        "structure": _clean(structure) or None,
        "parameter_aliases": {
            key: sorted(values)[0] for key, values in parameter_votes.items() if len(values) == 1
        },
        "unit_aliases": {
            key: sorted(values)[0] for key, values in unit_votes.items() if len(values) == 1
        },
        "headers": {role: sorted(values) for role, values in header_votes.items() if values},
        "wide_headers": sorted(wide_votes),
        "column_signatures": list(signatures.values()),
        "sections": sorted(section_votes),
        "ambiguous_parameter_aliases": sorted(
            key for key, values in parameter_votes.items() if len(values) > 1
        ),
        "ambiguous_unit_aliases": sorted(key for key, values in unit_votes.items() if len(values) > 1),
    }


def aggregate_profiles(profiles: Iterable[dict[str, Any]]) -> LearningProfile:
    """Agrega perfiles descartando cualquier regla con destinos en conflicto."""
    profile_list = [profile for profile in profiles if isinstance(profile, dict)]
    parameter_votes: dict[str, set[str]] = defaultdict(set)
    unit_votes: dict[str, set[str]] = defaultdict(set)
    headers: dict[str, set[str]] = defaultdict(set)
    wide_headers: set[str] = set()
    sections: set[str] = set()
    signatures: dict[str, dict[str, Any]] = {}
    conflicts: set[str] = set()

    for profile in profile_list:
        for key, value in (profile.get("parameter_aliases") or {}).items():
            if key and value:
                parameter_votes[str(key)].add(str(value))
        for key in profile.get("ambiguous_parameter_aliases") or []:
            conflicts.add(f"alias de parámetro ambiguo: {key}")
        for key, value in (profile.get("unit_aliases") or {}).items():
            if key and value:
                unit_votes[str(key)].add(str(value))
        for key in profile.get("ambiguous_unit_aliases") or []:
            conflicts.add(f"alias de unidad ambiguo: {key}")
        for role, values in (profile.get("headers") or {}).items():
            if role not in HEADER_ROLES:
                continue
            for value in values or []:
                key = _alias_key(value)
                if key:
                    headers[role].add(key)
        for value in profile.get("wide_headers") or []:
            key = _alias_key(value)
            if key:
                wide_headers.add(key)
        for value in profile.get("sections") or []:
            key = _alias_key(value)
            if key:
                sections.add(key)
        for signature in profile.get("column_signatures") or []:
            if not isinstance(signature, dict):
                continue
            layout = _clean(signature.get("layout")) or "desconocida"
            signature_headers = {
                role: _alias_key(value)
                for role, value in (signature.get("headers") or {}).items()
                if role in HEADER_ROLES and _alias_key(value)
            }
            if not signature_headers:
                continue
            key = f"{layout}:{sorted(signature_headers.items())}"
            signatures.setdefault(
                key,
                {
                    "layout": layout,
                    "headers": signature_headers,
                    "parameter_header": _alias_key(signature.get("parameter_header")) or None,
                },
            )

    parameter_aliases: dict[str, str] = {}
    for key, values in parameter_votes.items():
        if len(values) == 1:
            parameter_aliases[key] = next(iter(values))
        else:
            conflicts.add(f"alias de parámetro en conflicto: {key}")

    unit_aliases: dict[str, str] = {}
    for key, values in unit_votes.items():
        if len(values) == 1:
            unit_aliases[key] = next(iter(values))
        else:
            conflicts.add(f"alias de unidad en conflicto: {key}")

    # Un encabezado aprendido no puede pertenecer a dos roles distintos.
    role_by_header: dict[str, set[str]] = defaultdict(set)
    for role, values in headers.items():
        for value in values:
            role_by_header[value].add(role)
    for value, roles in role_by_header.items():
        if len(roles) > 1:
            conflicts.add(f"encabezado con roles en conflicto: {value}")

    cleaned_headers: dict[str, list[str]] = {}
    for role, values in headers.items():
        cleaned_headers[role] = sorted(
            value for value in values if len(role_by_header.get(value, set())) == 1
        )

    return LearningProfile(
        example_count=len(profile_list),
        parameter_aliases=parameter_aliases,
        unit_aliases=unit_aliases,
        headers={role: values for role, values in cleaned_headers.items() if values},
        wide_headers=sorted(wide_headers),
        column_signatures=list(signatures.values()),
        sections=sorted(sections),
        conflicts=sorted(conflicts),
    )


def load_learning(db: Session) -> LearningProfile:
    """Carga el perfil agregado de los ejemplos validados y activos."""
    examples = (
        db.query(AITrainingExample)
        .filter(
            AITrainingExample.status == "validado",
            AITrainingExample.is_active.is_(True),
        )
        .all()
    )
    return aggregate_profiles(example.profile_json or {} for example in examples)


def empty_profile() -> LearningProfile:
    return LearningProfile()
