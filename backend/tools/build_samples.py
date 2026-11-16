"""Genera los archivos de ejemplo de AQUA NORM en la carpeta samples/.

Los datos son ficticios y sirven para probar la carga, la normalización y la
comparación normativa. No corresponden a una muestra real.
"""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

PROJECT_DIR = Path(__file__).resolve().parents[2]
SAMPLES_DIR = PROJECT_DIR / "samples"

SAMPLE_CODE = "M-2026-001"
REPORT_NAME = "Informe de ensayo IE-2026-001"
LABORATORY = "Laboratorio de Ensayo AQUA LAB"
SAMPLE_DATE = "02/11/2026"

RESULTS = [
    ("pH", "7.4", "Unidad de pH", "SM 4500-H B"),
    ("Turbiedad", "8.0", "UNT", "SM 2130 B"),
    ("Color verdadero", "12", "UCV", "SM 2120 C"),
    ("Nitratos", "12.0", "mg/L", "SM 4500-NO3 E"),
    ("Nitritos", "0.05", "mg/L", "SM 4500-NO2 B"),
    ("Amonio", "0.30", "mg/L", "SM 4500-NH3 C"),
    ("Plomo", "0.050", "mg/L", "EPA 200.8"),
    ("Arsénico", "0.020", "mg/L", "EPA 200.8"),
    ("Cadmio", "0.004", "mg/L", "EPA 200.8"),
    ("Mercurio", "0.002", "mg/L", "EPA 200.8"),
    ("Escherichia coli", "0", "NMP/100 mL", "SM 9223 B"),
    ("Coliformes totales", "0", "NMP/100 mL", "SM 9222 B"),
]

METADATA = [
    ("Informe de ensayo", REPORT_NAME),
    ("Laboratorio de ensayo", LABORATORY),
    ("Código de muestra", SAMPLE_CODE),
    ("Fecha de muestreo", SAMPLE_DATE),
    ("Matriz", "Agua de consumo humano"),
    ("Observación", "Datos ficticios para demostración de AQUA NORM."),
]


def build_csv() -> Path:
    path = SAMPLES_DIR / "informe_laboratorio.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        for label, value in METADATA:
            writer.writerow([label, value])
        writer.writerow([])
        writer.writerow(["Parámetro", "Resultado", "Unidad", "Método"])
        writer.writerows(RESULTS)
    return path


def build_xlsx() -> Path:
    path = SAMPLES_DIR / "informe_laboratorio.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Resultados"

    sheet["A1"] = REPORT_NAME
    sheet["A1"].font = Font(bold=True, size=14)
    sheet.merge_cells("A1:D1")

    row = 2
    for label, value in METADATA:
        sheet.cell(row=row, column=1, value=label).font = Font(bold=True)
        sheet.cell(row=row, column=2, value=value)
        row += 1

    row += 1
    headers = ["Parámetro", "Resultado", "Unidad", "Método"]
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=row, column=column, value=header)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0B5ED7")
        cell.alignment = Alignment(horizontal="center")

    for result in RESULTS:
        row += 1
        for column, value in enumerate(result, start=1):
            sheet.cell(row=row, column=column, value=value)

    sheet.column_dimensions["A"].width = 26
    sheet.column_dimensions["B"].width = 16
    sheet.column_dimensions["C"].width = 18
    sheet.column_dimensions["D"].width = 24
    workbook.save(path)
    return path


def build_pdf() -> Path:
    path = SAMPLES_DIR / "informe_laboratorio.pdf"
    document = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
        title=REPORT_NAME,
        author=LABORATORY,
    )
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>AQUA LAB</b>", styles["Title"]),
        Paragraph(REPORT_NAME, styles["Heading2"]),
        Spacer(1, 0.4 * cm),
    ]

    metadata_rows = [[label, value] for label, value in METADATA]
    metadata_table = Table(metadata_rows, colWidths=[4.5 * cm, 11.5 * cm])
    metadata_table.setStyle(
        TableStyle(
            [
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1f2937")),
            ]
        )
    )
    story.extend([metadata_table, Spacer(1, 0.6 * cm)])

    data = [["Parámetro", "Resultado", "Unidad", "Método"]] + [list(row) for row in RESULTS]
    table = Table(data, colWidths=[4.6 * cm, 2.4 * cm, 3.6 * cm, 5.4 * cm], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b5ed7")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#94a3b8")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")]),
                ("ALIGN", (1, 1), (2, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.extend(
        [
            table,
            Spacer(1, 0.5 * cm),
            Paragraph(
                "Los resultados corresponden únicamente a la muestra recibida. "
                "Documento ficticio generado para probar AQUA NORM.",
                styles["Italic"],
            ),
        ]
    )
    document.build(story)
    return path


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    for path in (build_csv(), build_xlsx(), build_pdf()):
        print(f"Generado: {path.relative_to(PROJECT_DIR)}")


if __name__ == "__main__":
    main()
