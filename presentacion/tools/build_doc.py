"""Genera el documento técnico complementario de AQUA NORM (DOCX)."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "diagramas"
OUT = ROOT / "AQUA_NORM_documento_tecnico.docx"

NAVY = RGBColor(0x0B, 0x25, 0x45)
INK = RGBColor(0x10, 0x2A, 0x43)
MUTED = RGBColor(0x52, 0x60, 0x6D)
FRONT = RGBColor(0x0B, 0x6F, 0xA4)
API = RGBColor(0x33, 0x4E, 0x68)
IA = RGBColor(0x0E, 0x7C, 0x86)
DOC = RGBColor(0x5B, 0x4B, 0x8A)
CMP = RGBColor(0x1F, 0x4E, 0x79)
REP = RGBColor(0x2E, 0x7D, 0x32)
DATA = RGBColor(0x8A, 0x5A, 0x00)
AMBER = RGBColor(0xB2, 0x6A, 0x00)
RED = RGBColor(0xB3, 0x26, 0x1E)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT = "Segoe UI"
CONTENT_W = Cm(16.6)
LAND_W = Cm(24.6)
FIG = 1


# ---------------------------------------------------------------------------
# utilidades de formato
# ---------------------------------------------------------------------------
def shade(cell, hex_color: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc_pr.append(shd)


def cell_text(cell, value, size=8.8, color=INK, bold=False):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(1.2)
    p.paragraph_format.space_after = Pt(1.2)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run(str(value))
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color


def table(doc, headers, rows, widths=None, size=8.8, header_size=8.8, zebra=True, keep=True):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    # La fila de encabezado se repite si la tabla llega a ocupar dos páginas.
    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:tblHeader"))
    for j, head in enumerate(headers):
        cell = t.rows[0].cells[j]
        shade(cell, "0B2545")
        cell_text(cell, head, size=header_size, color=WHITE, bold=True)
        if widths:
            cell.width = Cm(widths[j])
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for j, value in enumerate(row):
            if widths:
                cells[j].width = Cm(widths[j])
            cell_text(cells[j], value, size=size)
            if zebra and i % 2 == 1:
                shade(cells[j], "F4F7FA")
    # Ninguna fila se parte entre páginas; las tablas cortas se mantienen unidas.
    for row in t.rows:
        tr_pr = row._tr.get_or_add_trPr()
        cant = OxmlElement("w:cantSplit")
        tr_pr.append(cant)
    if keep:
        for row in t.rows[:-1]:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def para(doc, value, size=10.5, color=INK, bold=False, italic=False,
         align=WD_ALIGN_PARAGRAPH.JUSTIFY, after=6, before=0, spacing=1.12):
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.line_spacing = spacing
    run = p.add_run(value)
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    return p


def rich(doc, parts, size=10.5, after=6, bullet=False, spacing=1.12):
    """Párrafo con tramos (texto, negrita)."""
    p = doc.add_paragraph(style="List Bullet" if bullet else None)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.line_spacing = spacing
    for text, bold in parts:
        run = p.add_run(text)
        run.font.name = FONT
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = INK
    return p


def bullets(doc, items, size=10.2):
    """Lista alternada: etiqueta en negrita seguida de su texto, o cadena simple."""
    i = 0
    while i < len(items):
        item = items[i]
        if isinstance(item, str):
            p = doc.add_paragraph(item, style="List Bullet")
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.1
            for run in p.runs:
                run.font.name = FONT
                run.font.size = Pt(size)
                run.font.color.rgb = INK
            i += 1
            continue
        label = str(item[0])
        body = items[i + 1] if i + 1 < len(items) and isinstance(items[i + 1], str) else ""
        p = doc.add_paragraph(style="List Bullet")
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.1
        r1 = p.add_run(label)
        r1.font.name = FONT
        r1.font.size = Pt(size)
        r1.font.bold = True
        r1.font.color.rgb = INK
        if body:
            r2 = p.add_run(body)
            r2.font.name = FONT
            r2.font.size = Pt(size)
            r2.font.color.rgb = INK
        i += 2 if body else 1


def h1(doc, number, title, color=NAVY, new_page=False):
    p = doc.add_heading(f"{number}. {title}", level=1)
    for run in p.runs:
        run.font.name = FONT
        run.font.size = Pt(17)
        run.font.color.rgb = color
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    if new_page:
        p.paragraph_format.page_break_before = True
    return p


def h2(doc, number, title, color=INK):
    text_value = f"{number}  {title}" if number else title
    p = doc.add_heading(text_value, level=2)
    for run in p.runs:
        run.font.name = FONT
        run.font.size = Pt(12)
        run.font.color.rgb = color
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    return p


def figure(doc, image, caption, width=CONTENT_W):
    global FIG
    doc.add_picture(str(IMG / image), width=width)
    doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.paragraphs[-1].paragraph_format.space_before = Pt(4)
    doc.paragraphs[-1].paragraph_format.space_after = Pt(2)
    doc.paragraphs[-1].paragraph_format.keep_with_next = True
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10)
    run = p.add_run(f"Figura {FIG} · {caption}")
    run.font.name = FONT
    run.font.size = Pt(8.5)
    run.font.italic = True
    run.font.color.rgb = MUTED
    FIG += 1
    return p


def new_section(doc, landscape=False):
    """Crea una sección nueva con la orientación pedida, heredando encabezado y pie."""
    section = doc.add_section(WD_SECTION.NEW_PAGE)
    if landscape:
        section.orientation = WD_ORIENT.LANDSCAPE
        section.page_width = Cm(29.7)
        section.page_height = Cm(21)
        section.top_margin = Cm(1.9)
        section.bottom_margin = Cm(1.7)
    else:
        section.orientation = WD_ORIENT.PORTRAIT
        section.page_width = Cm(21)
        section.page_height = Cm(29.7)
        section.top_margin = Cm(2.1)
        section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(0.9)
    return section


def note(doc, title, body, color="F4F7FA", accent="1F4E79"):
    t = doc.add_table(rows=1, cols=1)
    t.autofit = False
    cell = t.rows[0].cells[0]
    cell.width = CONTENT_W
    shade(cell, color)
    cell.text = ""
    p1 = cell.paragraphs[0]
    p1.paragraph_format.space_before = Pt(5)
    p1.paragraph_format.space_after = Pt(1)
    r = p1.add_run(title.upper())
    r.font.name = FONT
    r.font.size = Pt(8.6)
    r.font.bold = True
    r.font.color.rgb = RGBColor.from_string(accent)
    p2 = cell.add_paragraph()
    p2.paragraph_format.space_after = Pt(5)
    p2.paragraph_format.line_spacing = 1.1
    r2 = p2.add_run(body)
    r2.font.name = FONT
    r2.font.size = Pt(9.8)
    r2.font.color.rgb = INK
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def hrule(doc, color="D5DEE7", size=8):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    p_pr = p._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color)
    borders.append(bottom)
    p_pr.append(borders)


def page_break(doc):
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def field(paragraph, code):
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = code
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_text = OxmlElement("w:t")
    fld_text.text = "1"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_text)
    run._r.append(fld_end)
    return run


# ---------------------------------------------------------------------------
# documento
# ---------------------------------------------------------------------------
def setup(doc):
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.1)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)

    normal = doc.styles["Normal"]
    normal.font.name = FONT
    normal.font.size = Pt(10.5)
    normal.font.color.rgb = INK
    normal.paragraph_format.line_spacing = 1.12
    normal.paragraph_format.space_after = Pt(6)

    header = section.header.paragraphs[0]
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = header.add_run("AQUA NORM · Documento técnico complementario")
    run.font.name = FONT
    run.font.size = Pt(8)
    run.font.color.rgb = MUTED

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = footer.add_run("AQUA NORM · Análisis técnico del software · ")
    r1.font.name = FONT
    r1.font.size = Pt(8)
    r1.font.color.rgb = MUTED
    r2 = footer.add_run("página ")
    r2.font.name = FONT
    r2.font.size = Pt(8)
    r2.font.color.rgb = MUTED
    page = field(footer, "PAGE")
    page.font.size = Pt(8)
    page.font.color.rgb = MUTED
    page.font.name = FONT


def cover(doc):
    for _ in range(3):
        doc.add_paragraph()
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("ANÁLISIS TÉCNICO DEL SOFTWARE")
    run.font.name = FONT
    run.font.size = Pt(10.5)
    run.font.bold = True
    run.font.color.rgb = FRONT

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    run = p.add_run("AQUA NORM")
    run.font.name = FONT
    run.font.size = Pt(44)
    run.font.bold = True
    run.font.color.rgb = NAVY

    t = doc.add_table(rows=1, cols=1)
    t.autofit = False
    cell = t.rows[0].cells[0]
    cell.width = Cm(4.2)
    shade(cell, "0B6FA4")
    cell.paragraphs[0].paragraph_format.space_after = Pt(0)
    cell.paragraphs[0].paragraph_format.line_spacing = Pt(4)
    cell.paragraphs[0].add_run("").font.size = Pt(2)
    doc.add_paragraph().paragraph_format.space_after = Pt(10)

    para(doc, "Documento técnico complementario", size=20, color=INK, bold=True,
         align=WD_ALIGN_PARAGRAPH.LEFT, after=2)
    para(doc, "Arquitectura, módulos, métodos y diagramas", size=14, color=MUTED,
         align=WD_ALIGN_PARAGRAPH.LEFT, after=18)

    para(doc,
         "Cómo funciona AQUA NORM por dentro: recorrido de un informe de laboratorio "
         "desde el archivo original hasta el estado de cumplimiento, con revisión humana "
         "y trazabilidad completa.",
         size=11, color=INK, align=WD_ALIGN_PARAGRAPH.LEFT, after=14)

    hrule(doc, "0B6FA4", 12)

    para(doc, "Normas implementadas", size=9.5, color=MUTED, bold=True,
         align=WD_ALIGN_PARAGRAPH.LEFT, after=2)
    para(doc, "D.S. N.° 031-2010-SA — Reglamento de la Calidad del Agua para Consumo Humano\n"
              "D.S. N.° 004-2017-MINAM — Estándares de Calidad Ambiental (ECA) para Agua",
         size=10.2, color=INK, align=WD_ALIGN_PARAGRAPH.LEFT, after=16)

    para(doc, "Base documental", size=9.5, color=MUTED, bold=True,
         align=WD_ALIGN_PARAGRAPH.LEFT, after=2)
    para(doc, "Código fuente del backend y del frontend · suite de pruebas (109 aprobadas, 1 omitida) · "
              "INFORME_RECONOCIMIENTO_IA.md · diez diagramas técnicos A–J",
         size=10.2, color=INK, align=WD_ALIGN_PARAGRAPH.LEFT, after=26)

    para(doc, "Noviembre 2026", size=10, color=MUTED, align=WD_ALIGN_PARAGRAPH.LEFT, after=0)
    page_break(doc)


def toc(doc):
    # Título sin estilo de encabezado para que el índice no se referencie a sí mismo.
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run("Contenido")
    run.font.name = FONT
    run.font.size = Pt(17)
    run.font.bold = True
    run.font.color.rgb = NAVY

    para(doc, "Índice generado automáticamente a partir de los títulos. En Word se actualiza con "
              "Referencias → Actualizar tabla.",
         size=8.6, color=MUTED, italic=True, after=10)

    paragraph = doc.add_paragraph()
    run = paragraph.add_run()
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_sep)
    run._r.append(fld_end)


def label(doc, text):
    """Subtítulo interno de un bloque de diagrama: no entra en el índice."""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(11)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    run.font.name = FONT
    run.font.size = Pt(11)
    run.font.bold = True
    run.font.color.rgb = NAVY
    return p


def diagram_block(doc, number, title, color, image, caption,
                  what, function, components, relations, io):
    new_section(doc, landscape=True)
    h1(doc, number, title, color)
    figure(doc, image, caption, width=LAND_W)
    new_section(doc)
    label(doc, "Qué representa")
    para(doc, what)
    label(doc, "Función dentro del software")
    para(doc, function)
    label(doc, "Componentes que intervienen")
    bullets(doc, components)
    label(doc, "Relaciones con otros módulos")
    para(doc, relations)
    label(doc, "Información de entrada y de salida")
    bullets(doc, io)


def main():
    doc = Document()
    setup(doc)
    doc.core_properties.title = "AQUA NORM · Documento técnico complementario"
    doc.core_properties.author = "Análisis técnico AQUA NORM"
    doc.core_properties.subject = "Arquitectura, módulos, métodos y diagramas"
    cover(doc)
    toc(doc)

    # ------------------------------------------------------------------ 1
    h1(doc, 1, "Alcance, fuentes y método", new_page=True)
    para(doc,
         "Este documento complementa la presentación de dieciocho diapositivas y explica, con mayor "
         "detalle, la arquitectura y el funcionamiento interno de AQUA NORM. No es un manual de usuario "
         "ni un documento comercial: describe lo que el sistema hace realmente, con qué componentes y "
         "con qué evidencia. Cada afirmación se apoya en el código del backend y del frontend o en "
         "pruebas ejecutadas sobre documentos reales.")
    para(doc,
         "El software recibe informes de laboratorio de agua en PDF, Excel, CSV o imágenes, extrae los "
         "parámetros con apoyo de OCR, permite revisarlos y los compara contra dos normas peruanas. El "
         "resultado es una tabla por parámetro con su estado, el límite aplicado y la trazabilidad de la "
         "extracción.")

    h2(doc, "1.1", "Fuentes de evidencia")
    table(doc,
          ["Fuente", "Qué aporta", "Uso en este documento"],
          [("Backend (FastAPI, servicios, modelos)", "Routers, esquemas, servicios de dominio, motor de IA, comparador e informes.", "Arquitectura, componentes, métodos y reglas."),
           ("Frontend (SPA)", "11 vistas, app.js y api.js: navegación, llamadas y descargas.", "Capa de presentación y frontera HTTP."),
           ("Catálogo normativo JSON", "180 parámetros, 146 alias y 809 límites (125 del D.S. 031 y 684 del D.S. 004).", "Algoritmo de comparación y cobertura."),
           ("Suite de pruebas", "109 pruebas aprobadas y 1 omitida; compileall y node --check correctos.", "Verificación de lo afirmado."),
           ("INFORME_RECONOCIMIENTO_IA.md", "Resultados de extracción sobre UNI, LIM, INACAL y un escaneo de 20 páginas.", "Evidencia del procesamiento real.")],
          widths=[5.6, 6.2, 4.8])

    h2(doc, "1.2", "Regla de honestidad técnica")
    para(doc,
         "El documento separa de forma explícita tres categorías: lo implementado y verificado, lo que "
         "existe pero está desactivado por configuración y lo que constituye una propuesta de mejora. "
         "Ningún componente previsto se presenta como funcionalidad existente. Esta distinción es "
         "especialmente importante en el módulo de inteligencia artificial, donde varias capacidades "
         "están disponibles pero apagadas por defecto.")

    h2(doc, "1.3", "Cifras de referencia")
    table(doc,
          ["Indicador", "Valor", "Indicador", "Valor"],
          [("Líneas del backend", "17 360", "Endpoints REST", "76 en 10 routers"),
           ("Funciones", "457", "Tablas del modelo", "13"),
           ("Clases", "79", "Parámetros canónicos", "180"),
           ("Límites normativos", "809", "Alias registrados", "146"),
           ("Subcategorías", "21 (4 + 17)", "Pruebas", "109 aprobadas, 1 omitida")],
          widths=[4.4, 3.6, 4.4, 4.2])

    # ------------------------------------------------------------------ 2
    h1(doc, 2, "Problema y respuesta del sistema", AMBER)
    para(doc,
         "Los informes de laboratorio llegan en formatos distintos y con estructuras distintas: PDF "
         "digitales con tablas, escaneos, hojas de Excel y CSV. En una misma página conviven el nombre "
         "del parámetro, el valor, la unidad, el método y, a veces, el límite. Los nombres no son "
         "uniformes: el mismo parámetro puede aparecer como «DBO5», «DBO₅», «demanda bioquímica de "
         "oxígeno» o con una abreviatura propia del laboratorio. Las unidades también varían y algunas "
         "magnitudes se expresan en base seca o húmeda.")
    para(doc,
         "A eso se suma que las normas no son intercambiables. El D.S. 031-2010-SA regula el agua de "
         "consumo humano y organiza sus límites en anexos; el D.S. 004-2017-MINAM fija estándares de "
         "calidad ambiental y exige elegir una subcategoría (A1 a E3) según el cuerpo de agua. Comparar "
         "a mano obliga a recordar esa condición, a buscar el límite correcto y a decidir un estado, "
         "sin dejar rastro de cómo se llegó a él.")

    h2(doc, "2.1", "La regla de negocio central")
    note(doc, "Un parámetro ausente no es un parámetro que cumple",
         "El sistema distingue cuatro estados y nunca colapsa la ausencia de dato en un cumplimiento. "
         "Un parámetro que no aparece en el informe se marca como «no se encuentra en el informe»; uno "
         "que aparece pero carece de unidad, base o condición para evaluarse se marca como «no "
         "evaluable». Sólo cuando existe un valor comparable contra un límite aplicable se decide "
         "«cumple» o «no cumple».")
    table(doc,
          ["Estado", "Significado", "Efecto en los contadores"],
          [("CUMPLE", "El valor respeta el límite del parámetro.", "Suma a compliant."),
           ("NO CUMPLE", "Excede el máximo o no alcanza el mínimo.", "Suma a non_compliant."),
           ("NO EVALUABLE", "Hay dato, pero falta unidad, base o condición.", "Suma a not_evaluable."),
           ("NO SE ENCUENTRA EN EL INFORME", "El parámetro no está en el documento.", "Suma a not_found.")],
          widths=[4.6, 8.0, 4.0])
    para(doc,
         "El porcentaje de cumplimiento (compliance_percentage) se calcula sobre los parámetros "
         "evaluables, no sobre el catálogo completo ni sobre los ausentes. Esa decisión evita que un "
         "informe con pocos parámetros pero todos conformes aparezca como un cumplimiento global, y "
         "evita también que la ausencia de datos premie o castigue el resultado.")

    h2(doc, "2.2", "Separación de responsabilidades")
    table(doc,
          ["Etapa", "Quién la ejecuta", "Qué decide", "Qué no hace"],
          [("Extracción", "Motor de IA y procesamiento de documentos", "Qué filas hay y con qué valores.", "No evalúa cumplimiento."),
           ("Revisión", "Analista humano", "Qué se corrige y qué se confirma.", "No altera el valor original sin dejar rastro."),
           ("Comparación", "comparison.py (determinística)", "El estado de cada parámetro.", "No usa IA ni heurísticas opacas."),
           ("Informes", "reports.py y reporting.py", "Cómo se presenta el resultado.", "No recalculan estados.")],
          widths=[3.4, 5.0, 4.6, 4.0])


    # ------------------------------------------------------------------ 3
    h1(doc, 3, "Tecnologías y estructura del proyecto", IA, new_page=True)
    para(doc,
         "AQUA NORM es una aplicación monolítica modular. Un solo proceso sirve la API y el frontend "
         "estático; no hay colas, servicios distribuidos ni pasos de compilación en el cliente. Esa "
         "decisión simplifica el despliegue y hace que las llamadas internas sean funciones Python, no "
         "saltos de red.")
    table(doc,
          ["Capa", "Tecnología real", "Uso concreto"],
          [("Backend", "Python 3.12 · FastAPI · Pydantic · SQLAlchemy 2 · uvicorn", "76 endpoints en 10 routers, contratos validados y sesión por petición."),
           ("Frontend", "HTML, CSS y JavaScript · Bootstrap 5.3.3 · Chart.js 4.4.3", "SPA con router por hash, 11 vistas y descargas Blob; sin build."),
           ("Documentos", "PyMuPDF · Tesseract 5.4.0 (spa, eng, osd)", "Texto, tablas y palabras con coordenadas; OCR selectivo cuando hace falta."),
           ("Datos", "SQLite en desarrollo · PostgreSQL 16 en producción", "13 tablas, catálogo JSON y volúmenes persistentes."),
           ("Informes", "ReportLab · openpyxl", "PDF A4 horizontal, Excel multipágina y conclusiones automáticas."),
           ("Calidad", "pytest · compileall · node --check", "Verificación de comportamiento y de sintaxis.")],
          widths=[3.0, 7.6, 6.0])

    h2(doc, "3.1", "Organización del backend")
    para(doc, "El backend se organiza en cuatro grupos de módulos:")
    bullets(doc, [
        ("Routers: ", True),
        "auth, reports, analyses, normatives, parameters, dashboard, exports, settings, ai y training. "
        "Validan contratos, autorizan y delegan; no implementan reglas normativas.",
        ("Modelos y esquemas: ", True),
        "models.py define las 13 tablas y sus relaciones; schemas.py define los contratos de entrada y "
        "salida que Pydantic valida en cada petición.",
        ("Servicios de dominio: ", True),
        "ai/ (pipeline, document, ocr, matching, validation, reporting), comparison.py, normalizer.py, "
        "reports.py, parsers y seguridad.",
        ("Infraestructura: ", True),
        "sesión de base de datos, almacenamiento en storage/, catálogo normativo en JSON y "
        "configuración por variables de entorno.",
    ])

    h2(doc, "3.2", "Organización del frontend")
    para(doc,
         "El cliente es una SPA sin paso de compilación: index.html, app.js y api.js. app.js implementa "
         "un router por hash con once vistas (inicio, IA, manual, comparación, histórico, informes, "
         "normativa, ajustes y entrenamiento, entre otras). api.js centraliza las llamadas fetch con el "
         "token Bearer, el manejo de errores y la descarga de archivos como Blob. El token JWT se guarda "
         "en localStorage; el frontend no conoce tablas ni límites normativos.")

    # ------------------------------------------------------------------ 4
    diagram_block(doc, 4, "Arquitectura general", API,
                  "B_arquitectura.png", "Diagrama B. Arquitectura general del software",
                  "La organización del sistema en cuatro capas —presentación, API REST, servicios Python y "
                  "persistencia— y la dirección única de dependencia entre ellas. Cada flecha representa una "
                  "llamada real, no una relación decorativa.",
                  "Servir de mapa para ubicar cualquier comportamiento: permite saber si una regla vive en el "
                  "navegador, en un router, en un servicio o en la base de datos. También explica por qué el "
                  "frontend no puede alterar un estado de cumplimiento: no tiene acceso a las reglas.",
                  [("Capa 1 · Presentación: ", True),
                   "SPA con HTML, CSS y JavaScript, once vistas, Bootstrap y Chart.js. Consume /api/* y "
                   "recibe JSON o archivos; guarda el token en localStorage.",
                   ("Capa 2 · API REST: ", True),
                   "FastAPI con 76 endpoints en 10 routers. get_current_user y require_admin protegen las "
                   "rutas; schemas.py valida cada contrato; sirve el frontend estático, aplica fallback SPA, "
                   "CORS y expone /api/health.",
                   ("Capa 3 · Servicios: ", True),
                   "motor de análisis IA (ai/pipeline.py, document.py, ocr.py, matching.py, validation.py), "
                   "comparación normativa (comparison.py y normalizer.py), informes (reports.py y "
                   "ai/reporting.py), parsers y seguridad.",
                   ("Capa 4 · Persistencia: ", True),
                   "SQLAlchemy con 13 tablas sobre SQLite o PostgreSQL, y archivos en storage/uploads, "
                   "storage/exports y tessdata."],
                  "La presentación sólo habla con la API; la API delega en servicios; los servicios usan el "
                  "modelo y el catálogo. No existen llamadas de la capa 1 a la capa 3 ni de la capa 2 al "
                  "almacenamiento sin pasar por SQLAlchemy. Las flechas horizontales dentro de la capa 3 no "
                  "implican red: son llamadas de función en el mismo proceso.",
                  [("Entrada: ", True), "peticiones HTTP/JSON con JWT, archivos multipart y parámetros de consulta.",
                   ("Salida: ", True), "respuestas JSON tipadas, archivos PDF/XLSX y filas persistidas.",
                   ("Frontera de red: ", True), "sólo navegador→API y, opcionalmente, API→proveedor LLM."])

    note(doc, "Privacidad por diseño",
         "AI_ALLOW_EXTERNAL_DOCUMENTS=false por defecto: el documento no sale del servidor. Tesseract corre "
         "local y el proveedor LLM es opcional (AI_LLM_ENABLED=false). El sistema funciona sin conexión a "
         "servicios externos.", "F4F7FA", "334E68")


    # ------------------------------------------------------------------ 5
    diagram_block(doc, 5, "Casos de uso", CMP,
                  "A_casos_de_uso.png", "Diagrama A. Casos de uso del sistema",
                  "Qué puede hacer cada actor y cómo se reutilizan los casos de uso. El límite del sistema "
                  "separa lo que ocurre dentro de AQUA NORM de los actores externos.",
                  "Delimitar el alcance funcional antes de explicar la implementación. Las relaciones «include» "
                  "muestran reutilización obligatoria y «extend» una variante opcional; ninguna de ellas "
                  "representa un paso que el código no ejecute.",
                  [("Usuario (analista o administrador): ", True),
                   "inicia sesión, carga informes, analiza con IA, revisa y corrige la extracción, elige "
                   "normativa y subcategoría, ejecuta la comparación, consulta resultados, exporta y registra "
                   "análisis manuales.",
                   ("Administrador: ", True),
                   "gestiona la base normativa, entrena perfiles de extracción, administra usuarios y consulta "
                   "la auditoría.",
                   ("Casos incluidos: ", True),
                   "«analizar documento con IA» incluye «extraer, normalizar y validar parámetros»; «ejecutar "
                   "comparación normativa» incluye «evaluar cumplimiento por parámetro».",
                   ("Caso extendido: ", True),
                   "«exportar informe PDF / Excel» extiende la consulta de resultados y es opcional."],
                  "Cada caso de uso se materializa en endpoints y servicios: la carga y el análisis en "
                  "routers/ai y ai/pipeline; la revisión en la vista previa editable; la comparación en "
                  "routers/analyses y comparison.py; los informes en routers/exports y reports.py. Tesseract y "
                  "el proveedor LLM no son actores: son componentes internos que el sistema invoca.",
                  [("Entrada: ", True), "credenciales, archivos de informe, selección de norma y subcategoría, correcciones del analista.",
                   ("Salida: ", True), "sesión autenticada, vista previa, tabla de estados, archivos de informe y registros de auditoría.",
                   ("Actor externo: ", True), "sólo el usuario; todo lo demás ocurre dentro del límite del sistema."])

    # ------------------------------------------------------------------ 6
    diagram_block(doc, 6, "Componentes e interfaces", DOC,
                  "G_componentes.png", "Diagrama G. Componentes e interfaces",
                  "Los componentes independientes del sistema, sus responsabilidades y las tres fronteras de "
                  "comunicación: REST/JSON, llamadas Python en proceso y SQLAlchemy hacia los datos.",
                  "Responder «quién llama a quién». Es el diagrama que se consulta cuando hay que ubicar un "
                  "cambio: si afecta un contrato, se toca el router y el esquema; si afecta una regla, se toca "
                  "un servicio.",
                  [("Cliente: ", True), "SPA (app.js), api.js y las once vistas; habla REST/JSON sobre HTTPS con Bearer JWT.",
                   ("API: ", True), "routers/*.py con 76 endpoints, schemas.py con los contratos y deps.py/security.py con JWT, bcrypt y roles.",
                   ("Servicios: ", True), "ai/pipeline.py, ai/document.py + ocr.py, ai/matching.py + validation.py, comparison.py + normalizer.py.",
                   ("Datos: ", True), "models.py, la base SQLite/PostgreSQL y storage/ con el catálogo normativo JSON."],
                  "La API depende de los servicios y del modelo; los servicios dependen del modelo y del "
                  "catálogo. Los informes escriben PDF y XLSX en storage/exports sin pasar por la base: la "
                  "base guarda el análisis, no el archivo generado. No hay dependencias circulares entre "
                  "servicios: la orquestación vive en ai/pipeline.py y en ai/service.py.",
                  [("Interfaces: ", True), "REST/JSON entre navegador y API; funciones Python entre routers y servicios; sesiones SQLAlchemy hacia la base.",
                   ("Entrada: ", True), "petición HTTP, archivo, sesión de base y catálogo normativo.",
                   ("Salida: ", True), "JSON tipado, archivos en storage/exports y filas persistidas."])


    # ------------------------------------------------------------------ 7
    diagram_block(doc, 7, "Modelo de datos y clases", DATA,
                  "D_clases.png", "Diagrama D. Clases del dominio y relaciones",
                  "Las trece tablas reales del modelo, sus atributos principales y sus relaciones. No es un "
                  "diagrama de clases de comportamiento: muestra el estado que el sistema conserva.",
                  "Explicar qué se guarda y con qué cardinalidad. Es la base para entender la trazabilidad: "
                  "cada resultado comparado se puede rastrear hasta el informe y hasta la extracción que lo "
                  "originó.",
                  [("Usuario y documentos: ", True), "User, LaboratoryReport y ReportResult conservan propietario, metadatos del informe y valores originales y normalizados.",
                   ("Comparación: ", True), "Analysis guarda los contadores por norma y AnalysisResult una fila por parámetro evaluado.",
                   ("Catálogo: ", True), "Normative, NormCategory, NormSubcategory y NormLimit organizan 21 subcategorías y 809 límites.",
                   ("Control y aprendizaje: ", True), "AuditLog registra acciones; AIExtraction conserva la extracción; AITrainingExample guarda el original y el corregido."],
                  "LaboratoryReport 1—N ReportResult. Analysis 1—N AnalysisResult. Parameter 1—N NormLimit a través de parameter_key. Normative 1—N NormCategory 1—N NormSubcategory 1—N NormLimit. AIExtraction usa SET NULL al borrar informe o análisis, de modo que la evidencia no arrastre registros huérfanos.",
                  [("Entrada: ", True), "filas extraídas y confirmadas, catálogo normativo sembrado al iniciar.",
                   ("Salida: ", True), "estado persistido por parámetro, contadores del análisis y rastro de auditoría.",
                   ("Regla: ", True), "el valor original (value_text) y el normalizado (value_numeric) se conservan por separado."])

    h2(doc, "7.1", "Las trece entidades")
    table(doc,
          ["Entidad", "Propósito", "Campos o relaciones clave"],
          [("User", "Propietario de informes y extracciones.", "email único, hashed_password, role, is_active."),
           ("LaboratoryReport", "Informe cargado y confirmado.", "sample_code, laboratory, sample_date, metadata_json, owner_id."),
           ("ReportResult", "Fila tal como la reporta el laboratorio.", "raw_parameter, value_text, value_numeric, unit, qualifier, basis, row_order."),
           ("Parameter", "Parámetro canónico del catálogo.", "canonical_name, parameter_key, aliases (JSON), default_unit."),
           ("Analysis", "Una comparación por norma.", "normative_label, subcategory_label, total, found, not_found, compliant, non_compliant, compliance_percentage."),
           ("AnalysisResult", "Una fila por parámetro evaluado.", "status, norm_value_text, unit, observation, row_order."),
           ("Normative", "Norma cargada.", "code, short_name, authority, version, scope, is_active."),
           ("NormCategory", "Anexo o categoría.", "code, name, order, normative_id."),
           ("NormSubcategory", "Subcategoría A1…E3.", "code, name, order, category_id."),
           ("NormLimit", "Límite aplicable.", "operator, limit_min, limit_max, unit, basis, condition, special_rule."),
           ("AIExtraction", "Evidencia de la extracción.", "filename, status, provider, confidence, needs_review, items_json, stats_json."),
           ("AuditLog", "Registro de acciones.", "action, entity, entity_id, detail, user_id, created_at."),
           ("AITrainingExample", "Ejemplo corregido por el analista.", "kind, provider, original_json, corrected_json.")],
          widths=[4.0, 5.0, 7.6], size=8.4)


    # ------------------------------------------------------------------ 8
    diagram_block(doc, 8, "Métodos y funciones principales", IA,
                  "E_metodos.png", "Diagrama E. Métodos y funciones por módulo",
                  "Las funciones representativas de seis módulos, con su entrada y su salida. El diagrama "
                  "ordena el código por responsabilidad, no por archivo.",
                  "Mostrar los contratos internos: qué recibe y qué devuelve cada pieza. Permite explicar por "
                  "qué un router no contiene reglas y por qué los generadores de informes no recalculan "
                  "estados.",
                  [("API: ", True), "extract_document_endpoint, confirm_extraction_endpoint, create_analysis, create_manual_analysis, export_analysis_pdf.",
                   ("Pipeline IA: ", True), "analyze_document, standardize_items, _build_suggestions, _confidence, confirm_extraction.",
                   ("Documento y OCR: ", True), "extract_document, _read_pdf, _process_matrix, _words_to_matrix, ocr_image_result, preprocess_image.",
                   ("Coincidencia y comparación: ", True), "normalize_parameter, match_parameter, names_conflict, parse_value, convert_value, run_comparison, _find_limits, _select_limits, evaluate_result, _numeric_status.",
                   ("Informes: ", True), "export_analysis_pdf, export_analysis_excel, export_consolidated_pdf, export_ai_pdf, export_ai_excel."],
                  "analyze_document orquesta documento → OCR → coincidencia → validación y devuelve una vista "
                  "previa. confirm_extraction persiste el informe, los resultados y llama a run_comparison. "
                  "Los informes leen Analysis y AIExtraction. Ningún módulo de presentación implementa reglas "
                  "normativas: todas viven en comparison.py y normalizer.py.",
                  [("Entrada: ", True), "archivo y catálogo en la extracción; informe y subcategoría en la comparación; Analysis en los informes.",
                   ("Salida: ", True), "ExtractionBundle, DocumentContent, MatchResult, Evaluation, Analysis y archivos PDF/XLSX.",
                   ("Error: ", True), "cada función devuelve diagnóstico o lanza un error controlado con código HTTP."])

    h2(doc, "8.1", "Funciones que conviene conocer")
    table(doc,
          ["Función", "Módulo", "Entrada", "Salida"],
          [("analyze_document", "ai/pipeline.py", "archivo + catálogo", "ExtractionBundle con ítems y diagnóstico"),
           ("standardize_items", "ai/pipeline.py", "RawItem[]", "ítems normalizados + estadísticas"),
           ("extract_document", "ai/document.py", "PDF/XLSX/CSV/imagen", "DocumentContent (texto, tablas, ítems)"),
           ("ocr_image_result", "ai/ocr.py", "imagen PIL", "texto, matriz y PSM usado"),
           ("match_parameter", "ai/matching.py", "nombre + unidad", "MatchResult con clave y confianza"),
           ("normalize_parameter", "ai/matching.py", "texto + alias", "clave canónica"),
           ("parse_value", "normalizer.py", "«<0.5», «>», ND, rango", "valor interpretado"),
           ("convert_value", "normalizer.py", "valor + unidades", "valor convertido"),
           ("run_comparison", "comparison.py", "informe + subcategoría", "Analysis con estados y contadores"),
           ("_find_limits / _select_limits", "comparison.py", "ReportResult", "límites aplicables"),
           ("evaluate_result", "comparison.py", "resultado + límite", "Evaluation con estado"),
           ("confirm_extraction", "ai/service.py", "vista previa validada", "informe, resultados y análisis")],
          widths=[4.2, 3.6, 4.4, 4.4], size=8.2)


    # ------------------------------------------------------------------ 9
    diagram_block(doc, 9, "Flujo general del sistema", AMBER,
                  "C_flujo_general.png", "Diagrama C. Flujo general del sistema",
                  "El recorrido completo, desde el acceso hasta el cierre, con las decisiones que cambian de "
                  "ruta y las dos alternativas: el análisis manual y la salida de error controlada.",
                  "Explicar el orden real de las operaciones y dónde se produce cada validación. El diagrama "
                  "hace visible que la comparación ocurre después de la confirmación humana, no durante la "
                  "extracción.",
                  [("Entrada: ", True), "acceso con JWT, panel principal y elección de módulo.",
                   ("Extracción: ", True), "validación del archivo, lectura digital, decisión de ruta, OCR adaptativo y error controlado.",
                   ("Revisión: ", True), "estandarización, vista previa editable y confirmación.",
                   ("Comparación: ", True), "selección de normativa, subcategoría obligatoria para el D.S. 004 y run_comparison.",
                   ("Resultados: ", True), "guardar Analysis, consultar, exportar e historial con auditoría."],
                  "Cada etapa se apoya en los módulos del diagrama G: la extracción en ai/pipeline y ai/document, "
                  "la revisión en la vista previa de la SPA, la comparación en comparison.py y los resultados "
                  "en reports.py. La regla transversal de trazabilidad atraviesa todo el flujo: cada ejecución "
                  "conserva método, páginas, tablas, ítems, errores y tiempo.",
                  [("Entrada: ", True), "credenciales, archivo, norma y subcategoría.",
                   ("Salida: ", True), "Analysis, tabla por parámetro, archivos exportados y registros de auditoría.",
                   ("Rutas alternativas: ", True), "análisis manual con captura directa y error controlado 415/413/422/503 con diagnóstico visible."])

    # ------------------------------------------------------------------ 10
    diagram_block(doc, 10, "Procesamiento de informes de laboratorio", DOC,
                  "H_procesamiento_documentos.png", "Diagrama H. Procesamiento de documentos",
                  "Las tres etapas del procesamiento —lectura, estructuración y salida— y las decisiones que "
                  "determinan si se usa texto digital u OCR. Cada banda termina con su contrato de salida.",
                  "Detallar cómo un archivo heterogéneo se convierte en filas revisables. Es el diagrama que "
                  "explica por qué el sistema puede con informes digitales, escaneos y hojas de cálculo sin "
                  "inventar valores.",
                  [("Recepción y validación: ", True), "extensión permitida, tamaño ≤ 20 MB y archivo no vacío; respuestas 415 y 413.",
                   ("Lectura digital: ", True), "PyMuPDF extrae texto por página, tablas detectadas y bbox de palabras para reconstruir mallas.",
                   ("Decisión de ruta: ", True), "si hay texto o tablas suficientes se estructura; si no, se activa el OCR adaptativo.",
                   ("OCR: ", True), "render a DPI nativo o 300, corrección de sombras y orientación, PSM 4, 3 y 6, y elección de la matriz con más ítems.",
                   ("Estructuración: ", True), "RawItem[], secciones y metadatos, coincidencia de parámetros, valores y unidades, deduplicación y orden.",
                   ("Salida y control: ", True), "validación, confianza y alertas, vista previa editable, confirmación y traza de la ejecución."],
                  "La lectura alimenta a la estructuración mediante DocumentContent; la estructuración entrega "
                  "ítems y estadísticas; la salida y el control producen una AIExtraction persistida. La "
                  "coincidencia usa el catálogo (180 parámetros y 146 alias) y las protecciones para nombres "
                  "compuestos; la normalización usa parse_value y convert_value. El reintento es explícito y "
                  "deja rastro; nunca se corrige un valor en silencio.",
                  [("Entrada: ", True), "PDF, XLSX, CSV, PNG o JPG; hasta 20 MB.",
                   ("Salida: ", True), "DocumentContent, ítems normalizados con estadísticas y AIExtraction revisable.",
                   ("Diagnóstico: ", True), "método (texto, tabla, malla, OCR), PSM usado, páginas, tablas, ítems, errores y segundos."])

    h2(doc, "10.1", "Evidencia sobre documentos reales")
    table(doc,
          ["Documento", "Páginas", "Ítems", "Diagnóstico registrado"],
          [("UNI", "1", "7", "2 tablas · PSM 4"),
           ("LIM", "2", "29", "texto digital · 0,3 s"),
           ("INACAL", "18", "517", "extracción parcial · requiere revisión"),
           ("Escaneo", "20", "53", "OCR · 132–135 s")],
          widths=[3.6, 2.6, 2.6, 7.8])
    para(doc,
         "Los valores se citan tal como los reporta cada documento: no se completan ni se redondean. El "
         "tiempo del escaneo corresponde a veinte páginas y es la razón por la que una cola de trabajos "
         "figura entre las propuestas de mejora.", size=9.4, color=MUTED)


    # ------------------------------------------------------------------ 11
    diagram_block(doc, 11, "Secuencia de una solicitud", IA,
                  "F_secuencia.png", "Diagrama F. Secuencia de extracción, confirmación y comparación",
                  "El orden temporal de los mensajes entre ocho participantes, desde que el usuario sube el "
                  "informe hasta que recibe la tabla por parámetro.",
                  "Demostrar que la evaluación numérica ocurre sólo al confirmar. El diagrama separa la fase "
                  "de extracción (sin escritura) de la fase de persistencia y comparación, y muestra qué "
                  "devuelve cada llamada.",
                  [("Usuario y SPA: ", True), "subida del archivo, elección de la norma, revisión y confirmación.",
                   ("API: ", True), "POST /ai/extract y POST /ai/{id}/confirm; valida el contrato y autoriza.",
                   ("Pipeline y documento: ", True), "analyze_document y extract_document; lectura, OCR y coincidencia.",
                   ("Base de datos: ", True), "lectura del catálogo y escritura del informe, los resultados y el análisis.",
                   ("ai.service y comparación: ", True), "confirm_extraction persiste; run_comparison evalúa."],
                  "La SPA no escribe en la base: sólo envía peticiones. El pipeline estructura y devuelve; "
                  "ai.service persiste; comparison.py evalúa. La respuesta viaja al navegador antes de "
                  "cualquier escritura y, cuando se confirma, el análisis se guarda y se devuelve la tabla "
                  "por parámetro.",
                  [("Entrada: ", True), "multipart con el archivo y JWT; luego ítems revisados y norma elegida.",
                   ("Salida: ", True), "AIExtractionOut con confianza, Analysis con estados y tabla por parámetro.",
                   ("Garantía: ", True), "ninguna escritura ocurre antes de la confirmación humana."])

    # ------------------------------------------------------------------ 12
    diagram_block(doc, 12, "Algoritmo de comparación normativa", CMP,
                  "I_comparacion_normativa.png", "Diagrama I. Algoritmo de comparación normativa",
                  "El proceso determinístico que decide el estado de cada parámetro: búsqueda del límite, "
                  "conversión de unidades, verificación de base, interpretación del valor y clasificación.",
                  "Es el núcleo del sistema. Explica por qué dos ejecuciones con los mismos datos y la misma "
                  "norma producen el mismo resultado, y por qué la IA no participa en la decisión.",
                  [("Entrada: ", True), "ReportResult[], normativa elegida, subcategoría o condición y catálogo de límites.",
                   ("Búsqueda: ", True), "_find_limits resuelve parameter_key, alias y condición de la subcategoría.",
                   ("Conversión: ", True), "convert_value lleva la unidad del informe a la unidad del límite y conserva el valor original como texto.",
                   ("Interpretación: ", True), "numérico, menor que, mayor que, ausencia (ND) o rango; el calificador cambia la comparación, no el número.",
                   ("Clasificación: ", True), "CUMPLE, NO CUMPLE, NO EVALUABLE o NO SE ENCUENTRA EN EL INFORME."],
                  "comparison.py usa normalizer.py para unidades y valores, y el catálogo JSON sembrado en la "
                  "base. Guarda el resultado en Analysis y AnalysisResult. Los informes leen después esas "
                  "entidades, de modo que el estado mostrado y el exportado son el mismo. El D.S. 031 usa "
                  "límites por anexo (I–IV) sin subcategoría; el D.S. 004 exige A1…E3 y aplica reglas "
                  "especiales, como el amonio según pH y temperatura.",
                  [("Entrada: ", True), "valores extraídos, unidad, base, calificador y norma con subcategoría.",
                   ("Salida: ", True), "estado por parámetro, límite aplicado, contadores y porcentaje sobre evaluables.",
                   ("Excepción: ", True), "si falta unidad o base, el resultado es NO EVALUABLE; nunca se asume cumplimiento."])

    h2(doc, "12.1", "Cómo se leen los contadores")
    para(doc,
         "El Analysis guarda found, not_found, compliant, non_compliant y not_evaluable. El porcentaje de "
         "cumplimiento se calcula sobre los parámetros evaluables. Un parámetro no encontrado no cuenta "
         "como incumplimiento ni como cumplimiento: tiene su propio contador y su propio estado en la "
         "tabla, en la base y en el informe exportado.")
    note(doc, "Lectura correcta de un resultado",
         "«No evaluable» significa que el dato existe pero no puede compararse con rigor (por ejemplo, "
         "sin unidad o sin base). «No se encuentra en el informe» significa que el parámetro no fue "
         "reportado por el laboratorio. Son situaciones distintas y el sistema las conserva separadas.")


    # ------------------------------------------------------------------ 13
    h1(doc, 13, "Generación de informes", REP, new_page=True)
    para(doc,
         "Existen cuatro salidas y todas leen la misma fuente: Analysis, AnalysisResult y AIExtraction. "
         "Ningún generador vuelve a comparar ni recalcula estados, de modo que el archivo descargado "
         "coincide con lo que se validó en pantalla.")
    table(doc,
          ["Salida", "Formato", "Contenido"],
          [("PDF de análisis", "A4 horizontal · ReportLab", "Una fila por parámetro con valor, límite, estado y observación."),
           ("Excel de análisis", "XLSX multipágina · openpyxl", "Hojas de resumen, resultados y parámetros no encontrados."),
           ("PDF consolidado", "A4 horizontal", "Varios análisis en un solo documento para revisión comparativa."),
           ("PDF / Excel con IA", "PDF y XLSX", "Añade la traza de la extracción: método, páginas, ítems y confianza.")],
          widths=[4.4, 4.6, 7.6])
    para(doc,
         "Los archivos se escriben en storage/exports y se descargan como archivo; no se guardan en la base "
         "de datos ni se envían por correo. Las conclusiones automáticas se generan en ai/reporting.py a "
         "partir de los contadores del análisis, sin introducir valores nuevos.")

    # ------------------------------------------------------------------ 14
    diagram_block(doc, 14, "Despliegue", API,
                  "J_despliegue.png", "Diagrama J. Despliegue del sistema",
                  "Cómo se ejecuta AQUA NORM: navegador del usuario, contenedor de aplicación, PostgreSQL en "
                  "la red interna de docker-compose, volumen de archivos y proveedor LLM opcional.",
                  "Explicar la diferencia entre desarrollo y producción con una misma imagen. El diagrama "
                  "muestra dónde vive cada dato y qué servicios son opcionales.",
                  [("Cliente: ", True), "navegador con Chrome, Edge o Firefox; HTTP en el puerto 8000; token JWT en localStorage.",
                   ("Contenedor: ", True), "python:3.12-slim, uvicorn en 8000, usuario sin privilegios (uid 10001), Tesseract instalado en la imagen.",
                   ("Aplicación: ", True), "FastAPI y frontend estático con fallback SPA, CORS y /api/health.",
                   ("Datos: ", True), "PostgreSQL 16 en la red interna, volumen pgdata y storage/ para uploads, exports y tessdata.",
                   ("Opcional: ", True), "proveedor LLM o visión por HTTPS, desactivado por defecto."],
                  "La aplicación corre en un único contenedor y sirve la SPA. PostgreSQL no se publica salvo "
                  "que se exponga explícitamente. El healthcheck consulta /api/health cada 30 segundos. Al "
                  "iniciar se ejecutan create_all y las migraciones idempotentes, y se siembran normativas, "
                  "parámetros y límites. En desarrollo se usa SQLite y uvicorn --reload sin Docker, con la "
                  "misma aplicación y las mismas pruebas.",
                  [("Entrada: ", True), "tráfico HTTP del navegador y variables de entorno (DATABASE_URL, SECRET_KEY, AI_*).",
                   ("Salida: ", True), "respuestas JSON, archivos en el volumen y datos en PostgreSQL.",
                   ("Portabilidad: ", True), "la misma imagen sirve para desarrollo y producción; sólo cambian la configuración y el proxy TLS."])


    # ------------------------------------------------------------------ 15
    h1(doc, 15, "Seguridad, validaciones y control de errores", API)
    para(doc,
         "La seguridad se apoya en tres capas: autenticación, validación de entrada y privacidad del "
         "documento. Sobre ellas se apoya la integridad del dato, que es una regla de negocio antes que "
         "una medida técnica.")
    table(doc,
          ["Capa", "Implementación real", "Efecto"],
          [("Autenticación", "JWT HS256 de 8 h y contraseñas con bcrypt.", "Sesión firmada y verificación de credenciales."),
           ("Autorización", "Roles admin / analyst y require_admin en rutas sensibles.", "El catálogo, los usuarios y la auditoría quedan restringidos."),
           ("Validación", "Pydantic en cada contrato; extensión, tamaño ≤ 20 MB y archivo no vacío.", "Respuestas 415, 413 y 422 antes de procesar."),
           ("Privacidad", "AI_ALLOW_EXTERNAL_DOCUMENTS=false; Tesseract local; LLM apagado.", "El documento no sale del servidor por defecto."),
           ("Integridad", "Valor original y normalizado por separado; vista previa obligatoria.", "Una corrección humana nunca es silenciosa.")],
          widths=[3.4, 8.2, 5.0])
    para(doc,
         "Los errores se devuelven con código y diagnóstico visible. La salida de error controlada cubre "
         "415 (tipo no permitido), 413 (tamaño excedido), 422 (contrato inválido) y 503 (servicio no "
         "disponible, por ejemplo OCR). El archivo original no se descarta: la validación ocurre antes de "
         "persistir y el reintento es explícito.")

    # ------------------------------------------------------------------ 16
    h1(doc, 16, "Verificación y resultados", REP)
    para(doc,
         "La suite de pruebas quedó en 109 pruebas aprobadas y 1 omitida. También se verificó la sintaxis "
         "del backend con compileall y la del frontend con node --check. Las pruebas cubren normalización, "
         "comparación, extracción y contratos de la API.")
    table(doc,
          ["Verificación", "Resultado", "Alcance"],
          [("pytest", "109 passed, 1 skipped", "Normalización, comparación, extracción y API."),
           ("compileall", "Correcto", "Sintaxis de todos los módulos Python."),
           ("node --check", "Correcto", "Sintaxis de app.js y api.js."),
           ("Documentos reales", "UNI, LIM, INACAL y escaneo", "Extracción, OCR y diagnóstico por página."),
           ("Exportación", "PPTX y PDF", "Presentación de 18 diapositivas con notas del expositor.")],
          widths=[4.2, 4.6, 7.8])

    # ------------------------------------------------------------------ 17
    h1(doc, 17, "Limitaciones y propuestas de mejora", AMBER)
    para(doc,
         "Las siguientes propuestas no están implementadas. Se presentan como trabajo futuro y no deben "
         "confundirse con funcionalidades existentes.")
    bullets(doc, [
        ("Cola de trabajos para lotes largos. ", True),
        "El OCR de veinte páginas tarda más de dos minutos; una cola permitiría procesar en segundo plano "
        "y notificar al usuario.",
        ("Versionado formal de migraciones. ", True),
        "Hoy se usa create_all más ALTER TABLE idempotentes; Alembic daría historial y reversibilidad.",
        ("Panel de calidad por laboratorio. ", True),
        "Permitiría priorizar plantillas y revisiones según la tasa de acierto observada.",
        ("Hash o firma de los informes exportados. ", True),
        "Añadiría verificación de integridad del archivo descargado.",
        ("Cobertura automática del catálogo. ", True),
        "Detectar parámetros sin límite aplicable en una norma o subcategoría antes de comparar.",
    ])
    para(doc,
         "También conviene recordar dos límites de diseño: el módulo de entrenamiento guarda ejemplos "
         "corregidos para mejorar la coincidencia de nombres, pero no entrena un modelo generativo; y la "
         "visión o el LLM externos están disponibles pero desactivados por defecto, por lo que el "
         "funcionamiento ordinario es local.")


    # ------------------------------------------------------------------ 18
    h1(doc, 18, "Anexos", NAVY)
    h2(doc, "18.1", "Endpoints por router")
    table(doc,
          ["Router", "Endpoints", "Responsabilidad"],
          [("auth", "5", "Inicio de sesión, usuario actual y gestión de credenciales."),
           ("reports", "6", "Carga, consulta y eliminación de informes."),
           ("analyses", "7", "Creación manual, comparación y consulta de análisis."),
           ("normatives", "13", "Normas, categorías, subcategorías y límites."),
           ("parameters", "5", "Catálogo de parámetros y alias."),
           ("dashboard", "1", "Resumen de actividad."),
           ("exports", "5", "PDF y Excel de análisis, consolidado y con IA."),
           ("settings", "5", "Configuración del sistema."),
           ("ai", "15", "Extracción, confirmación, perfiles y estado del motor."),
           ("training", "14", "Ejemplos corregidos y perfiles de extracción."),
           ("Total", "76", "10 routers.")],
          widths=[3.6, 3.0, 10.0])
    para(doc,
         "La suma por router es 5 + 6 + 7 + 13 + 5 + 1 + 5 + 5 + 15 + 14 = 76. El total coincide con el "
         "conteo de rutas registradas en la aplicación.", size=9.4, color=MUTED)

    h2(doc, "18.2", "Glosario")
    table(doc,
          ["Término", "Significado en este documento"],
          [("ECA", "Estándar de Calidad Ambiental; en el D.S. 004-2017-MINAM depende de la subcategoría del cuerpo de agua."),
           ("LMP", "Límite máximo permisible; el D.S. 031-2010-SA organiza sus valores por anexos."),
           ("PSM", "Page Segmentation Mode de Tesseract; el sistema prueba 4, 3 y 6 y elige la matriz con más ítems."),
           ("OCR", "Reconocimiento óptico de caracteres; se usa sólo si la lectura digital no alcanza."),
           ("JWT", "Token firmado con HS256 y vigencia de 8 horas que identifica al usuario en cada petición."),
           ("ORM", "Mapeo objeto-relacional de SQLAlchemy; una sesión por petición."),
           ("RawItem", "Fila cruda extraída del documento antes de normalizar."),
           ("ExtractionBundle", "Resultado del pipeline: ítems, metadatos, diagnóstico y confianza."),
           ("No evaluable", "Hay dato, pero falta unidad, base o condición para compararlo con el límite."),
           ("No encontrado", "El parámetro no aparece en el informe; no es un incumplimiento ni un cumplimiento.")],
          widths=[4.2, 12.4])

    h2(doc, "18.3", "Índice de diagramas")
    table(doc,
          ["Código", "Diagrama", "Archivo"],
          [("A", "Casos de uso", "A_casos_de_uso.png / .svg"),
           ("B", "Arquitectura general", "B_arquitectura.png / .svg"),
           ("C", "Flujo general", "C_flujo_general.png / .svg"),
           ("D", "Clases del dominio", "D_clases.png / .svg"),
           ("E", "Métodos y funciones", "E_metodos.png / .svg"),
           ("F", "Secuencia", "F_secuencia.png / .svg"),
           ("G", "Componentes", "G_componentes.png / .svg"),
           ("H", "Procesamiento de documentos", "H_procesamiento_documentos.png / .svg"),
           ("I", "Comparación normativa", "I_comparacion_normativa.png / .svg"),
           ("J", "Despliegue", "J_despliegue.png / .svg")],
          widths=[2.2, 7.4, 7.0])

    if doc.paragraphs and not doc.paragraphs[-1].text.strip():
        tail = doc.paragraphs[-1]._element
        tail.getparent().remove(tail)
    para(doc,
         "Documento basado en el código fuente y en pruebas ejecutadas (noviembre de 2026). Las "
         "capacidades desactivadas por configuración o presentadas como propuesta se indican de forma "
         "explícita.",
         size=9.2, color=MUTED, italic=True, before=10, after=0)

    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
