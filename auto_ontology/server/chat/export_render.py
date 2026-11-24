"""Render a chat export (a list of blocks) as PDF or Word, in the look of the app's deck engine.

PowerPoint is drawn by the deck engine itself (``server/chat/export_deck.py``). PDF and Word follow it: the
organisation's PowerPoint format skill (accent, callout colour, heading and body font), the organisation's name and an
accent rule at the top, tables with a dark header row and zebra rows, right-aligned numbers, the source on every page.
No new dependency: both are written with the standard library. The PDF uses the standard Helvetica fonts, so
non-Latin text shows as "?" in the PDF only — Word keeps it. Titles are never cut: they wrap.

Blocks: ``("org", str)``, ``("title", str)``, ``("subtitle", str)``, ``("h", str)``, ``("p", str)``,
``("note", str)``, ``("table", Table)``.
"""

from __future__ import annotations

import io
import math
import zipfile
from dataclasses import dataclass, field
from typing import Any
from xml.sax.saxutils import escape


@dataclass
class Table:
    columns: list[str]
    rows: list[list[Any]]
    caption: str = ""
    total_rows: int = 0  # rows before any cap (0 = len(rows))
    numeric: list[bool] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.total_rows = self.total_rows or len(self.rows)
        if not self.numeric:
            self.numeric = [
                bool(self.rows)
                and all(_is_num(r[i]) or r[i] in (None, "") for r in self.rows)
                and any(_is_num(r[i]) for r in self.rows)
                for i in range(len(self.columns))
            ]


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fmt(v: Any) -> str:
    """A cell as a reader reads it: thousands separators, two decimals for fractions, nothing for null."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, int):
        return f"{v:,}"
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            return ""
        return f"{v:,.0f}" if v.is_integer() and abs(v) >= 1000 else f"{v:,.2f}"
    return str(v).replace("\n", " ")


Block = tuple[str, Any]

# the deck engine's palette (packs/deck.py): ink, body text, muted, rules, zebra rows
INK_HEX, TEXT_HEX, MUTED_HEX, LINE_HEX, ZEBRA_HEX = (
    "1B1B1F",
    "3A3A42",
    "6B6B76",
    "DDDDE2",
    "F6F6F8",
)
DEFAULT_STYLE = {
    "accent": "#5A00DB",
    "accent_soft": "#F4F0FD",
    "heading_font": "Georgia",
    "body_font": "Arial",
}
_SERIF = ("georgia", "times", "garamond", "cambria", "serif", "palatino", "book")


def _style(style: dict[str, Any] | None) -> dict[str, Any]:
    return {**DEFAULT_STYLE, **{k: v for k, v in (style or {}).items() if v}}


def _hex(h: str, fallback: str) -> str:
    h = str(h or "").lstrip("#").upper()
    return h if len(h) == 6 and all(c in "0123456789ABCDEF" for c in h) else fallback


# =========================================================================== PDF

# Helvetica advance widths (Adobe AFM, 1/1000 em) for ASCII 32..126; Latin-1 extras fall back to 556.
_HELV = [
    278, 278, 355, 556, 556, 889, 667, 191, 333, 333, 389, 584, 278, 333, 278, 278,
    556, 556, 556, 556, 556, 556, 556, 556, 556, 556, 278, 278, 584, 584, 584, 556,
    1015, 667, 667, 722, 722, 667, 611, 778, 722, 278, 500, 667, 556, 833, 722, 778,
    667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611, 278, 278, 278, 469, 556,
    333, 556, 556, 500, 556, 556, 278, 556, 556, 222, 222, 500, 222, 833, 556, 556,
    556, 556, 333, 500, 278, 556, 500, 722, 500, 500, 500, 334, 260, 334, 584,
]  # fmt: skip
_PAGE_W, _PAGE_H, _MARGIN = 595, 842, 50
_TRANSLATE = str.maketrans(
    {
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "−": "-",
        "…": "...",
    }
)


def _rgb(h: str) -> str:
    return " ".join(f"{int(h[i : i + 2], 16) / 255:.3f}" for i in (0, 2, 4))


def _win(s: str) -> bytes:
    return s.translate(_TRANSLATE).encode("cp1252", "replace")


def _width(s: str, size: float, bold: bool = False) -> float:
    w = sum(
        _HELV[ord(c) - 32] if 32 <= ord(c) <= 126 else 556
        for c in s.translate(_TRANSLATE)
    )
    return w * size / 1000 * (1.06 if bold else 1.0)


def _esc(b: bytes) -> bytes:
    return b.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _wrap(text: str, size: float, width: float, bold: bool = False) -> list[str]:
    out: list[str] = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            cand = f"{line} {word}" if line else word
            if _width(cand, size, bold) <= width or not line:
                line = cand
            else:
                out.append(line)
                line = word
        out.append(line)
    return out


def _clip(s: str, size: float, width: float, bold: bool = False) -> str:
    if _width(s, size, bold) <= width:
        return s
    while s and _width(s + "...", size, bold) > width:
        s = s[:-1]
    return s + "..."


class _Pdf:
    def __init__(self, footer: str, style: dict[str, Any]) -> None:
        self.ink, self.text_c, self.muted = (
            _rgb(INK_HEX),
            _rgb(TEXT_HEX),
            _rgb(MUTED_HEX),
        )
        self.rule, self.zebra = _rgb(LINE_HEX), _rgb(ZEBRA_HEX)
        self.accent = _rgb(_hex(style["accent"], "5A00DB"))
        self.soft = _rgb(_hex(style["accent_soft"], "F4F0FD"))
        self.serif = any(k in str(style["heading_font"]).lower() for k in _SERIF)
        self.footer = footer
        self.pages: list[list[bytes]] = []
        self.y = 0.0
        self._new()

    def _new(self) -> None:
        self.pages.append([])
        self.y = _PAGE_H - _MARGIN

    def need(self, h: float) -> bool:
        if self.y - h < _MARGIN + 24:
            self._new()
            return True
        return False

    def text(
        self,
        x: float,
        y: float,
        s: str,
        size: float,
        font: str = "/F1",
        color: str | None = None,
    ) -> None:
        self.pages[-1].append(
            f"BT {color or self.text_c} rg {font} {size} Tf {x:.1f} {y:.1f} Td (".encode()
            + _esc(_win(s))
            + b") Tj ET"
        )

    def rect(self, x: float, y: float, w: float, h: float, fill: str) -> None:
        self.pages[-1].append(
            f"{fill} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f".encode()
        )

    def line(
        self, x1: float, y1: float, x2: float, y2: float, color: str, w: float = 0.5
    ) -> None:
        self.pages[-1].append(
            f"{color} RG {w} w {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S".encode()
        )

    def para(
        self,
        s: str,
        size: float,
        font: str = "/F1",
        color: str | None = None,
        gap: float = 6,
    ) -> None:
        bold = font != "/F1"
        lead = size * 1.32
        for ln in _wrap(s, size, _PAGE_W - 2 * _MARGIN, bold):
            self.need(lead)
            self.y -= lead
            self.text(_MARGIN, self.y, ln, size, font, color)
        self.y -= gap

    def head_font(self) -> str:
        # Helvetica Bold: the layout measures text with Helvetica widths, so a serif heading would wrap and space
        # unevenly. Word uses the format skill's heading font.
        return "/F2"

    def table(self, t: Table, size: float = 8) -> None:
        avail = _PAGE_W - 2 * _MARGIN
        cells = [[fmt(v) for v in r] for r in t.rows]
        natural = [
            max([_width(c, size, True)] + [_width(r[i], size) for r in cells[:200]])
            + 12
            for i, c in enumerate(t.columns)
        ]
        widths = [max(w, 40) for w in natural]
        if sum(widths) > avail:
            widths = [w * avail / sum(widths) for w in widths]
        total = sum(widths)
        row_h = size * 2.0

        def header() -> None:
            self.y -= row_h
            self.rect(_MARGIN, self.y, total, row_h, self.ink)
            x = _MARGIN
            for i, c in enumerate(t.columns):
                s = _clip(c, size, widths[i] - 10, True)
                tx = (
                    x + widths[i] - 5 - _width(s, size, True) if t.numeric[i] else x + 5
                )
                self.text(tx, self.y + size * 0.65, s, size, "/F2", "1 1 1")
                x += widths[i]

        if t.caption:
            self.need(row_h * 3 + 14)
            self.para(t.caption, 9.5, "/F2", self.ink, 5)
        self.need(row_h * 2)
        header()
        for n, r in enumerate(cells):
            if self.need(row_h):
                header()
            self.y -= row_h
            if n % 2:
                self.rect(_MARGIN, self.y, total, row_h, self.zebra)
            x = _MARGIN
            for i, s in enumerate(r):
                s = _clip(s, size, widths[i] - 10)
                tx = x + widths[i] - 5 - _width(s, size) if t.numeric[i] else x + 5
                self.text(tx, self.y + size * 0.65, s, size, "/F1", self.ink)
                x += widths[i]
        self.line(_MARGIN, self.y, _MARGIN + total, self.y, self.rule)
        self.y -= 4
        if t.total_rows > len(t.rows):
            self.para(
                f"First {len(t.rows):,} of {t.total_rows:,} rows.", 8, "/F1", self.muted
            )
        self.y -= 8

    def build(self) -> bytes:
        n = len(self.pages)
        objs: dict[int, bytes] = {1: b"<< /Type /Catalog /Pages 2 0 R >>"}
        fonts = {3: "Helvetica", 4: "Helvetica-Bold", 5: "Helvetica-Bold"}
        for k, name in fonts.items():
            objs[k] = (
                f"<< /Type /Font /Subtype /Type1 /BaseFont /{name} /Encoding /WinAnsiEncoding >>".encode()
            )
        kids = []
        for i, ops in enumerate(self.pages):
            foot = f"{self.footer}   |   {i + 1} / {n}"
            ops = [
                *ops,
                f"{self.rule} RG 0.5 w {_MARGIN} {_MARGIN - 6} m {_PAGE_W - _MARGIN} {_MARGIN - 6} l S".encode(),
                f"BT {self.muted} rg /F1 7 Tf {_MARGIN} {_MARGIN - 18} Td (".encode()
                + _esc(_win(foot))
                + b") Tj ET",
            ]
            stream = b"\n".join(ops)
            cid, pid = 6 + 2 * i, 7 + 2 * i
            objs[cid] = (
                f"<< /Length {len(stream)} >>\nstream\n".encode()
                + stream
                + b"\nendstream"
            )
            objs[pid] = (
                f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {_PAGE_W} {_PAGE_H}] /Contents {cid} 0 R "
                "/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> >>"
            ).encode()
            kids.append(f"{pid} 0 R")
        objs[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {n} >>".encode()
        out = io.BytesIO()
        out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets = {}
        for k in sorted(objs):
            offsets[k] = out.tell()
            out.write(f"{k} 0 obj\n".encode() + objs[k] + b"\nendobj\n")
        xref = out.tell()
        size = max(objs) + 1
        out.write(f"xref\n0 {size}\n0000000000 65535 f \n".encode())
        for k in range(1, size):
            out.write(f"{offsets[k]:010d} 00000 n \n".encode())
        out.write(
            f"trailer << /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
        )
        return out.getvalue()


def to_pdf(
    blocks: list[Block], footer: str, style: dict[str, Any] | None = None
) -> bytes:
    pdf = _Pdf(footer, _style(style))
    for kind, v in blocks:
        if kind == "org":
            pdf.rect(_MARGIN, pdf.y - 3, 26, 2.2, pdf.accent)
            pdf.y -= 16
            pdf.text(_MARGIN, pdf.y, str(v).upper(), 8, "/F2", pdf.muted)
            pdf.y -= 18
        elif kind == "title":
            pdf.para(v, 22, pdf.head_font(), pdf.ink, 4)
        elif kind == "subtitle":
            pdf.para(v, 10, "/F1", pdf.muted, 8)
            pdf.line(_MARGIN, pdf.y + 2, _PAGE_W - _MARGIN, pdf.y + 2, pdf.rule)
            pdf.y -= 10
        elif kind == "h":
            pdf.need(80)
            pdf.y -= 8
            pdf.para(v, 14, pdf.head_font(), pdf.ink, 2)
            pdf.rect(_MARGIN, pdf.y - 5, 30, 1.6, pdf.accent)
            pdf.y -= 14
        elif kind == "p":
            pdf.para(v, 10.5, "/F1", pdf.text_c, 6)
        elif kind == "note":
            pdf.need(30)
            lines = _wrap(v, 8.5, _PAGE_W - 2 * _MARGIN - 16)
            h = len(lines) * 8.5 * 1.32 + 8
            pdf.rect(_MARGIN, pdf.y - h, _PAGE_W - 2 * _MARGIN, h, pdf.soft)
            pdf.rect(_MARGIN, pdf.y - h, 2.4, h, pdf.accent)
            y = pdf.y - 4
            for ln in lines:
                y -= 8.5 * 1.32
                pdf.text(_MARGIN + 10, y + 2, ln, 8.5, "/F1", pdf.ink)
            pdf.y -= h + 8
        elif kind == "table":
            pdf.table(v)
    return pdf.build()


# =========================================================================== DOCX

_W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _run(
    text: str,
    bold: bool = False,
    size: int | None = None,
    color: str | None = None,
    font: str | None = None,
) -> str:
    props = "".join(
        [
            f'<w:rFonts w:ascii="{escape(font)}" w:hAnsi="{escape(font)}" w:cs="{escape(font)}"/>'
            if font
            else "",
            "<w:b/>" if bold else "",
            f'<w:color w:val="{color}"/>' if color else "",
            f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>' if size else "",
        ]
    )
    rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
    return f'<w:r>{rpr}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def _p(text: str, style: str | None = None, **kw: Any) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{_run(text, **kw)}</w:p>"


def _docx_table(t: Table, soft: str) -> str:
    def cell(text: str, header: bool, right: bool, zebra: bool) -> str:
        fill = INK_HEX if header else (ZEBRA_HEX if zebra else "FFFFFF")
        jc = '<w:jc w:val="right"/>' if right else ""
        return (
            f'<w:tc><w:tcPr><w:shd w:val="clear" w:color="auto" w:fill="{fill}"/></w:tcPr>'
            f'<w:p><w:pPr><w:spacing w:before="30" w:after="30"/>{jc}</w:pPr>'
            f"{_run(text, bold=header, size=18, color='FFFFFF' if header else INK_HEX)}</w:p></w:tc>"
        )

    border = f'<w:bottom w:val="single" w:sz="4" w:space="0" w:color="{LINE_HEX}"/>'
    rows = [
        "<w:tr><w:trPr><w:tblHeader/></w:trPr>"
        + "".join(cell(c, True, t.numeric[i], False) for i, c in enumerate(t.columns))
        + "</w:tr>"
    ]
    rows += [
        "<w:tr>"
        + "".join(
            cell(fmt(v), False, t.numeric[i], n % 2 == 1) for i, v in enumerate(r)
        )
        + "</w:tr>"
        for n, r in enumerate(t.rows)
    ]
    out = _p(t.caption, "Caption") if t.caption else ""
    out += (
        '<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/>'
        f'<w:tblBorders>{border}</w:tblBorders><w:tblCellMar><w:left w:w="100" w:type="dxa"/>'
        '<w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr>'
        + "".join(rows)
        + "</w:tbl>"
    )
    if t.total_rows > len(t.rows):
        out += _p(f"First {len(t.rows):,} of {t.total_rows:,} rows.", "Note")
    return out + "<w:p/>"


def to_docx(
    blocks: list[Block], footer: str, style: dict[str, Any] | None = None
) -> bytes:
    st = _style(style)
    accent = _hex(st["accent"], "5A00DB")
    soft = _hex(st["accent_soft"], "F4F0FD")
    head_font, body_font = escape(str(st["heading_font"])), escape(str(st["body_font"]))
    body: list[str] = []
    for kind, v in blocks:
        if kind == "org":
            body.append(_p(str(v).upper(), "Org"))
        elif kind == "title":
            body.append(_p(v, "Title"))
        elif kind == "subtitle":
            body.append(_p(v, "Subtitle"))
        elif kind == "h":
            body.append(_p(v, "Heading1"))
        elif kind == "p":
            body.append(_p(v))
        elif kind == "note":
            body.append(_p(v, "Callout"))
        elif kind == "table":
            body.append(_docx_table(v, soft))
    style_xml = (
        '<w:style w:type="paragraph" w:styleId="{id}"><w:name w:val="{name}"/><w:basedOn w:val="Normal"/>'
        '<w:pPr><w:spacing w:before="{before}" w:after="{after}"/>{ppr}</w:pPr><w:rPr>{font}{bold}'
        '<w:color w:val="{color}"/><w:sz w:val="{size}"/><w:szCs w:val="{size}"/></w:rPr></w:style>'
    )
    hf = f'<w:rFonts w:ascii="{head_font}" w:hAnsi="{head_font}" w:cs="{head_font}"/>'
    rule = f'<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="6" w:color="{LINE_HEX}"/></w:pBdr>'
    accent_bar = f'<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="{accent}"/></w:pBdr>'
    shade = f'<w:shd w:val="clear" w:color="auto" w:fill="{soft}"/>'
    styles = "".join(
        style_xml.format(**s)
        for s in (
            dict(id="Org", name="Organisation", before=0, after=120, ppr=accent_bar, font="", bold="<w:b/>",
                 color=MUTED_HEX, size=16),
            dict(id="Title", name="Title", before=0, after=80, ppr="", font=hf, bold="", color=INK_HEX, size=44),
            dict(id="Subtitle", name="Subtitle", before=0, after=240, ppr=rule, font="", bold="", color=MUTED_HEX,
                 size=20),
            dict(id="Heading1", name="heading 1", before=320, after=120, ppr='<w:outlineLvl w:val="0"/>' + accent_bar,
                 font=hf, bold="", color=INK_HEX, size=28),
            dict(id="Caption", name="caption", before=120, after=60, ppr="", font="", bold="<w:b/>", color=INK_HEX,
                 size=19),
            dict(id="Note", name="Note", before=40, after=120, ppr="", font="", bold="", color=MUTED_HEX, size=17),
            dict(id="Callout", name="Callout", before=80, after=120, ppr=accent_bar + shade, font="", bold="",
                 color=INK_HEX, size=18),
        )
    )  # fmt: skip
    footer_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:ftr xmlns:w="{_W}">'
        f'<w:p><w:pPr><w:pBdr><w:top w:val="single" w:sz="4" w:space="4" w:color="{LINE_HEX}"/></w:pBdr></w:pPr>'
        f"{_run(footer, size=14, color=MUTED_HEX)}</w:p></w:ftr>"
    )
    sect = (
        '<w:sectPr><w:footerReference w:type="default" r:id="rId2" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"/>'
        '<w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
        'w:header="567" w:footer="567" w:gutter="0"/></w:sectPr>'
    )
    files = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
        '<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml"/>'
        "</Types>",
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        "</Relationships>",
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/footer" Target="footer1.xml"/>'
        "</Relationships>",
        "word/styles.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{_W}">'
        f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{body_font}" w:hAnsi="{body_font}" w:cs="{body_font}"/>'
        f'<w:color w:val="{TEXT_HEX}"/><w:sz w:val="21"/><w:szCs w:val="21"/></w:rPr></w:rPrDefault>'
        '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults>'
        '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
        f"{styles}</w:styles>",
        "word/footer1.xml": footer_xml,
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{_W}">'
        f"<w:body>{''.join(body)}{sect}</w:body></w:document>",
    }
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


def render(
    blocks: list[Block], fmt_: str, footer: str, style: dict[str, Any] | None = None
) -> bytes:
    """PDF or Word in the organisation's PowerPoint format skill. PowerPoint itself is drawn by the deck engine."""
    if fmt_ == "pdf":
        return to_pdf(blocks, footer, style)
    if fmt_ == "docx":
        return to_docx(blocks, footer, style)
    raise ValueError(f"unknown export format {fmt_!r}")
