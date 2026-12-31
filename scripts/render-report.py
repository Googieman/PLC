"""Render the reviewed Markdown report with ReportLab 5.2 on Linux."""

import re
from html import escape
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

DOCS = Path(__file__).resolve().parents[1] / "docs"
INK = "#17243c"
TEXT = "#263951"
MUTED = "#50647e"
PURPLE = "#6247cc"
for name, weight in [("Body", "Regular"), ("Bold", "Bold")]:
    pdfmetrics.registerFont(
        TTFont(name, f"/usr/share/fonts/liberation/LiberationSans-{weight}.ttf")
    )
pdfmetrics.registerFontFamily("Body", normal="Body", bold="Bold")
W, H = A4
X = 47
width = W - 2 * X
sections = (DOCS / "REPORT.md").read_text().strip().split("\n---\n")
c = Canvas(str(DOCS / "REPORT.pdf"), pagesize=A4)
c.setTitle("ChronoPLC | Timing fidelity and conveyor integrity monitoring")
c.setAuthor("ChronoPLC research project")


def line(x, y, value, size=10, fg=TEXT, font="Body", right=False):
    c.setFillColor(HexColor(fg))
    c.setFont(font, size)
    (c.drawRightString if right else c.drawString)(x, y, value)


def rule(y):
    c.setStrokeColor(HexColor("#d9deeb"))
    c.setLineWidth(0.65)
    c.line(X, y, W - X, y)


def inline(s):
    s = escape(s)
    s = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", s)
    s = re.sub(r"`(.*?)`", r'<font face="Courier" size="9.5">\1</font>', s)
    return re.sub(
        r"\[(.*?)\]\((https?://[^)]+)\)", r'<a href="\2" color="#6047c9"><u>\1</u></a>', s
    )


def para(y, s, sz=11.4, fg=TEXT, bold=False, gap=10):
    style = ParagraphStyle(
        "para",
        fontName="Bold" if bold else "Body",
        textColor=HexColor(fg),
        fontSize=sz,
        leading=sz * 1.36,
        spaceAfter=0,
    )
    p = Paragraph(inline(s), style)
    _, h = p.wrap(width, 1000)
    p.drawOn(c, X, y - h)
    return y - h - gap


def table(y, raw):
    rows = [[cell.strip() for cell in row.strip("|").split("|")] for row in raw.splitlines()]
    rows.pop(1)
    n = len(rows[0])
    natural = [
        max(pdfmetrics.stringWidth(row[j], "Bold", 10.1) for row in rows) + 17 for j in range(n)
    ]
    size = min(10.1, 10.1 * (width - 17 * n) / (sum(natural) - 17 * n))
    if size < 8.5:
        raise ValueError(f"Table too wide {rows[0]}")
    sizes = [(v - 17) * size / 10.1 + 17 for v in natural]
    extra = (width - sum(sizes)) / n
    for i, row in enumerate(rows):
        c.setFillColor(HexColor(INK if i == 0 else "#eef1fa" if i % 2 else "#f9fafd"))
        y -= 25
        c.rect(X, y, width, 25, fill=1, stroke=0)
        x = X
        for j, cell in enumerate(row):
            dx = sizes[j] + extra
            line(
                x + dx - 8 if j else x + 8,
                y + 9,
                cell,
                size,
                "#ffffff" if i == 0 else INK,
                "Bold" if (i == 0 or j == 0) else "Body",
                j > 0,
            )
            x += dx
    return y - 14


for idx, body in enumerate(sections, 1):
    line(X, H - 44, "ChronoPLC", 15, INK, "Bold")
    line(
        W - X, H - 43, "INDUSTRIAL CYBERSECURITY    /    RESEARCH REPORT", 8.5, PURPLE, "Bold", True
    )
    rule(H - 57)
    rule(45)
    line(X, 28, "Timing fidelity and conveyor integrity monitoring", 9, MUTED)
    line(W - X, 28, f"{idx:02}    /    {len(sections):02}", 9, PURPLE, "Bold", True)
    y = H - 76
    for p in body.strip().split("\n\n"):
        if p.startswith("# "):
            c.bookmarkPage(str(idx))
            c.addOutlineEntry(p[2:], str(idx))
            y = para(y, p[2:], 26 if idx == 1 else 23, INK, True, 13)
        elif p.startswith("## "):
            y = para(y - 4, p[3:], 14, INK, True, 5)
        elif p.startswith("> "):
            y = para(y, p[2:], 13, PURPLE, True, 14)
        elif p.startswith("!["):
            caption, rel = re.match(r"!\[(.+?)\]\((.+?)\)", p).groups()
            img = DOCS / rel
            iw, ih = Image.open(img).size
            w = min(width, 315 * iw / ih)
            h = w * ih / iw
            c.drawImage(str(img), X + (width - w) / 2, y - h, width=w, height=h)
            y = para(y - h - 3, caption, 9.5, MUTED, False, 14)
        elif p.startswith("|"):
            y = table(y, p)
        else:
            y = para(y, p)
    print("Page", idx, "bottom", int(y))
    if y < 48:
        raise ValueError(f"Page {idx} exceeds margin")
    c.showPage()
c.save()
