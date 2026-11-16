from __future__ import annotations

import math
import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from ..models import Analysis, AnalysisResult, NormLimit, Normative, NormSubcategory, ReportResult
from .normalizer import (
    convert_value,
    infer_basis,
    normalize_parameter,
    normalize_text,
    normalize_unit,
    parse_value,
    unit_dimension,
)

CUMPLE = "CUMPLE"
NO_CUMPLE = "NO CUMPLE"
NO_EVALUABLE = "NO EVALUABLE"
NO_ENCONTRADO = "NO SE ENCUENTRA EN EL INFORME"
ESTADOS = (CUMPLE, NO_CUMPLE, NO_EVALUABLE, NO_ENCONTRADO)

# ---------------------------------------------------------------------------
# Tablas de amoniaco del D.S. 004-2017-MINAM
# ---------------------------------------------------------------------------
AMMONIA_PH = [6.0, 6.5, 7.0, 7.5, 8.0, 8.5, 9.0, 10.0]
AMMONIA_TEMP = [0, 5, 10, 15, 20, 25, 30]
AMMONIA_FRESHWATER = [
    [231.0, 73.0, 23.1, 7.32, 2.33, 0.749, 0.250, 0.042],
    [153.0, 48.3, 15.3, 4.84, 1.54, 0.502, 0.172, 0.034],
    [102.0, 32.4, 10.3, 3.26, 1.04, 0.343, 0.121, 0.029],
    [69.7, 22.0, 6.98, 2.22, 0.715, 0.239, 0.089, 0.026],
    [48.0, 15.2, 4.82, 1.54, 0.499, 0.171, 0.067, 0.024],
    [33.5, 10.6, 3.37, 1.08, 0.354, 0.125, 0.053, 0.022],
    [23.7, 7.50, 2.39, 0.767, 0.256, 0.094, 0.043, 0.021],
]

MARINE_PH = [7.0, 7.2, 7.4, 7.6, 7.8, 8.0, 8.2, 8.4, 8.6, 8.8, 9.0]
MARINE_TEMP = [0, 5, 10, 15, 20, 25, 30, 35]
AMMONIA_MARINE = {
    10: [
        [41.0, 29.0, 20.0, 14.0, 9.40, 6.60, 4.40, 3.10],
        [26.0, 18.0, 12.0, 8.70, 5.90, 4.10, 2.80, 2.00],
        [17.0, 12.0, 7.80, 5.30, 3.70, 2.60, 1.80, 1.20],
        [10.0, 7.20, 5.00, 3.40, 2.40, 1.70, 1.20, 0.84],
        [6.60, 4.70, 3.10, 2.20, 1.50, 1.10, 0.75, 0.53],
        [4.10, 2.90, 2.00, 1.40, 0.97, 0.69, 0.47, 0.34],
        [2.70, 1.80, 1.30, 0.87, 0.62, 0.44, 0.31, 0.23],
        [1.70, 1.20, 0.81, 0.56, 0.41, 0.29, 0.21, 0.16],
        [1.10, 0.75, 0.53, 0.37, 0.27, 0.20, 0.15, 0.11],
        [0.69, 0.50, 0.34, 0.25, 0.18, 0.14, 0.11, 0.08],
        [0.44, 0.31, 0.23, 0.17, 0.13, 0.10, 0.08, 0.07],
    ],
    20: [
        [44.0, 30.0, 21.0, 14.0, 9.70, 6.60, 4.70, 3.10],
        [27.0, 19.0, 13.0, 9.00, 6.20, 4.40, 3.00, 2.10],
        [18.0, 12.0, 8.10, 5.60, 4.10, 2.70, 1.90, 1.30],
        [11.0, 7.50, 5.30, 3.40, 2.50, 1.70, 1.20, 0.84],
        [6.90, 4.70, 3.40, 2.30, 1.60, 1.10, 0.78, 0.53],
        [4.40, 3.00, 2.10, 1.50, 1.00, 0.72, 0.50, 0.34],
        [2.80, 1.90, 1.30, 0.94, 0.66, 0.47, 0.31, 0.24],
        [1.80, 1.20, 0.84, 0.59, 0.44, 0.30, 0.22, 0.16],
        [1.10, 0.78, 0.56, 0.41, 0.28, 0.20, 0.15, 0.12],
        [0.72, 0.50, 0.37, 0.26, 0.19, 0.14, 0.11, 0.08],
        [0.47, 0.34, 0.24, 0.18, 0.13, 0.10, 0.08, 0.07],
    ],
    30: [
        [47.0, 31.0, 22.0, 15.0, 11.0, 7.20, 5.00, 3.40],
        [29.0, 20.0, 14.0, 9.70, 6.60, 4.70, 3.10, 2.20],
        [19.0, 13.0, 8.70, 5.90, 4.10, 2.90, 2.00, 1.40],
        [12.0, 8.10, 5.60, 3.70, 3.10, 1.80, 1.30, 0.90],
        [7.50, 5.00, 3.40, 2.40, 1.70, 1.20, 0.81, 0.56],
        None,
        None,
        None,
        None,
        None,
        None,
    ],
}

# Factores para expresar una especie nitrogenada como N o como ion.
_BASIS_FACTOR = {
    "NO3": 14.0067 / 62.0049,
    "NO2": 14.0067 / 46.0055,
    "NH3": 14.0067 / 17.0305,
    "NO3-N": 1.0,
    "NO2-N": 1.0,
    "NH3-N": 1.0,
    "N": 1.0,
}


@dataclass
class Evaluation:
    status: str
    observation: str
    converted_value: float | None = None
    converted_unit: str | None = None
    norm_value_text: str = ""


def _fmt(value: float | None) -> str:
    if value is None:
        return "—"
    if abs(value) >= 1000:
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    if abs(value) >= 1:
        return f"{value:.4g}"
    return f"{value:.6g}"


def norm_value_text(limit: NormLimit) -> str:
    unit = f" {limit.unit}" if limit.unit and limit.unit != "—" else ""
    op = limit.operator
    if op == "lte":
        return f"≤ {_fmt(limit.limit_max)}{unit}"
    if op == "lt":
        return f"< {_fmt(limit.limit_max)}{unit}"
    if op == "gte":
        return f"≥ {_fmt(limit.limit_min)}{unit}"
    if op == "gt":
        return f"> {_fmt(limit.limit_min)}{unit}"
    if op == "range":
        return f"{_fmt(limit.limit_min)} – {_fmt(limit.limit_max)}{unit}"
    if op == "eq":
        if limit.value_text:
            return limit.value_text
        return f"= {_fmt(limit.limit_max)}{unit}"
    if op == "absence":
        return limit.value_text or "Ausencia"
    if op == "presence":
        return limit.value_text or "Presencia"
    if op == "variation":
        return f"Δ ≤ {_fmt(limit.limit_max)}{unit}"
    if op == "special":
        return "Según tabla normativa"
    return limit.value_text or op


# ---------------------------------------------------------------------------
# Conversión de unidades y bases
# ---------------------------------------------------------------------------
def _mass_unit(unit: str | None) -> tuple[str, float] | None:
    canonical = normalize_unit(unit)
    if not canonical:
        return None
    low = canonical.lower()
    if "/l" in low:
        dimension = "masa_volumen"
    elif "/kg" in low:
        dimension = "masa_masa"
    else:
        return None
    if low.startswith("mg"):
        return dimension, 1.0
    if low.startswith("µg") or low.startswith("ug"):
        return dimension, 1e-3
    if low.startswith("ng"):
        return dimension, 1e-6
    if low.startswith("g"):
        return dimension, 1e3
    return None


def convert_units(value: float, source: str | None, target: str | None) -> float | None:
    if target is None:
        return value
    source_norm = normalize_unit(source)
    target_norm = normalize_unit(target)
    if source_norm is None:
        return None
    if source_norm == target_norm:
        return value
    if target_norm in ("—", "Aceptable"):
        return value

    source_mass = _mass_unit(source_norm)
    target_mass = _mass_unit(target_norm)
    if source_mass and target_mass and source_mass[0] == target_mass[0]:
        return value * source_mass[1] / target_mass[1]

    # Microbiología: NMP y UFC no son intercambiables entre sí.
    if source_norm in ("NMP/100 mL", "UFC/100 mL", "UFC/mL") or target_norm in ("NMP/100 mL", "UFC/100 mL", "UFC/mL"):
        if source_norm == target_norm:
            return value
        if source_norm == "UFC/mL" and target_norm == "UFC/100 mL":
            return value * 100
        if source_norm == "UFC/100 mL" and target_norm == "UFC/mL":
            return value / 100
        return None

    converted = convert_value(value, source_norm, target_norm)
    return converted


def convert_basis(value: float, source_basis: str | None, target_basis: str | None) -> float | None:
    if not target_basis:
        return value
    if not source_basis:
        return None
    if source_basis == target_basis:
        return value
    if source_basis not in _BASIS_FACTOR or target_basis not in _BASIS_FACTOR:
        return None
    value_as_n = value * _BASIS_FACTOR[source_basis]
    return value_as_n / _BASIS_FACTOR[target_basis]


def _resolve_basis(result: ReportResult, limit: NormLimit) -> tuple[str | None, str | None, str | None]:
    """Devuelve (base_resultado, base_norma, error)."""
    result_basis = result.basis or infer_basis(result.parameter_name or result.raw_parameter, result.unit)
    norm_basis = limit.basis or infer_basis(limit.parameter_name, limit.unit)
    if not norm_basis:
        return result_basis, None, None
    if not result_basis:
        return None, norm_basis, (
            "El informe no especifica la base de expresión (por ejemplo NO3, NO3-N, NH3 o NH3-N); "
            "no es posible comparar sin ese dato."
        )
    if result_basis != norm_basis and (result_basis not in _BASIS_FACTOR or norm_basis not in _BASIS_FACTOR):
        return result_basis, norm_basis, f"Bases no compatibles: {result_basis} frente a {norm_basis}."
    return result_basis, norm_basis, None


# ---------------------------------------------------------------------------
# Comparación numérica y cualitativa
# ---------------------------------------------------------------------------
def _numeric_status(value: float, qualifier: str | None, operator: str, minimum: float | None, maximum: float | None) -> tuple[str, str]:
    tol = 1e-9
    if qualifier == "<":
        if operator in ("lte", "lt"):
            if maximum is not None and value <= maximum + tol:
                return CUMPLE, "El valor informado como “menor que” está por debajo del límite máximo."
            return NO_EVALUABLE, "El resultado es un límite de detección superior al máximo normativo; no se puede confirmar el cumplimiento."
        if operator in ("gte", "gt"):
            if minimum is not None and value <= minimum + tol:
                return NO_CUMPLE, "El resultado es “menor que” un valor que ya está por debajo del mínimo normativo."
            return NO_EVALUABLE, "El resultado es un límite de detección y no permite confirmar el mínimo normativo."
        if operator == "range":
            if minimum is not None and value <= minimum + tol:
                return NO_CUMPLE, "El resultado es “menor que” el mínimo del rango normativo."
            return NO_EVALUABLE, "El resultado es un límite de detección y no permite confirmar el rango normativo."
        return NO_EVALUABLE, "El resultado cualificado no permite una comparación numérica concluyente."
    if qualifier == ">":
        if operator == "lte":
            if maximum is not None and value >= maximum - tol:
                return NO_CUMPLE, "El resultado es “mayor que” un valor igual o superior al máximo normativo."
            return NO_EVALUABLE, "El resultado es un límite de detección y no permite confirmar el máximo normativo."
        if operator in ("gte", "gt"):
            if minimum is not None and value >= minimum - tol:
                return CUMPLE, "El valor informado como “mayor que” supera el mínimo normativo."
            return NO_EVALUABLE, "El resultado es un límite de detección y no permite confirmar el mínimo normativo."
        if operator == "range":
            if maximum is not None and value >= maximum - tol:
                return NO_CUMPLE, "El resultado es “mayor que” el máximo del rango normativo."
            return NO_EVALUABLE, "El resultado es un límite de detección y no permite confirmar el rango normativo."
        return NO_EVALUABLE, "El resultado cualificado no permite una comparación numérica concluyente."

    if operator == "lte":
        ok = maximum is not None and value <= maximum + tol
        return (CUMPLE, "El resultado no supera el límite máximo.") if ok else (NO_CUMPLE, "El resultado supera el límite máximo normativo.")
    if operator == "lt":
        ok = maximum is not None and value < maximum - tol
        return (CUMPLE, "El resultado es menor que el límite normativo.") if ok else (NO_CUMPLE, "El resultado no es menor que el límite normativo.")
    if operator == "gte":
        ok = minimum is not None and value >= minimum - tol
        return (CUMPLE, "El resultado alcanza el mínimo normativo.") if ok else (NO_CUMPLE, "El resultado está por debajo del mínimo normativo.")
    if operator == "gt":
        ok = minimum is not None and value > minimum + tol
        return (CUMPLE, "El resultado supera el mínimo normativo.") if ok else (NO_CUMPLE, "El resultado no supera el mínimo normativo.")
    if operator == "range":
        if minimum is None or maximum is None:
            return NO_EVALUABLE, "El rango normativo está incompleto."
        if value < minimum - tol:
            return NO_CUMPLE, "El resultado está por debajo del rango normativo."
        if value > maximum + tol:
            return NO_CUMPLE, "El resultado está por encima del rango normativo."
        return CUMPLE, "El resultado se encuentra dentro del rango normativo."
    if operator == "eq":
        if maximum is None:
            return NO_EVALUABLE, "El valor normativo está incompleto."
        if math.isclose(value, maximum, rel_tol=1e-9, abs_tol=tol):
            return CUMPLE, "El resultado coincide con el valor normativo."
        return NO_CUMPLE, "El resultado difiere del valor normativo."
    return NO_EVALUABLE, "Operador normativo no reconocido."


def _range_status(
    low: float,
    high: float,
    operator: str,
    minimum: float | None,
    maximum: float | None,
) -> tuple[str, str]:
    """Evalúa un resultado informado como intervalo [low, high]."""
    tol = 1e-9
    if operator in ("lte", "lt"):
        if maximum is None:
            return NO_EVALUABLE, "El límite máximo normativo está incompleto."
        if high <= maximum + tol:
            return CUMPLE, "El intervalo informado no supera el límite máximo normativo."
        if low > maximum + tol:
            return NO_CUMPLE, "El intervalo informado supera el límite máximo normativo."
        return NO_EVALUABLE, "El intervalo informado cruza el límite máximo; no se puede confirmar el cumplimiento."
    if operator in ("gte", "gt"):
        if minimum is None:
            return NO_EVALUABLE, "El límite mínimo normativo está incompleto."
        if low >= minimum - tol:
            return CUMPLE, "El intervalo informado alcanza el mínimo normativo."
        if high < minimum - tol:
            return NO_CUMPLE, "El intervalo informado está por debajo del mínimo normativo."
        return NO_EVALUABLE, "El intervalo informado cruza el límite mínimo; no se puede confirmar el cumplimiento."
    if operator == "range":
        if minimum is None or maximum is None:
            return NO_EVALUABLE, "El rango normativo está incompleto."
        if low >= minimum - tol and high <= maximum + tol:
            return CUMPLE, "El intervalo informado se encuentra dentro del rango normativo."
        if high < minimum - tol or low > maximum + tol:
            return NO_CUMPLE, "El intervalo informado está fuera del rango normativo."
        return NO_EVALUABLE, "El intervalo informado cruza un extremo del rango normativo."
    if operator == "eq":
        if maximum is None:
            return NO_EVALUABLE, "El valor normativo está incompleto."
        if math.isclose(low, maximum, rel_tol=1e-9, abs_tol=tol) and math.isclose(
            high, maximum, rel_tol=1e-9, abs_tol=tol
        ):
            return CUMPLE, "El intervalo coincide con el valor normativo."
        return NO_CUMPLE, "El intervalo no coincide con el valor normativo."
    return NO_EVALUABLE, "Operador normativo no reconocido para un intervalo."


def _qualitative_status(result: ReportResult, limit: NormLimit) -> Evaluation:
    pv = parse_value(result.value_text)
    text = normalize_text(result.value_text or result.raw_value or "")
    norm_text = normalize_text(limit.value_text or "")
    operator = limit.operator

    if operator == "absence":
        if pv.is_absence or text in {"ausencia", "ausente", "no detectado", "negativo", "no visible"}:
            return Evaluation(CUMPLE, "Se informa ausencia del parámetro.")
        if pv.is_presence or text.startswith("presencia") or text.startswith("positivo"):
            return Evaluation(NO_CUMPLE, "Se informa presencia del parámetro.")
        if pv.numeric is not None:
            if pv.numeric <= 0:
                return Evaluation(CUMPLE, "El valor numérico corresponde a ausencia (0).")
            return Evaluation(NO_CUMPLE, "El valor numérico es mayor que cero.")
        if "sin cambio" in text:
            return Evaluation(CUMPLE, "Se informa ausencia de cambio anormal.")
        return Evaluation(NO_EVALUABLE, "No se pudo interpretar si el resultado indica ausencia.")

    if operator == "presence":
        if pv.is_presence or text.startswith("presencia"):
            return Evaluation(CUMPLE, "Se informa presencia del parámetro.")
        if pv.is_absence:
            return Evaluation(NO_CUMPLE, "Se informa ausencia del parámetro.")
        return Evaluation(NO_EVALUABLE, "No se pudo interpretar si el resultado indica presencia.")

    if operator == "eq":
        if pv.numeric is not None and limit.limit_max is not None:
            return Evaluation(
                *_numeric_status(pv.numeric, pv.qualifier, "eq", None, limit.limit_max)
            )
        if "inaceptable" in text or "no aceptable" in text:
            return Evaluation(NO_CUMPLE, "El resultado se informa como inaceptable.")
        if "anormal" in text and "sin cambio" not in text:
            return Evaluation(NO_CUMPLE, "El resultado se informa como anormal.")
        if "aceptable" in norm_text:
            if "aceptable" in text:
                return Evaluation(CUMPLE, "El resultado se informa como aceptable.")
            return Evaluation(NO_EVALUABLE, "No se pudo interpretar la aceptabilidad del resultado.")
        if "sin cambio" in norm_text:
            if "sin cambio" in text:
                return Evaluation(CUMPLE, "Se informa sin cambio normal.")
            return Evaluation(NO_EVALUABLE, "No se pudo interpretar el cambio organoléptico.")
        if "no visible" in norm_text:
            if "no visible" in text or "ausencia" in text:
                return Evaluation(CUMPLE, "No se observa el parámetro.")
            if "visible" in text:
                return Evaluation(NO_CUMPLE, "Se observa el parámetro.")
            return Evaluation(NO_EVALUABLE, "No se pudo interpretar la visibilidad del parámetro.")
        if norm_text and norm_text == text:
            return Evaluation(CUMPLE, "El resultado coincide con el valor normativo.")
        return Evaluation(NO_EVALUABLE, "El resultado cualitativo no coincide de forma verificable con el valor normativo.")

    if operator == "variation":
        baseline = None
        if result.notes:
            match = re.search(r"(?:linea base|baseline|promedio)\s*[:=]?\s*([\d.,]+)", normalize_text(result.notes))
            if match:
                baseline = float(match.group(1).replace(",", "."))
        if baseline is None:
            return Evaluation(NO_EVALUABLE, "La norma expresa una variación respecto de una línea base y el informe no la proporciona.")
        if limit.limit_max is None:
            return Evaluation(NO_EVALUABLE, "El límite de variación está incompleto.")
        delta = abs((pv.numeric if pv.numeric is not None else 0) - baseline)
        status = CUMPLE if delta <= limit.limit_max + 1e-9 else NO_CUMPLE
        return Evaluation(status, f"Variación calculada: {_fmt(delta)} {limit.unit or ''} respecto de la línea base {_fmt(baseline)}.")

    return Evaluation(NO_EVALUABLE, "Operador cualitativo no reconocido.")


# ---------------------------------------------------------------------------
# Amoniaco especial
# ---------------------------------------------------------------------------
def _interp_1d(values: list[float], points: list[float], x: float) -> tuple[float, bool]:
    if x <= points[0]:
        return values[0], abs(x - points[0]) > 1e-9
    if x >= points[-1]:
        return values[-1], abs(x - points[-1]) > 1e-9
    for i in range(len(points) - 1):
        if points[i] <= x <= points[i + 1]:
            ratio = (x - points[i]) / (points[i + 1] - points[i])
            return values[i] + ratio * (values[i + 1] - values[i]), ratio not in (0, 1)
    return values[-1], False


def _interp_grid(rows: list[list[float]], xs: list[float], ys: list[float], x: float, y: float) -> tuple[float, bool]:
    # x = pH (filas), y = temperatura (columnas)
    if x < xs[0] or x > xs[-1] or y < ys[0] or y > ys[-1]:
        raise ValueError("fuera de rango")
    xi = max(i for i in range(len(xs)) if xs[i] <= x)
    xi = min(xi, len(xs) - 2)
    yi = max(i for i in range(len(ys)) if ys[i] <= y)
    yi = min(yi, len(ys) - 2)
    x0, x1 = xs[xi], xs[xi + 1]
    y0, y1 = ys[yi], ys[yi + 1]
    tx = 0 if x1 == x0 else (x - x0) / (x1 - x0)
    ty = 0 if y1 == y0 else (y - y0) / (y1 - y0)
    v00, v01 = rows[xi][yi], rows[xi][yi + 1]
    v10, v11 = rows[xi + 1][yi], rows[xi + 1][yi + 1]
    value = (
        v00 * (1 - tx) * (1 - ty)
        + v10 * tx * (1 - ty)
        + v01 * (1 - tx) * ty
        + v11 * tx * ty
    )
    interpolated = not (math.isclose(tx, 0) or math.isclose(tx, 1)) or not (math.isclose(ty, 0) or math.isclose(ty, 1))
    return value, interpolated


def _marine_value(ph: float, temp: float, salinity: float) -> tuple[float, bool] | None:
    if ph < MARINE_PH[0] or ph > MARINE_PH[-1] or temp < MARINE_TEMP[0] or temp > MARINE_TEMP[-1]:
        return None
    if salinity < 10 or salinity > 30:
        return None
    blocks: list[tuple[float, float, bool]] = []
    for sal in (10, 20, 30):
        rows = AMMONIA_MARINE[sal]
        try:
            value, interp = _interp_grid(rows, MARINE_PH, MARINE_TEMP, ph, temp)
        except (ValueError, TypeError):
            continue
        blocks.append((sal, value, interp))
    if not blocks:
        return None
    if salinity <= blocks[0][0]:
        return blocks[0][1], blocks[0][2]
    if salinity >= blocks[-1][0]:
        return blocks[-1][1], blocks[-1][2]
    for (s0, v0, i0), (s1, v1, i1) in zip(blocks, blocks[1:]):
        if s0 <= salinity <= s1:
            ratio = (salinity - s0) / (s1 - s0)
            return v0 + ratio * (v1 - v0), True or i0 or i1
    return None


def _context_float(context: dict, *keys: str) -> float | None:
    for key in keys:
        if key in context and context[key] not in (None, ""):
            try:
                return float(str(context[key]).replace(",", "."))
            except (TypeError, ValueError):
                continue
    return None


def _result_float(results: list[ReportResult], *keys: str) -> float | None:
    for result in results:
        if result.parameter_key in keys and result.value_numeric is not None:
            return result.value_numeric
    return None


def _special_ammonia(
    result: ReportResult,
    limit: NormLimit,
    context: dict,
    report_results: list[ReportResult],
) -> Evaluation:
    ph = _context_float(context, "ph", "pH") or _result_float(report_results, "ph")
    temp = _context_float(context, "temperatura", "temperature", "temp") or _result_float(report_results, "temperatura")
    marine = limit.special_rule == "ammonia_eca_marine"
    salinity = _context_float(context, "salinidad", "salinity") if marine else None

    if ph is None or temp is None:
        return Evaluation(NO_EVALUABLE, "El límite de amoniaco depende de pH y temperatura; el informe o el contexto no los proporciona.")
    if marine and salinity is None:
        return Evaluation(NO_EVALUABLE, "El límite de amoniaco marino depende de pH, temperatura y salinidad; falta la salinidad.")

    try:
        if marine:
            table = _marine_value(ph, temp, salinity or 0)
            if table is None:
                return Evaluation(
                    NO_EVALUABLE,
                    "No hay valor de la Tabla N° 2 para la combinación de pH, temperatura y salinidad informada.",
                )
            threshold, interpolated = table
            reference = f"Tabla N° 2 (pH {ph:g}, T {temp:g} °C, salinidad {salinity:g} g/kg)"
        else:
            threshold, interpolated = _interp_grid(AMMONIA_FRESHWATER, AMMONIA_PH, AMMONIA_TEMP, ph, temp)
            reference = f"Tabla N° 1 (pH {ph:g}, T {temp:g} °C)"
    except (ValueError, TypeError):
        return Evaluation(NO_EVALUABLE, "La combinación de pH y temperatura está fuera del rango de la tabla de amoniaco del ECA.")

    pv = parse_value(result.value_text)
    value = result.value_numeric if result.value_numeric is not None else pv.numeric
    if value is None:
        return Evaluation(NO_EVALUABLE, "No se pudo interpretar un valor numérico de amoniaco.")

    basis, norm_basis, error = _resolve_basis(result, limit)
    if error:
        return Evaluation(NO_EVALUABLE, error)
    converted = convert_basis(value, basis, norm_basis or "NH3")
    if converted is None:
        return Evaluation(NO_EVALUABLE, "No fue posible expresar el amoniaco en la base NH3 requerida por el ECA.")
    converted = convert_units(converted, result.unit, limit.unit)
    if converted is None:
        return Evaluation(NO_EVALUABLE, f"La unidad “{result.unit or 'sin unidad'}” no es compatible con “{limit.unit}”.")

    status = CUMPLE if converted <= threshold + 1e-9 else NO_CUMPLE
    observation = f"Límite de amoniaco obtenido de la {reference}"
    if interpolated:
        observation += " (valor interpolado)."
    else:
        observation += "."
    return Evaluation(
        status,
        observation,
        converted_value=converted,
        converted_unit=limit.unit,
        norm_value_text=f"≤ {_fmt(threshold)} {limit.unit or 'mg/L'} · {reference}",
    )


# ---------------------------------------------------------------------------
# Evaluación principal
# ---------------------------------------------------------------------------
def evaluate_result(
    result: ReportResult,
    limit: NormLimit,
    context: dict | None = None,
    report_results: list[ReportResult] | None = None,
) -> Evaluation:
    context = context or {}
    report_results = report_results or [result]

    if limit.special_rule in ("ammonia_eca_freshwater", "ammonia_eca_marine"):
        return _special_ammonia(result, limit, context, report_results)

    pv = parse_value(result.value_text)
    numeric = result.value_numeric if result.value_numeric is not None else pv.numeric
    qualifier = result.qualifier or pv.qualifier

    if limit.operator in ("absence", "presence", "eq", "variation"):
        return _qualitative_status(result, limit)

    if numeric is None:
        return Evaluation(NO_EVALUABLE, "No se pudo interpretar un valor numérico en el resultado.")

    # Límites microbiológicos de ausencia (0). NMP y UFC son métodos distintos
    # y no se convierten entre sí; cuando la norma exige ausencia, ambos son
    # indicadores válidos de presencia/ausencia (el D.S. 031 lo precisa en sus
    # notas: «si se usa NMP: < 1,8/100 mL»).
    micro_units = {"NMP/100 mL", "UFC/100 mL", "UFC/mL"}
    result_unit = normalize_unit(result.unit)
    limit_unit = normalize_unit(limit.unit)
    if (
        limit.operator in ("lte", "lt")
        and limit.limit_max == 0
        and result_unit in micro_units
        and limit_unit in micro_units
    ):
        if qualifier == "<":
            status = CUMPLE
        elif qualifier == ">":
            status = NO_CUMPLE
        else:
            status = CUMPLE if numeric <= 0 else NO_CUMPLE
        return Evaluation(
            status,
            "El límite normativo exige ausencia (0). Se evaluó como presencia/ausencia; "
            f"«{result.unit}» y «{limit.unit}» no se convierten numéricamente entre sí.",
            converted_value=numeric,
            converted_unit=limit.unit,
            norm_value_text=norm_value_text(limit),
        )

    if limit.unit and limit.unit not in ("—", "Unidad de pH"):
        if not result.unit:
            return Evaluation(NO_EVALUABLE, "El informe no indica la unidad del resultado; no se puede verificar la compatibilidad.")
        if unit_dimension(result.unit) is None and normalize_unit(result.unit) != normalize_unit(limit.unit):
            return Evaluation(NO_EVALUABLE, f"La unidad “{result.unit}” no es reconocible o no es compatible con “{limit.unit}”.")

    basis, norm_basis, error = _resolve_basis(result, limit)
    if error:
        return Evaluation(NO_EVALUABLE, error)

    # Resultados informados como intervalo (por ejemplo "0.5 - 1.2"): se
    # convierten ambos extremos y se evalúa el intervalo completo.
    if pv.is_range and pv.range_min is not None and pv.range_max is not None:
        low, high = pv.range_min, pv.range_max
        if norm_basis and basis and basis != norm_basis:
            converted_low = convert_basis(low, basis, norm_basis)
            converted_high = convert_basis(high, basis, norm_basis)
            if converted_low is None or converted_high is None:
                return Evaluation(NO_EVALUABLE, f"No se pudo convertir la base {basis} a {norm_basis}.")
            low, high = sorted((converted_low, converted_high))
        converted_low = convert_units(low, result.unit, limit.unit)
        converted_high = convert_units(high, result.unit, limit.unit)
        if converted_low is None or converted_high is None:
            return Evaluation(NO_EVALUABLE, f"La unidad “{result.unit or 'sin unidad'}” no es compatible con “{limit.unit}”.")
        low, high = sorted((converted_low, converted_high))
        status, observation = _range_status(low, high, limit.operator, limit.limit_min, limit.limit_max)
        return Evaluation(
            status,
            observation,
            converted_value=low,
            converted_unit=limit.unit,
            norm_value_text=norm_value_text(limit),
        )

    value = numeric
    if norm_basis and basis and basis != norm_basis:
        converted_basis = convert_basis(value, basis, norm_basis)
        if converted_basis is None:
            return Evaluation(NO_EVALUABLE, f"No se pudo convertir la base {basis} a {norm_basis}.")
        value = converted_basis

    converted = convert_units(value, result.unit, limit.unit)
    if converted is None:
        return Evaluation(NO_EVALUABLE, f"La unidad “{result.unit or 'sin unidad'}” no es compatible con “{limit.unit}”.")

    status, observation = _numeric_status(converted, qualifier, limit.operator, limit.limit_min, limit.limit_max)
    return Evaluation(
        status,
        observation,
        converted_value=converted,
        converted_unit=limit.unit,
        norm_value_text=norm_value_text(limit),
    )


def _select_limits(limits: list[NormLimit], condition: str | None) -> tuple[list[NormLimit], str | None]:
    if not limits:
        return [], "No existe un límite normativo para este parámetro en la subcategoría seleccionada."
    conditional = [l for l in limits if l.condition]
    unconditional = [l for l in limits if not l.condition]
    if condition:
        condition_norm = normalize_text(condition)
        matched = [
            l for l in conditional
            if normalize_text(l.condition) and (
                normalize_text(l.condition) in condition_norm or condition_norm in normalize_text(l.condition)
            )
        ]
        if matched:
            return matched, None
    if unconditional:
        return unconditional, None
    if len(limits) == 1:
        return limits, None
    options = "; ".join(sorted({l.condition or "" for l in conditional if l.condition}))
    return [], f"El parámetro tiene varios límites condicionados ({options}). Seleccione la condición aplicable."


_EQUIVALENT_KEYS: dict[str, tuple[str, ...]] = {
    "amoniaco": ("amoniaco_total", "amoniaco_n"),
    "amoniaco_total": ("amoniaco",),
    "amoniaco_n": ("amoniaco",),
    "fosforo": ("fosforo_total",),
    "fosforo_total": ("fosforo",),
    "nitrogeno": ("nitrogeno_total",),
    "nitrogeno_total": ("nitrogeno",),
    # Sinónimos seguros entre denominaciones usadas por ambas normas.
    "solidos_totales_disueltos": ("solidos_disueltos_totales",),
    "solidos_disueltos_totales": ("solidos_totales_disueltos",),
    # El D.S. 031 usa «Bacterias coliformes …» y el D.S. 004 «Coliformes …».
    # Son el mismo indicador; no se extiende la equivalencia a termotolerantes.
    "coliformes_totales": ("bacterias_coliformes_totales",),
    "bacterias_coliformes_totales": ("coliformes_totales",),
    "coliformes_termotolerantes": ("bacterias_coliformes_termotolerantes",),
    "bacterias_coliformes_termotolerantes": ("coliformes_termotolerantes",),
    "fluor": ("fluoruros",),
    "fluoruros": ("fluor",),
    "xileno": ("xilenos",),
    "xilenos": ("xileno",),
    "pentaclorofenol": ("pentaclorofenol_pcp",),
    "pentaclorofenol_pcp": ("pentaclorofenol",),
}


def _equivalent_keys(key: str | None) -> tuple[str, ...]:
    if not key:
        return ()
    candidates = list(_EQUIVALENT_KEYS.get(key, ()))
    if key.endswith("_total"):
        candidates.append(key[: -len("_total")])
    else:
        candidates.append(f"{key}_total")
    return tuple(dict.fromkeys(candidates))


def _find_limits(
    result: ReportResult,
    by_key: dict[str, list[NormLimit]],
    all_limits: list[NormLimit],
    norm_catalog: list[tuple[str, list[str], str | None]],
) -> list[NormLimit]:
    direct = by_key.get(result.parameter_key)
    if direct:
        return direct
    for candidate in _equivalent_keys(result.parameter_key):
        if candidate in by_key:
            return by_key[candidate]
    display = result.parameter_name or result.raw_parameter
    normalized = normalize_parameter(display, norm_catalog)
    from .ai.matching import names_conflict
    from .normalizer import slugify

    if normalized.matched and names_conflict(display, normalized.canonical_name):
        # La coincidencia difusa mezclaría fracciones distintas: se descarta y
        # se intenta sólo la clave literal del nombre informado.
        norm_key = slugify(display)
    else:
        norm_key = normalized.parameter_key
    if norm_key in by_key:
        return by_key[norm_key]
    for candidate in _equivalent_keys(norm_key):
        if candidate in by_key:
            return by_key[candidate]
    # Último recurso: comparación difusa con los nombres de los límites.
    best: tuple[float, NormLimit] | None = None
    raw = normalize_text(display)
    for limit in all_limits:
        from difflib import SequenceMatcher

        if names_conflict(display, limit.parameter_name):
            continue
        score = SequenceMatcher(None, raw, normalize_text(limit.parameter_name)).ratio()
        if score >= 0.86 and (best is None or score > best[0]):
            best = (score, limit)
    if best:
        return [l for l in all_limits if l.parameter_key == best[1].parameter_key]
    return []


def _reference(
    normative: Normative,
    subcategory: NormSubcategory | None,
    limit: NormLimit | None = None,
) -> str:
    reference = normative.short_name
    if subcategory:
        reference = f"{reference} · {subcategory.code}"
    if limit is not None and limit.condition:
        reference = f"{reference} · {limit.condition}"
    return reference


def _conditional_norm_text(limits: list[NormLimit]) -> str:
    parts: list[str] = []
    for limit in limits:
        text = norm_value_text(limit)
        if limit.condition:
            text = f"{text} ({limit.condition})"
        if text not in parts:
            parts.append(text)
    return " / ".join(parts) or "Según tabla normativa"


def run_comparison(
    db: Session,
    report,
    normative: Normative,
    subcategory: NormSubcategory | None,
    condition: str | None,
    context: dict | None = None,
    created_by_id: int | None = None,
) -> Analysis:
    query = db.query(NormLimit).filter(
        NormLimit.normative_id == normative.id,
        NormLimit.is_active.is_(True),
    )
    if subcategory is not None:
        query = query.filter(NormLimit.subcategory_id == subcategory.id)
    all_limits = query.order_by(NormLimit.id).all()

    by_key: dict[str, list[NormLimit]] = {}
    unique_keys: list[str] = []
    for limit in all_limits:
        if limit.parameter_key not in by_key:
            unique_keys.append(limit.parameter_key)
        by_key.setdefault(limit.parameter_key, []).append(limit)

    norm_catalog: dict[str, tuple[str, list[str], str | None]] = {}
    for limit in all_limits:
        norm_catalog[limit.parameter_key] = (limit.parameter_name, [], limit.unit)

    report_results = sorted(report.results, key=lambda r: r.row_order)
    analysis = Analysis(
        report_id=report.id,
        normative_id=normative.id,
        subcategory_id=subcategory.id if subcategory else None,
        evaluation_type="cumplimiento",
        condition=condition,
        context_json=context or {},
        status="completado",
        standard_version=normative.version,
        normative_label=normative.short_name,
        subcategory_label=subcategory.name if subcategory else None,
        notes=None,
        created_by_id=created_by_id or report.created_by_id,
    )

    rows: list[AnalysisResult] = []
    covered_keys: set[str] = set()
    index = 0
    for result in report_results:
        limits = _find_limits(result, by_key, all_limits, list(norm_catalog.values()))
        selected, selection_error = _select_limits(limits, condition)
        if not selected:
            rows.append(
                AnalysisResult(
                    report_result_id=result.id,
                    parameter_name=result.parameter_name,
                    norm_parameter_name=None,
                    result_value=result.value_numeric,
                    result_text=result.value_text,
                    result_qualifier=result.qualifier,
                    unit=result.unit,
                    norm_value_text="Sin límite aplicable",
                    status=NO_EVALUABLE,
                    observation=selection_error or "No se encontró un límite normativo aplicable.",
                    row_order=index,
                )
            )
            index += 1
            continue

        limit = selected[0]
        covered_keys.add(limit.parameter_key)
        evaluation = evaluate_result(result, limit, context, report_results)
        rows.append(
            AnalysisResult(
                report_result_id=result.id,
                parameter_name=result.parameter_name,
                norm_parameter_name=limit.parameter_name,
                result_value=result.value_numeric,
                result_text=result.value_text,
                result_qualifier=result.qualifier,
                unit=result.unit,
                converted_value=evaluation.converted_value,
                converted_unit=evaluation.converted_unit,
                norm_value_text=evaluation.norm_value_text or norm_value_text(limit),
                norm_operator=limit.operator,
                norm_unit=limit.unit,
                norm_reference=_reference(normative, subcategory, limit),
                status=evaluation.status,
                observation=evaluation.observation,
                row_order=index,
            )
        )
        index += 1

    # Todo parámetro normativo aplicable que no fue informado se incorpora a la
    # tabla con su límite verificado, sin resultado de laboratorio y sin valor
    # inventado. Nunca se marca como CUMPLE ni se excluye del alcance evaluado.
    missing_keys = [key for key in unique_keys if key not in covered_keys]
    for key in missing_keys:
        limits = by_key.get(key, [])
        selected, selection_error = _select_limits(limits, condition)
        if selected:
            limit = selected[0]
            norm_text = norm_value_text(limit)
            operator = limit.operator
            unit = limit.unit
            reference = _reference(normative, subcategory, limit)
            parameter_name = limit.parameter_name
            observation = (
                "El parámetro es exigido por la norma, pero no se encontró en el informe "
                "de laboratorio. No se asigna ningún valor."
            )
        else:
            limit = limits[0] if limits else None
            norm_text = _conditional_norm_text(limits) if limits else "Sin límite aplicable"
            operator = None
            unit = limit.unit if limit else None
            reference = _reference(normative, subcategory, limit)
            parameter_name = limit.parameter_name if limit else key
            observation = (
                "El parámetro es exigido por la norma, pero no se encontró en el informe "
                "de laboratorio. No se asigna ningún valor."
            )
            if selection_error:
                observation = f"{observation} {selection_error}"
        rows.append(
            AnalysisResult(
                report_result_id=None,
                parameter_name=parameter_name,
                norm_parameter_name=parameter_name,
                result_value=None,
                result_text=None,
                result_qualifier=None,
                unit=None,
                converted_value=None,
                converted_unit=None,
                norm_value_text=norm_text,
                norm_operator=operator,
                norm_unit=unit,
                norm_reference=reference,
                status=NO_ENCONTRADO,
                observation=observation,
                row_order=index,
            )
        )
        index += 1

    reported_rows = [row for row in rows if row.report_result_id is not None]
    analysis.results = rows
    analysis.total_evaluated = len(reported_rows)
    analysis.compliant = sum(1 for row in reported_rows if row.status == CUMPLE)
    analysis.non_compliant = sum(1 for row in reported_rows if row.status == NO_CUMPLE)
    analysis.not_evaluable = sum(1 for row in reported_rows if row.status == NO_EVALUABLE)
    analysis.found = len(covered_keys)
    analysis.not_found = len(missing_keys)
    analysis.total_applicable = len(unique_keys)
    denominator = analysis.compliant + analysis.non_compliant
    analysis.compliance_percentage = round(analysis.compliant / denominator * 100, 2) if denominator else 0.0

    if missing_keys:
        names = [by_key[key][0].parameter_name for key in missing_keys if by_key.get(key)]
        preview = ", ".join(names[:6])
        suffix = "…" if len(names) > 6 else ""
        analysis.notes = (
            f"{len(missing_keys)} parámetro(s) de la norma seleccionada no se encontraron en el "
            f"informe; se incluyen en la tabla comparativa con el estado «{NO_ENCONTRADO}» "
            f"y sin resultado de laboratorio: {preview}{suffix}."
        )
    return analysis
