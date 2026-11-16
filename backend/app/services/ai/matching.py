"""Reconocimiento semántico de parámetros con protecciones de seguridad.

La coincidencia exacta con el nombre canónico y con los alias verificados es
la vía principal. La similitud difusa sólo se acepta para nombres largos y
nunca cuando el texto original y el candidato difieren en fracciones, bases,
métodos o indicadores (por ejemplo disuelto vs total, libre vs total, N vs
ion, coliformes totales vs termotolerantes).
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from functools import lru_cache
from typing import Any, Iterable

from ..normalizer import (
    PARAMETER_ALIASES,
    normalize_parameter,
    normalize_text,
    slugify,
)

Catalog = Iterable[tuple[str, list[str], str | None]]

# Grupos de tokens que no deben confundirse entre sí.
_CONFLICT_GROUPS: tuple[frozenset[str], ...] = (
    frozenset({"disuelto", "disueltos", "total", "totales", "suspendido", "suspendidos", "sedimentable"}),
    frozenset({"libre", "total", "totales", "wad"}),
    frozenset({"aparente", "verdadero"}),
    frozenset({"fecal", "fecales", "termotolerante", "termotolerantes", "total", "totales"}),
    frozenset({"vi", "iii", "ii", "i"}),
    frozenset({"no3", "no2", "nh3", "n"}),
    frozenset({"huevo", "huevos", "larva", "larvas", "quiste", "quistes", "ooquiste", "ooquistes"}),
)

_ALLOWED_EXTRA_TOKENS = {
    "de",
    "del",
    "la",
    "el",
    "los",
    "las",
    "y",
    "e",
    "en",
    "como",
    "total",
    "totales",
    "bacterias",
    "organismos",
    "agua",
    "t",
}

# Símbolos químicos que sí existen en el catálogo normativo. Se usan para
# interpretar notaciones como «Pb(t)» o «As total» sin permitir que un símbolo
# desconocido (Ce, In, Sn, Nb…) caiga por similitud en otro parámetro.
_ELEMENT_CANONICALS: dict[str, tuple[str, ...]] = {
    "Ag": ("Plata",),
    "Al": ("Aluminio",),
    "As": ("Arsénico",),
    "B": ("Boro",),
    "Ba": ("Bario",),
    "Be": ("Berilio",),
    "Ca": ("Calcio",),
    "Cd": ("Cadmio",),
    "Co": ("Cobalto",),
    "Cr": ("Cromo total",),
    "Cu": ("Cobre",),
    "Fe": ("Hierro",),
    "Hg": ("Mercurio",),
    "K": ("Potasio",),
    "Mn": ("Manganeso",),
    "Mo": ("Molibdeno",),
    "N": ("Nitrógeno total",),
    "Na": ("Sodio",),
    "Ni": ("Níquel",),
    "P": ("Fósforo total",),
    "Pb": ("Plomo",),
    "Sb": ("Antimonio",),
    "Se": ("Selenio",),
    "Tl": ("Talio",),
    "U": ("Uranio",),
    "V": ("Vanadio",),
    "Zn": ("Zinc",),
}

_ELEMENT_PATTERN = re.compile(
    r"^\s*([A-Z][a-z]?)\s*(?:\(\s*(?:t|T|total)\s*\)|\s*[- ]?\s*(?:t|T))\s*$"
)
_ELEMENT_SYMBOL_PATTERN = re.compile(r"^[A-Z][a-z]?$")


def _element_candidates(raw_display: str) -> tuple[str, ...] | None:
    """Devuelve los nombres canónicos de un símbolo químico, o ``()`` si no aplica.

    ``None`` significa que el texto no es una notación de elemento y debe seguir
    el flujo normal. Una tupla vacía bloquea la coincidencia difusa para evitar
    equivalencias peligrosas entre símbolos no catalogados y otros parámetros.
    """
    text = raw_display.strip()
    match = _ELEMENT_PATTERN.match(text)
    if match:
        return _ELEMENT_CANONICALS.get(match.group(1), ())
    if _ELEMENT_SYMBOL_PATTERN.match(text):
        return _ELEMENT_CANONICALS.get(text, ())
    return None


# Reglas explícitas para abreviaturas frecuentes que no siempre están en los
# alias del catálogo. El valor es el nombre canónico preferido.
_SEMANTIC_RULES: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"^conductiv(?:idad)?(?: electrica)?$"), ("Conductividad",)),
    (re.compile(r"^turb(?:iedad|idez)?$"), ("Turbiedad",)),
    (re.compile(r"^(?:std|tds|tsd)$"), ("Sólidos totales disueltos", "Sólidos disueltos totales")),
    (
        re.compile(r"^solidos (?:totales disueltos|disueltos totales)$"),
        ("Sólidos totales disueltos", "Sólidos disueltos totales"),
    ),
    (re.compile(r"^p\s*\(t\)$|^fosforo total$|^p total$"), ("Fósforo total",)),
    (re.compile(r"^n\s*\(t\)$|^nitrogeno total$|^n total$"), ("Nitrógeno total",)),
    (re.compile(r"^cn libre$|^cianuro libre$"), ("Cianuro libre",)),
    (re.compile(r"^ag\s*\(t\)$|^plata total$"), ("Plata",)),
    (re.compile(r"^al\s*\(t\)$|^aluminio total$"), ("Aluminio",)),
    (re.compile(r"^as\s*\(t\)$|^arsenico total$"), ("Arsénico",)),
    (re.compile(r"^b\s*\(t\)$|^boro total$"), ("Boro",)),
    (re.compile(r"^ba\s*\(t\)$|^bario total$"), ("Bario",)),
    (re.compile(r"^be\s*\(t\)$|^berilio total$"), ("Berilio",)),
    (re.compile(r"^cd\s*\(t\)$|^cadmio total$"), ("Cadmio",)),
    (re.compile(r"^co\s*\(t\)$|^cobalto total$"), ("Cobalto",)),
    (re.compile(r"^cr\s*\(t\)$|^cromo total$"), ("Cromo total",)),
    (re.compile(r"^cr\s*\(vi\)$|^cromo vi$|^cromo hexavalente$"), ("Cromo VI",)),
    (re.compile(r"^cu\s*\(t\)$|^cobre total$"), ("Cobre",)),
    (re.compile(r"^fe\s*\(t\)$|^hierro total$"), ("Hierro",)),
    (re.compile(r"^hg\s*\(t\)$|^mercurio total$"), ("Mercurio",)),
    (re.compile(r"^mn\s*\(t\)$|^manganeso total$"), ("Manganeso",)),
    (re.compile(r"^mo\s*\(t\)$|^molibdeno total$"), ("Molibdeno",)),
    (re.compile(r"^ni\s*\(t\)$|^niquel total$"), ("Níquel",)),
    (re.compile(r"^pb\s*\(t\)$|^plomo total$"), ("Plomo",)),
    (re.compile(r"^sb\s*\(t\)$|^antimonio total$"), ("Antimonio",)),
    (re.compile(r"^se\s*\(t\)$|^selenio total$"), ("Selenio",)),
    (re.compile(r"^tl\s*\(t\)$|^talio total$"), ("Talio",)),
    (re.compile(r"^u\s*\(t\)$|^uranio total$"), ("Uranio",)),
    (re.compile(r"^v\s*\(t\)$|^vanadio total$"), ("Vanadio",)),
    (re.compile(r"^zn\s*\(t\)$|^zinc total$"), ("Zinc",)),
    (re.compile(r"^na\s*\(t\)$|^sodio total$"), ("Sodio",)),
    (re.compile(r"^k\s*\(t\)$|^potasio total$"), ("Potasio",)),
    (re.compile(r"^ca\s*\(t\)$|^calcio total$"), ("Calcio",)),
    (re.compile(r"^e\.?\s*coli$|^escherichia coli$"), ("Escherichia coli",)),
    (re.compile(r"^coliformes totales(?: \(nmp\)| nmp)?$"), ("Coliformes totales", "Bacterias coliformes totales")),
    (
        re.compile(r"^coliformes (?:termotolerantes|fecales)$"),
        ("Coliformes termotolerantes", "Bacterias coliformes termotolerantes"),
    ),
    (re.compile(r"^huevos de helmintos$"), ("Huevos y larvas de helmintos, quistes y ooquistes de protozoarios patógenos",)),
    (re.compile(r"^larvas de helmintos$"), ("Huevos y larvas de helmintos, quistes y ooquistes de protozoarios patógenos",)),
)


@lru_cache(maxsize=16384)
def _tokens(value: str) -> set[str]:
    return {token for token in normalize_text(value).replace("(", " ").replace(")", " ").split() if token}


@lru_cache(maxsize=32768)
def _conflict(raw: str, candidate: str) -> bool:
    raw_tokens = _tokens(raw)
    candidate_tokens = _tokens(candidate)
    if not raw_tokens or not candidate_tokens:
        return False
    for group in _CONFLICT_GROUPS:
        raw_group = raw_tokens & group
        candidate_group = candidate_tokens & group
        if raw_group and candidate_group and raw_group != candidate_group:
            # "cromo" -> "cromo total" es una ampliación admitida; "total" frente
            # a "disuelto" no lo es.
            if raw_group <= candidate_group and (candidate_group - raw_group) <= _ALLOWED_EXTRA_TOKENS:
                continue
            if candidate_group <= raw_group and (raw_group - candidate_group) <= _ALLOWED_EXTRA_TOKENS:
                continue
            return True
    # Una base explícita distinta (NO3/N, NH3/N) es un conflicto.
    raw_text = normalize_text(raw).replace(" ", "")
    candidate_text = normalize_text(candidate).replace(" ", "")
    for left, right in (("no3-n", "no3"), ("no2-n", "no2"), ("nh3-n", "nh3")):
        if (left in raw_text and right in candidate_text and left not in candidate_text) or (
            left in candidate_text and right in raw_text and left not in raw_text
        ):
            return True
    return False


def names_conflict(raw: str, candidate: str) -> bool:
    """True si dos nombres representan fracciones o indicadores distintos.

    Se expone para que el motor de comparación no acepte una coincidencia
    difusa que mezcle, por ejemplo, disuelto/total, libre/total o
    totales/termotolerantes.
    """
    return _conflict(raw, candidate)


@lru_cache(maxsize=65536)
def _score(raw: str, candidate: str) -> float:
    raw_base = normalize_text(raw)
    candidate_base = normalize_text(candidate)
    ratio = SequenceMatcher(None, raw_base, candidate_base).ratio()
    raw_tokens = _tokens(raw)
    candidate_tokens = _tokens(candidate)
    if raw_tokens and candidate_tokens:
        overlap = len(raw_tokens & candidate_tokens) / len(raw_tokens | candidate_tokens)
        ratio = max(ratio, overlap)
    return ratio


def _find_canonical(catalog: Catalog, preferred: tuple[str, ...]) -> tuple[str, list[str], str | None] | None:
    entries = list(catalog)
    by_name = {normalize_text(canonical): (canonical, aliases, unit) for canonical, aliases, unit in entries}
    for name in preferred:
        entry = by_name.get(normalize_text(name))
        if entry:
            return entry
    return None


def _alternatives(raw: str, catalog: Catalog, limit: int = 4) -> list[dict[str, Any]]:
    scored: list[tuple[float, str, str]] = []
    for canonical, aliases, _unit in catalog:
        if _conflict(raw, canonical):
            continue
        best = _score(raw, canonical)
        method = "canonical"
        for alias in aliases:
            score = _score(raw, alias)
            if score > best:
                best = score
                method = "alias"
        if best >= 0.45:
            scored.append((best, canonical, method))
    scored.sort(reverse=True)
    return [
        {"canonical_name": name, "confidence": round(score, 3), "method": method}
        for score, name, method in scored[:limit]
    ]


def match_parameter(
    raw_parameter: str,
    catalog: Catalog,
    unit: str | None = None,
    llm_suggestions: dict[str, dict[str, Any]] | None = None,
    learned_aliases: dict[str, str] | None = None,
) -> Any:
    """Devuelve un ``MatchResult`` para el nombre de parámetro."""
    from .types import MatchResult

    raw_display = re.sub(r"\s+", " ", str(raw_parameter or "")).strip(" :;|")
    raw_display = re.sub(r"^\s*(?:\d{1,3}[.)\-]|[•·*\-])\s+", "", raw_display)
    raw_display = raw_display.replace("*", "").strip()
    if not raw_display:
        return MatchResult(False, "Parámetro sin nombre", "parametro_sin_nombre", 0.0, "none", True)

    entries = list(catalog) if catalog else []

    # 0) Notación de símbolo químico: sólo se acepta el elemento equivalente.
    #    Esto evita que «Ce(t)» caiga en Conductividad o que «In(t)» caiga en
    #    Nitrógeno total por similitud difusa.
    element_candidates = _element_candidates(raw_display)
    if element_candidates is not None:
        if element_candidates:
            entry = _find_canonical(entries, element_candidates)
            if entry:
                canonical, _aliases, _unit = entry
                return MatchResult(
                    True,
                    canonical,
                    slugify(canonical),
                    0.95,
                    "elemento",
                    review_required=False,
                    alternatives=_alternatives(raw_display, entries),
                )
        return MatchResult(
            False,
            raw_display,
            slugify(raw_display),
            0.0,
            "elemento_no_catalogado",
            review_required=True,
            alternatives=_alternatives(raw_display, entries),
            issues=[
                "El nombre corresponde a un símbolo químico que no está en el catálogo "
                "normativo; se conserva el texto original."
            ],
        )

    # 1) Normalizador existente: nombre canónico y alias verificados.
    normalized = normalize_parameter(raw_display, entries)
    if normalized.matched and normalized.confidence >= 0.999:
        return MatchResult(
            True,
            normalized.canonical_name,
            normalized.parameter_key,
            1.0,
            "exacto",
            review_required=normalized.review_required,
            alternatives=[],
        )

    # 2) Alias aprendidos de ejemplos validados por un administrador. Sólo se
    #    aceptan si el destino existe en el catálogo y no hay conflicto
    #    semántico entre el nombre original y el canónico.
    if learned_aliases:
        learned = learned_aliases.get(normalize_text(raw_display))
        if learned:
            entry = _find_canonical(entries, (learned,))
            if entry and not _conflict(raw_display, entry[0]):
                return MatchResult(
                    True,
                    entry[0],
                    slugify(entry[0]),
                    0.97,
                    "aprendido",
                    review_required=False,
                    alternatives=_alternatives(raw_display, entries),
                )

    # 3) Reglas semánticas explícitas.
    raw_norm = normalize_text(raw_display)
    for pattern, preferred in _SEMANTIC_RULES:
        if pattern.match(raw_norm):
            entry = _find_canonical(entries, preferred)
            if entry:
                canonical, _aliases, _unit = entry
                if not _conflict(raw_display, canonical):
                    review = raw_norm in {"larvas de helmintos", "huevos de helmintos"}
                    issues = []
                    if review:
                        issues.append(
                            "El informe reporta una fracción del parámetro (huevos o larvas); "
                            "la norma puede evaluarlo en conjunto. Verifique la equivalencia."
                        )
                    return MatchResult(
                        True,
                        canonical,
                        slugify(canonical),
                        0.9 if not review else 0.78,
                        "semantico",
                        review_required=review,
                        alternatives=_alternatives(raw_display, entries),
                        issues=issues,
                    )

    # 3) Sugerencia opcional de un modelo de lenguaje (sólo nombres).
    suggestion = (llm_suggestions or {}).get(raw_display)
    if suggestion:
        entry = _find_canonical(entries, (suggestion["canonical_name"],))
        if entry and not _conflict(raw_display, entry[0]):
            confidence = min(0.92, max(0.5, float(suggestion.get("confidence", 0.7))))
            return MatchResult(
                True,
                entry[0],
                slugify(entry[0]),
                confidence,
                "llm",
                review_required=True,
                alternatives=_alternatives(raw_display, entries),
                issues=["Coincidencia sugerida por un modelo de lenguaje; requiere confirmación humana."],
            )

    # 4) Similitud difusa controlada.
    if normalized.matched and normalized.confidence >= 0.88:
        if not _conflict(raw_display, normalized.canonical_name):
            return MatchResult(
                True,
                normalized.canonical_name,
                normalized.parameter_key,
                normalized.confidence,
                "difuso",
                review_required=True,
                alternatives=_alternatives(raw_display, entries),
                issues=[f"Coincidencia aproximada con «{normalized.canonical_name}»."],
            )

    best: tuple[float, str, str] | None = None
    for canonical, aliases, _unit in entries:
        if _conflict(raw_display, canonical):
            continue
        for alias in [canonical, *aliases]:
            score = _score(raw_display, alias)
            if score >= 0.86 and (best is None or score > best[0]):
                best = (score, canonical, alias)
    if best is not None:
        score, canonical, _alias = best
        return MatchResult(
            True,
            canonical,
            slugify(canonical),
            round(score, 3),
            "difuso",
            review_required=True,
            alternatives=_alternatives(raw_display, entries),
            issues=[f"Coincidencia aproximada con «{canonical}»; confirme el parámetro."],
        )

    # 5) Sin coincidencia segura: conservar el texto original.
    return MatchResult(
        False,
        raw_display,
        slugify(raw_display),
        0.0,
        "none",
        review_required=True,
        alternatives=_alternatives(raw_display, entries),
        issues=["No se reconoció el parámetro en el catálogo; se conserva el texto original."],
    )


def static_catalog() -> list[tuple[str, list[str], str | None]]:
    from ..normalizer import DEFAULT_UNITS

    return [(canonical, list(aliases), DEFAULT_UNITS.get(canonical)) for canonical, aliases in PARAMETER_ALIASES.items()]
