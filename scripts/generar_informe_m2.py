"""Genera el informe PDF del MÃ³dulo 2 a partir de docs/documentacion-modulo2.md.

Uso: python scripts/generar_informe_m2.py
Salida: Informe_Modulo_2_Agustin_Murillo.pdf (raÃ­z del repo)
"""

from __future__ import annotations

import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "documentacion-modulo2.md"
OUT = ROOT / "Informe_Modulo_2_Agustin_Murillo.pdf"

BLUE = colors.HexColor("#244875")
TEXT = colors.HexColor("#303b49")
LIGHT = colors.HexColor("#e7f0f7")
GRID = colors.HexColor("#c8d2dc")
USABLE = 17 * cm

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="Cover", parent=styles["Title"], fontName="Helvetica-Bold",
                          fontSize=20, leading=25, textColor=BLUE, spaceAfter=10))
styles.add(ParagraphStyle(name="Sub", parent=styles["BodyText"], fontSize=9.5,
                          leading=13, textColor=colors.HexColor("#3d4d60"), spaceAfter=4))
styles.add(ParagraphStyle(name="H2m", parent=styles["Heading2"], fontName="Helvetica-Bold",
                          fontSize=13.5, leading=17, textColor=BLUE, spaceBefore=12, spaceAfter=6))
styles.add(ParagraphStyle(name="H3m", parent=styles["Heading3"], fontName="Helvetica-Bold",
                          fontSize=10.5, leading=13, textColor=colors.HexColor("#3d4d60"),
                          spaceBefore=8, spaceAfter=4))
styles.add(ParagraphStyle(name="BodyM", parent=styles["BodyText"], fontSize=9.2,
                          leading=12.6, textColor=TEXT, spaceAfter=6))
styles.add(ParagraphStyle(name="BulletM", parent=styles["BodyText"], fontSize=9.2,
                          leading=12.6, textColor=TEXT, leftIndent=14, bulletIndent=4,
                          spaceAfter=3))
styles.add(ParagraphStyle(name="CodeM", parent=styles["BodyText"], fontName="Courier",
                          fontSize=7.6, leading=9.6, textColor=colors.HexColor("#24303d"),
                          backColor=colors.HexColor("#f2f5f8"), borderPadding=5,
                          leftIndent=4, rightIndent=4, spaceBefore=4, spaceAfter=8))
styles.add(ParagraphStyle(name="Cell", parent=styles["BodyText"], fontSize=7.8,
                          leading=10, textColor=TEXT))
styles.add(ParagraphStyle(name="CellH", parent=styles["BodyText"], fontSize=7.8,
                          leading=10, textColor=colors.white, fontName="Helvetica-Bold"))

_REPL = {
    "\u2014": "-", "\u2013": "-", "\u00d7": "x", "\u2192": "->", "\u2265": ">=",
    "\u2264": "<=", "\u2026": "...", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u00ab": '"', "\u00bb": '"', "\u2022": "*",
}


def san(t: str) -> str:
    for k, v in _REPL.items():
        t = t.replace(k, v)
    return t


def rich(t: str) -> str:
    t = san(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return re.sub(r"`([^`]+)`", r'<font name="Courier" size="8">\1</font>', t)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(GRID)
    canvas.line(1.5 * cm, 1.45 * cm, A4[0] - 1.5 * cm, 1.45 * cm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(colors.HexColor("#657586"))
    canvas.drawString(1.5 * cm, 0.85 * cm,
                      "MÃ³dulo 2 - Infraestructura TecnolÃ³gica para IA - AgustÃ­n Murillo")
    canvas.drawRightString(A4[0] - 1.5 * cm, 0.85 * cm, f"PÃ¡gina {doc.page}")
    canvas.restoreState()


def parse_table(rows: list[str]) -> Table:
    grid = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    grid = [r for r in grid if not all(set(c) <= set("-: ") for c in r)]
    header, body = grid[0], grid[1:]
    n = len(header)
    data = [[Paragraph(rich(c), styles["CellH"]) for c in header]]
    for r in body:
        r = (r + [""] * n)[:n]
        data.append([Paragraph(rich(c), styles["Cell"]) for c in r])
    lens = [max(len(r[i]) for r in grid) for i in range(n)]
    widths = [max(1.3 * cm, USABLE * w / max(sum(lens), 1)) for w in lens]
    scale = USABLE / sum(widths)
    widths = [w * scale for w in widths]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), BLUE),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def build() -> None:
    lines = SRC.read_text(encoding="utf-8").splitlines()
    flow = []
    i = 0
    n = len(lines)
    first_h1 = True
    while i < n:
        line = lines[i]
        if line.startswith("```"):
            i += 1
            buf = []
            while i < n and not lines[i].startswith("```"):
                buf.append(san(lines[i]))
                i += 1
            i += 1
            flow.append(Preformatted("\n".join(buf), styles["CodeM"]))
            continue
        if line.strip().startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                rows.append(lines[i])
                i += 1
            flow.append(parse_table(rows))
            flow.append(Spacer(1, 0.25 * cm))
            continue
        if line.startswith("# "):
            style = "Cover" if first_h1 else "H2m"
            first_h1 = False
            flow.append(Paragraph(rich(line[2:].strip()), styles[style]))
        elif line.startswith("## "):
            flow.append(Paragraph(rich(line[3:].strip()), styles["H2m"]))
        elif line.startswith("### "):
            flow.append(Paragraph(rich(line[4:].strip()), styles["H3m"]))
        elif line.startswith("- ") or line.startswith("* "):
            flow.append(Paragraph(rich(line[2:].strip()), styles["BulletM"], bulletText="\u2022"))
        elif re.match(r"^\d+\.\s", line):
            flow.append(Paragraph(rich(line.strip()), styles["BulletM"]))
        elif line.startswith("Trabajo Final") or line.startswith("Curso 2") or line.startswith("Autor:"):
            flow.append(Paragraph(rich(line.strip()), styles["Sub"]))
        elif line.strip():
            buf = [line.strip()]
            i += 1
            while i < n and lines[i].strip() and not lines[i].startswith(("#", "- ", "* ", "```", "|")) \
                    and not re.match(r"^\d+\.\s", lines[i]) \
                    and not lines[i].startswith(("Trabajo Final", "Curso 2", "Autor:")):
                buf.append(lines[i].strip())
                i += 1
            flow.append(Paragraph(rich(" ".join(buf)), styles["BodyM"]))
            continue
        i += 1

    doc = SimpleDocTemplate(str(OUT), pagesize=A4,
                            leftMargin=1.9 * cm, rightMargin=1.9 * cm,
                            topMargin=1.7 * cm, bottomMargin=1.8 * cm,
                            title="MÃ³dulo 2 - Infraestructura TecnolÃ³gica para IA")
    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    print(f"PDF generado: {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    build()

