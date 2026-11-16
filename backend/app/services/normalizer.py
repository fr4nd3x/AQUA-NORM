from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Iterable


# ---------------------------------------------------------------------------
# Texto
# ---------------------------------------------------------------------------
@lru_cache(maxsize=16384)
def normalize_text(value: str | None) -> str:
    if not value:
        return ""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = (
        text.lower()
        .replace("µ", "u")
        .replace("μ", "u")
        .replace("α", "alfa")
        .replace("β", "beta")
    )
    text = text.replace("°", " ").replace("º", " ")
    text = re.sub(r"[^a-z0-9%<>=\-.,/() ]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def slugify(value: str) -> str:
    text = normalize_text(value)
    text = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    return text[:110] or "parametro"


def _strip_parenthetical(value: str) -> str:
    text = re.sub(r"\([^)]*\)", " ", value)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# Unidades
# ---------------------------------------------------------------------------
_UNIT_MAP: dict[str, str] = {
    "mg/l": "mg/L",
    "mgl-1": "mg/L",
    "mg l-1": "mg/L",
    "mg/l-1": "mg/L",
    "miligramos por litro": "mg/L",
    "ug/l": "µg/L",
    "µg/l": "µg/L",
    "ugl-1": "µg/L",
    "µg/l-1": "µg/L",
    "ug/l-1": "µg/L",
    "ppb": "µg/L",
    "ng/l": "ng/L",
    "g/l": "g/L",
    "ppm": "mg/L",
    "mg/kg": "mg/kg",
    "ug/kg": "µg/kg",
    "nmp/100 ml": "NMP/100 mL",
    "nmp/100ml": "NMP/100 mL",
    "nmp/100 ml.": "NMP/100 mL",
    "nmp/100ml.": "NMP/100 mL",
    "nmp/100ml": "NMP/100 mL",
    "ufc/100 ml": "UFC/100 mL",
    "ufc/100ml": "UFC/100 mL",
    "ufc/ml": "UFC/mL",
    "ufc/ml.": "UFC/mL",
    "unt": "UNT",
    "ucv": "UCV",
    "ucv escala pt/co": "UCV",
    "escala pt/co": "UCV",
    "us/cm": "µS/cm",
    "µs/cm": "µS/cm",
    "umho/cm": "µmho/cm",
    "µmho/cm": "µmho/cm",
    "ms/cm": "mS/cm",
    "ph": "Unidad de pH",
    "unidad de ph": "Unidad de pH",
    "valor de ph": "Unidad de pH",
    "c": "°C",
    "°c": "°C",
    "grados celsius": "°C",
    "bq/l": "Bq/L",
    "msv/ano": "mSv/año",
    "msv/año": "mSv/año",
    "n° org/l": "N° org/L",
    "n° organismo/l": "N° organismo/L",
    "n organismos/l": "N° organismo/L",
    "huevo/l": "Huevo/L",
    "presencia/100 ml": "Presencia/100 mL",
    "presencia/100ml": "Presencia/100 mL",
    "---": "—",
    "—": "—",
    "-": "—",
}

# Unidades adicionales frecuentes en informes peruanos (CERTIMIN, INACAL, SGS…).
_UNIT_MAP.update(
    {
        "ntu": "UNT",
        "jtu": "JTU",
        "unid de ph": "Unidad de pH",
        "unidades de ph": "Unidad de pH",
        "unidad ph": "Unidad de pH",
        "organismos/l": "Organismos/L",
        "organismo/l": "Organismo/L",
        "org/l": "Organismos/L",
        "n organismos/l": "Organismo/L",
        "n org/l": "Organismos/L",
        "huevos/l": "Huevos/L",
        "huevo/l": "Huevos/L",
        "larvas/l": "Larvas/L",
        "larva/l": "Larvas/L",
        "mg p/l": "mg P/L",
        "mg n/l": "mg N/L",
        "mg no3/l": "mg/L NO3",
        "mg no3-n/l": "mg/L NO3-N",
        "mg no2/l": "mg/L NO2",
        "mg no2-n/l": "mg/L NO2-N",
        "mg nh3/l": "mg/L NH3",
        "mg nh3-n/l": "mg/L NH3-N",
        "mg caco3/l": "mg/L CaCO3",
        "mg/l caco3": "mg/L CaCO3",
        "mg o2/l": "mg/L O2",
        "mg/l o2": "mg/L O2",
        "meq/l": "meq/L",
        "mmol/l": "mmol/L",
        "ms/m": "mS/m",
        "us/m": "µS/m",
        "µs/m": "µS/m",
        "ppt": "ppt",
        "ppq": "ppq",
        "mg/g": "mg/g",
        "ug/g": "µg/g",
        "µg/g": "µg/g",
        "%": "%",
        "porcentaje": "%",
    }
)


def normalize_unit(unit: str | None) -> str | None:
    if unit is None:
        return None
    cleaned = str(unit).strip().replace(" ", " ")
    if not cleaned:
        return None
    key = normalize_text(cleaned)
    key = key.replace("μ", "u")
    if key in _UNIT_MAP:
        return _UNIT_MAP[key]
    # Correcciones habituales de notación de laboratorio.
    compact = key.replace(" ", "")
    for candidate, canonical in _UNIT_MAP.items():
        if candidate.replace(" ", "") == compact:
            return canonical
    return cleaned


# Dimensiones usadas para verificar compatibilidad y convertir.
_DIMENSIONS: dict[str, tuple[str, float]] = {
    "mg/L": ("masa_volumen", 1.0),
    "µg/L": ("masa_volumen", 1e-3),
    "ng/L": ("masa_volumen", 1e-6),
    "g/L": ("masa_volumen", 1e3),
    "mg/kg": ("masa_masa", 1.0),
    "µg/kg": ("masa_masa", 1e-3),
    "NMP/100 mL": ("micro_100ml", 1.0),
    "UFC/100 mL": ("micro_100ml", 1.0),
    "UFC/mL": ("micro_ml", 1.0),
    "UNT": ("turbiedad", 1.0),
    "UCV": ("color", 1.0),
    "µS/cm": ("conductividad", 1.0),
    "µmho/cm": ("conductividad", 1.0),
    "mS/cm": ("conductividad", 1e3),
    "Unidad de pH": ("ph", 1.0),
    "°C": ("temperatura", 1.0),
    "Bq/L": ("radiactividad", 1.0),
    "mSv/año": ("dosis", 1.0),
    "N° org/L": ("organismos_l", 1.0),
    "N° organismo/L": ("organismos_l", 1.0),
    "Organismos/L": ("organismos_l", 1.0),
    "Organismo/L": ("organismos_l", 1.0),
    "Huevo/L": ("huevos_l", 1.0),
    "Huevos/L": ("huevos_l", 1.0),
    "Larva/L": ("larvas_l", 1.0),
    "Larvas/L": ("larvas_l", 1.0),
    "Presencia/100 mL": ("presencia_100ml", 1.0),
    "mg P/L": ("masa_volumen", 1.0),
    "mg N/L": ("masa_volumen", 1.0),
    "mg/L NO3": ("masa_volumen", 1.0),
    "mg/L NO3-N": ("masa_volumen", 1.0),
    "mg/L NO2": ("masa_volumen", 1.0),
    "mg/L NO2-N": ("masa_volumen", 1.0),
    "mg/L NH3": ("masa_volumen", 1.0),
    "mg/L NH3-N": ("masa_volumen", 1.0),
    "mg/L CaCO3": ("masa_volumen", 1.0),
    "mg/L O2": ("masa_volumen", 1.0),
    "meq/L": ("meq_volumen", 1.0),
    "mmol/L": ("mmol_volumen", 1.0),
    "mS/m": ("conductividad", 10.0),
    "µS/m": ("conductividad", 0.01),
    "JTU": ("turbiedad", 1.0),
    "mg/g": ("masa_masa", 1.0),
    "µg/g": ("masa_masa", 1e-3),
    "%": ("porcentaje", 1.0),
    "ppt": ("masa_volumen", 1e-6),
    "ppq": ("masa_volumen", 1e-9),
    "—": ("cualitativo", 1.0),
    "Aceptable": ("cualitativo", 1.0),
}


def unit_dimension(unit: str | None) -> str | None:
    canonical = normalize_unit(unit)
    if canonical in _DIMENSIONS:
        return _DIMENSIONS[canonical][0]
    # Unidades compuestas: mg CaCO3/L, mg N/L, mg NO3/L, etc.
    if canonical:
        lowered = canonical.lower()
        if "/l" in lowered and ("mg" in lowered):
            return "masa_volumen"
        if "/l" in lowered and ("ug" in lowered or "µg" in lowered):
            return "masa_volumen"
    return None


def convert_value(value: float, from_unit: str | None, to_unit: str | None) -> float | None:
    """Convierte entre unidades compatibles. Devuelve None si no son compatibles."""
    source = normalize_unit(from_unit)
    target = normalize_unit(to_unit)
    if source == target:
        return value
    if source not in _DIMENSIONS or target not in _DIMENSIONS:
        return None
    source_dim, source_factor = _DIMENSIONS[source]
    target_dim, target_factor = _DIMENSIONS[target]
    if source_dim != target_dim:
        return None
    return value * source_factor / target_factor


# ---------------------------------------------------------------------------
# Valores de laboratorio
# ---------------------------------------------------------------------------
@dataclass
class ParsedValue:
    text: str | None
    numeric: float | None
    qualifier: str | None
    is_absence: bool = False
    is_presence: bool = False
    qualitative: str | None = None
    range_min: float | None = None
    range_max: float | None = None
    is_range: bool = False
    # Incertidumbre declarada por el laboratorio («0.50 ± 0.05»). Se conserva
    # como texto porque no todos los informes usan la misma notación.
    uncertainty: str | None = None


_ABSENCE_TERMS = {
    "ausencia",
    "ausente",
    "no detectado",
    "no detectada",
    "nd",
    "n.d.",
    "negativo",
    "no visible",
    "sin cambio normal",
    "sin cambio anormal",
}
_PRESENCE_TERMS = {"presencia", "presente", "positivo", "visible"}


_SUPERSCRIPT = str.maketrans(
    {
        "⁰": "0",
        "¹": "1",
        "²": "2",
        "³": "3",
        "⁴": "4",
        "⁵": "5",
        "⁶": "6",
        "⁷": "7",
        "⁸": "8",
        "⁹": "9",
        "⁻": "-",
        "⁺": "+",
    }
)


def _to_float(raw: str) -> float | None:
    text = raw.strip().translate(_SUPERSCRIPT).replace(" ", "")
    if not text:
        return None
    # Notación científica con x/× 10^n o con exponente E.
    match = re.fullmatch(r"([+-]?\d+(?:[.,]\d+)?)[x×]\s*10\^?([+-]?\d+)", text, flags=re.I)
    if match:
        number = float(match.group(1).replace(",", "."))
        return number * (10 ** int(match.group(2)))
    match = re.fullmatch(r"([+-]?\d+(?:[.,]\d+)?)[eE]([+-]?\d+)", text)
    if match:
        number = float(match.group(1).replace(",", "."))
        return number * (10 ** int(match.group(2)))
    # Quitar separadores de miles y normalizar decimal.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        value = float(text)
        return value if math.isfinite(value) else None
    except ValueError:
        return None


def parse_value(raw: str | None) -> ParsedValue:
    if raw is None:
        return ParsedValue(None, None, None)
    original = str(raw).strip()
    if not original:
        return ParsedValue(None, None, None)
    lowered = normalize_text(original)
    if lowered in _ABSENCE_TERMS or any(term in lowered for term in ("no detectado", "ausencia")):
        return ParsedValue(original, None, None, is_absence=True, qualitative=original)
    if lowered in _PRESENCE_TERMS or lowered.startswith("presencia"):
        return ParsedValue(original, None, None, is_presence=True, qualitative=original)
    if lowered in {"aceptable", "inaceptable", "no aceptable"}:
        return ParsedValue(original, None, None, qualitative=original)

    qualifier = None
    for symbol, label in (("<=", "<"), ("<=", "<"), ("≤", "<"), (">=", ">"), ("≥", ">"), ("<", "<"), (">", ">")):
        if original.startswith(symbol):
            qualifier = label
            original = original[len(symbol) :].strip()
            break
    if lowered.startswith("menor que"):
        qualifier = "<"
        original = re.sub(r"(?i)menor\s+que", "", original).strip()
    elif lowered.startswith("mayor que"):
        qualifier = ">"
        original = re.sub(r"(?i)mayor\s+que", "", original).strip()

    # Incertidumbre declarada: «0.50 ± 0.05», «0.50 +/- 0.05» o
    # «0.50 +- 0.05». El valor central es el resultado; la incertidumbre se
    # conserva aparte para no alterar el número original.
    uncertainty = None
    uncertainty_match = re.match(
        r"^\s*(?P<value>[<>≤≥]?\s*[+-]?\d+(?:[.,]\d+)?(?:\s*[x×]\s*10\^?[+-]?\d+)?)\s*"
        r"(?:±|\+/-|\+-)\s*(?P<unc>[+-]?\d+(?:[.,]\d+)?)\s*$",
        original,
    )
    if uncertainty_match:
        qualifier_text = uncertainty_match.group("value").strip()
        qualifier = None
        for symbol, label in (("<=", "<"), ("≤", "<"), (">=", ">"), ("≥", ">"), ("<", "<"), (">", ">")):
            if qualifier_text.startswith(symbol):
                qualifier = label
                qualifier_text = qualifier_text[len(symbol) :].strip()
                break
        numeric = _to_float(qualifier_text)
        if numeric is not None:
            return ParsedValue(
                raw,
                numeric,
                qualifier,
                uncertainty=uncertainty_match.group("unc"),
            )

    # Intervalos informados como "0.5 - 1.2", "0.5 a 1.2" o "0.5 – 1.2".
    range_match = re.fullmatch(
        r"\s*(\d+(?:[.,]\d+)?)\s*(?:-|–|—|a|to)\s*(\d+(?:[.,]\d+)?)\s*",
        original,
        flags=re.I,
    )
    if range_match:
        first = _to_float(range_match.group(1))
        second = _to_float(range_match.group(2))
        if first is not None and second is not None:
            low, high = sorted((first, second))
            return ParsedValue(
                raw,
                None,
                qualifier,
                range_min=low,
                range_max=high,
                is_range=True,
            )

    # Algunos informes incluyen la unidad dentro del valor.
    cleaned = re.sub(r"(?i)\b(mg/l|ug/l|µg/l|nmp/100\s*ml|ufc/100\s*ml|unt|ucv)\b", "", original).strip()
    numeric = _to_float(cleaned)
    if numeric is None:
        numeric = _to_float(original)
    return ParsedValue(original if numeric is not None else raw, numeric, qualifier)


def split_value_unit(text: str | None) -> tuple[str | None, str | None]:
    """Separa un valor numérico de una unidad escrita en la misma celda.

    Devuelve ``(valor, unidad)``. Sólo separa cuando el valor es numérico y el
    sufijo es una unidad reconocida; en cualquier otro caso conserva el texto
    original y no inventa una unidad. El texto original debe guardarse aparte
    (``raw_value``/``unit_raw``) para mantener la trazabilidad.
    """
    if text is None:
        return None, None
    raw = str(text).strip()
    if not raw:
        return raw, None
    match = re.match(
        r"^(?P<value>[<>≤≥]?\s*[+-]?\d+(?:[.,]\d+)?(?:\s*[x×]\s*10\^?[+-]?\d+)?(?:\s*[eE][+-]?\d+)?)"
        r"\s*(?P<unit>[^\d\s].{0,23})$",
        raw,
    )
    if not match:
        return raw, None
    unit = match.group("unit").strip(" ,;")
    if not unit:
        return raw, None
    canonical = normalize_unit(unit)
    if canonical and (unit_dimension(canonical) is not None or canonical in {"—", "Aceptable"}):
        return match.group("value").strip(), canonical
    return raw, None


def infer_basis(raw_parameter: str, unit: str | None = None) -> str | None:
    text = normalize_text(f"{raw_parameter} {unit or ''}")
    compact = text.replace(" ", "")
    if any(token in compact for token in ("no3-n", "n-no3", "nitratonitrogeno", "nitrogenonitrico")):
        return "NO3-N"
    if any(token in compact for token in ("no2-n", "n-no2", "nitritonitrogeno")):
        return "NO2-N"
    if any(token in compact for token in ("nh3-n", "amoniacon", "nitrogenoamoniacal")):
        return "NH3-N"
    # Expresiones del tipo "nitratos como N", "NO3 expresado como N" o
    # "amonio en forma de nitrógeno": la base es el nitrógeno, no el ion.
    expressed_as_n = any(
        token in compact
        for token in ("comon", "comonitrogeno", "expresadocomon", "expresadoenformaden", "enformaden")
    )
    if expressed_as_n:
        if any(token in compact for token in ("no3", "nitrato")):
            return "NO3-N"
        if any(token in compact for token in ("no2", "nitrito")):
            return "NO2-N"
        if any(token in compact for token in ("nh3", "amoniaco", "amonio")):
            return "NH3-N"
    if "caco3" in compact:
        return "CaCO3"
    if "no3" in compact:
        return "NO3"
    if "no2" in compact:
        return "NO2"
    if "nh3" in compact:
        return "NH3"
    # Nombres sin ion explícito: el laboratorio suele expresar estos
    # parámetros en su forma iónica (NO3, NO2, NH3). La base sólo se fuerza
    # cuando el nombre no indica ya una expresión como nitrógeno.
    if "nitrato" in compact:
        return "NO3"
    if "nitrito" in compact:
        return "NO2"
    if "amoniaco" in compact or "amonio" in compact:
        return "NH3"
    if "nitrogeno" in compact:
        return "N"
    return None


# ---------------------------------------------------------------------------
# Catálogo de parámetros y alias
# ---------------------------------------------------------------------------
# El nombre canónico es el que se usa en las normas. Los alias permiten
# reconocer variantes habituales de los informes de laboratorio.
PARAMETER_ALIASES: dict[str, list[str]] = {
    "Bacterias coliformes totales": ["coliformes totales", "coliforme total", "bacterias coliformes totales"],
    "Escherichia coli": ["e coli", "e. coli", "escherichia coli", "e.coli"],
    "Bacterias coliformes termotolerantes": [
        "coliformes termotolerantes",
        "coliformes fecales",
        "coliformes termo tolerantes",
        "bacterias coliformes fecales",
    ],
    "Bacterias heterotróficas": ["bacterias heterotrofas", "heterotrofas", "heterotrophic plate count"],
    "Huevos y larvas de helmintos, quistes y ooquistes de protozoarios patógenos": [
        "huevos de helmintos",
        "huevos y larvas de helmintos",
        "huevos y larvas de helmintos quistes y ooquistes de protozoarios patogenos",
        "formas parasitarias",
        "parasitos",
    ],
    "Virus": ["virus", "virus entericos"],
    "Organismos de vida libre": ["organismos de vida libre", "organismos de vida libre algas protozoarios copepodos rotiferos nematodos"],
    "Olor": ["olor"],
    "Sabor": ["sabor"],
    "Color": ["color", "color verdadero", "color (ucv)", "color escala pt/co"],
    "Color aparente": ["color aparente", "color aparente (ucv)"],
    "Turbiedad": ["turbiedad", "turbidez", "turbiedad nefelometrica"],
    "pH": ["ph", "potencial de hidrogeno", "potencial hidrogeno", "potencial de hidrogeno (ph)"],
    "Conductividad": ["conductividad", "conductividad electrica", "conductividad (25 c)", "ce"],
    "Sólidos totales disueltos": ["solidos totales disueltos", "solidos disueltos totales", "std", "tds", "solidos disueltos"],
    "Sólidos disueltos totales": ["solidos disueltos totales", "solidos totales disueltos", "std", "tds"],
    "Cloruros": ["cloruros", "cloruro"],
    "Sulfatos": ["sulfatos", "sulfato"],
    "Dureza total": ["dureza", "dureza total", "dureza total (caco3)"],
    "Dureza cálcica": ["dureza calcica", "dureza de calcio", "dureza calcio"],
    "Amoniaco": ["amoniaco", "amonio", "nh3", "amoniaco total"],
    "Amoniaco- N": ["amoniaco n", "amoniaco-n", "nh3-n", "nitrogeno amoniacal"],
    "Amoniaco total": ["amoniaco total", "amoniaco total (nh3)", "nh3 total"],
    "Hierro": ["hierro", "fe"],
    "Manganeso": ["manganeso", "mn"],
    "Aluminio": ["aluminio", "al"],
    "Cobre": ["cobre", "cu"],
    "Zinc": ["zinc", "zn"],
    "Sodio": ["sodio", "na"],
    "Antimonio": ["antimonio", "sb"],
    "Arsénico": ["arsenico", "as"],
    "Bario": ["bario", "ba"],
    "Boro": ["boro", "b"],
    "Cadmio": ["cadmio", "cd"],
    "Cianuro": ["cianuro", "cianuro total", "cn"],
    "Cianuro total": ["cianuro total", "cianuro", "cn total"],
    "Cianuro libre": ["cianuro libre", "cn libre"],
    "Cianuro Wad": ["cianuro wad", "cianuro libre"],
    "Cloro": ["cloro", "cloro total"],
    "Cloro residual libre": ["cloro residual libre", "cloro residual", "cloro libre", "cloro libre residual"],
    "Clorito": ["clorito", "clo2"],
    "Clorato": ["clorato", "clo3"],
    "Cromo total": ["cromo total", "cromo", "cr total"],
    "Cromo VI": ["cromo vi", "cromo hexavalente", "cr vi", "cr6"],
    "Flúor": ["fluor", "fluoruro", "fluoruros", "f"],
    "Fluoruros": ["fluoruros", "fluoruro", "fluor"],
    "Mercurio": ["mercurio", "hg"],
    "Níquel": ["niquel", "ni"],
    "Nitratos": ["nitratos", "nitrato", "nitratos (no3-)", "nitratos (no3)", "no3", "nitrato (no3-)"],
    "Nitritos": ["nitritos", "nitrito", "nitritos (no2-)", "nitritos (no2)", "no2", "nitrito (no2-)"],
    "Plomo": ["plomo", "pb"],
    "Selenio": ["selenio", "se"],
    "Molibdeno": ["molibdeno", "mo"],
    "Uranio": ["uranio", "u"],
    "Plata": ["plata", "ag"],
    "Vanadio": ["vanadio", "v"],
    "Talio": ["talio", "tl"],
    "Berilio": ["berilio", "be"],
    "Cobalto": ["cobalto", "co"],
    "Litio": ["litio", "li"],
    "Magnesio": ["magnesio", "mg"],
    "Trihalometanos totales": ["trihalometanos totales", "trihalometanos", "thm", "thms"],
    "Hidrocarburo disuelto o emulsionado; aceite mineral": [
        "hidrocarburo disuelto o emulsionado",
        "aceite mineral",
        "hidrocarburos disueltos",
    ],
    "Aceites y grasas": ["aceites y grasas", "grasas y aceites", "aceites y grasas (meh)"],
    "Hidrocarburos totales de petróleo": [
        "hidrocarburos totales de petroleo",
        "hidrocarburos totales de petroleo (c8-c40)",
        "htp",
        "tph",
    ],
    "Hidrocarburos de petróleo": ["hidrocarburos de petroleo"],
    "Benceno": ["benceno"],
    "Etilbenceno": ["etilbenceno"],
    "Tolueno": ["tolueno"],
    "Xileno": ["xileno", "xilenos"],
    "Benzo(a)pireno": ["benzo(a)pireno", "benzo a pireno", "benzopireno"],
    "Pentaclorofenol": ["pentaclorofenol", "pentaclorofenol (pcp)", "pcp"],
    "Bifenilos policlorados (PCB)": ["bifenilos policlorados", "bifenilos policlorados (pcb)", "pcb"],
    "Aldrín": ["aldrin"],
    "Dieldrín": ["dieldrin"],
    "Aldrín + Dieldrín": ["aldrin + dieldrin", "aldrin y dieldrin"],
    "Aldrín y dieldrín": ["aldrin y dieldrin", "aldrin + dieldrin"],
    "Clordano": ["clordano", "clordano (total de isomeros)"],
    "DDT": ["ddt", "dicloro difenil tricloroetano", "ddt (total de isomeros)"],
    "Endrin": ["endrin"],
    "Endosulfán": ["endosulfan"],
    "Heptacloro": ["heptacloro"],
    "Heptacloro Epóxido": ["heptacloro epoxido"],
    "Heptacloro + Heptacloro Epóxido": ["heptacloro + heptacloro epoxido", "heptacloro y heptacloroepoxido"],
    "Heptacloro y heptacloroepóxido": ["heptacloro y heptacloroepoxido", "heptacloro + heptacloro epoxido"],
    "Lindano": ["lindano", "gamma hch", "gamma hch (lindano)"],
    "Metoxicloro": ["metoxicloro"],
    "Atrazina": ["atrazina"],
    "Carbofurano": ["carbofurano"],
    "Aldicarb": ["aldicarb"],
    "Malatión": ["malation"],
    "Paratión": ["paration"],
    "Microcistina-LR": ["microcistina-lr", "microcistina lr"],
    "Oxígeno disuelto": ["oxigeno disuelto", "od"],
    "Demanda bioquímica de oxígeno (DBO5)": ["dbo", "dbo5", "demanda bioquimica de oxigeno", "demanda bioquimica de oxigeno (dbo5)"],
    "Demanda química de oxígeno (DQO)": ["dqo", "d.q.o", "d q o", "demanda quimica de oxigeno", "demanda quimica de oxigeno (dqo)"],
    "Sólidos suspendidos totales": ["solidos suspendidos totales", "solidos suspendidos", "sst"],
    "Fósforo total": ["fosforo total", "fosforo"],
    "Nitrógeno total": ["nitrogeno total"],
    "Clorofila A": ["clorofila a", "clorofila-a"],
    "Temperatura": ["temperatura"],
    "Fenoles": ["fenoles"],
    "Sulfuros": ["sulfuros", "sulfuro"],
    "Detergentes (SAAM)": ["detergentes", "detergentes (saam)", "saam"],
    "Materiales flotantes de origen antropogénico": [
        "materiales flotantes de origen antropogenico",
        "material flotante",
    ],
    "Formas parasitarias": ["formas parasitarias", "huevos de helmintos"],
    "Coliformes termotolerantes": ["coliformes termotolerantes", "coliformes fecales"],
    "Coliformes totales": ["coliformes totales"],
    "Vibrio cholerae": ["vibrio cholerae", "v cholerae"],
    "Giardia duodenalis": ["giardia duodenalis", "giardia lamblia", "giardia"],
    "Enterococos intestinales": ["enterococos intestinales", "enterococos"],
    "Salmonella spp": ["salmonella spp", "salmonella"],
    "Bromoformo": ["bromoformo"],
    "Cloroformo": ["cloroformo"],
    "Dibromoclorometano": ["dibromoclorometano"],
    "Bromodiclorometano": ["bromodiclorometano"],
    "Bromato": ["bromato"],
    "Cloruro de vinilo": ["cloruro de vinilo"],
    "Acrilamida": ["acrilamida"],
    "Epiclorhidrina": ["epiclorhidrina"],
    "1,2-dicloroetano": ["1,2-dicloroetano", "1 2 dicloroetano"],
    "Tetracloroeteno": ["tetracloroeteno", "percloroetileno"],
    "Tricloroeteno": ["tricloroeteno"],
    "Tetracloruro de carbono": ["tetracloruro de carbono"],
    "1,2-Diclorobenceno": ["1,2-diclorobenceno"],
    "1,4-Diclorobenceno": ["1,4-diclorobenceno"],
    "1,1-Dicloroeteno": ["1,1-dicloroeteno"],
    "1,2-Dicloroeteno": ["1,2-dicloroeteno"],
    "Diclorometano": ["diclorometano"],
    "Estireno": ["estireno"],
    "Hexaclorobutadieno": ["hexaclorobutadieno"],
    "Hexaclorobenceno": ["hexaclorobenceno"],
    "Monocloramina": ["monocloramina"],
    "2,4-D": ["2,4-d", "2 4 d"],
    "2,4-DB": ["2,4-db", "2 4 db"],
    "2,4,5-T": ["2,4,5-t", "2 4 5 t"],
    "2,4,6-Triclorofenol": ["2,4,6-triclorofenol", "2 4 6 triclorofenol"],
    "Ácido edético (EDTA)": ["acido edetico", "edta"],
    "Ácido nitrilotriacético": ["acido nitrilotriacetico", "nta"],
    "Cloruro de cianógeno (como CN)": ["cloruro de cianogeno", "cloruro de cianogeno (como cn)"],
    "Hidrato de cloral (tricloroacetaldehído)": ["hidrato de cloral", "tricloroacetaldehido"],
    "Dosis de referencia total": ["dosis de referencia total"],
    "Actividad global α": ["actividad global alfa", "actividad global a"],
    "Actividad global β": ["actividad global beta", "actividad global b"],
}

# Alias adicionales observados en informes de laboratorio (abreviaturas,
# símbolos con sufijo "(t)" de "total" y denominaciones alternativas).
_EXTRA_PARAMETER_ALIASES: dict[str, list[str]] = {
    "Conductividad": [
        "conductiv",
        "conductividad electrica",
        "conductividad eléctrica",
        "conductividad (25 c)",
        "conductividad (25°c)",
        "conductividad a 25 c",
        "ce",
    ],
    "Turbiedad": [
        "turbidez",
        "turb",
        "turbiedad nefelometrica",
        "turbidez nefelometrica",
        "turbiedad (ntu)",
        "turbidez (ntu)",
    ],
    "Sólidos totales disueltos": [
        "std",
        "tds",
        "tsd",
        "solidos disueltos totales",
        "solidos totales disueltos",
        "solidos disueltos",
        "solidos disueltos totales (tds)",
    ],
    "Sólidos disueltos totales": ["tsd", "tds", "std", "solidos totales disueltos"],
    "Fósforo total": ["p(t)", "p total", "pt", "fosforo total", "fósforo total", "fosforo (p)", "p-total"],
    "Nitrógeno total": ["n(t)", "n total", "nt", "nitrogeno total", "nitrógeno total", "n-total"],
    "Plata": ["ag(t)", "ag total", "plata total"],
    "Aluminio": ["al(t)", "al total", "aluminio total"],
    "Arsénico": ["as(t)", "as total", "arsenico total", "arsénico total"],
    "Boro": ["b(t)", "b total", "boro total"],
    "Bario": ["ba(t)", "ba total", "bario total"],
    "Berilio": ["be(t)", "be total", "berilio total"],
    "Cadmio": ["cd(t)", "cd total", "cadmio total"],
    "Cobalto": ["co(t)", "co total", "cobalto total"],
    "Cromo total": ["cr(t)", "cr total", "cromo (t)", "cromo total", "cromo"],
    "Cromo VI": ["cr(vi)", "cr vi", "cromo (vi)", "cromo hexavalente", "cromo vi"],
    "Cobre": ["cu(t)", "cu total", "cobre total"],
    "Hierro": ["fe(t)", "fe total", "hierro total"],
    "Mercurio": ["hg(t)", "hg total", "mercurio total"],
    "Manganeso": ["mn(t)", "mn total", "manganeso total"],
    "Molibdeno": ["mo(t)", "mo total", "molibdeno total"],
    "Níquel": ["ni(t)", "ni total", "niquel total", "níquel total"],
    "Plomo": ["pb(t)", "pb total", "plomo total"],
    "Antimonio": ["sb(t)", "sb total", "antimonio total"],
    "Selenio": ["se(t)", "se total", "selenio total"],
    "Talio": ["tl(t)", "tl total", "talio total"],
    "Uranio": ["u(t)", "u total", "uranio total"],
    "Vanadio": ["v(t)", "v total", "vanadio total"],
    "Zinc": ["zn(t)", "zn total", "zinc total"],
    "Sodio": ["na(t)", "na total", "sodio total"],
    "Potasio": ["potasio", "k(t)", "k total", "potasio total"],
    "Calcio": ["calcio", "ca(t)", "ca total", "calcio total"],
    "Organismos de vida libre": [
        "organismos de vida libre (nematodos)",
        "organismos de vida libre nematodos",
        "organismos vivos libres",
        "nematodos",
    ],
    "Huevos y larvas de helmintos, quistes y ooquistes de protozoarios patógenos": [
        "larvas de helmintos",
        "huevos de helmintos",
        "huevos y larvas",
        "huevos y larvas de helmintos",
        "quistes y ooquistes",
    ],
    "Fenoles": ["fenoles totales", "fenol", "fenoles (meh)"],
    "Cianuro libre": ["cn libre", "cianuro libre", "cianuro libre (cn)"],
    "Aceites y grasas": ["aceites y grasas (meh)", "grasas y aceites", "grasas"],
    "Detergentes (SAAM)": ["detergentes", "saam", "detergentes anionicos", "detergentes aniónicos"],
    "Coliformes totales": ["coliformes totales (nmp)", "coliformes totales nmp", "coliformes totales (ufc)"],
    "Coliformes termotolerantes": ["coliformes fecales", "coliformes termo tolerantes"],
    "Bacterias coliformes totales": ["coliformes totales", "coliformes totales (nmp)"],
    "Bacterias coliformes termotolerantes": ["coliformes termotolerantes", "coliformes fecales"],
    "Escherichia coli": ["e. coli", "e coli", "escherichia coli", "e.coli"],
    "Color": ["color verdadero", "color (ucv)", "color escala pt/co", "color pt/co"],
    "Color aparente": ["color aparente", "color aparente (ucv)"],
    "Sólidos suspendidos totales": ["sst", "solidos suspendidos", "solidos suspendidos totales"],
    "Demanda bioquímica de oxígeno (DBO5)": ["dbo5", "dbo", "dbo5 (mg/l)", "demanda bioquimica de oxigeno"],
    "Demanda química de oxígeno (DQO)": ["dqo", "d.q.o", "d q o", "demanda quimica de oxigeno", "dqo (mg/l)"],
    "Oxígeno disuelto": ["od", "oxigeno disuelto (od)", "oxigeno disuelto"],
    "Cloro residual libre": ["cloro libre", "cloro residual", "cloro residual libre (mg/l)"],
    "Cloro": ["cloro total"],
    "Dureza total": ["dureza", "dureza total (caco3)", "dureza tot", "durezatot"],
    "Dureza cálcica": ["dureza calcica", "dureza de calcio", "dureza calcio"],
    "Sulfatos": ["sulfato"],
    "Cloruros": ["cloruro"],
    "Nitratos": ["nitratos (no3)", "nitrato", "no3", "nitrato (no3-)"],
    "Nitritos": ["nitritos (no2)", "nitrito", "no2", "nitrito (no2-)"],
    "Amoniaco": ["amonio", "nh3", "amoniaco total"],
    "Amoniaco- N": ["amoniaco n", "amoniaco-n", "nh3-n", "nitrogeno amoniacal"],
    "Temperatura": ["temp", "temperatura del agua"],
}

for _canonical, _extra_aliases in _EXTRA_PARAMETER_ALIASES.items():
    PARAMETER_ALIASES.setdefault(_canonical, [])
    for _alias in _extra_aliases:
        if _alias and _alias.lower() not in {item.lower() for item in PARAMETER_ALIASES[_canonical]}:
            PARAMETER_ALIASES[_canonical].append(_alias)

# Categorías para el catálogo inicial.
PARAMETER_CATEGORIES: dict[str, str] = {
    "Bacterias coliformes totales": "Microbiológico",
    "Escherichia coli": "Microbiológico",
    "Bacterias coliformes termotolerantes": "Microbiológico",
    "Bacterias heterotróficas": "Microbiológico",
    "Huevos y larvas de helmintos, quistes y ooquistes de protozoarios patógenos": "Parasitológico",
    "Virus": "Microbiológico",
    "Organismos de vida libre": "Biológico",
    "Olor": "Organoléptico",
    "Sabor": "Organoléptico",
    "Color": "Organoléptico",
    "Color aparente": "Organoléptico",
    "Turbiedad": "Organoléptico",
    "pH": "Físico-químico",
    "Conductividad": "Físico-químico",
    "Temperatura": "Físico-químico",
    "Sólidos totales disueltos": "Físico-químico",
    "Sólidos disueltos totales": "Físico-químico",
    "Sólidos suspendidos totales": "Físico-químico",
    "Oxígeno disuelto": "Físico-químico",
    "Demanda bioquímica de oxígeno (DBO5)": "Físico-químico",
    "Demanda química de oxígeno (DQO)": "Físico-químico",
    "Cloruros": "Inorgánico",
    "Sulfatos": "Inorgánico",
    "Dureza total": "Inorgánico",
    "Dureza cálcica": "Inorgánico",
    "Amoniaco": "Inorgánico",
    "Amoniaco- N": "Inorgánico",
    "Amoniaco total": "Inorgánico",
    "Nitratos": "Inorgánico",
    "Nitritos": "Inorgánico",
    "Fósforo total": "Inorgánico",
    "Nitrógeno total": "Inorgánico",
    "Clorofila A": "Biológico",
    "Fenoles": "Orgánico",
    "Sulfuros": "Inorgánico",
    "Detergentes (SAAM)": "Orgánico",
    "Materiales flotantes de origen antropogénico": "Físico-químico",
}

DEFAULT_UNITS: dict[str, str] = {
    "pH": "Unidad de pH",
    "Color": "UCV",
    "Color aparente": "UCV",
    "Dureza total": "mg/L CaCO3",
    "Dureza cálcica": "mg/L CaCO3",
    "Turbiedad": "UNT",
    "Conductividad": "µS/cm",
    "Temperatura": "°C",
    "Oxígeno disuelto": "mg/L",
    "Bacterias coliformes totales": "UFC/100 mL",
    "Escherichia coli": "UFC/100 mL",
    "Bacterias coliformes termotolerantes": "UFC/100 mL",
    "Bacterias heterotróficas": "UFC/mL",
    "Coliformes termotolerantes": "NMP/100 mL",
    "Coliformes totales": "NMP/100 mL",
    "Huevos y larvas de helmintos, quistes y ooquistes de protozoarios patógenos": "N° org/L",
    "Formas parasitarias": "N° organismo/L",
    "Organismos de vida libre": "N° organismo/L",
    "Virus": "UFC/mL",
    "Olor": "—",
    "Sabor": "—",
    "Dosis de referencia total": "mSv/año",
    "Actividad global α": "Bq/L",
    "Actividad global β": "Bq/L",
}


@dataclass
class NormalizedParameter:
    canonical_name: str
    parameter_key: str
    matched: bool
    confidence: float
    category: str = "General"
    default_unit: str | None = None
    basis: str | None = None
    review_required: bool = False


def _build_static_catalog() -> list[tuple[str, list[str], str | None]]:
    entries: list[tuple[str, list[str], str | None]] = []
    for canonical, aliases in PARAMETER_ALIASES.items():
        entries.append((canonical, aliases, DEFAULT_UNITS.get(canonical)))
    return entries


STATIC_CATALOG = _build_static_catalog()


def normalize_parameter(
    raw_parameter: str,
    catalog: Iterable[tuple[str, list[str], str | None]] | None = None,
) -> NormalizedParameter:
    """Estandariza un nombre de parámetro contra el catálogo.

    No inventa unidades. Si no hay coincidencia suficiente, conserva el texto
    original y marca el resultado para revisión humana.
    """
    raw_clean = normalize_text(raw_parameter)
    raw_base = _strip_parenthetical(raw_clean)
    basis = infer_basis(raw_parameter)
    entries = list(catalog) if catalog else STATIC_CATALOG

    def build(canonical: str, default_unit: str | None, score: float, review: bool = False) -> NormalizedParameter:
        return NormalizedParameter(
            canonical_name=canonical,
            parameter_key=slugify(canonical),
            matched=True,
            confidence=round(score, 3),
            category=PARAMETER_CATEGORIES.get(canonical, "General"),
            default_unit=default_unit,
            basis=basis,
            review_required=review,
        )

    # 1) Coincidencia exacta con el nombre canónico. Tiene prioridad sobre los
    # alias para evitar que "Amoniaco total" caiga en "Amoniaco", o que
    # "Cianuro Wad" caiga en "Cianuro libre".
    for canonical, _aliases, default_unit in entries:
        canonical_clean = normalize_text(canonical)
        if raw_clean == canonical_clean or raw_base == _strip_parenthetical(canonical_clean):
            return build(canonical, default_unit, 1.0)

    # 2) Coincidencia exacta con un alias.
    for canonical, aliases, default_unit in entries:
        for alias in aliases:
            alias_clean = normalize_text(alias)
            if not alias_clean:
                continue
            if raw_clean == alias_clean or raw_base == _strip_parenthetical(alias_clean):
                return build(canonical, default_unit, 1.0)

    # 3) Coincidencia difusa sólo para nombres suficientemente largos.
    best: tuple[float, str, str | None, str] | None = None
    for canonical, aliases, default_unit in entries:
        for alias in [canonical, *aliases]:
            alias_clean = normalize_text(alias)
            if not alias_clean:
                continue
            score = SequenceMatcher(None, raw_base, _strip_parenthetical(alias_clean)).ratio()
            if len(raw_base) >= 5 and score > 0.88 and (best is None or score > best[0]):
                best = (score, canonical, default_unit, "fuzzy")

    if best is not None:
        score, canonical, default_unit, _ = best
        return NormalizedParameter(
            canonical_name=canonical,
            parameter_key=slugify(canonical),
            matched=True,
            confidence=round(score, 3),
            category=PARAMETER_CATEGORIES.get(canonical, "General"),
            default_unit=default_unit,
            basis=basis,
            review_required=score < 0.94,
        )

    display = re.sub(r"\s+", " ", str(raw_parameter)).strip()
    return NormalizedParameter(
        canonical_name=display,
        parameter_key=slugify(display),
        matched=False,
        confidence=0.0,
        category="Sin clasificar",
        default_unit=None,
        basis=basis,
        review_required=True,
    )
