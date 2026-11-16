from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BASE_DIR.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"
DATA_DIR = BASE_DIR / "app" / "data"
STORAGE_DIR = PROJECT_DIR / "storage"
UPLOAD_DIR = STORAGE_DIR / "uploads"
EXPORT_DIR = STORAGE_DIR / "exports"


class Settings(BaseSettings):
    """Configuración central de AQUA NORM.

    Todos los valores pueden sobreescribirse con variables de entorno o un
    archivo .env ubicado en backend/.env.
    """

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AQUA NORM"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = False

    secret_key: str = "cambiar-esta-clave-en-produccion-aqua-norm-2026"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 480

    database_url: str = f"sqlite:///{(BASE_DIR / 'aqua_norm.db').as_posix()}"
    allowed_origins: str = "*"
    max_upload_mb: int = 20

    upload_dir: str = str(UPLOAD_DIR)
    export_dir: str = str(EXPORT_DIR)

    # ----------------------- Análisis inteligente (IA) -----------------------
    # El motor de IA sólo estructura la información. La evaluación numérica
    # siempre la realiza el motor determinístico de comparación.
    ai_enabled: bool = True
    ai_ocr_enabled: bool = True
    ai_ocr_lang: str = "spa+eng"
    ai_min_confidence: float = 0.55
    ai_review_confidence: float = 0.80
    # Límites de trabajo para documentos extensos. Se informan como advertencia
    # cuando el documento se trunca; nunca se inventan resultados omitidos.
    ai_max_pages: int = 60
    ai_max_pages_ocr: int = 25
    ai_max_rows: int = 5000
    # Presupuesto de tiempo por documento. Al agotarse se conserva lo extraído,
    # se informa en el diagnóstico y no se inventan resultados faltantes.
    ai_max_seconds: float = 240.0
    # Estrategia de reconocimiento de tablas de PyMuPDF: "lines" es la más
    # rápida y estable para informes de laboratorio con cuadrícula; "text"
    # ayuda en tablas sin líneas. La extracción de texto se mantiene como
    # respaldo cuando no se detectan tablas.
    ai_pdf_table_strategy: str = "lines"
    # Reconstrucción de tablas por coordenadas de palabras. Es la alternativa
    # principal cuando el PDF no tiene cuadrícula completa (muy frecuente en
    # informes con líneas parciales o sin líneas).
    ai_layout_reconstruction: bool = True
    # Umbrales para decidir si una página parece escaneada. Nunca se aplica OCR
    # a una página que ya produjo resultados.
    ai_ocr_min_chars: int = 80
    ai_ocr_image_coverage: float = 0.35
    ai_ocr_dpi: int = 300
    # Tesseract es un programa externo. Si no está en el PATH, se puede fijar
    # la ruta con TESSERACT_CMD o dejar que el detector la busque en las rutas
    # habituales de Windows/Linux/macOS.
    tesseract_cmd: str | None = None
    # Directorio con archivos spa.traineddata/eng.traineddata. Es opcional:
    # si no se indica, se busca en storage/tessdata y en el sistema.
    tessdata_dir: str | None = None

    # Asistencia opcional de un modelo de lenguaje para nombres ambiguos.
    # Desactivada por defecto: no se envía información a servicios externos
    # sin autorización explícita del usuario.
    ai_llm_enabled: bool = False
    ai_llm_provider: str = "none"  # none | openai | ollama
    ai_llm_base_url: str = "https://api.openai.com/v1"
    ai_llm_model: str = "gpt-4o-mini"
    ai_llm_api_key: str | None = None
    ai_llm_timeout: float = 30.0
    ai_llm_max_items: int = 25
    ai_allow_external_documents: bool = False
    # Análisis multimodal opcional: envía el texto OCR y una imagen de la
    # página al proveedor configurado para estructurar filas que el OCR no
    # pudo reconstruir. Desactivado por defecto; se usa sólo como complemento
    # y sus resultados siempre se marcan para revisión humana.
    ai_vision_enabled: bool = False
    ai_vision_model: str = "gpt-4o-mini"
    ai_vision_max_pages: int = 3
    ai_vision_max_side: int = 1800

    demo_admin_email: str = "admin@aquanorm.pe"
    demo_admin_password: str = "Admin123!"
    demo_analyst_email: str = "analista@aquanorm.pe"
    demo_analyst_password: str = "Analista123!"

    @property
    def cors_origins(self) -> list[str]:
        if self.allowed_origins.strip() == "*":
            return ["*"]
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    Path(settings.export_dir).mkdir(parents=True, exist_ok=True)
    return settings


settings = get_settings()
