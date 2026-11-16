"""Instala/comprueba los datos de idioma de Tesseract para AQUA NORM.

Tesseract es un programa externo y sus idiomas se distribuyen como archivos
``.traineddata``. Este script descarga los que falten en ``storage/tessdata``
(sin necesidad de permisos de administrador) y muestra el diagnóstico final.

Uso:
    python backend/tools/setup_ocr.py
    python backend/tools/setup_ocr.py --check
    python backend/tools/setup_ocr.py --langs spa,eng,osd --force

Variables opcionales:
    TESSDATA_DIR        directorio de destino (por defecto storage/tessdata)
    TESSDATA_URL_BASE   origen de los archivos (por defecto tessdata estándar)
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.ai.ocr import (  # noqa: E402
    LOCAL_TESSDATA_DIR,
    available_languages,
    clear_ocr_cache,
    ocr_diagnostics,
)

DEFAULT_SOURCE = "https://github.com/tesseract-ocr/tessdata/raw/main"
MANUAL_HELP = """
Descarga manual:
  https://github.com/tesseract-ocr/tessdata/raw/main/spa.traineddata
  https://github.com/tesseract-ocr/tessdata/raw/main/eng.traineddata
  https://github.com/tesseract-ocr/tessdata/raw/main/osd.traineddata
Guárdelos en: {directory}

Windows (instalador oficial UB Mannheim):
  winget install --id UB-Mannheim.TesseractOCR --exact
  o descargue https://github.com/UB-Mannheim/tesseract/wiki

Linux (Debian/Ubuntu):
  sudo apt install tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng

macOS:
  brew install tesseract tesseract-lang
"""


def _target_directory() -> Path:
    from app.config import settings

    if settings.tessdata_dir:
        return Path(settings.tessdata_dir).expanduser()
    return LOCAL_TESSDATA_DIR


def _download(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "AQUA-NORM-OCR/1.0"})
    temporary: Path | None = None
    try:
        with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310
            with tempfile.NamedTemporaryFile(
                dir=destination.parent, suffix=".part", delete=False
            ) as handle:
                temporary = Path(handle.name)
                while True:
                    chunk = response.read(1024 * 256)
                    if not chunk:
                        break
                    handle.write(chunk)
        size = temporary.stat().st_size
        if size < 100_000:
            raise RuntimeError(f"La descarga es demasiado pequeña ({size} bytes): {url}")
        temporary.replace(destination)
    except Exception:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description="Instala los idiomas de Tesseract")
    parser.add_argument(
        "--langs",
        default=os.environ.get("OCR_LANGS", "spa,eng,osd"),
        help="Idiomas separados por coma (por defecto spa,eng,osd)",
    )
    parser.add_argument(
        "--source",
        default=os.environ.get("TESSDATA_URL_BASE", DEFAULT_SOURCE),
        help="URL base de los archivos .traineddata",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Sólo comprobar; no descargar archivos",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Volver a descargar aunque el archivo ya exista",
    )
    args = parser.parse_args()

    requested = [item.strip().lower() for item in args.langs.split(",") if item.strip()]
    target = _target_directory()
    installed = available_languages()
    missing = [item for item in requested if item not in installed]

    print(f"Directorio de destino: {target}")
    print(f"Idiomas detectados: {', '.join(sorted(installed)) or 'ninguno'}")
    print(f"Idiomas solicitados: {', '.join(requested)}")

    if not missing:
        print("Todos los idiomas solicitados ya están disponibles.")
    elif args.check:
        print(f"Faltan: {', '.join(missing)} (ejecute sin --check para descargarlos).")
        print(MANUAL_HELP.format(directory=target))
        return 1
    else:
        target.mkdir(parents=True, exist_ok=True)
        for language in missing:
            destination = target / f"{language}.traineddata"
            if destination.exists() and not args.force:
                print(f"Ya existe: {destination}")
                continue
            url = f"{args.source.rstrip('/')}/{language}.traineddata"
            print(f"Descargando {language} desde {url} ...")
            try:
                _download(url, destination)
            except (urllib.error.URLError, OSError, RuntimeError) as exc:
                print(f"ERROR al descargar {language}: {exc}")
                print(MANUAL_HELP.format(directory=target))
                return 1
            print(f"Guardado: {destination} ({destination.stat().st_size} bytes)")

    clear_ocr_cache()
    diagnostics = ocr_diagnostics(run_test=True)
    print("\nDiagnóstico del OCR")
    print(f"  Estado general: {diagnostics['status']} — {diagnostics['message']}")
    for component in diagnostics["components"]:
        print(
            f"  [{component['status']:>8}] {component['label']}: "
            f"{component.get('detail', '')}"
        )
    return 0 if diagnostics["available"] and not diagnostics["languages"]["missing"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
