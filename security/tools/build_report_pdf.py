#!/usr/bin/env python3
"""
Render a Markdown report as PDF (so the two never drift apart):

    python3 security/tools/build_report_pdf.py                  # SECURITY-AUDIT.md -> Security-Audit-Report.pdf
    python3 security/tools/build_report_pdf.py SOURCE.md OUT.pdf

Handles what the reports use: headings (#, ##, ###), paragraphs, bullet lists, pipe tables, **bold**, `code` and [links](url).
Requires reportlab.
"""

import re
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import (
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "audits" / "SECURITY-AUDIT.md"
OUT = HERE.parent / "audits" / "Security-Audit-Report.pdf"

MAROON = colors.HexColor("#A03A43")
INK = colors.HexColor("#1f1a1b")
MUTED = colors.HexColor("#6b6164")
LINE = colors.HexColor("#e6dfe0")
SEVERITY = {
    "crit": colors.HexColor("#7f1d1d"),
    "high": colors.HexColor("#c2410c"),
    "medium": colors.HexColor("#b45309"),
    "low": colors.HexColor("#4d7c0f"),
    "info": colors.HexColor("#475569"),
}

base = getSampleStyleSheet()
TITLE = ParagraphStyle(
    "T",
    parent=base["Title"],
    fontName="Helvetica-Bold",
    fontSize=17,
    leading=21,
    textColor=INK,
    alignment=0,
    spaceAfter=6,
)
H2 = ParagraphStyle(
    "H2",
    parent=base["Heading2"],
    fontName="Helvetica-Bold",
    fontSize=12.5,
    textColor=MAROON,
    spaceBefore=10,
    spaceAfter=4,
    keepWithNext=1,
)
H3 = ParagraphStyle(
    "H3",
    parent=base["Heading3"],
    fontName="Helvetica-Bold",
    fontSize=10.5,
    leading=13,
    spaceBefore=7,
    spaceAfter=3,
    textColor=INK,
)
BODY = ParagraphStyle(
    "B",
    parent=base["Normal"],
    fontName="Helvetica",
    fontSize=8.6,
    leading=11.8,
    textColor=INK,
    spaceAfter=4,
)
CELL = ParagraphStyle("C", parent=BODY, fontSize=7.4, leading=9.3, spaceAfter=0)
HEAD = ParagraphStyle("H", parent=CELL, fontName="Helvetica-Bold")
SEV = ParagraphStyle("S", parent=HEAD, textColor=colors.white, alignment=1)


def inline(text):
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    # code spans first, kept aside so emphasis markers inside them (KPI_<SOURCE>_URL) stay literal
    spans = []
    text = re.sub(r"`([^`]+)`", lambda m: spans.append(m.group(1)) or f"\x00{len(spans) - 1}\x00", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)([^*]+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", text)
    text = re.sub(r"(?<![\w_])_(?!\s)([^_]+?)(?<!\s)_(?![\w_])", r"<i>\1</i>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1", text)
    text = re.sub(r"\x00(\d+)\x00", lambda m: f'<font face="Courier" size="7.6">{spans[int(m.group(1))]}</font>', text)
    return text


def severity_colour(text):
    key = text.strip().lower()
    for name, colour in SEVERITY.items():
        if key.startswith(name):
            return colour
    return None


def table(rows, width):
    header, body = rows[0], rows[1:]
    columns = len(header)
    # wider columns for longer text
    lengths = [
        max(len(row[i]) if i < len(row) else 0 for row in rows) for i in range(columns)
    ]
    # short columns (IDs, severities) get just enough room for their longest word; the rest share what's left
    fixed = {
        i: max(
            stringWidth(word, "Helvetica-Bold", 7.4)
            for row in rows
            if i < len(row)
            for word in row[i].split() or [""]
        )
        + 10
        for i, length in enumerate(lengths)
        if length <= 10
    }
    flexible = {
        i: min(max(length, 6), 110)
        for i, length in enumerate(lengths)
        if i not in fixed
    }
    remaining = width - sum(fixed.values())
    widths = [
        fixed[i] if i in fixed else remaining * flexible[i] / sum(flexible.values())
        for i in range(columns)
    ]
    # never narrower than a column's longest word (a word split over two lines reads badly); the room that takes
    # comes from the wider flexible columns
    floors = {
        i: max(
            stringWidth(word, "Helvetica-Bold", 7.4)
            for row in rows
            if i < len(row)
            for word in row[i].split() or [""]
        )
        + 10
        for i in flexible
    }
    short = {i for i in flexible if widths[i] < floors[i]}
    if short and len(short) < len(flexible):
        needed = sum(floors[i] - widths[i] for i in short)
        donors = [i for i in flexible if i not in short]
        spare = sum(widths[i] for i in donors)
        for i in short:
            widths[i] = floors[i]
        for i in donors:
            widths[i] -= needed * widths[i] / spare
    sev_col = next(
        (i for i, cell in enumerate(header) if cell.strip().lower().startswith("sev")),
        None,
    )
    data = [[Paragraph(inline(cell), HEAD) for cell in header]]
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f4eeef")),
        ("LINEBELOW", (0, 0), (-1, 0), 0.8, MAROON),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    for r, row in enumerate(body, start=1):
        row = (row + [""] * columns)[:columns]
        cells = []
        for c, cell in enumerate(row):
            colour = severity_colour(cell) if c == sev_col else None
            cells.append(Paragraph(inline(cell), SEV if colour else CELL))
            if colour:
                style += [
                    ("BACKGROUND", (c, r), (c, r), colour),
                    ("VALIGN", (c, r), (c, r), "MIDDLE"),
                ]
        data.append(cells)
    result = Table(data, colWidths=widths, repeatRows=1)
    result.setStyle(TableStyle(style))
    return result


def parse(markdown, width):
    story, paragraph, bullets, rows = [], [], [], []

    def flush():
        nonlocal paragraph, bullets, rows
        if paragraph:
            story.append(Paragraph(inline(" ".join(paragraph)), BODY))
            paragraph = []
        if bullets:
            story.append(
                ListFlowable(
                    [
                        ListItem(Paragraph(inline(item), BODY), leftIndent=10)
                        for item in bullets
                    ],
                    bulletType="bullet",
                    start="•",
                    leftIndent=10,
                )
            )
            bullets = []
        if rows:
            story.append(table(rows, width))
            story.append(Spacer(1, 4))
            rows = []

    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.startswith("# "):
            flush()
            story.append(Paragraph(inline(line[2:]), TITLE))
        elif line.startswith("## "):
            flush()
            story.append(Paragraph(inline(line[3:]), H2))
        elif line.startswith("### "):
            flush()
            story.append(Paragraph(inline(line[4:]), H3))
        elif line.startswith("|"):
            if paragraph or bullets:
                flush()
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell) for cell in cells if cell):
                continue
            rows.append(cells)
        elif line.startswith("- "):
            if paragraph or rows:
                flush()
            bullets.append(line[2:])
        elif line.startswith("  ") and bullets:
            bullets[-1] += " " + line.strip()
        elif not line.strip():
            flush()
        else:
            if rows or bullets:
                flush()
            paragraph.append(line.strip())
    flush()
    return story


def page(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(MAROON)
    canvas.rect(0, A4[1] - 6, A4[0], 6, stroke=0, fill=1)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, f"Eaglelion - {FOOTER} - Confidential")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


FOOTER = "Security audit report"


def main():
    global FOOTER
    source = Path(sys.argv[1]) if len(sys.argv) > 2 else SOURCE
    out = (
        Path(sys.argv[2])
        if len(sys.argv) > 2
        else Path(sys.argv[1])
        if len(sys.argv) > 1
        else OUT
    )
    markdown = source.read_text()
    # the report's own title ("# Security checklist report — Eaglelion — ...") names the PDF and its footer
    heading = next(
        (line[2:] for line in markdown.splitlines() if line.startswith("# ")),
        "Security report",
    )
    FOOTER = heading.split(" — ")[0]
    doc = SimpleDocTemplate(
        str(out),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=17 * mm,
        title=FOOTER,
        subject=heading,
    )
    doc.build(parse(markdown, A4[0] - 36 * mm), onFirstPage=page, onLaterPages=page)
    print(f"written {out}")


if __name__ == "__main__":
    main()
