"""Proveedor de lenguaje opcional para desambiguar nombres de parámetros.

Diseño deliberadamente conservador:

* Desactivado por defecto (``AI_LLM_ENABLED=false``).
* Nunca envía el documento completo, sólo nombres de parámetros y el catálogo
  canónico.
* Para proveedores externos exige ``AI_ALLOW_EXTERNAL_DOCUMENTS=true``.
* El resultado del modelo es una *sugerencia*; la validación y la evaluación
  numérica siguen siendo determinísticas. Si el modelo falla o responde algo
  fuera del catálogo, se ignora.
"""

from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request
from typing import Any

from ...config import settings


def llm_provider() -> str:
    provider = (settings.ai_llm_provider or "none").strip().lower()
    if not settings.ai_llm_enabled:
        return "none"
    if provider not in {"openai", "ollama"}:
        return "none"
    if provider == "openai" and not settings.ai_llm_api_key:
        return "none"
    return provider


def llm_is_external() -> bool:
    return llm_provider() == "openai"


def llm_available() -> bool:
    provider = llm_provider()
    if provider == "none":
        return False
    if llm_is_external() and not settings.ai_allow_external_documents:
        return False
    return True


def _request_json(url: str, payload: dict, headers: dict[str, str] | None = None) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **(headers or {})},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=settings.ai_llm_timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _chat(messages: list[dict[str, str]]) -> str:
    provider = llm_provider()
    if provider == "openai":
        url = settings.ai_llm_base_url.rstrip("/") + "/chat/completions"
        data = _request_json(
            url,
            {
                "model": settings.ai_llm_model,
                "messages": messages,
                "temperature": 0,
                "response_format": {"type": "json_object"},
            },
            {"Authorization": f"Bearer {settings.ai_llm_api_key}"},
        )
        return data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if provider == "ollama":
        url = settings.ai_llm_base_url.rstrip("/") + "/api/chat"
        data = _request_json(
            url,
            {
                "model": settings.ai_llm_model,
                "messages": messages,
                "stream": False,
                "options": {"temperature": 0},
            },
        )
        return data.get("message", {}).get("content", "")
    return ""


def suggest_parameter_matches(
    raw_names: list[str],
    canonical_names: list[str],
) -> dict[str, dict[str, Any]]:
    """Devuelve sugerencias {nombre_original: {canonical_name, confidence}}.

    Sólo se envían nombres de parámetros, nunca valores, metadatos ni el
    documento. Cualquier respuesta fuera del catálogo se descarta.
    """
    if not llm_available() or not raw_names:
        return {}
    raw_names = [name for name in dict.fromkeys(raw_names) if name][: settings.ai_llm_max_items]
    canonical = sorted(set(canonical_names))[:600]
    prompt = (
        "Eres un asistente de normalización de parámetros de laboratorio de agua. "
        "Recibirás nombres tal como aparecen en informes y un catálogo canónico. "
        "Devuelve SOLO un objeto JSON cuya clave sea el nombre original y cuyo valor "
        "sea {\"canonical_name\": <nombre exacto del catálogo o null>, "
        "\"confidence\": <0..1>}. No inventes nombres fuera del catálogo. "
        "Si dos parámetros representan fracciones, métodos o indicadores distintos, "
        "no los iguales (por ejemplo disuelto vs total, libre vs total, N vs ion)."
    )
    user = json.dumps({"nombres": raw_names, "catalogo": canonical}, ensure_ascii=False)
    try:
        content = _chat([
            {"role": "system", "content": prompt},
            {"role": "user", "content": user},
        ])
        parsed = json.loads(content) if content else {}
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError):
        return {}
    except Exception:  # noqa: BLE001 - un proveedor externo nunca debe romper el análisis
        return {}

    allowed = set(canonical)
    suggestions: dict[str, dict[str, Any]] = {}
    if not isinstance(parsed, dict):
        return suggestions
    for raw, value in parsed.items():
        if not isinstance(value, dict):
            continue
        name = value.get("canonical_name")
        if name not in allowed:
            continue
        try:
            confidence = float(value.get("confidence", 0.0))
        except (TypeError, ValueError):
            confidence = 0.0
        confidence = max(0.0, min(1.0, confidence))
        if confidence <= 0:
            continue
        suggestions[str(raw)] = {"canonical_name": name, "confidence": confidence}
    return suggestions


# ---------------------------------------------------------------------------
# Análisis multimodal opcional
# ---------------------------------------------------------------------------
def vision_available() -> bool:
    """True si hay un proveedor configurado para analizar una imagen.

    Reutiliza el proveedor del asistente de nombres (OpenAI u Ollama), pero
    requiere ``AI_VISION_ENABLED=true``. Un proveedor externo exige además
    ``AI_ALLOW_EXTERNAL_DOCUMENTS=true``: nunca se envía una página sin esa
    autorización explícita.
    """
    if not settings.ai_vision_enabled:
        return False
    return llm_available()


def _normalize_vision_text(value: Any, max_length: int) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value)).strip(" :;|")
    if not text:
        return None
    return text[:max_length]


def _valid_vision_value(value: Any) -> str | None:
    """Acepta sólo valores cortos que parezcan un resultado de laboratorio.

    Rechaza frases largas o explicaciones del modelo: si no es un valor
    reconocible, se descarta la fila en lugar de inventar un resultado.
    """
    text = _normalize_vision_text(value, 80)
    if not text:
        return None
    if re.search(r"\d", text):
        return text
    normalized = re.sub(r"[^a-záéíóúüñ ]", "", text.lower()).strip()
    qualitative = {
        "ausencia",
        "presencia",
        "no detectado",
        "no detectada",
        "no aplica",
        "negativo",
        "positivo",
        "incoloro",
        "inodoro",
        "transparente",
        "sin olor",
        "sin color",
        "nd",
        "n/a",
    }
    if normalized in qualitative:
        return text
    if any(symbol in text for symbol in ("<", ">", "≤", "≥")) and len(text) <= 40:
        return text
    if len(normalized.split()) <= 3 and not text.endswith("."):
        return text
    return None


def _vision_chat(prompt: str, image_bytes: bytes, mime: str) -> str:
    provider = llm_provider()
    if provider == "none" or not image_bytes:
        return ""
    encoded = base64.b64encode(image_bytes).decode("ascii")
    model = settings.ai_vision_model or settings.ai_llm_model
    if provider == "openai":
        url = settings.ai_llm_base_url.rstrip("/") + "/chat/completions"
        data = _request_json(
            url,
            {
                "model": model,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime};base64,{encoded}"},
                            },
                        ],
                    }
                ],
                "temperature": 0,
                "response_format": {"type": "json_object"},
            },
            {"Authorization": f"Bearer {settings.ai_llm_api_key}"},
        )
        return data.get("choices", [{}])[0].get("message", {}).get("content", "")
    if provider == "ollama":
        url = settings.ai_llm_base_url.rstrip("/") + "/api/chat"
        data = _request_json(
            url,
            {
                "model": model,
                "messages": [
                    {"role": "user", "content": prompt, "images": [encoded]}
                ],
                "stream": False,
                "options": {"temperature": 0},
            },
        )
        return data.get("message", {}).get("content", "")
    return ""


def extract_structure_from_image(
    image_bytes: bytes,
    ocr_text: str,
    canonical_names: list[str] | None = None,
    mime: str = "image/jpeg",
    page: int = 1,
) -> dict[str, Any]:
    """Pide al modelo multimodal una estructura de la página.

    Devuelve ``{"metadata": {...}, "items": [...]}`` con texto sin interpretar.
    El llamador valida y normaliza; esta función nunca evalúa límites
    normativos ni completa valores ausentes.
    """
    if not vision_available() or not image_bytes:
        return {"metadata": {}, "items": []}
    catalog = sorted(set(canonical_names or []))[:500]
    prompt = (
        "Eres un asistente de extracción de informes de laboratorio de agua. "
        "Recibirás el texto OCR de una página y su imagen. Devuelve SOLO un "
        "objeto JSON con esta forma: "
        '{"metadata": {"report_name": ..., "report_number": ..., '
        '"laboratory": ..., "applicant": ..., "project": ..., '
        '"sample_type": ..., "sample_origin": ..., "sampling_time": ..., '
        '"sample_date": ..., "received_date": ..., "analysis_date": ..., '
        '"report_date": ..., "reference_document": ..., "responsible": ...}, '
        '"items": [{"raw_parameter": ..., "value_text": ..., "unit_raw": ..., '
        '"method": ..., "section": ..., "page": 1, "confidence": 0.0}]}. '
        "Copia los valores exactamente como aparecen, conservando decimales, "
        "signos <, >, ≤, ≥, unidades y notación científica. No completes ni "
        "inventes valores: si un dato no es legible, usa null y no lo incluyas "
        "en items. No calcules cumplimiento normativo. Catálogo de referencia: "
        + json.dumps(catalog, ensure_ascii=False)
        + "\nTexto OCR:\n"
        + (ocr_text or "")[:12000]
    )
    try:
        content = _vision_chat(prompt, image_bytes, mime)
        parsed = json.loads(content) if content else {}
    except (urllib.error.URLError, TimeoutError, ValueError, KeyError, IndexError):
        return {"metadata": {}, "items": []}
    except Exception:  # noqa: BLE001 - el proveedor nunca debe romper el análisis
        return {"metadata": {}, "items": []}

    if not isinstance(parsed, dict):
        return {"metadata": {}, "items": []}
    raw_items = parsed.get("items")
    items: list[dict[str, Any]] = []
    if isinstance(raw_items, list):
        for entry in raw_items[: settings.ai_max_rows]:
            if not isinstance(entry, dict):
                continue
            parameter = _normalize_vision_text(entry.get("raw_parameter"), 300)
            value = _valid_vision_value(entry.get("value_text"))
            if not parameter or not value:
                continue
            try:
                confidence = float(entry.get("confidence", 0.0))
            except (TypeError, ValueError):
                confidence = 0.0
            items.append(
                {
                    "raw_parameter": parameter,
                    "value_text": value,
                    "unit_raw": _normalize_vision_text(entry.get("unit_raw"), 60),
                    "method": _normalize_vision_text(entry.get("method"), 160),
                    "section": _normalize_vision_text(entry.get("section"), 160),
                    "page": page,
                    "confidence": max(0.0, min(1.0, confidence)),
                }
            )

    metadata_in = parsed.get("metadata") if isinstance(parsed.get("metadata"), dict) else {}
    metadata: dict[str, str] = {}
    for key, max_length in (
        ("report_name", 255),
        ("report_number", 160),
        ("laboratory", 255),
        ("applicant", 255),
        ("project", 400),
        ("sample_type", 160),
        ("sample_origin", 255),
        ("sampling_time", 40),
        ("sample_date", 40),
        ("received_date", 40),
        ("analysis_date", 40),
        ("report_date", 40),
        ("reference_document", 400),
        ("responsible", 200),
    ):
        value = _normalize_vision_text(metadata_in.get(key), max_length)
        if value:
            metadata[key] = value
    return {"metadata": metadata, "items": items}

