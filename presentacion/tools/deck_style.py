"""Estilos, geometría y primitivas de la presentación de AQUA NORM."""

from __future__ import annotations

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# --- paleta ---------------------------------------------------------------
NAVY = RGBColor(0x0B, 0x25, 0x45)
INK = RGBColor(0x10, 0x2A, 0x43)
MUTED = RGBColor(0x52, 0x60, 0x6D)
LINE = RGBColor(0xD5, 0xDE, 0xE7)
PANEL = RGBColor(0xF4, 0xF7, 0xFA)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
FRONT = RGBColor(0x0B, 0x6F, 0xA4)
API = RGBColor(0x33, 0x4E, 0x68)
IA = RGBColor(0x0E, 0x7C, 0x86)
DOC = RGBColor(0x5B, 0x4B, 0x8A)
CMP = RGBColor(0x1F, 0x4E, 0x79)
REP = RGBColor(0x2E, 0x7D, 0x32)
DATA = RGBColor(0x8A, 0x5A, 0x00)
EXT = RGBColor(0x5F, 0x6B, 0x7A)
RED = RGBColor(0xB3, 0x26, 0x1E)
AMBER = RGBColor(0xB2, 0x6A, 0x00)
GREEN = RGBColor(0x2E, 0x7D, 0x32)

FONT = "Segoe UI"
TOTAL = 18
SW, SH = 13.333, 7.5


def light(c: RGBColor, amount: float = 0.90) -> RGBColor:
    """Mezcla un color con blanco."""
    return RGBColor(
        int(c[0] + (255 - c[0]) * amount),
        int(c[1] + (255 - c[1]) * amount),
        int(c[2] + (255 - c[2]) * amount),
    )


def deck() -> Presentation:
    prs = Presentation()
    prs.slide_width = Inches(SW)
    prs.slide_height = Inches(SH)
    return prs


def blank(prs: Presentation):
    return prs.slides.add_slide(prs.slide_layouts[6])


def box(s, x, y, w, h, fill=None, line=None, lw=1.0, radius=None, dashed=False):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = s.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.shadow.inherit = False
    if fill is None:
        shape.fill.background()
    else:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fill
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(lw)
        if dashed:
            shape.line.dash_style = MSO_LINE_DASH_STYLE.DASH
    if radius:
        shape.adjustments[0] = radius
    shape.text_frame.word_wrap = True
    return shape


def frame(shape, anchor=MSO_ANCHOR.TOP, margin=0.10):
    tf = shape.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(margin * 0.62)
    tf.vertical_anchor = anchor
    return tf


def para(tf, text, size=12, color=INK, bold=False, align=PP_ALIGN.LEFT,
         before=3, spacing=1.0, italic=False, first=False):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(before)
    p.space_after = Pt(0)
    p.line_spacing = spacing
    run = p.add_run()
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    run.font.name = FONT
    return p


def runs(tf, parts, size=11, align=PP_ALIGN.LEFT, before=2, spacing=1.0, first=False):
    """Párrafo con varios tramos: [(texto, color, bold, italic?)]."""
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.space_before = Pt(before)
    p.space_after = Pt(0)
    p.line_spacing = spacing
    for part in parts:
        text, color, bold = part[0], part[1], part[2]
        italic = part[3] if len(part) > 3 else False
        run = p.add_run()
        run.text = text
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.italic = italic
        run.font.color.rgb = color
        run.font.name = FONT
    return p


def text(s, x, y, w, h, value, size=12, color=INK, bold=False,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=1.0, italic=False):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    for i, line in enumerate(value.split("\n")):
        para(tf, line, size=size, color=color, bold=bold, align=align,
             before=0, spacing=spacing, italic=italic, first=(i == 0))
    return tb


def header(s, kicker, title, subtitle, color=NAVY, n=1):
    box(s, 0.60, 0.30, 0.085, 0.70, fill=color)
    text(s, 0.82, 0.26, 11.9, 0.26, kicker.upper(), size=9.5, color=color, bold=True)
    text(s, 0.82, 0.45, 11.9, 0.52, title, size=25.5, color=NAVY, bold=True)
    if subtitle:
        text(s, 0.83, 1.04, 11.8, 0.34, subtitle, size=11.8, color=MUTED)
    box(s, 0.60, 1.46, 12.13, 0.012, fill=LINE)


def footer(s, n):
    box(s, 0.60, 6.99, 12.13, 0.01, fill=LINE)
    text(s, 0.60, 7.06, 8.2, 0.24, "AQUA NORM · Análisis técnico del software", size=8, color=MUTED)
    text(s, 11.2, 7.06, 1.53, 0.24, f"{n:02d} / {TOTAL}", size=8, color=MUTED, align=PP_ALIGN.RIGHT)


def notes(s, value):
    s.notes_slide.notes_text_frame.text = value


def pic(s, path, x, y, w, caption=None, color=MUTED):
    h = w * 1012 / 1800
    s.shapes.add_picture(str(path), Inches(x), Inches(y), width=Inches(w))
    if caption:
        text(s, x, y + h + 0.06, w, 0.3, caption, size=8.6, color=color, italic=True)
    return y + h


def fit(text_value, w, h, size, spacing=1.12):
    """Reduce el tamaño hasta que el texto quepa de forma estimada."""
    while size > 7:
        chars = max(8, int(w * 72 / (size * 0.50)))
        lines = sum(max(1, -(-len(t) // chars)) for t in text_value.split("\n"))
        if lines * size * spacing / 72 <= h:
            return size
        size -= 0.5
    return size


def card(s, x, y, w, h, title, body, color, tsize=12.5, bsize=10.2,
         fill=None, bar=True, tcolor=None):
    box(s, x, y, w, h, fill=fill if fill else light(color, 0.93), line=light(color, 0.55), radius=0.06)
    if bar:
        box(s, x, y, 0.055, h, fill=color)
    text(s, x + 0.16, y + 0.12, w - 0.26, 0.42, title, size=tsize, color=tcolor or color, bold=True)
    size = fit(body, w - 0.30, h - 0.60, bsize)
    text(s, x + 0.16, y + 0.12 + 0.30, w - 0.28, h - 0.50, body, size=size, color=INK, spacing=1.04)


def pill(s, x, y, w, h, label, color, size=9.4, fill=None):
    box(s, x, y, w, h, fill=fill if fill else light(color, 0.90), line=color, lw=0.9, radius=0.45)
    text(s, x + 0.05, y, w - 0.10, h, label, size=size, color=color, bold=True,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)


def stat(s, x, y, w, value, label, color):
    text(s, x, y, w, 0.55, value, size=30, color=color, bold=True)
    text(s, x, y + 0.52, w, 0.42, label, size=9.6, color=MUTED, spacing=1.05)


def sidebar(s, x, y, w, h, title, items, color):
    box(s, x, y, w, h, fill=light(color, 0.95), line=light(color, 0.60), radius=0.04)
    box(s, x, y, w, 0.075, fill=color)
    text(s, x + 0.18, y + 0.20, w - 0.32, 0.3, title.upper(), size=9.4, color=color, bold=True)
    cursor = y + 0.56
    for head, body in items:
        text(s, x + 0.18, cursor, w - 0.34, 0.24, head, size=9.8, color=INK, bold=True)
        size = fit(body, w - 0.36, 0.52, 8.8)
        tb = text(s, x + 0.18, cursor + 0.23, w - 0.34, 0.52, body, size=size, color=MUTED, spacing=1.02)
        cursor += 0.23 + 0.30 * max(1, len(body) // 34 + 1) + 0.10
        if cursor > y + h - 0.4:
            break
