"""Proveedor OCR opcional con preprocesamiento y reconstrucción de tablas.

El sistema funciona sin OCR. Si ``pytesseract`` y el binario de Tesseract
están disponibles, se usan para documentos escaneados o imágenes. En caso
contrario, la extracción se degrada de forma controlada y se informa al
usuario en lugar de inventar resultados.

Detección del motor
-------------------
Tesseract no se instala con ``pip``: es un programa aparte. Este módulo lo
busca en este orden:

1. ``TESSERACT_CMD`` (variable de entorno o ``TESSERACT_CMD`` en ``.env``).
2. ``pytesseract.pytesseract.tesseract_cmd`` si apunta a un archivo real.
3. El ``PATH`` del sistema.
4. Rutas habituales de Windows, Linux y macOS, incluida una copia portátil
   dentro del proyecto (``tesseract/`` o ``storage/tesseract/``).

Los archivos de idioma (``spa.traineddata``, ``eng.traineddata`` y
``osd.traineddata``) se buscan en el directorio configurado con
``TESSDATA_DIR``/``TESSDATA_PREFIX``, en ``storage/tessdata`` y en las rutas
del sistema. Si los idiomas están repartidos entre varios directorios se
construye un directorio combinado en ``storage/tessdata/.merged`` mediante
enlaces duros (o copias), de modo que no hace falta escribir en
``C:\\Program Files`` ni ejecutar el servidor como administrador.

Cuando el OCR está disponible se aplica, en este orden:

1. Corrección de orientación EXIF y giro detectado por Tesseract OSD.
2. Escala de grises, reducción de ruido, autocontraste y ampliación de
   imágenes pequeñas. La binarización de Otsu se usa como reintento cuando el
   texto reconocido es escaso (fotos con poco contraste, faxes, etc.).
3. OCR con un modo de página adecuado para tablas (``--psm 6``).
4. Reconstrucción de filas y columnas a partir de las coordenadas de cada
   palabra (``image_to_data``), usando anclas de columna globales para no
   mezclar valores de columnas distintas.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import threading
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import metadata
from pathlib import Path
from statistics import median
from typing import Any

from ...config import PROJECT_DIR, STORAGE_DIR, settings

try:  # pragma: no cover - depende del entorno de ejecución
    import pytesseract
except Exception:  # noqa: BLE001
    pytesseract = None  # type: ignore[assignment]

try:  # pragma: no cover
    from PIL import Image, ImageFilter, ImageOps
except Exception:  # noqa: BLE001
    Image = None  # type: ignore[assignment]
    ImageFilter = None  # type: ignore[assignment]
    ImageOps = None  # type: ignore[assignment]

try:  # pragma: no cover
    import numpy as np
except Exception:  # noqa: BLE001
    np = None  # type: ignore[assignment]


REQUIRED_LANGUAGES = ("spa", "eng", "osd")
RECOMMENDED_LANGUAGES = ("spa", "eng")
LOCAL_TESSDATA_DIR = STORAGE_DIR / "tessdata"
MERGED_TESSDATA_DIR = LOCAL_TESSDATA_DIR / ".merged"
_MERGE_LOCK = threading.Lock()
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


@dataclass
class OCRResult:
    """Texto, matriz de tabla y trazabilidad de una operación OCR."""

    text: str = ""
    matrix: list[list[str]] = field(default_factory=list)
    confidence: float = 0.0
    engine: str | None = None
    psm: int | None = None
    preprocessed: bool = False
    orientation_corrected: int = 0
    skew_corrected: float = 0.0
    notes: list[str] = field(default_factory=list)

    @property
    def used(self) -> bool:
        return bool(self.text.strip() or self.matrix)


# ---------------------------------------------------------------------------
# Detección del ejecutable de Tesseract
# ---------------------------------------------------------------------------
def _expand(value: str | None) -> str | None:
    if not value:
        return None
    expanded = os.path.expandvars(os.path.expanduser(str(value).strip().strip('"')))
    return expanded or None


def _resolve_candidate(candidate: str | None) -> str | None:
    """Convierte una ruta o nombre de comando en una ruta existente."""
    value = _expand(candidate)
    if not value:
        return None
    path = Path(value)
    if path.is_file():
        return str(path.resolve())
    # Un nombre suelto se resuelve con el PATH.
    if not path.is_absolute() and len(path.parts) == 1:
        found = shutil.which(value)
        return str(Path(found).resolve()) if found else None
    return None


def _candidate_commands() -> list[str | None]:
    candidates: list[str | None] = [
        settings.tesseract_cmd,
        os.environ.get("TESSERACT_CMD"),
    ]
    if pytesseract is not None:
        try:
            candidates.append(getattr(pytesseract.pytesseract, "tesseract_cmd", None))
        except Exception:  # noqa: BLE001
            pass
    candidates.append(shutil.which("tesseract"))

    if sys.platform.startswith("win"):
        local_appdata = os.environ.get("LOCALAPPDATA") or ""
        program_files = os.environ.get("ProgramFiles") or r"C:\Program Files"
        program_files_x86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
        candidates.extend(
            [
                rf"{program_files}\Tesseract-OCR\tesseract.exe",
                rf"{program_files_x86}\Tesseract-OCR\tesseract.exe",
                rf"{local_appdata}\Programs\Tesseract-OCR\tesseract.exe",
                rf"{local_appdata}\Tesseract-OCR\tesseract.exe",
                rf"{local_appdata}\Microsoft\WinGet\Links\tesseract.exe",
                r"C:\ProgramData\chocolatey\bin\tesseract.exe",
            ]
        )
    else:
        candidates.extend(
            [
                "/usr/bin/tesseract",
                "/usr/local/bin/tesseract",
                "/opt/homebrew/bin/tesseract",
                "/usr/local/homebrew/bin/tesseract",
                "/snap/bin/tesseract",
            ]
        )

    # Copia portátil dentro del proyecto (útil en servidores sin permisos).
    candidates.extend(
        [
            str(PROJECT_DIR / "tesseract" / "tesseract.exe"),
            str(PROJECT_DIR / "tesseract" / "tesseract"),
            str(STORAGE_DIR / "tesseract" / "tesseract.exe"),
            str(STORAGE_DIR / "tesseract" / "tesseract"),
        ]
    )

    result: list[str | None] = []
    seen: set[str] = set()
    for candidate in candidates:
        resolved = _resolve_candidate(candidate)
        if resolved and resolved not in seen:
            seen.add(resolved)
            result.append(resolved)
    return result


def _run_tesseract(command: str, *args: str, timeout: float = 20.0) -> str:
    """Ejecuta Tesseract sin abrir una consola en Windows."""
    completed = subprocess.run(  # noqa: S603 - ruta validada por el sistema
        [command, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=_CREATE_NO_WINDOW,
        check=False,
    )
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        raise RuntimeError(detail or f"Tesseract terminó con código {completed.returncode}")
    return (completed.stdout or "").strip()


@lru_cache(maxsize=1)
def tesseract_command() -> str | None:
    """Ruta del ejecutable de Tesseract, verificada ejecutando ``--version``."""
    for candidate in _candidate_commands():
        try:
            _run_tesseract(candidate, "--version", timeout=15)
        except Exception:  # noqa: BLE001
            continue
        if pytesseract is not None:
            try:
                pytesseract.pytesseract.tesseract_cmd = candidate
            except Exception:  # noqa: BLE001
                pass
        return candidate
    return None


@lru_cache(maxsize=1)
def tesseract_version() -> str | None:
    command = tesseract_command()
    if not command:
        return None
    try:
        output = _run_tesseract(command, "--version", timeout=15)
    except Exception:  # noqa: BLE001
        return None
    first = (output.splitlines() or [""])[0].strip()
    match = re.search(r"tesseract\s+v?([\w.\-]+)", first, re.IGNORECASE)
    return match.group(1) if match else (first or None)


# ---------------------------------------------------------------------------
# Detección de idiomas y directorio de datos
# ---------------------------------------------------------------------------
def _tessdata_from_prefix(prefix: str | None) -> list[Path]:
    value = _expand(prefix)
    if not value:
        return []
    root = Path(value)
    # TESSDATA_PREFIX puede apuntar al directorio tessdata o a su padre.
    return [root, root / "tessdata"] if root.name.lower() != "tessdata" else [root]


def _known_tessdata_dirs() -> list[Path]:
    candidates: list[Path] = []
    candidates.extend(_tessdata_from_prefix(settings.tessdata_dir))
    candidates.extend(_tessdata_from_prefix(os.environ.get("TESSDATA_PREFIX")))
    candidates.append(LOCAL_TESSDATA_DIR)

    command = tesseract_command()
    if command:
        candidates.append(Path(command).parent / "tessdata")
    candidates.extend(
        [
            Path("/usr/share/tesseract-ocr/5/tessdata"),
            Path("/usr/share/tesseract-ocr/4.00/tessdata"),
            Path("/usr/share/tessdata"),
            Path("/usr/local/share/tessdata"),
            Path("/opt/homebrew/share/tessdata"),
            Path("/usr/local/share/tessdata"),
        ]
    )

    result: list[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve()
        except Exception:  # noqa: BLE001
            resolved = candidate
        key = str(resolved).lower()
        if key in seen or not resolved.is_dir():
            continue
        seen.add(key)
        result.append(resolved)
    return result


def _traineddata_files(directory: Path) -> dict[str, Path]:
    try:
        files = {
            path.stem.lower(): path
            for path in directory.glob("*.traineddata")
            if path.is_file() and path.stat().st_size > 1024
        }
    except Exception:  # noqa: BLE001
        return {}
    return files


def _languages_in(directory: Path | None) -> dict[str, Path]:
    return _traineddata_files(directory) if directory else {}


def available_languages() -> set[str]:
    """Idiomas instalados, detectados por los archivos ``.traineddata``."""
    languages: set[str] = set()
    for directory in _known_tessdata_dirs():
        languages.update(_traineddata_files(directory))
    if not languages and pytesseract is not None and tesseract_command():
        try:
            config = _tessdata_config()
            languages.update(
                item.strip()
                for item in pytesseract.get_languages(config=config)
                if item.strip()
            )
        except Exception:  # noqa: BLE001
            pass
    return languages


def _merge_tessdata(directories: list[Path]) -> Path | None:
    """Combina los ``.traineddata`` disponibles en un único directorio local.

    Se usan enlaces duros cuando es posible (mismo volumen) y copias en caso
    contrario. Así se pueden usar ``spa`` descargado en el proyecto junto con
    ``eng`` y ``osd`` instalados por el sistema sin permisos de administrador.
    """
    if not directories:
        return None
    with _MERGE_LOCK:
        try:
            MERGED_TESSDATA_DIR.mkdir(parents=True, exist_ok=True)
            for directory in directories:
                for name, source in _traineddata_files(directory).items():
                    target = MERGED_TESSDATA_DIR / f"{name}.traineddata"
                    try:
                        if target.exists() and target.stat().st_size == source.stat().st_size:
                            continue
                        if target.exists():
                            target.unlink()
                        try:
                            os.link(source, target)
                        except Exception:  # noqa: BLE001
                            shutil.copy2(source, target)
                    except Exception:  # noqa: BLE001
                        continue
        except Exception:  # noqa: BLE001
            return None
    return MERGED_TESSDATA_DIR if _traineddata_files(MERGED_TESSDATA_DIR) else None


@lru_cache(maxsize=1)
def ensure_tessdata_dir() -> Path | None:
    """Devuelve el directorio de idiomas que debe usar Tesseract.

    Si el directorio preferido ya contiene los idiomas necesarios se usa tal
    cual. Si los idiomas están repartidos, se devuelve el directorio combinado.
    """
    directories = [directory for directory in _known_tessdata_dirs() if _traineddata_files(directory)]
    if not directories:
        return None
    required = set(RECOMMENDED_LANGUAGES)
    preferred = directories[0]
    if required.issubset(_traineddata_files(preferred)):
        return preferred
    return _merge_tessdata(directories) or preferred


def _use_tessdata_env() -> str | None:
    """Fija ``TESSDATA_PREFIX`` al directorio de idiomas resuelto.

    Se usa la variable de entorno en lugar de ``--tessdata-dir`` porque
    ``pytesseract`` divide la configuración con ``shlex`` y, en Windows, una
    ruta entre comillas se pasa literalmente (incluidas las comillas), lo que
    impide cargar los idiomas cuando el directorio del proyecto contiene
    espacios o caracteres acentuados.
    """
    directory = ensure_tessdata_dir()
    if directory:
        os.environ["TESSDATA_PREFIX"] = str(directory)
    return str(directory) if directory else None


def _tessdata_config() -> str:
    """Compatibilidad: los datos se seleccionan con ``TESSDATA_PREFIX``."""
    _use_tessdata_env()
    return ""


def _pytesseract_config(psm: int) -> str:
    _use_tessdata_env()
    return f"--oem 3 --psm {psm}"


def _language(lang: str) -> tuple[str, list[str]]:
    """Devuelve el idioma utilizable y una nota si el solicitado no existe."""
    notes: list[str] = []
    requested = [
        part.strip()
        for part in re.split(r"[+,]", (lang or settings.ai_ocr_lang or "spa"))
        if part.strip()
    ]
    available = available_languages()
    if not available:
        return "".join(requested), notes

    usable = [item for item in requested if item in available]
    if usable:
        return "+".join(dict.fromkeys(usable)), notes

    if "eng" in available:
        notes.append(
            f"El idioma OCR «{'+'.join(requested)}» no está instalado; se usó «eng». "
            "El texto puede perder acentos y caracteres propios del español."
        )
        return "eng", notes
    notes.append(
        f"El idioma OCR «{'+'.join(requested)}» no está instalado y no hay un idioma "
        "de respaldo; se usó el idioma predeterminado de Tesseract."
    )
    return "", notes


def ocr_unavailable_reason() -> str:
    """Explica qué componente falta para que el OCR funcione."""
    missing: list[str] = []
    if pytesseract is None:
        missing.append(
            "falta el paquete Python pytesseract (instale backend/requirements-ai.txt)"
        )
    if Image is None:
        missing.append("falta Pillow para abrir y convertir las páginas a imagen")
    if not tesseract_command():
        missing.append(
            "no se encontró el ejecutable de Tesseract (instálelo o defina TESSERACT_CMD)"
        )
    if missing:
        return "OCR no disponible: " + "; ".join(missing) + "."

    languages = available_languages()
    missing_languages = [item for item in RECOMMENDED_LANGUAGES if item not in languages]
    if missing_languages:
        return (
            "OCR disponible con limitaciones: faltan los idiomas "
            f"{', '.join(missing_languages)} (descárguelos con "
            "`python backend/scripts/setup_ocr.py`)."
        )
    return ""


# ---------------------------------------------------------------------------
# Estado del motor y diagnóstico
# ---------------------------------------------------------------------------
def _package_version(name: str) -> str | None:
    try:
        return metadata.version(name)
    except Exception:  # noqa: BLE001
        return None


@lru_cache(maxsize=1)
def ocr_engine_name() -> str | None:
    if pytesseract is None or Image is None:
        return None
    version = tesseract_version()
    if not version:
        return None
    return f"tesseract {version}".strip()


def ocr_available() -> bool:
    return ocr_engine_name() is not None


def clear_ocr_cache() -> None:
    """Invalida la detección (útil tras instalar Tesseract o idiomas)."""
    tesseract_command.cache_clear()
    tesseract_version.cache_clear()
    ensure_tessdata_dir.cache_clear()
    ocr_engine_name.cache_clear()


def _test_ocr(language: str = "spa") -> dict[str, Any]:
    """Procesa una imagen generada al vuelo para comprobar el OCR completo."""
    result: dict[str, Any] = {
        "ok": False,
        "expected": "AQUA NORM pH 7.2 mg/L",
        "text": "",
        "confidence": None,
        "seconds": None,
        "error": None,
    }
    if not ocr_available():
        result["error"] = ocr_unavailable_reason()
        return result
    try:
        from time import perf_counter

        from PIL import ImageDraw, ImageFont

        image = Image.new("RGB", (1100, 220), "white")
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.load_default(size=42)
        except Exception:  # noqa: BLE001
            font = ImageFont.load_default()
        draw.text((40, 70), "AQUA NORM pH 7.2 mg/L", fill="black", font=font)

        usable_language, notes = _language(language)
        start = perf_counter()
        text = pytesseract.image_to_string(  # type: ignore[union-attr]
            image,
            lang=usable_language or None,
            config=_pytesseract_config(7),
        )
        elapsed = perf_counter() - start
        normalized = re.sub(r"[^A-Za-z0-9.]", "", text or "")
        result.update(
            text=(text or "").strip(),
            seconds=round(elapsed, 3),
            confidence=None,
            notes=notes,
        )
        tokens = normalized.lower()
        result["ok"] = "7.2" in normalized or "aqua" in tokens or "ph" in tokens
        if not result["ok"]:
            result["error"] = "Tesseract respondió, pero no reconoció el texto de prueba."
    except Exception as exc:  # noqa: BLE001
        result["error"] = str(exc)
    return result


def ocr_diagnostics(run_test: bool = True) -> dict[str, Any]:
    """Estado detallado de cada componente del OCR para el panel administrativo."""
    command = tesseract_command()
    version = tesseract_version()
    languages = sorted(available_languages())
    missing = [item for item in RECOMMENDED_LANGUAGES if item not in languages]
    tessdata = ensure_tessdata_dir()
    pymupdf_version = _package_version("PyMuPDF") or _package_version("pymupdf")
    pytesseract_version = _package_version("pytesseract")

    pymupdf_ok = False
    try:
        import pymupdf

        pymupdf_ok = True
        pymupdf_version = getattr(pymupdf, "__version__", pymupdf_version)
    except Exception:  # noqa: BLE001
        pymupdf_ok = False

    test = _test_ocr(settings.ai_ocr_lang) if run_test else None
    available = ocr_available()
    status = "ok" if available and not missing else ("parcial" if available else "no_disponible")
    if status == "ok" and test is not None and not test["ok"]:
        status = "parcial"

    if not available:
        message = ocr_unavailable_reason()
    elif missing:
        message = (
            f"OCR operativo con Tesseract {version or ''}, pero faltan idiomas: "
            f"{', '.join(missing)}. Se usará el idioma disponible como respaldo."
        ).strip()
    elif test is not None and not test["ok"]:
        message = "OCR instalado, pero la prueba de reconocimiento no fue concluyente."
    else:
        message = f"OCR operativo con Tesseract {version or ''} ({'+'.join(settings.ai_ocr_lang.split('+'))})."

    components = [
        {
            "name": "pytesseract",
            "label": "pytesseract (Python)",
            "status": "ok" if pytesseract is not None else "error",
            "detail": (
                f"Versión {pytesseract_version}" if pytesseract is not None and pytesseract_version
                else "No instalado" if pytesseract is None
                else "Importado correctamente"
            ),
        },
        {
            "name": "tesseract",
            "label": "Binario Tesseract",
            "status": "ok" if command else "error",
            "detail": (
                f"Versión {version} — {command}" if command and version
                else f"Encontrado en {command}" if command
                else "No encontrado. Instálelo o defina TESSERACT_CMD."
            ),
            "path": command,
        },
        {
            "name": "languages",
            "label": "Idiomas OCR",
            "status": "ok" if not missing else ("parcial" if languages else "error"),
            "detail": (
                f"Disponibles: {', '.join(languages) or 'ninguno'}"
                + (f". Faltan: {', '.join(missing)}" if missing else "")
            ),
            "available": languages,
            "missing": missing,
            "directory": str(tessdata) if tessdata else None,
        },
        {
            "name": "pymupdf",
            "label": "PyMuPDF (render de PDF)",
            "status": "ok" if pymupdf_ok else "error",
            "detail": (
                f"Versión {pymupdf_version}" if pymupdf_ok and pymupdf_version
                else "No disponible" if not pymupdf_ok
                else "Disponible"
            ),
        },
        {
            "name": "pillow",
            "label": "Pillow (imágenes)",
            "status": "ok" if Image is not None else "error",
            "detail": (
                f"Versión {_package_version('Pillow')}" if Image is not None
                else "No disponible"
            ),
        },
        {
            "name": "numpy",
            "label": "NumPy (corrección de inclinación)",
            "status": "ok" if np is not None else "parcial",
            "detail": (
                f"Versión {_package_version('numpy')}" if np is not None
                else "No disponible: se omite la corrección fina de inclinación."
            ),
        },
        {
            "name": "test",
            "label": "Prueba de OCR",
            "status": (
                "ok" if test and test["ok"] else "parcial" if test and test.get("error") and available
                else "error" if test else "omitida"
            ),
            "detail": (
                f"Texto reconocido: «{test['text'].splitlines()[0]}»"
                if test and test["text"]
                else (test or {}).get("error") or "No ejecutada"
            ),
        },
    ]

    return {
        "available": available,
        "status": status,
        "message": message,
        "pytesseract": {
            "installed": pytesseract is not None,
            "version": pytesseract_version,
        },
        "tesseract": {
            "installed": bool(command),
            "version": version,
            "path": command,
            "source": (
                "env" if command and command == _resolve_candidate(settings.tesseract_cmd)
                else "auto"
            ),
        },
        "languages": {
            "installed": languages,
            "required": list(RECOMMENDED_LANGUAGES),
            "missing": missing,
            "tessdata_dir": str(tessdata) if tessdata else None,
        },
        "pymupdf": {"installed": pymupdf_ok, "version": pymupdf_version},
        "pillow": {"installed": Image is not None, "version": _package_version("Pillow")},
        "numpy": {"installed": np is not None, "version": _package_version("numpy")},
        "test": test,
        "components": components,
        "settings": {
            "ocr_enabled": bool(settings.ai_ocr_enabled),
            "lang": settings.ai_ocr_lang,
            "dpi": settings.ai_ocr_dpi,
            "max_pages_ocr": settings.ai_max_pages_ocr,
        },
    }


# ---------------------------------------------------------------------------
# Preprocesamiento
# ---------------------------------------------------------------------------
def _noise_score(gray: Any) -> float:
    """Estimación rápida del ruido: diferencia media frente a la mediana 3x3."""
    if np is None or ImageFilter is None:
        return 0.0
    try:
        original = np.asarray(gray, dtype=np.float32)
        filtered = np.asarray(gray.filter(ImageFilter.MedianFilter(3)), dtype=np.float32)
        return float(np.mean(np.abs(original - filtered)))
    except Exception:  # noqa: BLE001
        return 0.0


def _otsu_threshold(gray: Any) -> int:
    """Umbral de Otsu para binarizar documentos con poco contraste."""
    if np is None:
        return 128
    try:
        values = np.asarray(gray, dtype=np.uint8).ravel()
        histogram = np.bincount(values, minlength=256).astype(np.float64)
        total = float(histogram.sum())
        if total <= 0:
            return 128
        levels = np.arange(256, dtype=np.float64)
        weight_background = 0.0
        sum_background = 0.0
        sum_total = float((levels * histogram).sum())
        best_variance = -1.0
        threshold = 127
        for level in range(256):
            weight_background += histogram[level]
            if weight_background == 0:
                continue
            weight_foreground = total - weight_background
            if weight_foreground == 0:
                break
            sum_background += level * histogram[level]
            mean_background = sum_background / weight_background
            mean_foreground = (sum_total - sum_background) / weight_foreground
            variance = (
                weight_background
                * weight_foreground
                * (mean_background - mean_foreground) ** 2
            )
            if variance > best_variance:
                best_variance = variance
                threshold = level
        return int(threshold)
    except Exception:  # noqa: BLE001
        return 128


def _binarize(image: Any) -> Any:
    """Aplica binarización de Otsu conservando signos y valores impresos."""
    if Image is None:
        return image
    try:
        gray = image.convert("L") if image.mode != "L" else image
        threshold = _otsu_threshold(gray)
        return gray.point(lambda value: 255 if value > threshold else 0, mode="L")
    except Exception:  # noqa: BLE001
        return image


def _remove_shadows(image: Any) -> tuple[Any, bool]:
    """Corrige sombras y fondos desiguales sin borrar trazos finos.

    Se estima el fondo con una versión reducida de la imagen y un filtro de
    máximo; después se divide la imagen original por ese fondo. La operación
    sólo se aplica cuando el fondo tiene una variación clara, para no alterar
    escaneos ya limpios.
    """
    if Image is None or np is None or ImageFilter is None:
        return image, False
    try:
        gray = image.convert("L") if image.mode != "L" else image
        width, height = gray.size
        if width < 80 or height < 80:
            return image, False
        small_width = max(32, width // 8)
        small_height = max(32, int(height * small_width / width))
        small = gray.resize((small_width, small_height), Image.Resampling.BILINEAR)
        background_small = small.filter(ImageFilter.MaxFilter(5))
        background_small = background_small.filter(ImageFilter.GaussianBlur(1.5))
        background = background_small.resize((width, height), Image.Resampling.BILINEAR)
        background_values = np.asarray(background, dtype=np.float32)
        if background_values.size == 0:
            return image, False
        spread = float(
            np.percentile(background_values, 95) - np.percentile(background_values, 5)
        )
        if spread < 35.0:
            return image, False
        values = np.asarray(gray, dtype=np.float32)
        corrected = np.clip(values / np.maximum(background_values, 1.0) * 255.0, 0.0, 255.0)
        return Image.fromarray(corrected.astype(np.uint8), mode="L"), True
    except Exception:  # noqa: BLE001
        return image, False


def _adaptive_binarize(image: Any, window: int = 31, k: float = 0.2) -> Any:
    """Binarización adaptativa (Sauvola) para fotos con iluminación desigual.

    Se usa como reintento cuando Otsu no recupera texto. El umbral se calcula
    por ventana local, de modo que una sombra no convierte una zona entera en
    negro ni elimina los decimales y signos de una tabla.
    """
    if Image is None or np is None:
        return image
    try:
        gray = image.convert("L") if image.mode != "L" else image
        values = np.asarray(gray, dtype=np.float64)
        if values.ndim != 2 or min(values.shape) < 16:
            return image
        size = max(15, int(window) | 1)
        size = min(size, min(values.shape))
        if size % 2 == 0:
            size -= 1
        if size < 3:
            return image
        radius = size // 2
        padded = np.pad(values, radius, mode="reflect")
        integral = padded.cumsum(axis=0).cumsum(axis=1)
        integral_sq = (padded * padded).cumsum(axis=0).cumsum(axis=1)
        integral = np.pad(integral, ((1, 0), (1, 0)), mode="constant")
        integral_sq = np.pad(integral_sq, ((1, 0), (1, 0)), mode="constant")

        def window_sum(table: Any) -> Any:
            return (
                table[size:, size:]
                - table[:-size, size:]
                - table[size:, :-size]
                + table[:-size, :-size]
            )

        count = float(size * size)
        mean = window_sum(integral) / count
        mean_sq = window_sum(integral_sq) / count
        variance = np.maximum(mean_sq - mean * mean, 0.0)
        std = np.sqrt(variance)
        threshold = mean * (1.0 + k * (std / 128.0 - 1.0))
        binary = np.where(values > threshold, 255, 0).astype(np.uint8)
        return Image.fromarray(binary, mode="L")
    except Exception:  # noqa: BLE001
        return image


def preprocess_image(
    image: Any,
    min_width: int = 1800,
    max_side: int = 3600,
    binarize: bool = False,
) -> Any:
    """Mejora una imagen para OCR sin alterar el archivo original.

    Corrige la orientación EXIF de las fotografías, convierte a escala de
    grises, reduce ruido de escaneos/fotos, normaliza el contraste y amplía
    imágenes pequeñas. La binarización es opcional y se reserva para
    reintentos: un umbral agresivo borra resultados escritos a lápiz o en gris.
    """
    if Image is None or ImageOps is None:
        return image
    try:
        processed = ImageOps.exif_transpose(image)
    except Exception:  # noqa: BLE001
        processed = image
    try:
        if processed.mode not in ("L", "RGB"):
            processed = processed.convert("RGB")
        processed = processed.convert("L")
        # Las sombras de un escaneo o foto se corrigen antes del contraste:
        # si se aplica autocontraste primero, la zona oscura se satura y el
        # texto de esa zona se pierde.
        processed, _shadow_removed = _remove_shadows(processed)
        # cutoff=0 normaliza el rango sin recortar porcentajes del histograma:
        # en una página con poco texto (un informe real), un cutoff del 1 %
        # puede eliminar todos los píxeles oscuros y dejar la página en blanco.
        processed = ImageOps.autocontrast(processed, cutoff=0)
        if ImageFilter is not None and _noise_score(processed) > 6.0:
            processed = processed.filter(ImageFilter.MedianFilter(3))
            processed = ImageOps.autocontrast(processed, cutoff=0)
        width, height = processed.size
        if width <= 0 or height <= 0:
            return processed
        scale = max(min_width / width, 1.0)
        if max(width, height) * scale > max_side:
            scale = max_side / max(width, height)
        if scale > 1.01:
            processed = processed.resize(
                (max(1, int(width * scale)), max(1, int(height * scale))),
                Image.Resampling.LANCZOS,
            )
        if binarize:
            processed = _binarize(processed)
        return processed
    except Exception:  # noqa: BLE001
        return image


def _correct_orientation(image: Any) -> tuple[Any, int, list[str]]:
    """Corrige giros de 90/180/270 usando Tesseract OSD si está disponible."""
    notes: list[str] = []
    if not ocr_available():
        return image, 0, notes
    try:
        _use_tessdata_env()
        osd = pytesseract.image_to_osd(image)  # type: ignore[union-attr]
    except Exception:  # noqa: BLE001
        return image, 0, notes
    match = re.search(r"Rotate:\s*(\d+)", osd or "")
    if not match:
        return image, 0, notes
    angle = int(match.group(1)) % 360
    if angle not in {90, 180, 270}:
        return image, 0, notes
    # Tesseract OSD puede invertir una página ya alineada cuando hay pocas
    # líneas. Sólo se aplica el giro si la detección es suficientemente fiable.
    orientation_confidence = 0.0
    script_confidence = 0.0
    orientation_match = re.search(r"Orientation confidence:\s*([\d.]+)", osd or "")
    script_match = re.search(r"Script confidence:\s*([\d.]+)", osd or "")
    if orientation_match:
        orientation_confidence = float(orientation_match.group(1))
    if script_match:
        script_confidence = float(script_match.group(1))
    if orientation_confidence < 1.0 or script_confidence < 0.5:
        return image, 0, notes
    try:
        corrected = image.rotate(-angle, expand=True, fillcolor=255)
        notes.append(
            "Orientación corregida automáticamente "
            f"({angle}°, confianza {orientation_confidence:.1f})."
        )
        return corrected, angle, notes
    except Exception:  # noqa: BLE001
        return image, 0, notes


def _estimate_skew(image: Any, max_angle: float = 8.0, step: float = 0.5) -> float:
    """Estima la inclinación fina (no múltiplos de 90°) por perfil de filas.

    Se prueban giros pequeños y se elige el que maximiza la varianza de la
    proyección horizontal: cuando las líneas de texto están alineadas, las
    filas de tinta se concentran y la varianza aumenta. Requiere NumPy; si no
    está disponible o la imagen no tiene tinta suficiente, devuelve 0.
    """
    if Image is None or np is None:
        return 0.0
    try:
        small = image.convert("L") if image.mode != "L" else image
        width, height = small.size
        if width > 900:
            scale = 900 / width
            small = small.resize((900, max(1, int(height * scale))), Image.Resampling.BILINEAR)
        base = np.asarray(small, dtype=np.float32)
        ink = np.clip(255.0 - base, 0.0, None)
        if float(ink.mean()) < 1.0:
            return 0.0
        base_score = float(np.var(ink.sum(axis=1)))
        if base_score <= 0:
            return 0.0
        best_angle = 0.0
        best_score = base_score
        angle = -max_angle
        while angle <= max_angle + 1e-6:
            if abs(angle) >= step:
                rotated = small.rotate(angle, resample=Image.Resampling.BILINEAR, expand=False, fillcolor=255)
                rows = np.asarray(rotated, dtype=np.float32)
                score = float(np.var(np.clip(255.0 - rows, 0.0, None).sum(axis=1)))
                if score > best_score:
                    best_score = score
                    best_angle = angle
            angle += step
        # Sólo se acepta una mejora clara para no girar imágenes ya alineadas.
        if abs(best_angle) >= 0.5 and best_score > base_score * 1.08:
            return best_angle
        return 0.0
    except Exception:  # noqa: BLE001
        return 0.0


def _deskew(image: Any) -> tuple[Any, float, list[str]]:
    """Corrige la inclinación fina de una página escaneada o fotografiada."""
    angle = _estimate_skew(image)
    if not angle:
        return image, 0.0, []
    try:
        corrected = image.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=255)
    except Exception:  # noqa: BLE001
        return image, 0.0, []
    return corrected, angle, [f"Inclinación corregida automáticamente ({angle:.1f}°)."]


# ---------------------------------------------------------------------------
# Reconstrucción de tablas
# ---------------------------------------------------------------------------
def _normalize_ocr_text(value: str) -> str:
    """Normaliza caracteres OCR sin alterar el contenido numérico.

    NFKC convierte dígitos y letras de ancho completo, superíndices y otras
    variantes tipográficas. Los signos de comparación se unifican, pero nunca
    se sustituyen números ni se completan valores que el motor no leyó.
    """
    text = unicodedata.normalize("NFKC", str(value or ""))
    text = (
        text.replace("≦", "≤")
        .replace("⩽", "≤")
        .replace("≧", "≥")
        .replace("⩾", "≥")
        .replace("＜", "<")
        .replace("＞", ">")
        .replace("〈", "<")
        .replace("〉", ">")
        .replace("−", "-")
        .replace("–", "-")
        .replace("—", "-")
    )
    text = text.strip("|¦ \t\r\n")
    return re.sub(r"\s+", " ", text).strip()


def _word_boxes(data: dict[str, list]) -> list[tuple[float, float, float, float, str]]:
    words: list[tuple[float, float, float, float, str]] = []
    texts = data.get("text") or []
    for index, text in enumerate(texts):
        value = _normalize_ocr_text(text)
        if not value:
            continue
        try:
            confidence = float(data.get("conf", [])[index] or 0)
        except (IndexError, TypeError, ValueError):
            confidence = 0.0
        if confidence < 0:
            continue
        try:
            left = float(data["left"][index])
            top = float(data["top"][index])
            width = float(data["width"][index])
            height = float(data["height"][index])
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if width <= 0 or height <= 0:
            continue
        words.append((left, top, left + width, top + height, value))
    return words


def _group_lines(
    words: list[tuple[float, float, float, float, str]],
) -> list[list[tuple[float, float, str]]]:
    """Agrupa palabras en líneas por su coordenada vertical."""
    if not words:
        return []
    heights = [max(1.0, item[3] - item[1]) for item in words]
    tolerance = max(3.0, median(heights) * 0.6)
    lines: list[dict[str, Any]] = []
    for x0, y0, x1, y1, text in sorted(words, key=lambda item: (item[1], item[0])):
        center = (y0 + y1) / 2
        target = None
        for line in lines:
            if abs(line["y"] - center) <= tolerance:
                target = line
                break
        if target is None:
            target = {"y": center, "words": []}
            lines.append(target)
        target["words"].append((x0, x1, text))
    lines.sort(key=lambda item: item["y"])
    return [sorted(line["words"], key=lambda item: item[0]) for line in lines]


def _line_cells(
    line: list[tuple[float, float, str]],
    gap_threshold: float,
) -> list[tuple[float, float, str]]:
    """Separa una línea en celdas usando los huecos horizontales."""
    cells: list[tuple[float, float, str]] = []
    current: list[str] = []
    start: float | None = None
    end: float | None = None
    previous_x1: float | None = None
    for x0, x1, text in line:
        if previous_x1 is not None and x0 - previous_x1 > gap_threshold and current:
            cells.append((start or x0, end or previous_x1, " ".join(current).strip()))
            current = []
            start = None
            end = None
        if start is None:
            start = x0
        end = x1
        current.append(text)
        previous_x1 = x1
    if current:
        cells.append((start or 0.0, end or 0.0, " ".join(current).strip()))
    return [cell for cell in cells if cell[2]]


def _column_bands(
    rows: list[list[tuple[float, float, str]]],
) -> list[tuple[float, float]]:
    """Calcula bandas verticales de columna a partir de filas con ≥2 celdas.

    Se excluyen los títulos de una sola celda para que una línea de ancho
    completo no fusione todas las columnas de la tabla.
    """
    intervals: list[tuple[float, float]] = []
    for cells in rows:
        if len(cells) < 2:
            continue
        intervals.extend((cell[0], cell[1]) for cell in cells)
    if len(intervals) < 2:
        return []
    intervals.sort(key=lambda item: item[0])
    bands: list[list[float]] = []
    for start, end in intervals:
        if end <= start:
            continue
        if bands and start < bands[-1][1] - 2.0:
            bands[-1][1] = max(bands[-1][1], end)
        else:
            bands.append([start, end])
    return [(start, end) for start, end in bands]


def _matrix_from_ocr_data(data: dict[str, list]) -> list[list[str]]:
    """Reconstruye una matriz de tabla a partir de ``image_to_data``.

    Primero agrupa palabras en líneas y líneas en celdas. Después calcula
    bandas de columna globales con las celdas de las filas que realmente
    parecen tablas (dos o más celdas). Así un valor no se desplaza a la
    columna vecina cuando otra fila tiene una celda vacía.
    """
    words = _word_boxes(data)
    if not words:
        return []
    lines = _group_lines(words)
    if not lines:
        return []

    heights = [max(1.0, item[3] - item[1]) for item in words]
    gap_threshold = max(12.0, median(heights) * 1.4)

    rows: list[list[tuple[float, float, str]]] = []
    for line in lines:
        cells = _line_cells(line, gap_threshold)
        if cells:
            rows.append(cells)

    bands = _column_bands(rows)
    if len(bands) < 2:
        # Sin estructura de columnas fiable se conserva el texto por celdas.
        width = max(len(row) for row in rows)
        return [
            [cell[2] for cell in row] + [""] * (width - len(row))
            for row in rows
        ]

    matrix: list[list[str]] = []
    for cells in rows:
        if len(cells) < 2:
            # Títulos, notas y encabezados de sección se conservan como una
            # fila de una sola celda; no se fuerza su ubicación en una columna.
            matrix.append([cells[0][2]] + [""] * (len(bands) - 1))
            continue
        values = [""] * len(bands)
        for x0, x1, text in cells:
            center = (x0 + x1) / 2
            index = min(
                range(len(bands)),
                key=lambda item: (
                    0.0
                    if bands[item][0] <= center <= bands[item][1]
                    else min(abs(center - bands[item][0]), abs(center - bands[item][1]))
                ),
            )
            values[index] = f"{values[index]} {text}".strip()
        matrix.append(values)
    return matrix


def _text_from_ocr_data(data: dict[str, list]) -> str:
    """Reconstruye el texto OCR por líneas a partir de las coordenadas."""
    lines = _group_lines(_word_boxes(data))
    return "\n".join(
        " ".join(text for _x0, _x1, text in line).strip() for line in lines
    ).strip()


_HEADER_WORDS = (
    "parametro",
    "parametros",
    "analito",
    "resultado",
    "resultados",
    "unidad",
    "unidades",
    "metodo",
    "metodos",
    "limite",
    "muestra",
)


def _header_hits(row: list[str]) -> int:
    hits = 0
    for cell in row:
        normalized = _normalize_ocr_text(cell).lower()
        if not normalized:
            continue
        if any(
            normalized == word or normalized.startswith(f"{word} ")
            for word in _HEADER_WORDS
        ):
            hits += 1
    return hits


def _table_quality(matrix: list[list[str]]) -> float:
    """Puntúa una matriz por estructura de tabla, no por cantidad de texto.

    Se premian las filas con tres o más celdas, los encabezados y las celdas
    con datos; se penalizan las matrices con muchas columnas vacías (típicas
    de un modo de segmentación que mezcla el pie de página con la tabla) y los
    caracteres ilegibles.
    """
    if not matrix:
        return 0.0
    counts = [sum(1 for cell in row if cell.strip()) for row in matrix]
    structured = sum(1 for count in counts if count >= 3)
    numeric = sum(
        1
        for row in matrix
        for cell in row
        if re.search(r"\d", cell or "")
    )
    headers = sum(1 for row in matrix if _header_hits(row) >= 2)
    widths = [count for count in counts if count >= 2]
    common_width = median(widths) if widths else 0
    width = max(counts, default=0)
    extra_columns = max(0, width - int(common_width))
    unreadable = sum(
        (cell or "").count("\ufffd") + (cell or "").count("\u25a1")
        for row in matrix
        for cell in row
    )
    return (
        structured * 7.0
        + min(numeric, 80) * 0.5
        + headers * 12.0
        - extra_columns * 3.0
        - unreadable * 0.5
    )


def _candidate_score(text: str, matrix: list[list[str]], psm: int) -> float:
    """Combina calidad de tabla, texto útil y preferencia por modo.

    ``psm 4`` (una columna de texto de tamaño variable) es el modo que mejor
    conserva tablas completas; ``psm 3`` sirve para páginas con varios bloques
    y ``psm 6`` sólo se prefiere cuando produce una matriz estructurada mejor.
    """
    preference = {4: 3.0, 3: 2.0, 6: 1.0}.get(psm, 0.0)
    return _table_quality(matrix) * 3.0 + _text_quality(text) * 0.05 + preference


_SCIENTIFIC_TAIL = re.compile(r"(?i)([x×]\s*10)\s*([^\d\s^]{0,2})\s*$")


def _recover_scientific_exponents(
    matrix: list[list[str]],
    data: dict[str, list],
    image: Any,
    lang: str,
) -> tuple[list[list[str]], list[str]]:
    """Recupera exponentes de notación científica recortando la celda.

    A la resolución nativa de un escaneo, el superíndice de ``15 x10⁶`` mide
    pocos píxeles y Tesseract suele devolver un carácter ilegible. Se recorta
    la zona del exponente y se reconoce por separado, sin completar el valor
    si el recorte no es concluyente.
    """
    notes: list[str] = []
    if not matrix or not ocr_available() or Image is None:
        return matrix, notes

    recovered: list[tuple[str, str]] = []
    texts = data.get("text") or []
    for index, raw_text in enumerate(texts):
        value = str(raw_text or "").strip()
        match = _SCIENTIFIC_TAIL.search(value)
        if not match:
            continue
        if match.group(2) and match.group(2).isdigit():
            continue
        try:
            left = float(data["left"][index])
            top = float(data["top"][index])
            width = float(data["width"][index])
            height = float(data["height"][index])
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if width <= 0 or height <= 0:
            continue
        # El superíndice ocupa la parte derecha y superior de la palabra que
        # Tesseract agrupó como «x10?». Se prueban dos recortes estrechos y se
        # exige que las lecturas coincidan: si no hay consenso no se completa
        # el exponente.
        votes: list[str] = []
        for x0_factor, x1_factor, y0_factor, y1_factor in (
            (0.62, 1.15, -0.50, 0.70),
            (0.66, 1.10, -0.45, 0.65),
        ):
            box = (
                int(max(0, left + width * x0_factor)),
                int(max(0, top + height * y0_factor)),
                int(left + width * x1_factor),
                int(top + height * y1_factor),
            )
            try:
                crop = image.crop(box)
                if crop.width < 4 or crop.height < 4:
                    continue
                crop = crop.resize(
                    (crop.width * 8, crop.height * 8), Image.Resampling.LANCZOS
                )
                if ImageOps is not None:
                    crop = ImageOps.autocontrast(crop, cutoff=0)
            except Exception:  # noqa: BLE001
                continue
            for psm in (7, 8):
                try:
                    candidate = pytesseract.image_to_string(  # type: ignore[union-attr]
                        crop,
                        lang="eng",
                        config=(
                            f"--oem 3 --psm {psm} "
                            "-c tessedit_char_whitelist=0123456789+-"
                        ),
                    ).strip()
                except Exception:  # noqa: BLE001
                    continue
                candidate = re.sub(r"\s+", "", candidate)
                if re.fullmatch(r"[+\-]?\d{1,2}", candidate):
                    votes.append(candidate)
        if votes:
            counts = Counter(votes)
            exponent, votes_for = counts.most_common(1)[0]
            if votes_for * 2 > len(votes):
                recovered.append((match.group(1), exponent))

    if not recovered:
        if any(_SCIENTIFIC_TAIL.search(str(text or "")) for text in texts):
            notes.append(
                "La notación científica se conservó sin completar el exponente: "
                "no se pudo leer con seguridad."
            )
        return matrix, notes

    updated = [[cell for cell in row] for row in matrix]
    for base, exponent in recovered:
        normalized_base = _normalize_ocr_text(base) or base
        for row in updated:
            for column, cell in enumerate(row):
                text = str(cell or "")
                if not _SCIENTIFIC_TAIL.search(text):
                    continue
                replacement = f"{normalized_base}^{exponent}"
                new_text = _SCIENTIFIC_TAIL.sub(replacement, text)
                if new_text != text:
                    row[column] = new_text
                    break
            else:
                continue
            break
    notes.append(
        "Se recuperaron exponentes de notación científica recortando la imagen "
        "a mayor resolución; el texto OCR original se conserva en la vista previa."
    )
    return updated, notes


# ---------------------------------------------------------------------------
# Ejecución del OCR
# ---------------------------------------------------------------------------
def _image_to_string(image: Any, lang: str, psm: int) -> tuple[str, list[str]]:
    notes: list[str] = []
    language, language_notes = _language(lang)
    notes.extend(language_notes)
    config = _pytesseract_config(psm)
    try:
        text = pytesseract.image_to_string(image, lang=language or None, config=config) or ""  # type: ignore[union-attr]
        return text, notes
    except Exception as exc:  # noqa: BLE001
        notes.append(f"OCR (psm {psm}) falló: {exc}")
        try:
            text = pytesseract.image_to_string(image, config=config) or ""  # type: ignore[union-attr]
            return text, notes
        except Exception:  # noqa: BLE001
            return "", notes


def _image_to_data(image: Any, lang: str, psm: int) -> tuple[dict[str, list], list[str]]:
    notes: list[str] = []
    language, language_notes = _language(lang)
    notes.extend(language_notes)
    config = _pytesseract_config(psm)
    try:
        data = pytesseract.image_to_data(  # type: ignore[union-attr]
            image,
            lang=language or None,
            config=config,
            output_type=pytesseract.Output.DICT,  # type: ignore[union-attr]
        )
        return data, notes
    except Exception as exc:  # noqa: BLE001
        notes.append(f"OCR por coordenadas (psm {psm}) falló: {exc}")
        try:
            data = pytesseract.image_to_data(  # type: ignore[union-attr]
                image,
                config=config,
                output_type=pytesseract.Output.DICT,  # type: ignore[union-attr]
            )
            return data, notes
        except Exception:  # noqa: BLE001
            return {}, notes


def _text_quality(text: str) -> int:
    """Cantidad de caracteres útiles, para comparar dos intentos de OCR."""
    return len(re.sub(r"[^0-9A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", "", text or ""))


def _confidence(data: dict[str, list]) -> float:
    values: list[float] = []
    for raw in data.get("conf", []) or []:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            continue
        if value >= 0:
            values.append(value)
    return round(sum(values) / len(values) / 100.0, 3) if values else 0.0


def ocr_image_result(image: Any, lang: str = "spa") -> OCRResult:
    """Ejecuta OCR sobre una imagen PIL con preprocesamiento y matriz."""
    if not ocr_available() or Image is None:
        return OCRResult(notes=[ocr_unavailable_reason()])

    notes: list[str] = []
    original = image
    try:
        preprocessed = preprocess_image(image)
    except Exception as exc:  # noqa: BLE001
        preprocessed = image
        notes.append(f"No se pudo preprocesar la imagen: {exc}")
    corrected, angle, orientation_notes = _correct_orientation(preprocessed)
    notes.extend(orientation_notes)
    corrected, skew, skew_notes = _deskew(corrected)
    notes.extend(skew_notes)

    def evaluate(candidate_image: Any, psm: int) -> dict[str, Any] | None:
        data, data_notes = _image_to_data(candidate_image, lang, psm)
        notes.extend(data_notes)
        if not data or not data.get("text"):
            return None
        matrix = _matrix_from_ocr_data(data)
        text = _text_from_ocr_data(data)
        if not text.strip():
            text, text_notes = _image_to_string(candidate_image, lang, psm)
            notes.extend(text_notes)
        return {
            "image": candidate_image,
            "psm": psm,
            "data": data,
            "matrix": matrix,
            "text": text,
            "table": _table_quality(matrix),
            "score": _candidate_score(text, matrix, psm),
        }

    candidates: list[dict[str, Any]] = []
    for psm in (4, 3, 6):
        candidate = evaluate(corrected, psm)
        if candidate is not None:
            candidates.append(candidate)
            # Si el primer modo ya reconstruyó una tabla clara, no se gastan
            # dos pasadas completas de Tesseract en la misma página. Los otros
            # modos se prueban cuando la estructura es ambigua o escasa.
            if (
                psm == 4
                and candidate["table"] >= 30.0
                and _text_quality(candidate["text"]) >= 25
            ):
                break

    # Reintento con binarización sólo cuando el resultado es pobre. Se prueban
    # Otsu y Sauvola (adaptativa): una sombra o un fondo irregular puede hacer
    # que Otsu borre los signos y decimales de una tabla.
    best = max(candidates, key=lambda item: item["score"]) if candidates else None
    if best is None or best["table"] < 15.0 or _text_quality(best["text"]) < 25:
        for binary in (_binarize(corrected), _adaptive_binarize(corrected)):
            if binary is corrected:
                continue
            for psm in ((best or {}).get("psm", 4), 4, 3):
                candidate = evaluate(binary, psm)
                if candidate is None:
                    continue
                candidates.append(candidate)
                if best is None or candidate["score"] > best["score"]:
                    best = candidate
        if best is not None and best["image"] is not corrected:
            notes.append(
                "Se aplicó binarización adaptativa para recuperar texto de un "
                "escaneo con contraste desigual."
            )

    if best is None:
        return OCRResult(
            text="",
            matrix=[],
            engine=ocr_engine_name(),
            preprocessed=preprocessed is not original,
            orientation_corrected=angle,
            skew_corrected=skew,
            notes=list(dict.fromkeys([*notes, "El OCR no devolvió texto legible."])),
        )

    psm = int(best["psm"])
    working = best["image"]
    data = best["data"]
    text = best["text"]
    matrix = best["matrix"]
    if len(candidates) > 1:
        evaluated = ", ".join(
            f"psm {item['psm']} ({item['score']:.0f})"
            for item in candidates
            if item["psm"] in {4, 3, 6}
        )
        notes.append(
            f"Se evaluaron varios modos de segmentación: {evaluated}; "
            f"se eligió psm {psm} por conservar mejor filas y columnas."
        )

    matrix, exponent_notes = _recover_scientific_exponents(matrix, data, working, lang)
    notes.extend(exponent_notes)

    # Si no se pudo reconstruir la matriz, se conserva al menos el texto.
    if not matrix and text.strip():
        notes.append("El OCR no pudo reconstruir columnas; se procesó como texto.")
    return OCRResult(
        text=text,
        matrix=matrix,
        confidence=_confidence(data),
        engine=ocr_engine_name(),
        psm=psm,
        preprocessed=preprocessed is not original,
        orientation_corrected=angle,
        skew_corrected=skew,
        notes=list(dict.fromkeys(notes)),
    )


def ocr_image_bytes_result(data: bytes, lang: str = "spa") -> OCRResult:
    """Variante de ``ocr_image_result`` para bytes de imagen."""
    if not ocr_available() or Image is None:
        return OCRResult(notes=[ocr_unavailable_reason()])
    try:
        with Image.open(io.BytesIO(data)) as image:
            return ocr_image_result(image, lang=lang)
    except Exception as exc:  # noqa: BLE001
        return OCRResult(notes=[f"No se pudo abrir la imagen para OCR: {exc}"])


def ocr_pixmap_result(pixmap: Any, lang: str = "spa") -> OCRResult:
    """OCR sobre un pixmap de PyMuPDF, conservando la matriz de tabla."""
    if not ocr_available():
        return OCRResult(notes=[ocr_unavailable_reason()])
    try:
        data = pixmap.tobytes("png")
    except Exception as exc:  # noqa: BLE001
        return OCRResult(notes=[f"No se pudo convertir la página a imagen: {exc}"])
    return ocr_image_bytes_result(data, lang=lang)


# Compatibilidad con la API anterior: devuelven sólo el texto.
def ocr_image_bytes(data: bytes, lang: str = "spa") -> str:
    return ocr_image_bytes_result(data, lang=lang).text


def ocr_pixmap(pixmap: Any, lang: str = "spa") -> str:
    return ocr_pixmap_result(pixmap, lang=lang).text
