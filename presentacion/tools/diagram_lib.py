"""Utilidades de dibujo para los diagramas técnicos de AQUA NORM.

Lienzo fijo de 1800 x 1012 unidades (16:9), eje Y hacia abajo. Todas las
cajas ajustan tipografía y envuelven el texto para que nada se desborde.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt

plt.rcParams.update(
    {"font.family": "DejaVu Sans", "font.size": 11, "svg.fonttype": "none", "axes.linewidth": 0}
)

W, H = 1800, 1012
CHAR = 1.24  # ancho medio de carácter en múltiplos del tamaño de fuente

NAVY = "#0B2545"
INK = "#102A43"
MUTED = "#52606D"
LINE = "#C7D2DD"
PANEL = "#F5F8FB"
WHITE = "#FFFFFF"
FRONT = "#0B6FA4"
API = "#334E68"
IA = "#0E7C86"
DOC = "#5B4B8A"
CMP = "#1F4E79"
REP = "#2E7D32"
DATA = "#8A5A00"
EXT = "#6B7280"
RED = "#B3261E"
AMBER = "#B26A00"
GREEN = "#2E7D32"
GRAY = "#5F6B7A"


def tint(hex_color: str, amount: float = 0.88):
    v = hex_color.lstrip("#")
    r, g, b = (int(v[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return (r + (1 - r) * amount, g + (1 - g) * amount, b + (1 - b) * amount)


def text_width(text: str, size: float, bold: bool = False) -> float:
    return len(text) * size * CHAR * (1.05 if bold else 1.0)


def fit_size(text: str, max_width: float, size: float, minimum: float = 6.0, bold: bool = False) -> float:
    width = text_width(text, size, bold)
    if width <= max_width:
        return size
    return max(minimum, size * max_width / width)


def wrap(text: str, width: float, size: float, factor: float = CHAR) -> list[str]:
    if not text:
        return []
    chars = max(6, int(width / (size * factor)))
    return textwrap.wrap(text, chars, break_long_words=False) or [text]


class Diagram:
    def __init__(self, code: str, title: str, subtitle: str, color: str = NAVY):
        self.code = code
        self.color = color
        self.fig = plt.figure(figsize=(12, 6.7467), dpi=200)
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, W)
        self.ax.set_ylim(H, 0)
        self.ax.axis("off")
        self.fig.patch.set_facecolor(WHITE)
        self.ax.add_patch(
            mpatches.FancyBboxPatch(
                (46, 30), 42, 56, boxstyle="round,pad=0,rounding_size=6", facecolor=color, edgecolor="none"
            )
        )
        self.ax.text(67, 58, code, color=WHITE, fontsize=19, fontweight="bold", ha="center", va="center")
        self.ax.text(102, 34, title, color=INK, fontsize=17.5, fontweight="bold", va="top")
        self.ax.text(103, 77, subtitle, color=MUTED, fontsize=9.6, va="top")
        self.ax.plot([46, W - 46], [100, 100], color=LINE, lw=1)
        self.ax.plot([46, W - 46], [964, 964], color=LINE, lw=0.8)
        self.ax.text(46, 980, "AQUA NORM · Análisis técnico del software", color=MUTED, fontsize=8.5)
        self.ax.text(W - 46, 980, f"Diagrama {code}", color=MUTED, fontsize=8.5, ha="right")

    # -- primitivas ------------------------------------------------------
    def text(self, x, y, value, size=10.5, color=INK, weight="normal", ha="left", va="top", **kw):
        return self.ax.text(x, y, value, fontsize=size, color=color, fontweight=weight, ha=ha, va=va, **kw)

    def band(self, x, y, w, h, label, color, size=9.5):
        self.ax.add_patch(
            mpatches.FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=0,rounding_size=10",
                facecolor=tint(color, 0.95), edgecolor=tint(color, 0.5), lw=1.2, linestyle=(0, (6, 4)),
            )
        )
        self.ax.text(x + 14, y + 8, label.upper(), fontsize=size, color=color, fontweight="bold", va="top")

    def box(self, x, y, w, h, title, lines=(), color=API, fill=None, size=9.4,
            title_size=11.0, align="left", dashed=False, radius=8, weight="bold", title_color=None):
        face = tint(color, 0.93) if fill is None else fill
        self.ax.add_patch(
            mpatches.FancyBboxPatch(
                (x, y), w, h, boxstyle=f"round,pad=0,rounding_size={radius}",
                facecolor=face, edgecolor=color, lw=1.35, linestyle=(0, (5, 3)) if dashed else "solid",
            )
        )
        pad = 12
        inner = w - 2 * pad
        tcolor = title_color or color
        if align == "center":
            if lines:
                body = " ".join(str(v) for v in lines)
                label = f"{title}\n{body}" if title else body
            else:
                label = title
            self.ax.text(
                x + w / 2, y + h / 2, label, fontsize=fit_size(label, inner, title_size, 6.6, True),
                color=tcolor, fontweight=weight, ha="center", va="center", linespacing=1.4,
            )
            return y + h
        t_lines = [t for t in str(title).split("\n")] if title else []
        t_size = title_size
        for t in t_lines:
            t_size = min(t_size, fit_size(t, inner, title_size, 7.0, True))
        cursor = y + 8
        for t in t_lines:
            self.ax.text(x + pad, cursor, t, fontsize=t_size, color=tcolor, fontweight=weight, va="top")
            cursor += t_size * 2.55
        body_size = size
        body: list[str] = []
        while True:
            body = []
            for ln in lines:
                body.extend(wrap(str(ln), inner, body_size))
            needed = cursor + len(body) * body_size * 2.6
            if not body or needed <= y + h - 5 or body_size <= 6.2:
                break
            body_size -= 0.25
        for part in body:
            self.ax.text(x + pad, cursor, part, fontsize=body_size, color=INK, va="top")
            cursor += body_size * 2.6
        return y + h

    def chip(self, x, y, w, h, label, color=API, size=9.2, fill=None, text_color=None, dashed=False):
        self.ax.add_patch(
            mpatches.FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=0,rounding_size=6",
                facecolor=fill or tint(color, 0.9), edgecolor=color, lw=1.0,
                linestyle=(0, (4, 3)) if dashed else "solid",
            )
        )
        self.ax.text(
            x + w / 2, y + h / 2, label, fontsize=fit_size(label, w - 10, size, 6.2, True),
            color=text_color or color, ha="center", va="center", fontweight="bold", linespacing=1.3,
        )

    def ellipse(self, cx, cy, w, h, label, color=CMP, size=9.6, fill=None, dashed=False):
        self.ax.add_patch(
            mpatches.Ellipse(
                (cx, cy), w, h, facecolor=fill or tint(color, 0.93), edgecolor=color, lw=1.25,
                linestyle=(0, (5, 3)) if dashed else "solid",
            )
        )
        self.ax.text(
            cx, cy, label, fontsize=fit_size(label, w * 0.78, size, 6.2, False),
            color=INK, ha="center", va="center", linespacing=1.32,
        )

    def diamond(self, cx, cy, w, h, label, color=AMBER, size=9.2):
        self.ax.add_patch(
            mpatches.Polygon(
                [(cx, cy - h / 2), (cx + w / 2, cy), (cx, cy + h / 2), (cx - w / 2, cy)],
                closed=True, facecolor=tint(color, 0.9), edgecolor=color, lw=1.25,
            )
        )
        self.ax.text(cx, cy, label, fontsize=fit_size(label, w * 0.55, size, 6.2, False),
                     color=INK, ha="center", va="center", linespacing=1.25)

    def actor(self, cx, cy, label, color=NAVY):
        self.ax.add_patch(mpatches.Circle((cx, cy - 34), 11, facecolor=WHITE, edgecolor=color, lw=1.5))
        self.ax.plot([cx, cx], [cy - 23, cy + 6], color=color, lw=1.5)
        self.ax.plot([cx - 17, cx + 17], [cy - 9, cy - 9], color=color, lw=1.5)
        self.ax.plot([cx, cx - 13], [cy + 6, cy + 28], color=color, lw=1.5)
        self.ax.plot([cx, cx + 13], [cy + 6, cy + 28], color=color, lw=1.5)
        self.ax.text(cx, cy + 36, label, fontsize=9.8, color=color, ha="center", va="top", fontweight="bold")

    def arrow(self, p1, p2, label=None, color=GRAY, lw=1.6, dashed=False, both=False, rad=0.0,
              size=8.8, label_offset=(0, 0), zorder=2):
        self.ax.add_patch(
            mpatches.FancyArrowPatch(
                p1, p2, arrowstyle="<|-|>" if both else "-|>", mutation_scale=13, color=color, lw=lw,
                linestyle=(0, (4, 3)) if dashed else "solid",
                connectionstyle=f"arc3,rad={rad}", shrinkA=1, shrinkB=1, zorder=zorder,
            )
        )
        if label:
            mx = (p1[0] + p2[0]) / 2 + label_offset[0]
            my = (p1[1] + p2[1]) / 2 + label_offset[1]
            self.ax.text(
                mx, my, label, fontsize=size, color=color, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.22", facecolor=WHITE, edgecolor="none", alpha=0.94), zorder=zorder + 1,
            )

    def elbow(self, points, label=None, color=GRAY, lw=1.5, dashed=False, size=8.6, label_at=None, head=True):
        for a, b in zip(points, points[1:]):
            self.ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=lw,
                         linestyle=(0, (4, 3)) if dashed else "solid", solid_capstyle="round", zorder=2)
        if head:
            self.ax.annotate("", xy=points[-1], xytext=points[-2],
                             arrowprops=dict(arrowstyle="-|>", color=color, lw=lw, mutation_scale=13), zorder=2)
        if label:
            lx, ly = label_at or points[len(points) // 2]
            self.ax.text(
                lx, ly, label, fontsize=size, color=color, ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.2", facecolor=WHITE, edgecolor="none", alpha=0.94), zorder=3,
            )

    def badge(self, x, y, value, color, size=8.8, r=12):
        self.ax.add_patch(mpatches.Circle((x, y), r, facecolor=color, edgecolor="none", zorder=5))
        self.ax.text(x, y + 0.5, value, fontsize=size, color=WHITE, ha="center", va="center", fontweight="bold", zorder=6)

    def legend(self, x, y, items, size=8.4, gap=200):
        cursor = x
        for label, color, dashed in items:
            self.ax.plot([cursor, cursor + 30], [y, y], color=color, lw=1.7,
                         linestyle=(0, (4, 3)) if dashed else "solid")
            self.ax.text(cursor + 37, y, label, fontsize=size, color=MUTED, va="center")
            cursor += gap

    def save(self, directory: Path, stem: str):
        directory.mkdir(parents=True, exist_ok=True)
        png = directory / f"{stem}.png"
        svg = directory / f"{stem}.svg"
        self.fig.savefig(png, dpi=200, facecolor=WHITE, bbox_inches=None)
        self.fig.savefig(svg, facecolor=WHITE, bbox_inches=None)
        plt.close(self.fig)
        return png, svg
