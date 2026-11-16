"""Generación de reportes PDF y Excel de AQUA NORM."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from ..config import settings

STATUS_COLORS = {
    "CUMPLE": colors.HexColor("#198754"),
    "NO CUMPLE": colors.HexColor("#dc3545"),
    "NO EVALUABLE": colors.HexColor("#d97706"),
    "NO SE ENCUENTRA EN EL INFORME": colors.HexColor("#6c757d"),
}
STATUS_FILLS = {
    "CUMPLE": "D1E7DD",
    "NO CUMPLE": "F8D7DA",
    "NO EVALUABLE": "FFF3CD",
    "NO SE ENCUENTRA EN EL INFORME": "E2E3E5",
}
BLUE = colors.HexColor("#0d6efd")
DARK_BLUE = colors.HexColor("#0a3d91")
LIGHT_BLUE = colors.HexColor("#e7f1ff")
GRAY = colors.HexColor("#6c757d")
LIGHT_GRAY = colors.HexColor("#f3f5f7")
BORDER = colors.HexColor("#d7dde3")

_FONT_NAME = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"


def _register_fonts() -> tuple[str, str]:
    """Registra una fuente Unicode si está disponible en el sistema."""
    global _FONT_NAME, _FONT_BOLD
    candidates = [
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf"),
        ("C:/Windows/Fonts/calibri.ttf", "C:/Windows/Fonts/calibrib.ttf"),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for regular, bold in candidates:
        if Path(regular).exists():
            try:
                pdfmetrics.registerFont(TTFont("AquaNormSans", regular))
                pdfmetrics.registerFont(TTFont("AquaNormSans-Bold", bold if Path(bold).exists() else regular))
                _FONT_NAME = "AquaNormSans"
                _FONT_BOLD = "AquaNormSans-Bold"
                return _FONT_NAME, _FONT_BOLD
            except Exception:  # noqa: BLE001 - se usa Helvetica como respaldo
                continue
    return _FONT_NAME, _FONT_BOLD


def _pdf_text(value) -> str:
    text = "" if value is None else str(value)
    replacements = {
        "\u2264": "<=",
        "\u2265": ">=",
        "\u0394": "Delta ",
        "\u03b1": "alfa",
        "\u03b2": "beta",
        "\u2013": "-",
        "\u2014": "-",
        "\u201c": '"',
        "\u201d": '"',
        "\u2018": "'",
        "\u2019": "'",
        "\u00a0": " ",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    text = "".join(char for char in text if char == "\n" or ord(char) >= 32)
    return escape(text)


def _fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.6g}"
    return str(value)


def _result_text(result) -> str:
    if result.result_text:
        return _pdf_text(result.result_text)
    if result.result_value is not None:
        return _fmt(result.result_value)
    return "—"


def _norm_parameter_name(result) -> str:
    return result.norm_parameter_name or result.parameter_name or "—"


def _unit_text(result) -> str:
    return result.converted_unit or result.unit or result.norm_unit or "—"


def _summary_metrics(analysis) -> list[tuple[str, str]]:
    return [
        (_fmt(analysis.total_applicable), "Parámetros aplicables"),
        (_fmt(analysis.found), "Informados"),
        (_fmt(analysis.not_found), "No en el informe"),
        (_fmt(analysis.total_evaluated), "Evaluados"),
        (_fmt(analysis.compliant), "Cumple"),
        (_fmt(analysis.non_compliant), "No cumple"),
        (_fmt(analysis.not_evaluable), "No evaluable"),
        (f"{analysis.compliance_percentage:.1f}%", "% cumplimiento"),
    ]


def _conclusions(analysis) -> list[str]:
    """Interpretación técnica automática, explícitamente marcada como tal."""
    conclusions: list[str] = []
    label = analysis.normative_label or "la normativa seleccionada"
    if analysis.subcategory_label:
        label += f" · {analysis.subcategory_label}"
    sample = getattr(analysis.report, "sample_code", None) or "La muestra"
    if analysis.non_compliant:
        conclusions.append(
            f"{sample}: {analysis.non_compliant} parámetro(s) NO CUMPLEN con {label}. "
            f"El cumplimiento sobre parámetros evaluables es {analysis.compliance_percentage:.2f}%."
        )
    elif analysis.compliant:
        conclusions.append(
            f"{sample}: todos los parámetros evaluables ({analysis.compliant}) CUMPLEN con {label}. "
            f"El cumplimiento sobre parámetros evaluables es {analysis.compliance_percentage:.2f}%."
        )
    else:
        conclusions.append(
            f"{sample}: no hubo parámetros evaluables frente a {label}; revise unidades, bases y "
            "datos faltantes antes de emitir una conclusión."
        )
    if analysis.not_found:
        conclusions.append(
            f"{sample}: {analysis.not_found} parámetro(s) aplicables no se encontraron en el informe "
            "y se muestran sin resultado de laboratorio; no se les asignó ningún valor ni se "
            "consideraron conformes."
        )
    if analysis.not_evaluable:
        conclusions.append(
            f"{sample}: {analysis.not_evaluable} parámetro(s) informados quedaron NO EVALUABLES y "
            "requieren revisión del dato, la unidad o la condición normativa."
        )
    conclusions.append(
        "Interpretación técnica generada automáticamente por el motor determinístico. "
        "No sustituye la revisión de un profesional competente ni la verificación del informe original."
    )
    return conclusions


def _page_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)
    canvas.line(doc.leftMargin, 1.35 * cm, doc.pagesize[0] - doc.rightMargin, 1.35 * cm)
    canvas.setFont(_FONT_NAME, 7.5)
    canvas.setFillColor(GRAY)
    canvas.drawString(doc.leftMargin, 0.9 * cm, f"{settings.app_name} · Reporte generado automáticamente")
    canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 0.9 * cm, f"Página {doc.page}")
    canvas.restoreState()


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "AquaTitle", parent=base["Title"], fontName=_FONT_BOLD, fontSize=20,
            leading=24, textColor=DARK_BLUE, alignment=TA_LEFT, spaceAfter=2,
        ),
        "subtitle": ParagraphStyle(
            "AquaSubtitle", parent=base["Normal"], fontName=_FONT_NAME, fontSize=9.5,
            leading=13, textColor=GRAY, spaceAfter=10,
        ),
        "section": ParagraphStyle(
            "AquaSection", parent=base["Heading2"], fontName=_FONT_BOLD, fontSize=12,
            leading=15, textColor=DARK_BLUE, spaceBefore=10, spaceAfter=6,
        ),
        "body": ParagraphStyle(
            "AquaBody", parent=base["Normal"], fontName=_FONT_NAME, fontSize=8.5,
            leading=11, textColor=colors.HexColor("#212529"),
        ),
        "small": ParagraphStyle(
            "AquaSmall", parent=base["Normal"], fontName=_FONT_NAME, fontSize=7.5,
            leading=9.5, textColor=colors.HexColor("#343a40"),
        ),
        "cell": ParagraphStyle(
            "AquaCell", parent=base["Normal"], fontName=_FONT_NAME, fontSize=7.4,
            leading=9.2, textColor=colors.HexColor("#212529"),
        ),
        "cell_bold": ParagraphStyle(
            "AquaCellBold", parent=base["Normal"], fontName=_FONT_BOLD, fontSize=7.4,
            leading=9.2, textColor=colors.HexColor("#212529"),
        ),
        "status": ParagraphStyle(
            "AquaStatus", parent=base["Normal"], fontName=_FONT_BOLD, fontSize=7.2,
            leading=9, alignment=TA_CENTER, textColor=colors.white,
        ),
        "metric": ParagraphStyle(
            "AquaMetric", parent=base["Normal"], fontName=_FONT_BOLD, fontSize=15,
            leading=18, alignment=TA_CENTER, textColor=DARK_BLUE,
        ),
        "metric_label": ParagraphStyle(
            "AquaMetricLabel", parent=base["Normal"], fontName=_FONT_NAME, fontSize=7.2,
            leading=9, alignment=TA_CENTER, textColor=GRAY,
        ),
    }


def _metadata_table(analysis, styles) -> Table:
    report = analysis.report
    rows = [
        ["Informe", report.report_name, "Código de muestra", report.sample_code],
        ["Laboratorio", report.laboratory or "—", "Fecha de muestreo", _fmt(report.sample_date)],
        ["Norma aplicada", analysis.normative_label, "Versión", analysis.standard_version],
        ["Subcategoría", analysis.subcategory_label or "Toda la norma", "Condición", analysis.condition or "—"],
        ["Fecha de análisis", analysis.created_at.strftime("%d/%m/%Y %H:%M") if analysis.created_at else "—", "Responsable", getattr(analysis.owner, "full_name", "—")],
    ]
    data = []
    for row in rows:
        data.append([
            Paragraph(f"<b>{_pdf_text(row[0])}</b>", styles["small"]),
            Paragraph(_pdf_text(row[1]), styles["small"]),
            Paragraph(f"<b>{_pdf_text(row[2])}</b>", styles["small"]),
            Paragraph(_pdf_text(row[3]), styles["small"]),
        ])
    table = Table(data, colWidths=[3.2 * cm, 9.2 * cm, 3.6 * cm, 9.2 * cm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
                ("BACKGROUND", (2, 0), (2, -1), LIGHT_BLUE),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _summary_table(analysis, styles) -> Table:
    metrics = _summary_metrics(analysis)
    header = [Paragraph(label, styles["metric_label"]) for _, label in metrics]
    values = [Paragraph(value, styles["metric"]) for value, _ in metrics]
    table = Table([values, header], colWidths=[3.3 * cm] * len(metrics), hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_GRAY),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def export_analysis_pdf(analysis, path: str | Path) -> Path:
    _register_fonts()
    styles = _styles()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(path),
        pagesize=landscape(A4),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.35 * cm,
        bottomMargin=1.6 * cm,
        title=f"{settings.app_name} - {analysis.report.report_name}",
        author=settings.app_name,
    )

    story = [
        Paragraph(f"{_pdf_text(settings.app_name)}", styles["title"]),
        Paragraph(
            "Sistema de evaluación de calidad del agua frente a la normativa peruana",
            styles["subtitle"],
        ),
        _metadata_table(analysis, styles),
        Spacer(1, 0.35 * cm),
        Paragraph("Resumen del análisis", styles["section"]),
        _summary_table(analysis, styles),
        Spacer(1, 0.35 * cm),
    ]

    if analysis.notes:
        story.append(
            KeepTogether(
                [
                    Paragraph("Observaciones generales", styles["section"]),
                    Paragraph(_pdf_text(analysis.notes), styles["body"]),
                ]
            )
        )

    story.append(Paragraph("Tabla comparativa", styles["section"]))
    header = [
        Paragraph("<b>N.°</b>", styles["cell_bold"]),
        Paragraph("<b>Parámetro normativo</b>", styles["cell_bold"]),
        Paragraph("<b>Resultado del informe</b>", styles["cell_bold"]),
        Paragraph("<b>Unidad</b>", styles["cell_bold"]),
        Paragraph("<b>Límite normativo</b>", styles["cell_bold"]),
        Paragraph("<b>Estado</b>", styles["cell_bold"]),
        Paragraph("<b>Referencia normativa</b>", styles["cell_bold"]),
        Paragraph("<b>Observaciones</b>", styles["cell_bold"]),
    ]
    data = [header]
    for number, result in enumerate(analysis.results, start=1):
        data.append(
            [
                Paragraph(str(number), styles["cell"]),
                Paragraph(_pdf_text(_norm_parameter_name(result)), styles["cell"]),
                Paragraph(_result_text(result), styles["cell"]),
                Paragraph(_pdf_text(_unit_text(result)), styles["cell"]),
                Paragraph(_pdf_text(result.norm_value_text or "—"), styles["cell"]),
                Paragraph(_pdf_text(result.status), styles["status"]),
                Paragraph(_pdf_text(result.norm_reference or "—"), styles["cell"]),
                Paragraph(_pdf_text(result.observation or "—"), styles["cell"]),
            ]
        )

    table = Table(
        data,
        repeatRows=1,
        colWidths=[
            1.0 * cm, 4.0 * cm, 2.2 * cm, 1.8 * cm, 3.2 * cm, 3.4 * cm, 4.0 * cm, 6.9 * cm
        ],
        hAlign="LEFT",
    )
    style_commands = [
        ("BACKGROUND", (0, 0), (-1, 0), DARK_BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for row_index, result in enumerate(analysis.results, start=1):
        color = STATUS_COLORS.get(result.status)
        if color is not None:
            style_commands.append(("BACKGROUND", (5, row_index), (5, row_index), color))
        if row_index % 2 == 0:
            style_commands.append(("BACKGROUND", (0, row_index), (4, row_index), colors.HexColor("#fbfcfd")))
            style_commands.append(("BACKGROUND", (6, row_index), (7, row_index), colors.HexColor("#fbfcfd")))
    table.setStyle(TableStyle(style_commands))
    story.append(table)

    story.append(Paragraph("Conclusiones técnicas automáticas", styles["section"]))
    for conclusion in _conclusions(analysis):
        story.append(Paragraph(f"• {_pdf_text(conclusion)}", styles["body"]))

    story.append(Spacer(1, 0.5 * cm))
    story.append(
        Paragraph(
            "Trazabilidad: los valores normativos provienen de la base normativa editable de "
            f"{_pdf_text(settings.app_name)} (versión {_pdf_text(analysis.standard_version)}). "
            "Los parámetros ausentes del informe se muestran con el estado «NO SE ENCUENTRA EN EL "
            "INFORME», sin valor asignado. Los resultados marcados como NO EVALUABLE requieren "
            "revisión del dato de entrada, de la unidad o de la condición normativa aplicable. "
            "Este reporte no sustituye la interpretación de un profesional competente.",
            styles["small"],
        )
    )

    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return path


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
_THIN = Side(style="thin", color="D7DDE3")
_EXCEL_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_HEADER_FILL = PatternFill("solid", fgColor="0A3D91")
_SUBHEADER_FILL = PatternFill("solid", fgColor="E7F1FF")


def _style_header(ws, row: int, columns: int) -> None:
    for column in range(1, columns + 1):
        cell = ws.cell(row=row, column=column)
        cell.fill = _HEADER_FILL
        cell.font = Font(color="FFFFFF", bold=True, size=10)
        cell.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
        cell.border = _EXCEL_BORDER


def _set_widths(ws, widths: list[float]) -> None:
    for index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(index)].width = width


def export_analysis_excel(analysis, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()

    # Hoja Resumen
    summary = workbook.active
    summary.title = "Resumen"
    summary.sheet_view.showGridLines = False
    summary["A1"] = settings.app_name
    summary["A1"].font = Font(size=18, bold=True, color="0A3D91")
    summary["A2"] = "Reporte de comparación normativa"
    summary["A2"].font = Font(size=11, color="6C757D")
    summary.merge_cells("A1:D1")
    summary.merge_cells("A2:D2")

    report = analysis.report
    metadata = [
        ("Informe", report.report_name),
        ("Código de muestra", report.sample_code),
        ("Laboratorio", report.laboratory or "—"),
        ("Fecha de muestreo", str(report.sample_date or "—")),
        ("Norma aplicada", analysis.normative_label),
        ("Versión", analysis.standard_version),
        ("Subcategoría", analysis.subcategory_label or "Toda la norma"),
        ("Condición", analysis.condition or "—"),
        ("Fecha de análisis", analysis.created_at.strftime("%d/%m/%Y %H:%M") if analysis.created_at else "—"),
        ("Responsable", getattr(analysis.owner, "full_name", "—")),
    ]
    row = 4
    for label, value in metadata:
        summary.cell(row=row, column=1, value=label).font = Font(bold=True, size=10)
        summary.cell(row=row, column=1).fill = _SUBHEADER_FILL
        summary.cell(row=row, column=1).border = _EXCEL_BORDER
        summary.cell(row=row, column=2, value=value).border = _EXCEL_BORDER
        summary.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
        row += 1

    row += 1
    summary.cell(row=row, column=1, value="Resumen de cumplimiento").font = Font(bold=True, size=12, color="0A3D91")
    row += 1
    metrics = [
        ("Parámetros aplicables", analysis.total_applicable),
        ("Parámetros informados", analysis.found),
        ("No se encuentra en el informe", analysis.not_found),
        ("Parámetros evaluados", analysis.total_evaluated),
        ("Cumple", analysis.compliant),
        ("No cumple", analysis.non_compliant),
        ("No evaluable", analysis.not_evaluable),
        ("% cumplimiento", f"{analysis.compliance_percentage:.2f}%"),
    ]
    for label, value in metrics:
        summary.cell(row=row, column=1, value=label).font = Font(bold=True)
        summary.cell(row=row, column=1).border = _EXCEL_BORDER
        summary.cell(row=row, column=2, value=value).border = _EXCEL_BORDER
        row += 1

    if analysis.notes:
        row += 1
        summary.cell(row=row, column=1, value="Observaciones generales").font = Font(bold=True, size=12, color="0A3D91")
        row += 1
        summary.cell(row=row, column=1, value=analysis.notes).alignment = Alignment(wrap_text=True, vertical="top")
        summary.merge_cells(start_row=row, start_column=1, end_row=row + 3, end_column=4)
        row += 4

    row += 1
    summary.cell(row=row, column=1, value="Conclusiones técnicas automáticas").font = Font(bold=True, size=12, color="0A3D91")
    row += 1
    for conclusion in _conclusions(analysis):
        summary.cell(row=row, column=1, value=conclusion).alignment = Alignment(wrap_text=True, vertical="top")
        summary.merge_cells(start_row=row, start_column=1, end_row=row + 1, end_column=4)
        row += 2

    _set_widths(summary, [32, 26, 18, 18])

    # Hoja Comparación (ocho columnas exigidas por el reporte técnico)
    sheet = workbook.create_sheet("Comparación")
    headers = [
        "N.°",
        "Parámetro normativo",
        "Resultado del informe",
        "Unidad",
        "Límite normativo",
        "Estado",
        "Referencia normativa",
        "Observaciones",
    ]
    sheet.append(headers)
    _style_header(sheet, 1, len(headers))
    for index, result in enumerate(analysis.results, start=1):
        sheet.append(
            [
                index,
                _norm_parameter_name(result),
                result.result_text if result.result_text is not None else result.result_value,
                _unit_text(result),
                result.norm_value_text,
                result.status,
                result.norm_reference or "",
                result.observation or "",
            ]
        )
        row_index = sheet.max_row
        fill = STATUS_FILLS.get(result.status)
        for column in range(1, len(headers) + 1):
            cell = sheet.cell(row=row_index, column=column)
            cell.border = _EXCEL_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if fill:
                cell.fill = PatternFill("solid", fgColor=fill)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:H{sheet.max_row}"
    _set_widths(sheet, [6, 32, 18, 14, 26, 28, 26, 50])

    # Hoja Trazabilidad
    trace = workbook.create_sheet("Trazabilidad")
    trace.sheet_view.showGridLines = False
    trace.append(["Campo", "Valor"])
    _style_header(trace, 1, 2)
    trace_rows = [
        ("Aplicación", f"{settings.app_name} v{settings.app_version}"),
        ("Norma", analysis.normative_label),
        ("Versión normativa", analysis.standard_version),
        ("Subcategoría", analysis.subcategory_label or "Toda la norma"),
        ("Condición", analysis.condition or "—"),
        ("Tipo de evaluación", analysis.evaluation_type),
        ("Contexto de evaluación", json.dumps(analysis.context_json or {}, ensure_ascii=False, indent=2)),
        ("Generado", datetime.now().strftime("%d/%m/%Y %H:%M:%S")),
        ("Advertencia", "Los resultados NO EVALUABLE requieren revisión del dato de entrada, unidad o condición normativa."),
    ]
    for label, value in trace_rows:
        trace.append([label, value])
        trace.cell(row=trace.max_row, column=1).font = Font(bold=True)
        for column in (1, 2):
            trace.cell(row=trace.max_row, column=column).border = _EXCEL_BORDER
            trace.cell(row=trace.max_row, column=column).alignment = Alignment(vertical="top", wrap_text=True)
    _set_widths(trace, [26, 80])

    workbook.save(path)
    return path


def _comparison_table(analysis, styles) -> Table:
    header = [
        Paragraph("<b>N.°</b>", styles["cell_bold"]),
        Paragraph("<b>Parámetro normativo</b>", styles["cell_bold"]),
        Paragraph("<b>Resultado del informe</b>", styles["cell_bold"]),
        Paragraph("<b>Unidad</b>", styles["cell_bold"]),
        Paragraph("<b>Límite normativo</b>", styles["cell_bold"]),
        Paragraph("<b>Estado</b>", styles["cell_bold"]),
        Paragraph("<b>Referencia normativa</b>", styles["cell_bold"]),
        Paragraph("<b>Observaciones</b>", styles["cell_bold"]),
    ]
    data = [header]
    for number, result in enumerate(analysis.results, start=1):
        data.append(
            [
                Paragraph(str(number), styles["cell"]),
                Paragraph(_pdf_text(_norm_parameter_name(result)), styles["cell"]),
                Paragraph(_result_text(result), styles["cell"]),
                Paragraph(_pdf_text(_unit_text(result)), styles["cell"]),
                Paragraph(_pdf_text(result.norm_value_text or "—"), styles["cell"]),
                Paragraph(_pdf_text(result.status), styles["status"]),
                Paragraph(_pdf_text(result.norm_reference or "—"), styles["cell"]),
                Paragraph(_pdf_text(result.observation or "—"), styles["cell"]),
            ]
        )
    table = Table(
        data,
        repeatRows=1,
        colWidths=[
            1.0 * cm, 4.0 * cm, 2.2 * cm, 1.8 * cm, 3.2 * cm, 3.4 * cm, 4.0 * cm, 6.9 * cm
        ],
        hAlign="LEFT",
    )
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), DARK_BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for row_index, result in enumerate(analysis.results, start=1):
        color = STATUS_COLORS.get(result.status)
        if color is not None:
            commands.append(("BACKGROUND", (5, row_index), (5, row_index), color))
        if row_index % 2 == 0:
            commands.append(("BACKGROUND", (0, row_index), (4, row_index), colors.HexColor("#fbfcfd")))
            commands.append(("BACKGROUND", (6, row_index), (7, row_index), colors.HexColor("#fbfcfd")))
    table.setStyle(TableStyle(commands))
    return table


def _analysis_pdf_story(analysis, styles) -> list:
    report = analysis.report
    story = [
        Paragraph(
            f"Muestra {_pdf_text(report.sample_code)} · {_pdf_text(analysis.normative_label)}",
            styles["section"],
        ),
        _metadata_table(analysis, styles),
        Spacer(1, 0.3 * cm),
        Paragraph("Resumen del análisis", styles["section"]),
        _summary_table(analysis, styles),
        Spacer(1, 0.3 * cm),
    ]
    if analysis.notes:
        story.append(Paragraph("Observaciones generales", styles["section"]))
        story.append(Paragraph(_pdf_text(analysis.notes), styles["body"]))
    story.append(Paragraph("Tabla comparativa", styles["section"]))
    story.append(_comparison_table(analysis, styles))
    story.append(Paragraph("Conclusiones técnicas automáticas", styles["section"]))
    for conclusion in _conclusions(analysis):
        story.append(Paragraph(f"• {_pdf_text(conclusion)}", styles["body"]))
    return story


def export_consolidated_pdf(
    analyses,
    path: str | Path,
    title: str = "Reporte consolidado de comparación normativa",
) -> Path:
    """PDF consolidado: cada muestra conserva su propia sección, sin mezclarse."""
    _register_fonts()
    styles = _styles()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(path),
        pagesize=landscape(A4),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.35 * cm,
        bottomMargin=1.6 * cm,
        title=f"{settings.app_name} - {title}",
        author=settings.app_name,
    )
    analyses = list(analyses)
    story: list = [
        Paragraph(_pdf_text(settings.app_name), styles["title"]),
        Paragraph(_pdf_text(title), styles["subtitle"]),
        Paragraph(
            f"Documento consolidado de {len(analyses)} muestra(s). Cada muestra se presenta en una "
            "sección independiente; los resultados no se mezclan entre muestras.",
            styles["body"],
        ),
        Spacer(1, 0.4 * cm),
    ]
    for index, analysis in enumerate(analyses):
        story.extend(_analysis_pdf_story(analysis, styles))
        if index < len(analyses) - 1:
            story.append(PageBreak())
    story.append(Spacer(1, 0.5 * cm))
    story.append(
        Paragraph(
            "Trazabilidad: los límites provienen de la base normativa verificada de "
            f"{_pdf_text(settings.app_name)}. Los parámetros ausentes se muestran con el estado "
            "«NO SE ENCUENTRA EN EL INFORME» y sin valor asignado. Las conclusiones son "
            "interpretaciones automáticas y no sustituyen la revisión profesional.",
            styles["small"],
        )
    )
    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return path


def _safe_sheet_name(value: str, used: set[str], fallback: str) -> str:
    name = re.sub(r"[\\/*?:\[\]]", "_", str(value or fallback)).strip() or fallback
    name = name[:31]
    candidate = name
    counter = 2
    while candidate in used:
        suffix = f" ({counter})"
        candidate = f"{name[:31 - len(suffix)]}{suffix}"
        counter += 1
    used.add(candidate)
    return candidate


def _analysis_excel_sheet(workbook, analysis, used_names: set[str]):
    report = analysis.report
    sheet = workbook.create_sheet(
        _safe_sheet_name(report.sample_code, used_names, f"Análisis {analysis.id}")
    )
    sheet.sheet_view.showGridLines = False
    sheet["A1"] = settings.app_name
    sheet["A1"].font = Font(size=16, bold=True, color="0A3D91")
    sheet["A2"] = f"Muestra {report.sample_code} · {analysis.normative_label}"
    sheet["A2"].font = Font(size=11, color="6C757D")
    sheet.merge_cells("A1:H1")
    sheet.merge_cells("A2:H2")

    metadata = [
        ("Informe", report.report_name),
        ("Código de muestra", report.sample_code),
        ("Laboratorio", report.laboratory or "—"),
        ("Fecha de muestreo", str(report.sample_date or "—")),
        ("Norma aplicada", analysis.normative_label),
        ("Versión", analysis.standard_version),
        ("Subcategoría", analysis.subcategory_label or "Toda la norma"),
        ("Condición", analysis.condition or "—"),
        ("Fecha de análisis", analysis.created_at.strftime("%d/%m/%Y %H:%M") if analysis.created_at else "—"),
        ("Responsable", getattr(analysis.owner, "full_name", "—")),
    ]
    row = 4
    for label, value in metadata:
        sheet.cell(row=row, column=1, value=label).font = Font(bold=True)
        sheet.cell(row=row, column=1).fill = _SUBHEADER_FILL
        sheet.cell(row=row, column=1).border = _EXCEL_BORDER
        sheet.cell(row=row, column=2, value=value).border = _EXCEL_BORDER
        sheet.merge_cells(start_row=row, start_column=2, end_row=row, end_column=8)
        row += 1

    row += 1
    sheet.cell(row=row, column=1, value="Resumen de cumplimiento").font = Font(bold=True, size=12, color="0A3D91")
    row += 1
    for label, value in _summary_metrics(analysis):
        sheet.cell(row=row, column=1, value=label).font = Font(bold=True)
        sheet.cell(row=row, column=1).border = _EXCEL_BORDER
        sheet.cell(row=row, column=2, value=value).border = _EXCEL_BORDER
        row += 1

    row += 1
    headers = [
        "N.°",
        "Parámetro normativo",
        "Resultado del informe",
        "Unidad",
        "Límite normativo",
        "Estado",
        "Referencia normativa",
        "Observaciones",
    ]
    header_row = row
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=header_row, column=column, value=header)
        cell.fill = _HEADER_FILL
        cell.font = Font(color="FFFFFF", bold=True, size=10)
        cell.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
        cell.border = _EXCEL_BORDER
    row += 1
    for index, result in enumerate(analysis.results, start=1):
        values = [
            index,
            _norm_parameter_name(result),
            result.result_text if result.result_text is not None else result.result_value,
            _unit_text(result),
            result.norm_value_text,
            result.status,
            result.norm_reference or "",
            result.observation or "",
        ]
        fill = STATUS_FILLS.get(result.status)
        for column, value in enumerate(values, start=1):
            cell = sheet.cell(row=row, column=column, value=value)
            cell.border = _EXCEL_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if fill:
                cell.fill = PatternFill("solid", fgColor=fill)
        row += 1

    row += 1
    sheet.cell(row=row, column=1, value="Conclusiones técnicas automáticas").font = Font(bold=True, size=12, color="0A3D91")
    row += 1
    for conclusion in _conclusions(analysis):
        sheet.cell(row=row, column=1, value=conclusion).alignment = Alignment(wrap_text=True, vertical="top")
        sheet.merge_cells(start_row=row, start_column=1, end_row=row + 1, end_column=8)
        row += 2
    _set_widths(sheet, [32, 34, 18, 14, 26, 28, 26, 50])
    sheet.freeze_panes = f"A{header_row + 1}"
    return sheet


def export_consolidated_excel(
    analyses,
    path: str | Path,
    title: str = "Reporte consolidado",
) -> Path:
    """Excel consolidado: una hoja de resumen y una hoja independiente por muestra."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Resumen consolidado"
    summary.sheet_view.showGridLines = False
    summary["A1"] = settings.app_name
    summary["A1"].font = Font(size=18, bold=True, color="0A3D91")
    summary["A2"] = title
    summary["A2"].font = Font(size=11, color="6C757D")
    summary.merge_cells("A1:K1")
    summary.merge_cells("A2:K2")

    analyses = list(analyses)
    headers = [
        "N.°",
        "Muestra",
        "Norma",
        "Subcategoría",
        "Aplicables",
        "Informados",
        "No en el informe",
        "Evaluados",
        "Cumple",
        "No cumple",
        "No evaluable",
        "% cumplimiento",
    ]
    row = 4
    for column, header in enumerate(headers, start=1):
        cell = summary.cell(row=row, column=column, value=header)
        cell.fill = _HEADER_FILL
        cell.font = Font(color="FFFFFF", bold=True, size=10)
        cell.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
        cell.border = _EXCEL_BORDER
    row += 1
    for index, analysis in enumerate(analyses, start=1):
        values = [
            index,
            analysis.report.sample_code,
            analysis.normative_label,
            analysis.subcategory_label or "Toda la norma",
            analysis.total_applicable,
            analysis.found,
            analysis.not_found,
            analysis.total_evaluated,
            analysis.compliant,
            analysis.non_compliant,
            analysis.not_evaluable,
            f"{analysis.compliance_percentage:.2f}%",
        ]
        for column, value in enumerate(values, start=1):
            cell = summary.cell(row=row, column=column, value=value)
            cell.border = _EXCEL_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        row += 1
    _set_widths(summary, [6, 22, 28, 24, 12, 12, 16, 12, 10, 12, 14, 16])

    used_names: set[str] = set()
    for analysis in analyses:
        _analysis_excel_sheet(workbook, analysis, used_names)

    workbook.save(path)
    return path


def export_report_excel(report, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()
    summary = workbook.active
    summary.title = "Informe"
    summary.sheet_view.showGridLines = False
    summary["A1"] = settings.app_name
    summary["A1"].font = Font(size=18, bold=True, color="0A3D91")
    summary["A2"] = "Resultados del informe de laboratorio"
    summary["A2"].font = Font(size=11, color="6C757D")
    summary.merge_cells("A1:D1")
    summary.merge_cells("A2:D2")

    metadata = [
        ("Informe", report.report_name),
        ("Código de muestra", report.sample_code),
        ("Laboratorio", report.laboratory or "—"),
        ("Fecha de muestreo", str(report.sample_date or "—")),
        ("Fecha de recepción", str(report.received_date or "—")),
        ("Tipo de archivo", report.file_type),
        ("Estado", report.status),
        ("Registrado", report.created_at.strftime("%d/%m/%Y %H:%M") if report.created_at else "—"),
    ]
    row = 4
    for label, value in metadata:
        summary.cell(row=row, column=1, value=label).font = Font(bold=True)
        summary.cell(row=row, column=1).fill = _SUBHEADER_FILL
        summary.cell(row=row, column=1).border = _EXCEL_BORDER
        summary.cell(row=row, column=2, value=value).border = _EXCEL_BORDER
        summary.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
        row += 1
    _set_widths(summary, [26, 24, 18, 18])

    sheet = workbook.create_sheet("Resultados")
    headers = ["N°", "Parámetro informado", "Parámetro normalizado", "Resultado", "Unidad", "Base", "Método", "Página", "Revisión", "Notas"]
    sheet.append(headers)
    _style_header(sheet, 1, len(headers))
    for index, result in enumerate(report.results, start=1):
        sheet.append(
            [
                index,
                result.raw_parameter,
                result.parameter_name,
                result.value_text if result.value_text is not None else result.value_numeric,
                result.unit or "",
                result.basis or "",
                result.method or "",
                result.page or "",
                "Sí" if result.review_required else "No",
                result.notes or "",
            ]
        )
        for column in range(1, len(headers) + 1):
            cell = sheet.cell(row=sheet.max_row, column=column)
            cell.border = _EXCEL_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:J{sheet.max_row}"
    _set_widths(sheet, [5, 30, 30, 16, 14, 10, 26, 8, 10, 44])

    workbook.save(path)
    return path
