"""Estandarización, validación y ordenamiento de resultados extraídos."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Iterable

from ...config import settings
from ..normalizer import (
    infer_basis,
    normalize_text,
    normalize_unit,
    parse_value,
    split_value_unit,
    unit_dimension,
)
from .matching import match_parameter
from .learning import LearningProfile
from .types import RawItem

# Clasificación de muestras de control/QC.
_CONTROL_SAMPLE_PATTERN = re.compile(
    r"\b(blanco|blk|adici[oó]n|spike|std|est[aá]ndar|recuperaci[oó]n|rango|dup|duplicad[oa]|"
    r"control|lcs|mrc|fortificad[oa]|matriz\s+fortificada)\b",
    re.IGNORECASE,
)


def _sample_type(sample_code: str | None) -> str:
    if not sample_code:
        return "muestra"
    return "control" if _CONTROL_SAMPLE_PATTERN.search(str(sample_code)) else "muestra"


_ORIGINAL_SAMPLE_SUFFIX = re.compile(
    r"\s*\(\s*(?:original|muestra\s+original|muestra\s+original\s+duplicad[oa]?)\s*\)\s*$",
    re.IGNORECASE,
)


def _normalize_sample_code(sample_code: str | None) -> str | None:
    """Unifica rótulos como «CAP-01 (Original)» con el código de muestra base.

    «Original» identifica la misma muestra ya listada en los resultados, no una
    muestra distinta. Los duplicados («Dup») se conservan como controles para
    que el motor pueda excluirlos de la evaluación de cumplimiento.
    """
    if not sample_code:
        return None
    text = re.sub(r"\s+", " ", str(sample_code)).strip()
    text = _ORIGINAL_SAMPLE_SUFFIX.sub("", text).strip()
    return text or None


# Orden técnico preestablecido para presentar los resultados.
_PARAMETER_ORDER: tuple[str, ...] = (
    "pH",
    "Temperatura",
    "Conductividad",
    "Turbiedad",
    "Color",
    "Color aparente",
    "Sólidos totales disueltos",
    "Sólidos disueltos totales",
    "Sólidos suspendidos totales",
    "Oxígeno disuelto",
    "Demanda bioquímica de oxígeno (DBO5)",
    "Demanda química de oxígeno (DQO)",
    "Cloruros",
    "Sulfatos",
    "Dureza total",
    "Dureza cálcica",
    "Bicarbonatos",
    "Nitratos",
    "Nitritos",
    "Nitratos + Nitritos",
    "Amoniaco",
    "Amoniaco- N",
    "Amoniaco total",
    "Nitrógeno total",
    "Fósforo total",
    "Fenoles",
    "Sulfuros",
    "Detergentes (SAAM)",
    "Aceites y grasas",
    "Hidrocarburos totales de petróleo",
    "Hidrocarburos de petróleo",
    "Cianuro",
    "Cianuro total",
    "Cianuro libre",
    "Cianuro Wad",
    "Cloro",
    "Cloro residual libre",
    "Flúor",
    "Fluoruros",
    "Aluminio",
    "Antimonio",
    "Arsénico",
    "Bario",
    "Berilio",
    "Boro",
    "Cadmio",
    "Calcio",
    "Cobalto",
    "Cobre",
    "Cromo total",
    "Cromo VI",
    "Hierro",
    "Litio",
    "Magnesio",
    "Manganeso",
    "Mercurio",
    "Molibdeno",
    "Níquel",
    "Plata",
    "Plomo",
    "Potasio",
    "Selenio",
    "Sodio",
    "Talio",
    "Uranio",
    "Vanadio",
    "Zinc",
    "Bacterias coliformes totales",
    "Coliformes totales",
    "Bacterias coliformes termotolerantes",
    "Coliformes termotolerantes",
    "Escherichia coli",
    "Bacterias heterotróficas",
    "Enterococos intestinales",
    "Huevos y larvas de helmintos, quistes y ooquistes de protozoarios patógenos",
    "Formas parasitarias",
    "Huevos de helmintos",
    "Giardia duodenalis",
    "Organismos de vida libre",
    "Vibrio cholerae",
    "Salmonella spp",
    "Virus",
    "Olor",
    "Sabor",
    "Materiales flotantes de origen antropogénico",
    "Actividad global α",
    "Actividad global β",
    "Dosis de referencia total",
)
_ORDER_INDEX = {normalize_text(name): index for index, name in enumerate(_PARAMETER_ORDER)}


def _order_rank(name: str) -> int:
    return _ORDER_INDEX.get(normalize_text(name), 1000)


def _is_qualitative(parsed) -> bool:
    return bool(parsed.is_absence or parsed.is_presence or parsed.qualitative)


def _unit_issue(
    unit: str | None,
    default_unit: str | None,
    numeric: float | None,
    parsed,
    parameter_name: str | None = None,
) -> tuple[bool | None, str | None]:
    """Devuelve (compatible, problema)."""
    if not unit:
        # Parámetros adimensionales (pH, conductividad sin unidad explícita en
        # algunos informes) no exigen una unidad: marcar «falta unidad» en pH
        # genera ruido y oculta problemas reales.
        if normalize_text(parameter_name) == "ph":
            return True, None
        if numeric is not None:
            return None, "El resultado numérico no indica unidad."
        return None, None
    if unit in ("—", "Aceptable") or _is_qualitative(parsed):
        return True, None
    dimension = unit_dimension(unit)
    if dimension is None:
        return False, f"La unidad «{unit}» no es reconocible."
    if default_unit:
        default_dimension = unit_dimension(default_unit)
        if default_dimension and dimension != default_dimension:
            return False, (
                f"La unidad «{unit}» no es compatible con la unidad esperada "
                f"«{default_unit}» para este parámetro."
            )
    return True, None


def _value_issues(parameter_name: str, parsed, value_text: str | None) -> list[str]:
    issues: list[str] = []
    numeric = parsed.numeric
    if value_text is None or not str(value_text).strip():
        issues.append("La fila no contiene un resultado; no se completa ningún valor.")
        return issues
    if numeric is None and not _is_qualitative(parsed) and not parsed.is_range:
        issues.append("No se pudo interpretar el resultado como valor numérico, intervalo o cualitativo.")
        return issues
    if parsed.is_range:
        return issues
    if numeric is None:
        return issues
    key = normalize_text(parameter_name)
    if key == "ph" and not (0 <= numeric <= 14):
        issues.append("El pH está fuera del intervalo físico 0–14; posible error de lectura.")
    if key == "temperatura" and not (-5 <= numeric <= 60):
        issues.append("La temperatura está fuera de un intervalo típico de agua; verifique el valor.")
    if key == "conductividad" and not (0 < numeric <= 1_000_000):
        issues.append("La conductividad está fuera de un intervalo físicamente posible; verifique el valor y la unidad.")
    if key == "turbiedad" and not (0 <= numeric <= 100_000):
        issues.append("La turbiedad está fuera de un intervalo típico; verifique el valor y la unidad.")
    if key in {"solidos totales disueltos", "solidos disueltos totales"} and not (0 <= numeric <= 1_000_000):
        issues.append("Los sólidos disueltos están fuera de un intervalo típico; verifique el valor y la unidad.")
    if numeric < 0:
        issues.append("El resultado es negativo; verifique la lectura.")
    if numeric > 1e9:
        issues.append("El resultado es inusualmente alto; verifique la lectura y la unidad.")
    return issues


def _confidence(match_confidence: float, parsed, unit_compatible: bool | None, issues: list[str]) -> float:
    if match_confidence <= 0:
        return 0.0
    if parsed.numeric is not None or parsed.is_range:
        value_factor = 1.0
    elif _is_qualitative(parsed):
        value_factor = 0.95
    elif parsed.text:
        value_factor = 0.35
    else:
        value_factor = 0.2
    if unit_compatible is True:
        unit_factor = 1.0
    elif unit_compatible is False:
        unit_factor = 0.45
    else:
        unit_factor = 0.7
    confidence = match_confidence * value_factor * unit_factor
    if issues:
        confidence = min(confidence, 0.7)
    return round(max(0.0, min(1.0, confidence)), 3)


def _item_id(index: int, raw: RawItem) -> str:
    parts = [str(index), raw.page or 0, raw.table_index or 0, raw.row_index or 0, raw.column_index or 0]
    return "item-" + "-".join(str(part) for part in parts)


def standardize_items(
    raw_items: Iterable[RawItem],
    catalog: list[tuple[str, list[str], str | None]],
    llm_suggestions: dict[str, dict[str, Any]] | None = None,
    learning: LearningProfile | None = None,
) -> tuple[list[dict[str, Any]], list[str], dict[str, Any]]:
    """Convierte filas crudas en resultados estandarizados y validados."""
    raw_list = list(raw_items)
    default_units = {canonical: unit for canonical, _aliases, unit in catalog}
    parameter_aliases = learning.parameter_aliases if learning else None
    unit_aliases = learning.unit_aliases if learning else None
    items: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen_warnings: set[str] = set()

    def _learned_unit(value: str | None) -> str | None:
        normalized = normalize_unit(value)
        if not normalized or not unit_aliases:
            return normalized
        return unit_aliases.get(normalize_text(normalized), normalized)

    for index, raw in enumerate(raw_list):
        parsed = parse_value(raw.value_text)
        unit = _learned_unit(raw.unit_raw) if raw.unit_raw else None
        unit_detected_from_value = bool(raw.unit_detected_from_value)
        # Algunos PDF/OCR ponen la unidad dentro de la celda de resultado. Se
        # separa sólo si la unidad es reconocible y se conserva el texto original.
        inline_value, inline_unit = split_value_unit(raw.value_text)
        if inline_unit:
            if not unit:
                unit = _learned_unit(inline_unit)
                unit_detected_from_value = True
                parsed = parse_value(inline_value)
            elif normalize_unit(inline_unit) != normalize_unit(unit):
                parsed = parse_value(inline_value)
        if unit == "—" and parsed.numeric is not None:
            unit = None
        basis = infer_basis(raw.raw_parameter, unit)
        match = match_parameter(
            raw.raw_parameter,
            catalog,
            unit=unit,
            llm_suggestions=llm_suggestions,
            learned_aliases=parameter_aliases,
        )
        default_unit = default_units.get(match.canonical_name)
        unit_compatible, unit_issue = _unit_issue(
            unit, default_unit, parsed.numeric, parsed, match.canonical_name
        )
        issues = list(match.issues)
        if inline_unit and raw.unit_raw and normalize_unit(inline_unit) != normalize_unit(unit):
            issues.append(
                f"La celda de resultado incluye la unidad «{inline_unit}», distinta de la "
                f"columna de unidad «{raw.unit_raw}». Confirme cuál corresponde."
            )
        if inline_unit and not raw.unit_raw:
            issues.append(
                f"La unidad «{inline_unit}» se detectó dentro de la celda de resultado; "
                "verifique que corresponda al parámetro."
            )
        if unit_issue:
            issues.append(unit_issue)
        issues.extend(_value_issues(match.canonical_name, parsed, raw.value_text))
        if raw.location == "vision-ia":
            issues.append(
                "Fila sugerida por IA multimodal; revise el valor contra la imagen del informe."
            )
        if not raw.raw_parameter or len(normalize_text(raw.raw_parameter)) < 2:
            issues.append("El nombre del parámetro es demasiado corto o está vacío.")

        confidence = _confidence(match.confidence, parsed, unit_compatible, issues)
        review = bool(match.review_required or issues or confidence < settings.ai_review_confidence)
        sample_code = _normalize_sample_code(raw.sample_code)

        item = {
            "id": _item_id(index, raw),
            "raw_parameter": raw.raw_parameter,
            "parameter_name": match.canonical_name,
            "parameter_key": match.parameter_key,
            "matched": match.matched,
            "match_method": match.method,
            "confidence": confidence,
            "value_text": raw.value_text,
            "value_numeric": parsed.numeric,
            "raw_value": raw.raw_value or raw.value_text,
            "qualifier": parsed.qualifier,
            "uncertainty": parsed.uncertainty,
            "unit": unit,
            "unit_raw": raw.unit_raw,
            "unit_detected_from_value": unit_detected_from_value,
            "unit_compatible": unit_compatible,
            "basis": basis,
            "method": raw.method,
            "page": raw.page,
            "location": raw.location,
            "table_index": raw.table_index,
            "row_index": raw.row_index,
            "column_index": raw.column_index,
            "sample_code": sample_code,
            "sample_type": _sample_type(sample_code),
            # Informe de origen: dos informes distintos pueden repetir el mismo
            # código de muestra y no son un duplicado ni un conflicto.
            "report_key": raw.report_key,
            "report_number": raw.report_number,
            "parameter_code": raw.parameter_code,
            "section": raw.section,
            "column_header": raw.column_header,
            "column_headers": dict(raw.column_headers or {}),
            "review_required": review,
            "issues": list(dict.fromkeys(issues)),
            "notes": None,
            "detection_limit": raw.detection_limit,
            "alternatives": match.alternatives,
            "is_range": parsed.is_range,
            "range_min": parsed.range_min,
            "range_max": parsed.range_max,
        }
        items.append(item)

        for issue in item["issues"]:
            key = f"{match.canonical_name}: {issue}"
            if key not in seen_warnings:
                warnings.append(key)
                seen_warnings.add(key)

    # Duplicados: sólo se eliminan cuando son idénticos en parámetro, muestra,
    # valor, unidad, base y calificador. Valores distintos con la misma unidad
    # se conservan y se marcan como conflicto; dos métodos con unidades
    # diferentes no se consideran un conflicto de valores.
    deduped: list[dict[str, Any]] = []
    signatures: dict[tuple, dict[str, Any]] = {}
    parameter_values: dict[tuple, set[tuple]] = {}
    duplicates_removed = 0
    conflicts = 0
    for item in items:
        sample = normalize_text(item.get("sample_code") or "")
        # El informe forma parte de la identidad: dos informes distintos con el
        # mismo código de muestra deben conservarse por separado.
        report = normalize_text(item.get("report_key") or "")
        parameter = item.get("parameter_key") or ""
        value_signature = (
            normalize_text(item.get("value_text") or ""),
            item.get("unit") or "",
            item.get("qualifier") or "",
            item.get("basis") or "",
        )
        signature = (parameter, sample, report, *value_signature)
        pkey = (parameter, sample, report, item.get("unit") or "")
        parameter_values.setdefault(pkey, set()).add(value_signature)
        if sample and signature in signatures:
            duplicates_removed += 1
            first = signatures[signature]
            first["notes"] = (
                (first.get("notes") + " ") if first.get("notes") else ""
            ) + "Se eliminó un duplicado idéntico localizado en otra página o tabla."
            continue
        signatures[signature] = item
        deduped.append(item)

    # Marcar conflictos: mismo parámetro, muestra y unidad con valores diferentes.
    for item in deduped:
        sample = normalize_text(item.get("sample_code") or "")
        report = normalize_text(item.get("report_key") or "")
        pkey = (item.get("parameter_key") or "", sample, report, item.get("unit") or "")
        if sample and len(parameter_values.get(pkey, set())) > 1:
            conflicts += 1
            item["review_required"] = True
            issue = (
                "El documento contiene más de un valor con la misma unidad para este "
                "parámetro y muestra; se conservaron ambos y se requiere verificar "
                "cuál corresponde."
            )
            if issue not in item["issues"]:
                item["issues"].append(issue)
            if issue not in warnings:
                warnings.append(issue)

    deduped.sort(
        key=lambda item: (
            normalize_text(item.get("sample_code") or ""),
            _order_rank(item.get("parameter_name") or ""),
            item.get("page") or 0,
            item.get("row_index") or 0,
            item.get("column_index") or 0,
        )
    )

    recognized = sum(1 for item in deduped if item.get("matched"))
    review_count = sum(1 for item in deduped if item.get("review_required"))
    average_confidence = (
        sum(float(item.get("confidence") or 0) for item in deduped) / len(deduped) if deduped else 0.0
    )
    categories = Counter()
    for item in deduped:
        if not item.get("matched"):
            categories["Sin clasificar"] += 1
        else:
            categories["Reconocido"] += 1

    stats = {
        "total_items": len(deduped),
        "raw_items": len(raw_list),
        "recognized": recognized,
        "unrecognized": len(deduped) - recognized,
        "needs_review": review_count,
        "duplicates_removed": duplicates_removed,
        "conflicts": conflicts,
        "average_confidence": round(average_confidence, 3),
        "matched_percentage": round((recognized / len(deduped) * 100) if deduped else 0.0, 1),
        "samples": sorted({item.get("sample_code") for item in deduped if item.get("sample_code")}),
        "control_samples": sorted(
            {item.get("sample_code") for item in deduped if item.get("sample_type") == "control"}
        ),
        "environmental_samples": sorted(
            {item.get("sample_code") for item in deduped if item.get("sample_type") != "control" and item.get("sample_code")}
        ),
        "categories": dict(categories),
    }
    return deduped, warnings[:80], stats
