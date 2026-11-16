"""Exporta la presentación a PDF e imágenes PNG para revisión visual."""

from __future__ import annotations

import sys
from pathlib import Path

import win32com.client

ROOT = Path(__file__).resolve().parent.parent
PPTX = ROOT / "AQUA_NORM_presentacion_tecnica.pptx"
PDF = ROOT / "AQUA_NORM_presentacion_tecnica.pdf"
PREVIEW = Path(r"C:\Users\panch\AppData\Local\Temp\opencode\preview")


def export(pdf_only=False):
    PREVIEW.mkdir(parents=True, exist_ok=True)
    app = win32com.client.Dispatch("PowerPoint.Application")
    app.Visible = 1
    presentation = app.Presentations.Open(str(PPTX), WithWindow=False)
    try:
        presentation.SaveAs(str(PDF), 32)
        if not pdf_only:
            for i, slide in enumerate(presentation.Slides, start=1):
                target = PREVIEW / f"slide_{i:02d}.png"
                slide.Export(str(target), "PNG", 1600, 900)
    finally:
        presentation.Close()
        app.Quit()
    print(PDF)


if __name__ == "__main__":
    export(pdf_only="--pdf" in sys.argv)
