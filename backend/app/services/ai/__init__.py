"""Motor de análisis inteligente de informes de laboratorio.

La IA se limita a comprender y estructurar el documento. La evaluación
numérica y normativa siempre la realiza el motor determinístico existente
(``app.services.comparison``).
"""

from .pipeline import analyze_document
from .service import (
    confirm_extraction,
    create_extraction,
    delete_extraction,
    get_extraction,
    list_extractions,
    serialize_extraction,
    update_extraction,
)

__all__ = [
    "analyze_document",
    "confirm_extraction",
    "create_extraction",
    "delete_extraction",
    "get_extraction",
    "list_extractions",
    "serialize_extraction",
    "update_extraction",
]
