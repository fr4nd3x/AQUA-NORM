"""Exporta el documento técnico a PDF con Word y actualiza índice y campos."""

from __future__ import annotations

from pathlib import Path

import win32com.client

ROOT = Path(__file__).resolve().parent.parent
DOCX = ROOT / "AQUA_NORM_documento_tecnico.docx"
PDF = ROOT / "AQUA_NORM_documento_tecnico.pdf"


def export():
    word = win32com.client.Dispatch("Word.Application")
    word.Visible = False
    word.DisplayAlerts = 0
    document = word.Documents.Open(str(DOCX), ReadOnly=False)
    try:
        document.Fields.Update()
        for index in range(1, document.TablesOfContents.Count + 1):
            document.TablesOfContents(index).Update()
        document.Repaginate()
        # Guarda el DOCX con el índice ya paginado para que se vea al abrirlo.
        document.Save()
        document.SaveAs2(str(PDF), FileFormat=17)
    finally:
        document.Close(False)
        word.Quit()
    print(PDF)


if __name__ == "__main__":
    export()
