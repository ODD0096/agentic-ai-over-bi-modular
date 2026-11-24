"""Render synthetic fixture sources (Markdown, CSV) as real Office/PDF files at load time — no binaries in git.

Standard library only, except PPTX (python-pptx, already a declared dependency). The files are minimal but valid:
DOCX opens in Word (headings use the built-in Heading styles), XLSX opens in Excel (inline strings, numbers as
numbers), PDF opens in any reader (uncompressed text, Helvetica). The parser reads DOCX, XLSX and PPTX; it refuses
PDF on purpose (ADR-06/16), so a rendered PDF exercises the ``unsupported`` path with a genuine file.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
from xml.sax.saxutils import escape

_HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")


def _blocks(markdown: str) -> list[tuple[str, str]]:
    """(kind, text) blocks: ("h1".."h4", title), ("p", paragraph), ("row", "a | b | c") for table rows."""
    out: list[tuple[str, str]] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            out.append(("p", " ".join(x.strip() for x in para)))
            para.clear()

    for line in markdown.replace("\f", "\n").splitlines():
        m = _HEADING.match(line)
        if m:
            flush()
            out.append((f"h{len(m.group(1))}", m.group(2)))
        elif line.strip().startswith("|"):
            flush()
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                out.append(("row", " | ".join(cells)))
        elif not line.strip():
            flush()
        elif line.lstrip().startswith(("- ", "* ")):
            flush()
            out.append(("p", "• " + line.lstrip()[2:].strip()))
        else:
            para.append(line)
    flush()
    return out


def _zip(files: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


# --------------------------------------------------------------------------- DOCX

_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def markdown_to_docx(markdown: str) -> bytes:
    paras = []
    for kind, text in _blocks(markdown):
        t = escape(text)
        if kind.startswith("h"):
            paras.append(
                f'<w:p><w:pPr><w:pStyle w:val="Heading{kind[1]}"/></w:pPr><w:r><w:t xml:space="preserve">{t}</w:t></w:r></w:p>'
            )
        else:
            paras.append(f'<w:p><w:r><w:t xml:space="preserve">{t}</w:t></w:r></w:p>')
    styles = "".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{i}"><w:name w:val="heading {i}"/><w:basedOn w:val="Normal"/>'
        f'<w:pPr><w:outlineLvl w:val="{i - 1}"/></w:pPr><w:rPr><w:b/></w:rPr></w:style>'
        for i in range(1, 5)
    )
    return _zip(
        {
            "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
            "</Types>",
            "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
            "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
            "</Relationships>",
            "word/styles.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:styles xmlns:w="{_W_NS}">'
            '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
            f"{styles}</w:styles>",
            "word/document.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="{_W_NS}">'
            f"<w:body>{''.join(paras)}</w:body></w:document>",
        }
    )


# --------------------------------------------------------------------------- XLSX

_S_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def csv_to_xlsx(text: str, sheet: str = "Data") -> bytes:
    rows = list(csv.reader(io.StringIO(text)))
    xml_rows = []
    for i, row in enumerate(rows, start=1):
        cells = []
        for j, v in enumerate(row):
            ref = f"{_col(j)}{i}"
            if i > 1 and re.fullmatch(r"-?\d+(\.\d+)?", v.strip()):
                cells.append(f'<c r="{ref}"><v>{v.strip()}</v></c>')
            else:
                cells.append(
                    f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(v)}</t></is></c>'
                )
        xml_rows.append(f'<row r="{i}">{"".join(cells)}</row>')
    return _zip(
        {
            "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            "</Types>",
            "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            "</Relationships>",
            "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            "</Relationships>",
            "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{_S_NS}" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            f'<sheets><sheet name="{escape(sheet)}" sheetId="1" r:id="rId1"/></sheets></workbook>',
            "xl/worksheets/sheet1.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{_S_NS}">'
            f"<sheetData>{''.join(xml_rows)}</sheetData></worksheet>",
        }
    )


# --------------------------------------------------------------------------- PPTX


def markdown_to_pptx(markdown: str) -> bytes:
    """One slide per level-1/2 heading; paragraphs and table rows become the slide body."""
    from pptx import Presentation  # noqa: PLC0415

    deck = Presentation()
    slides: list[tuple[str, list[str]]] = []
    lead: list[str] = []  # lines before the first heading go on the first slide, not a slide of their own
    for kind, text in _blocks(markdown):
        if kind in ("h1", "h2"):
            slides.append((text, lead))
            lead = []
        elif not slides:
            lead.append(text)
        else:
            slides[-1][1].append(text)
    if lead:
        slides.append(("", lead))
    for title, body in slides:
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = title
        slide.placeholders[1].text = "\n".join(body)[:3000]
    buf = io.BytesIO()
    deck.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- PDF


_ASCII = str.maketrans(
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


def _pdf_text(s: str) -> str:
    s = s.translate(_ASCII).encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def markdown_to_pdf(markdown: str, lines_per_page: int = 48, scan: bool = False) -> bytes:
    """A plain, valid PDF 1.4 (uncompressed text, Helvetica 10pt, wrapped at 95 characters). `scan`: the same pages
    without a text layer (each line drawn as a grey bar, as a scanned page reads to a parser without OCR)."""
    import textwrap  # noqa: PLC0415

    lines: list[str] = []
    for kind, text in _blocks(markdown):
        if kind.startswith("h") and lines:
            lines.append("")
        lines.extend(textwrap.wrap(text, 95) or [""])
    pages = [
        lines[i : i + lines_per_page]
        for i in range(0, max(len(lines), 1), lines_per_page)
    ]
    objects: list[bytes] = []
    kids = []
    font_id = 3 + 2 * len(pages)
    for n, page in enumerate(pages):
        content_id, page_id = 3 + 2 * n, 4 + 2 * n
        kids.append(f"{page_id} 0 R")
        if scan:
            ops = ["0.6 g"] + [
                f"50 {790 - 12 * k} {min(495, 5 * len(line))} 7 re f"
                for k, line in enumerate(page)
                if line
            ]
        else:
            ops = ["BT", "/F1 10 Tf", "12 TL", "50 790 Td"]
            for line in page:
                ops.append(f"({_pdf_text(line)}) Tj T*")
            ops.append("ET")
        stream = "\n".join(ops).encode("latin-1")
        objects.append(
            f"{content_id} 0 obj << /Length {len(stream)} >> stream\n".encode()
            + stream
            + b"\nendstream endobj\n"
        )
        objects.append(
            f"{page_id} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Contents {content_id} 0 R /Resources << /Font << /F1 {font_id} 0 R >> >> >> endobj\n".encode()
        )
    head = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        f"2 0 obj << /Type /Pages /Kids [{' '.join(kids)}] /Count {len(pages)} >> endobj\n".encode(),
    ]
    tail = [
        f"{font_id} 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n".encode()
    ]
    body = head + objects + tail
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for obj in body:
        offsets.append(out.tell())
        out.write(obj)
    xref = out.tell()
    out.write(f"xref\n0 {len(body) + 1}\n0000000000 65535 f \n".encode())
    # objects are written in id order 1..n except the page/content interleave, so map ids to offsets
    by_id = {}
    for obj, off in zip(body, offsets):
        by_id[int(obj.split(b" ", 1)[0])] = off
    for i in range(1, len(body) + 1):
        out.write(f"{by_id[i]:010d} 00000 n \n".encode())
    out.write(
        f"trailer << /Size {len(body) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return out.getvalue()


def render(source_text: str, render_as: str) -> bytes:
    if render_as == "docx":
        return markdown_to_docx(source_text)
    if render_as == "pptx":
        return markdown_to_pptx(source_text)
    if render_as == "pdf":
        # the corpus's PDF documents are its "unsupported" case: delivered as scans, which the parser refuses
        # (no OCR); a PDF with a text layer is rendered with `pdf_text`
        return markdown_to_pdf(source_text, scan=True)
    if render_as == "pdf_text":
        return markdown_to_pdf(source_text)
    if render_as == "xlsx":
        return csv_to_xlsx(source_text)
    raise ValueError(f"cannot render as {render_as!r}")
