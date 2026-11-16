"""Exportaciones PDF y Excel del análisis inteligente.

Incluye la tabla extraída, la tabla estandarizada, la comparación normativa,
los listados de cumplimiento, observaciones técnicas, conclusiones
preliminares y la trazabilidad de página/ubicación.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ...config import settings
from .service import _confidence

try:  # pragma: no cover - importación defensiva
    from ..reports import (
        BORDER,
        DARK_BLUE,
        GRAY,
        LIGHT_BLUE,
        STATUS_COLORS,
        STATUS_FILLS,
        _EXCEL_BORDER,
        _HEADER_FILL,
        _SUBHEADER_FILL,
        _fmt,
        _page_footer,
        _pdf_text,
        _register_fonts,
        _safe_sheet_name,
        _set_widths,
        _style_header,
        _styles,
    )
except Exception:  # noqa: BLE001 - respaldo mínimo si cambia la API interna
    raise

_STATUS_LABEL = {
    "CUMPLE": "Cumple",
    "NO CUMPLE": "No cumple",
    "NO EVALUABLE": "No evaluable",
    "NO SE ENCUENTRA EN EL INFORME": "No se encuentra en el informe",
}


def _norm_parameter_name(result: Any) -> str:
    return result.norm_parameter_name or result.parameter_name or "—"


def _unit_text(result: Any) -> str:
    return result.converted_unit or result.unit or result.norm_unit or "—"


def _summary_metrics(analysis: Any) -> list[tuple[str, str]]:
    return [
        (_fmt(analysis.total_applicable), "Aplicables"),
        (_fmt(analysis.found), "Informados"),
        (_fmt(analysis.not_found), "No en el informe"),
        (_fmt(analysis.total_evaluated), "Evaluados"),
        (_fmt(analysis.compliant), "Cumple"),
        (_fmt(analysis.non_compliant), "No cumple"),
        (_fmt(analysis.not_evaluable), "No evaluable"),
        (f"{analysis.compliance_percentage:.1f}%", "% cumplimiento"),
    ]


def _text(value: Any) -> str:
    return _pdf_text(_fmt(value) if value is None or isinstance(value, (int, float)) else value)


def _item_value(item: dict[str, Any]) -> str:
    value = item.get("value_text")
    if value is None or not str(value).strip():
        if item.get("value_numeric") is not None:
            value = _fmt(item.get("value_numeric"))
        else:
            return "—"
    return str(value)


def _location(item: dict[str, Any]) -> str:
    parts: list[str] = []
    if item.get("page"):
        parts.append(f"Página {item['page']}")
    if item.get("location"):
        parts.append(str(item["location"]))
    return " · ".join(parts) or "—"


def _review_text(item: dict[str, Any]) -> str:
    flags: list[str] = []
    if item.get("review_required"):
        flags.append("Requiere revisión")
    if item.get("matched") is False:
        flags.append("No reconocido")
    if item.get("unit_compatible") is False:
        flags.append("Unidad incompatible")
    issues = "; ".join(item.get("issues") or [])
    return " · ".join(flags + ([issues] if issues else [])) or "—"


def _document_rows(extraction) -> list[tuple[str, str]]:
    document = extraction.document_json or {}
    return [
        ("Archivo", extraction.filename),
        ("Tipo de archivo", extraction.file_type),
        ("Páginas / hojas", str(document.get("pages", "—"))),
        ("Tablas detectadas", str(document.get("tables", "—"))),
        ("Estructura reconocida", str(document.get("layout", "—"))),
        ("OCR utilizado", "Sí" + (f" ({document.get('ocr_engine')})" if document.get("ocr_engine") else "") if extraction.ocr_used else "No"),
        ("Proveedor de extracción", extraction.provider),
        ("Confianza global", f"{float(extraction.confidence or 0):.1%}"),
        ("Estado", extraction.status),
        ("Fecha de análisis", extraction.created_at.strftime("%d/%m/%Y %H:%M") if extraction.created_at else "—"),
    ]


def _metadata_rows(extraction) -> list[tuple[str, str]]:
    metadata = extraction.metadata_json or {}
    return [
        ("Código de muestra", metadata.get("sample_code") or "—"),
        ("Informe", metadata.get("report_name") or "—"),
        ("Número de informe", metadata.get("report_number") or "—"),
        ("Laboratorio", metadata.get("laboratory") or "—"),
        ("Solicitante", metadata.get("applicant") or "—"),
        ("Proyecto", metadata.get("project") or "—"),
        ("Tipo de muestra", metadata.get("sample_type") or "—"),
        ("Procedencia", metadata.get("sample_origin") or "—"),
        ("Fecha de muestreo", metadata.get("sample_date") or "—"),
        ("Hora de muestreo", metadata.get("sampling_time") or "—"),
        ("Fecha de recepción", metadata.get("received_date") or "—"),
        ("Fecha de análisis", metadata.get("analysis_date") or "—"),
        ("Fecha de emisión", metadata.get("report_date") or "—"),
        ("Documento de consulta", metadata.get("reference_document") or "—"),
        ("Responsable", metadata.get("responsible") or "—"),
        ("Matriz", metadata.get("matrix") or "—"),
        ("Observaciones", metadata.get("notes") or "—"),
    ]


def _technical_observations(extraction, analyses: list[Any]) -> list[str]:
    observations: list[str] = []
    stats = extraction.stats_json or {}
    if extraction.ocr_used:
        observations.append("El documento se procesó con OCR; verifique nombres, unidades y decimales.")
    if stats.get("duplicates_removed"):
        observations.append(
            f"Se eliminaron {stats['duplicates_removed']} duplicado(s) idénticos localizados en otra página o tabla."
        )
    if stats.get("conflicts"):
        observations.append(
            f"Se conservaron {stats['conflicts']} posible(s) conflicto(s) de valores para un mismo parámetro y muestra."
        )
    if stats.get("unrecognized"):
        observations.append(
            f"{stats['unrecognized']} resultado(s) no se reconocieron en el catálogo; se conserva el texto original."
        )
    observations.extend(str(warning) for warning in (extraction.warnings_json or []))
    for analysis in analyses:
        if analysis.notes:
            observations.append(f"{analysis.normative_label}: {analysis.notes}")
    return list(dict.fromkeys(observation for observation in observations if observation))[:120]


def _conclusions(extraction, reports: list[Any], analyses: list[Any]) -> list[str]:
    conclusions: list[str] = []
    if not analyses:
        conclusions.append(
            "No se ejecutó la comparación normativa. Seleccione una norma y confirme el análisis para obtener el cumplimiento."
        )
        return conclusions
    for analysis in analyses:
        sample = getattr(analysis.report, "sample_code", None) or "muestra"
        label = analysis.normative_label or "normativa"
        if analysis.subcategory_label:
            label += f" · {analysis.subcategory_label}"
        if analysis.non_compliant:
            conclusions.append(
                f"{sample}: {analysis.non_compliant} parámetro(s) NO CUMPLEN con {label}. "
                f"Cumplimiento sobre parámetros evaluables: {analysis.compliance_percentage:.2f}%."
            )
        elif analysis.compliant:
            conclusions.append(
                f"{sample}: todos los parámetros evaluables ({analysis.compliant}) CUMPLEN con {label}. "
                f"Cumplimiento sobre parámetros evaluables: {analysis.compliance_percentage:.2f}%."
            )
        else:
            conclusions.append(
                f"{sample}: no hubo parámetros evaluables frente a {label}; revise unidades, bases y datos faltantes."
            )
        if analysis.not_evaluable:
            conclusions.append(
                f"{sample}: {analysis.not_evaluable} parámetro(s) quedaron NO EVALUABLES y requieren revisión."
            )
        if analysis.not_found:
            conclusions.append(
                f"{sample}: {analysis.not_found} parámetro(s) aplicables no se encontraron en el informe y "
                "se muestran sin resultado de laboratorio; no se les asignó ningún valor ni se "
                "consideraron conformes."
            )
    conclusions.append(
        "Conclusión preliminar generada automáticamente. No sustituye la interpretación de un profesional "
        "competente ni la verificación de la cadena de custodia y del informe original."
    )
    return conclusions


def _status_items(analysis, status: str) -> list[Any]:
    return [result for result in analysis.results if result.status == status]


def _summary_table(rows: Iterable[tuple[str, str]], styles) -> Table:
    data = [
        [
            Paragraph(f"<b>{_pdf_text(label)}</b>", styles["small"]),
            Paragraph(_pdf_text(value), styles["small"]),
        ]
        for label, value in rows
    ]
    table = Table(data, colWidths=[5.0 * cm, 21.5 * cm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), LIGHT_BLUE),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _extraction_table(extraction, styles, standardized: bool) -> Table:
    if standardized:
        headers = ["N°", "Parámetro original", "Parámetro estandarizado", "Valor", "Unidad", "Confianza", "Ubicación", "Revisión / observaciones"]
    else:
        headers = ["N°", "Parámetro original", "Valor original", "Unidad original", "Página", "Ubicación", "Método", "Observaciones"]
    data = [[Paragraph(f"<b>{header}</b>", styles["cell_bold"]) for header in headers]]
    for index, item in enumerate(extraction.items_json or [], start=1):
        if standardized:
            data.append(
                [
                    Paragraph(str(index), styles["cell"]),
                    Paragraph(_pdf_text(item.get("raw_parameter") or "—"), styles["cell"]),
                    Paragraph(_pdf_text(item.get("parameter_name") or "—"), styles["cell"]),
                    Paragraph(_text(_item_value(item)), styles["cell"]),
                    Paragraph(_pdf_text(item.get("unit") or item.get("unit_raw") or "—"), styles["cell"]),
                    Paragraph(f"{float(item.get('confidence') or 0):.0%}", styles["cell"]),
                    Paragraph(_pdf_text(_location(item)), styles["cell"]),
                    Paragraph(_pdf_text(_review_text(item)), styles["cell"]),
                ]
            )
        else:
            data.append(
                [
                    Paragraph(str(index), styles["cell"]),
                    Paragraph(_pdf_text(item.get("raw_parameter") or "—"), styles["cell"]),
                    Paragraph(_pdf_text(_item_value(item)), styles["cell"]),
                    Paragraph(_pdf_text(item.get("unit_raw") or item.get("unit") or "—"), styles["cell"]),
                    Paragraph(str(item.get("page") or "—"), styles["cell"]),
                    Paragraph(_pdf_text(item.get("location") or "—"), styles["cell"]),
                    Paragraph(_pdf_text(item.get("method") or "—"), styles["cell"]),
                    Paragraph(_pdf_text(_review_text(item)), styles["cell"]),
                ]
            )
    widths = (
        [0.7 * cm, 4.1 * cm, 4.0 * cm, 2.2 * cm, 1.7 * cm, 1.5 * cm, 4.7 * cm, 7.8 * cm]
        if standardized
        else [0.7 * cm, 4.5 * cm, 2.4 * cm, 2.0 * cm, 1.2 * cm, 5.6 * cm, 3.8 * cm, 6.5 * cm]
    )
    table = Table(data, repeatRows=1, colWidths=widths, hAlign="LEFT")
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), DARK_BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    for row_index in range(1, len(data)):
        if row_index % 2 == 0:
            commands.append(("BACKGROUND", (0, row_index), (-1, row_index), colors.HexColor("#fbfcfd")))
    table.setStyle(TableStyle(commands))
    return table


def _analysis_tables(analysis, styles) -> list[Any]:
    story: list[Any] = []
    report = analysis.report
    story.append(
        Paragraph(
            f"Comparación normativa · {_pdf_text(report.sample_code)} · {_pdf_text(analysis.normative_label)}",
            styles["section"],
        )
    )
    metrics = _summary_metrics(analysis)
    metric_table = Table(
        [
            [Paragraph(f"<b>{_pdf_text(label)}</b>", styles["metric_label"]) for _, label in metrics],
            [Paragraph(_pdf_text(value), styles["metric"]) for value, _ in metrics],
        ],
        colWidths=[3.3 * cm] * len(metrics),
        hAlign="LEFT",
    )
    metric_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT_BLUE),
                ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.extend([metric_table, Spacer(1, 0.25 * cm)])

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
    data = [[Paragraph(f"<b>{header}</b>", styles["cell_bold"]) for header in headers]]
    for number, result in enumerate(analysis.results, start=1):
        data.append(
            [
                Paragraph(str(number), styles["cell"]),
                Paragraph(_pdf_text(_norm_parameter_name(result)), styles["cell"]),
                Paragraph(_pdf_text(result.result_text if result.result_text is not None else _fmt(result.result_value)), styles["cell"]),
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
        colWidths=[1.0 * cm, 4.0 * cm, 2.2 * cm, 1.8 * cm, 3.2 * cm, 3.4 * cm, 4.0 * cm, 6.9 * cm],
        hAlign="LEFT",
    )
    commands = [
        ("BACKGROUND", (0, 0), (-1, 0), DARK_BLUE),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]
    for row_index, result in enumerate(analysis.results, start=1):
        color = STATUS_COLORS.get(result.status)
        if color is not None:
            commands.append(("BACKGROUND", (5, row_index), (5, row_index), color))
        if row_index % 2 == 0:
            commands.append(("BACKGROUND", (0, row_index), (4, row_index), colors.HexColor("#fbfcfd")))
            commands.append(("BACKGROUND", (6, row_index), (7, row_index), colors.HexColor("#fbfcfd")))
    table.setStyle(TableStyle(commands))
    story.append(table)

    for status, title in (
        ("CUMPLE", "Parámetros que cumplen"),
        ("NO CUMPLE", "Parámetros que no cumplen"),
        ("NO EVALUABLE", "Parámetros no evaluables"),
        ("NO SE ENCUENTRA EN EL INFORME", "Parámetros no encontrados en el informe"),
    ):
        results = _status_items(analysis, status)
        story.append(Paragraph(title, styles["section"]))
        if results:
            for result in results:
                story.append(
                    Paragraph(
                        f"• {_pdf_text(result.parameter_name)}: "
                        f"{_pdf_text(result.result_text if result.result_text is not None else _fmt(result.result_value))} "
                        f"{_pdf_text(result.unit or '')} — {_pdf_text(result.observation or result.status)}",
                        styles["body"],
                    )
                )
        else:
            story.append(Paragraph("Sin registros en esta categoría.", styles["small"]))
    story.append(Spacer(1, 0.3 * cm))
    return story


def export_ai_pdf(extraction, reports: list[Any], analyses: list[Any], path: str | Path) -> Path:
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
        title=f"{settings.app_name} - Análisis inteligente - {extraction.filename}",
        author=settings.app_name,
    )
    story: list[Any] = [
        Paragraph(_pdf_text(settings.app_name), styles["title"]),
        Paragraph("Análisis inteligente de informes de laboratorio", styles["subtitle"]),
        Paragraph("Información del documento", styles["section"]),
        _summary_table(_document_rows(extraction), styles),
        Spacer(1, 0.3 * cm),
        Paragraph("Metadatos reconocidos", styles["section"]),
        _summary_table(_metadata_rows(extraction), styles),
        Spacer(1, 0.3 * cm),
        Paragraph("Resultados extraídos (texto original)", styles["section"]),
        _extraction_table(extraction, styles, standardized=False),
        PageBreak(),
        Paragraph("Resultados estandarizados y validados", styles["section"]),
        _extraction_table(extraction, styles, standardized=True),
        Spacer(1, 0.4 * cm),
    ]

    if analyses:
        story.append(Paragraph("Comparación normativa", styles["section"]))
        for analysis in analyses:
            story.extend(_analysis_tables(analysis, styles))
            if analysis is not analyses[-1]:
                story.append(PageBreak())
    else:
        story.append(
            Paragraph(
                "No se ejecutó la comparación normativa para esta extracción. "
                "Puede confirmar el análisis seleccionando una norma y una categoría.",
                styles["body"],
            )
        )

    story.append(Paragraph("Observaciones técnicas", styles["section"]))
    observations = _technical_observations(extraction, analyses)
    if observations:
        for observation in observations:
            story.append(Paragraph(f"• {_pdf_text(observation)}", styles["body"]))
    else:
        story.append(Paragraph("Sin observaciones técnicas adicionales.", styles["small"]))

    story.append(Paragraph("Conclusiones preliminares", styles["section"]))
    for conclusion in _conclusions(extraction, reports, analyses):
        story.append(Paragraph(f"• {_pdf_text(conclusion)}", styles["body"]))

    story.append(Spacer(1, 0.4 * cm))
    story.append(
        Paragraph(
            "Trazabilidad: la IA sólo estructura y estandariza la información del documento. "
            "Los límites y la evaluación numérica provienen de la base normativa verificada de "
            f"{_pdf_text(settings.app_name)}. Ningún valor ausente fue inventado. "
            "Las filas marcadas para revisión deben verificarse contra el informe original.",
            styles["small"],
        )
    )
    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    return path


# ---------------------------------------------------------------------------
# Excel
# ---------------------------------------------------------------------------
def _excel_header(sheet, headers: list[str]) -> None:
    sheet.append(headers)
    _style_header(sheet, 1, len(headers))


def _excel_border_row(sheet, row: int, columns: int) -> None:
    for column in range(1, columns + 1):
        cell = sheet.cell(row=row, column=column)
        cell.border = _EXCEL_BORDER
        cell.alignment = Alignment(vertical="top", wrap_text=True)


_COMPARISON_HEADERS = [
    "N.°",
    "Parámetro normativo",
    "Resultado del informe",
    "Unidad",
    "Límite normativo",
    "Estado",
    "Referencia normativa",
    "Observaciones",
]


def _write_comparison_sheet(sheet, analysis) -> None:
    _excel_header(sheet, _COMPARISON_HEADERS)
    if analysis is None:
        _set_widths(sheet, [6, 32, 18, 14, 26, 28, 26, 50])
        return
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
        for column in range(1, len(_COMPARISON_HEADERS) + 1):
            cell = sheet.cell(row=row_index, column=column)
            cell.border = _EXCEL_BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            if fill:
                cell.fill = PatternFill("solid", fgColor=fill)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:H{sheet.max_row}"
    _set_widths(sheet, [6, 32, 18, 14, 26, 28, 26, 50])


def export_ai_excel(extraction, reports: list[Any], analyses: list[Any], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook = Workbook()

    summary = workbook.active
    summary.title = "Resumen"
    summary.sheet_view.showGridLines = False
    summary["A1"] = settings.app_name
    summary["A1"].font = Font(size=18, bold=True, color="0A3D91")
    summary["A2"] = "Análisis inteligente de informes de laboratorio"
    summary["A2"].font = Font(size=11, color="6C757D")
    summary.merge_cells("A1:D1")
    summary.merge_cells("A2:D2")

    row = 4
    for section_title, rows in (
        ("Información del documento", _document_rows(extraction)),
        ("Metadatos reconocidos", _metadata_rows(extraction)),
    ):
        summary.cell(row=row, column=1, value=section_title).font = Font(bold=True, size=12, color="0A3D91")
        row += 1
        for label, value in rows:
            summary.cell(row=row, column=1, value=label).font = Font(bold=True)
            summary.cell(row=row, column=1).fill = _SUBHEADER_FILL
            summary.cell(row=row, column=2, value=value)
            summary.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
            _excel_border_row(summary, row, 4)
            row += 1
        row += 1

    summary.cell(row=row, column=1, value="Resumen de la extracción").font = Font(bold=True, size=12, color="0A3D91")
    row += 1
    stats = extraction.stats_json or {}
    for label, value in (
        ("Resultados totales", stats.get("total_items", 0)),
        ("Reconocidos", stats.get("recognized", 0)),
        ("No reconocidos", stats.get("unrecognized", 0)),
        ("Requieren revisión", stats.get("needs_review", 0)),
        ("Duplicados eliminados", stats.get("duplicates_removed", 0)),
        ("Conflictos conservados", stats.get("conflicts", 0)),
        ("Confianza promedio", f"{float(stats.get('average_confidence') or 0):.1%}"),
        ("Confianza global", f"{float(extraction.confidence or 0):.1%}"),
    ):
        summary.cell(row=row, column=1, value=label).font = Font(bold=True)
        summary.cell(row=row, column=1).fill = _SUBHEADER_FILL
        summary.cell(row=row, column=2, value=value)
        summary.merge_cells(start_row=row, start_column=2, end_row=row, end_column=4)
        _excel_border_row(summary, row, 4)
        row += 1
    row += 1

    if analyses:
        summary.cell(row=row, column=1, value="Resumen de cumplimiento").font = Font(bold=True, size=12, color="0A3D91")
        row += 1
        for analysis in analyses:
            summary.cell(row=row, column=1, value=f"{analysis.report.sample_code} · {analysis.normative_label}").font = Font(bold=True)
            row += 1
            for label, value in (
                ("Parámetros aplicables", analysis.total_applicable),
                ("Parámetros informados", analysis.found),
                ("No se encuentra en el informe", analysis.not_found),
                ("Parámetros evaluados", analysis.total_evaluated),
                ("Cumple", analysis.compliant),
                ("No cumple", analysis.non_compliant),
                ("No evaluable", analysis.not_evaluable),
                ("% cumplimiento", f"{analysis.compliance_percentage:.2f}%"),
                ("Subcategoría", analysis.subcategory_label or "Toda la norma"),
            ):
                summary.cell(row=row, column=1, value=label)
                summary.cell(row=row, column=2, value=value)
                _excel_border_row(summary, row, 2)
                row += 1
            row += 1

    summary.cell(row=row, column=1, value="Conclusiones preliminares").font = Font(bold=True, size=12, color="0A3D91")
    row += 1
    for conclusion in _conclusions(extraction, reports, analyses):
        summary.cell(row=row, column=1, value=conclusion).alignment = Alignment(wrap_text=True, vertical="top")
        summary.merge_cells(start_row=row, start_column=1, end_row=row + 1, end_column=4)
        row += 2
    _set_widths(summary, [30, 26, 18, 18])

    # Hoja Extracción
    extraction_sheet = workbook.create_sheet("Extracción")
    headers = [
        "N°",
        "Parámetro original",
        "Valor original",
        "Unidad original",
        "Página",
        "Ubicación",
        "Método",
        "Límite de detección",
        "Observaciones",
    ]
    _excel_header(extraction_sheet, headers)
    for index, item in enumerate(extraction.items_json or [], start=1):
        extraction_sheet.append(
            [
                index,
                item.get("raw_parameter") or "",
                _item_value(item),
                item.get("unit_raw") or item.get("unit") or "",
                item.get("page") or "",
                item.get("location") or "",
                item.get("method") or "",
                item.get("detection_limit") or "",
                _review_text(item),
            ]
        )
        _excel_border_row(extraction_sheet, extraction_sheet.max_row, len(headers))
    extraction_sheet.freeze_panes = "A2"
    extraction_sheet.auto_filter.ref = f"A1:I{extraction_sheet.max_row}"
    _set_widths(extraction_sheet, [5, 34, 16, 16, 8, 34, 26, 16, 48])

    # Hoja Estandarizado
    standardized = workbook.create_sheet("Estandarizado")
    headers = [
        "N°",
        "Parámetro original",
        "Parámetro estandarizado",
        "Clave",
        "Valor",
        "Unidad",
        "Base",
        "Calificador",
        "Confianza",
        "Página",
        "Ubicación",
        "Revisión",
        "Observaciones",
    ]
    _excel_header(standardized, headers)
    for index, item in enumerate(extraction.items_json or [], start=1):
        standardized.append(
            [
                index,
                item.get("raw_parameter") or "",
                item.get("parameter_name") or "",
                item.get("parameter_key") or "",
                _item_value(item),
                item.get("unit") or "",
                item.get("basis") or "",
                item.get("qualifier") or "",
                float(item.get("confidence") or 0),
                item.get("page") or "",
                item.get("location") or "",
                "Sí" if item.get("review_required") else "No",
                "; ".join(item.get("issues") or []),
            ]
        )
        row_index = standardized.max_row
        _excel_border_row(standardized, row_index, len(headers))
        standardized.cell(row=row_index, column=9).number_format = "0%"
    standardized.freeze_panes = "A2"
    standardized.auto_filter.ref = f"A1:M{standardized.max_row}"
    _set_widths(standardized, [5, 32, 32, 24, 14, 14, 10, 10, 10, 8, 32, 10, 48])

    # Hoja Comparativo: una hoja por muestra para no mezclar resultados y
    # mantener exactamente las ocho columnas del reporte técnico.
    used_names: set[str] = {"Resumen", "Extracción", "Estandarizado", "Trazabilidad"}
    if analyses:
        for analysis in analyses:
            comparison = workbook.create_sheet(
                _safe_sheet_name(
                    f"Comparativo {analysis.report.sample_code}",
                    used_names,
                    f"Comparativo {analysis.id}",
                )
            )
            _write_comparison_sheet(comparison, analysis)
    else:
        comparison = workbook.create_sheet("Comparativo")
        _write_comparison_sheet(comparison, None)

    # Hoja Trazabilidad
    trace = workbook.create_sheet("Trazabilidad")
    trace.sheet_view.showGridLines = False
    _excel_header(trace, ["Campo", "Valor"])
    trace_rows = [
        ("Aplicación", f"{settings.app_name} v{settings.app_version}"),
        ("Archivo", extraction.filename),
        ("Identificador de extracción", extraction.id),
        ("Proveedor", extraction.provider),
        ("OCR utilizado", "Sí" if extraction.ocr_used else "No"),
        ("Confianza global", f"{float(extraction.confidence or 0):.1%}"),
        ("Estado", extraction.status),
        ("Informes generados", ", ".join(str(report.id) for report in reports) or "—"),
        ("Análisis generados", ", ".join(str(analysis.id) for analysis in analyses) or "—"),
        ("Generado", datetime.now().strftime("%d/%m/%Y %H:%M:%S")),
        ("Sugerencias", json.dumps(extraction.suggestions_json or {}, ensure_ascii=False, indent=2)),
        ("Advertencia", "Los parámetros ausentes del informe se muestran como «NO SE ENCUENTRA EN EL INFORME» sin valor asignado. Los valores NO EVALUABLE y las filas marcadas para revisión requieren verificación humana."),
    ]
    for label, value in trace_rows:
        trace.append([label, value])
        trace.cell(row=trace.max_row, column=1).font = Font(bold=True)
        _excel_border_row(trace, trace.max_row, 2)
    _set_widths(trace, [30, 100])

    workbook.save(path)
    return path
