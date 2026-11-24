"""Turn a file into anchored sections. Only formats we can parse faithfully with what is installed (ADR-06).

Supported: .txt / .md (pages split on form feed ``\\f``, sections on Markdown headings), .html / .htm (headings),
.csv (row blocks with the header repeated), .pptx (one section per slide, python-pptx), .docx (sections on Word
heading styles) and .xlsx (row blocks per sheet) — the last two read with the standard library only (ADR-16).
Everything else — PDF, legacy .doc/.xls, images, scans — raises :class:`Unsupported`; nothing is guessed.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from html.parser import HTMLParser

MAX_BYTES = 5 * 1024 * 1024
MAX_UNPACKED_BYTES = 50 * 1024 * 1024  # zip-bomb guard for OOXML
_TEXT_EXT = {".txt", ".md", ".markdown"}
_HTML_EXT = {".html", ".htm"}
_CSV_EXT = {".csv"}
_PPTX_EXT = {".pptx"}
_DOCX_EXT = {".docx"}
_XLSX_EXT = {".xlsx"}
SUPPORTED = sorted(_TEXT_EXT | _HTML_EXT | _CSV_EXT | _PPTX_EXT | _DOCX_EXT | _XLSX_EXT)


class Unsupported(ValueError):
    """This file cannot be parsed faithfully here; the reason is recorded on the document."""


@dataclass(frozen=True)
class Section:
    anchor: str  # human citation anchor, e.g. "p. 2 · §3.1 Price escalation", "slide 4", "rows 2-21"
    anchor_kind: str  # page_section | section | slide | rows
    title: str
    text: str


def _ext(filename: str) -> str:
    m = re.search(r"(\.[A-Za-z0-9]+)$", filename or "")
    return m.group(1).lower() if m else ""


def _decode(data: bytes) -> str:
    if b"\x00" in data[:4096]:
        raise Unsupported("binary content in a text file")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise Unsupported("text is not UTF-8") from exc


_HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*#*\s*$")


def _markdown(text: str) -> list[Section]:
    pages = text.split("\f")
    multi_page = len(pages) > 1
    out: list[Section] = []
    for page_no, page in enumerate(pages, start=1):
        title, buf = "", []

        def flush() -> None:
            body = "\n".join(buf).strip()
            if body:
                where = f"p. {page_no}" if multi_page else ""
                sec = f"§{title}" if title else ""
                anchor = " · ".join(x for x in (where, sec) if x) or "document"
                out.append(
                    Section(
                        anchor, "page_section" if multi_page else "section", title, body
                    )
                )

        for line in page.splitlines():
            m = _HEADING.match(line)
            if m:
                flush()
                title, buf = m.group(2).strip(), []
            else:
                buf.append(line)
        flush()
    return out


class _HtmlText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.sections: list[tuple[str, list[str]]] = [("", [])]
        self._skip = 0
        self._in_heading = False
        self._heading: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:  # noqa: ARG002
        if tag in ("script", "style", "noscript", "template"):
            self._skip += 1
        elif tag in ("h1", "h2", "h3"):
            self._in_heading, self._heading = True, []
        elif tag in ("p", "br", "li", "tr", "div"):
            self.sections[-1][1].append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript", "template") and self._skip:
            self._skip -= 1
        elif tag in ("h1", "h2", "h3") and self._in_heading:
            self._in_heading = False
            self.sections.append((" ".join("".join(self._heading).split()), []))

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        (self._heading if self._in_heading else self.sections[-1][1]).append(data)


def _html(text: str) -> list[Section]:
    p = _HtmlText()
    p.feed(text)
    out = []
    for title, parts in p.sections:
        body = re.sub(r"\n\s*\n+", "\n\n", "".join(parts)).strip()
        if body:
            out.append(
                Section(f"§{title}" if title else "document", "section", title, body)
            )
    return out


def _csv(text: str, block: int = 20) -> list[Section]:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return []
    header, body = rows[0], rows[1:]
    out = []
    for start in range(0, len(body), block):
        part = body[start : start + block]
        lines = [", ".join(f"{h}: {v}" for h, v in zip(header, r)) for r in part]
        first, last = (
            start + 2,
            start + 1 + len(part),
        )  # spreadsheet row numbers (header is row 1)
        out.append(Section(f"rows {first}-{last}", "rows", "", "\n".join(lines)))
    return out


def _pptx(data: bytes) -> list[Section]:
    if not data.startswith(b"PK\x03\x04"):
        raise Unsupported("not a PowerPoint (OOXML) file")
    import zipfile  # noqa: PLC0415

    from pptx import Presentation  # noqa: PLC0415

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            unpacked = sum(i.file_size for i in z.infolist())
    except zipfile.BadZipFile as exc:
        raise Unsupported("PowerPoint file is not a valid archive") from exc
    if unpacked > MAX_UNPACKED_BYTES:
        raise Unsupported("PowerPoint file expands beyond the size limit")

    try:
        deck = Presentation(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise Unsupported("PowerPoint file could not be read") from exc
    out = []
    for n, slide in enumerate(deck.slides, start=1):
        title = ""
        if slide.shapes.title is not None and slide.shapes.title.has_text_frame:
            title = slide.shapes.title.text_frame.text.strip()
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame and shape != slide.shapes.title:
                texts.append(shape.text_frame.text)
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    texts.append(" | ".join(c.text for c in row.cells))
        body = "\n".join(t.strip() for t in texts if t and t.strip())
        if body or title:
            out.append(
                Section(
                    f"slide {n}" + (f" · {title}" if title else ""),
                    "slide",
                    title,
                    body or title,
                )
            )
    return out


# ---- OOXML with the standard library (ADR-16): zip + XML, size-guarded, no external entities

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _ooxml(data: bytes, kind: str) -> "dict[str, bytes]":
    import zipfile  # noqa: PLC0415

    if not data.startswith(b"PK\x03\x04"):
        raise Unsupported(f"not a {kind} (OOXML) file")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if sum(i.file_size for i in infos) > MAX_UNPACKED_BYTES:
                raise Unsupported(f"{kind} file expands beyond the size limit")
            return {
                i.filename: z.read(i)
                for i in infos
                if i.filename.endswith((".xml", ".rels"))
            }
    except zipfile.BadZipFile as exc:
        raise Unsupported(f"{kind} file is not a valid archive") from exc


def _xml(raw: bytes):  # noqa: ANN202 — xml.etree Element
    import xml.etree.ElementTree as ET  # noqa: PLC0415

    if b"<!DOCTYPE" in raw[:2048] or b"<!ENTITY" in raw:
        raise Unsupported("XML with a document type or entities is not read")
    try:
        return ET.fromstring(raw)  # noqa: S314 — DOCTYPE/ENTITY refused above
    except ET.ParseError as exc:
        raise Unsupported("the file's XML could not be read") from exc


def _docx(data: bytes) -> list[Section]:
    parts = _ooxml(data, "Word")
    if "word/document.xml" not in parts:
        raise Unsupported("Word file has no document part")
    body = _xml(parts["word/document.xml"]).find(f"{_W}body")
    if body is None:
        return []
    out: list[Section] = []
    title, buf = "", []

    def flush() -> None:
        text = "\n".join(b for b in buf if b.strip()).strip()
        if text:
            out.append(
                Section(f"§{title}" if title else "document", "section", title, text)
            )

    for block in body:
        if block.tag == f"{_W}p":
            style = block.find(f"{_W}pPr/{_W}pStyle")
            style_id = (style.get(f"{_W}val") or "") if style is not None else ""
            text = "".join(t.text or "" for t in block.iter(f"{_W}t")).strip()
            if style_id.lower().startswith(("heading", "title")) and text:
                flush()
                title, buf = text, []
            elif text:
                buf.append(text)
        elif block.tag == f"{_W}tbl":
            for row in block.iter(f"{_W}tr"):
                cells = [
                    "".join(t.text or "" for t in c.iter(f"{_W}t")).strip()
                    for c in row.iter(f"{_W}tc")
                ]
                buf.append(" | ".join(cells))
    flush()
    return out


def _col_index(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref or "A").group(0):  # type: ignore[union-attr]
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def _xlsx(data: bytes, block: int = 20) -> list[Section]:
    parts = _ooxml(data, "Excel")
    shared: list[str] = []
    if "xl/sharedStrings.xml" in parts:
        for si in _xml(parts["xl/sharedStrings.xml"]).iter(f"{_S}si"):
            shared.append("".join(t.text or "" for t in si.iter(f"{_S}t")))
    if "xl/workbook.xml" not in parts:
        raise Unsupported("Excel file has no workbook part")
    rels = {}
    if "xl/_rels/workbook.xml.rels" in parts:
        for rel in _xml(parts["xl/_rels/workbook.xml.rels"]):
            rels[rel.get("Id")] = "xl/" + (rel.get("Target") or "").lstrip(
                "/"
            ).removeprefix("xl/")
    out: list[Section] = []
    for sheet in _xml(parts["xl/workbook.xml"]).iter(f"{_S}sheet"):
        name = sheet.get("name") or "Sheet"
        path = rels.get(sheet.get(f"{_R}id") or "", "")
        if path not in parts:
            continue
        rows: list[list[str]] = []
        for r in _xml(parts[path]).iter(f"{_S}row"):
            cells: dict[int, str] = {}
            for c in r.iter(f"{_S}c"):
                t = c.get("t")
                v = c.find(f"{_S}v")
                if (
                    t == "s"
                    and v is not None
                    and (v.text or "").isdigit()
                    and int(v.text) < len(shared)
                ):
                    val = shared[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter(f"{_S}t"))
                else:
                    val = (v.text or "") if v is not None else ""
                cells[_col_index(c.get("r") or "")] = val
            if cells:
                rows.append([cells.get(i, "") for i in range(max(cells) + 1)])
        if not rows:
            continue
        header, body_rows = rows[0], rows[1:]
        for start in range(0, len(body_rows), block):
            part = body_rows[start : start + block]
            lines = [
                ", ".join(f"{h}: {v}" for h, v in zip(header, row) if v != "")
                for row in part
            ]
            out.append(
                Section(
                    f"sheet {name} · rows {start + 2}-{start + 1 + len(part)}",
                    "rows",
                    name,
                    "\n".join(lines),
                )
            )
    return out



# PDF (owner decision, 19 Nov 2026: financial statements arrive as PDF): the text layer only, read with the standard
# library. Each page's content streams (plain or FlateDecode) are scanned for text-showing operators (Tj, TJ, ', ")
# between BT and ET; a line break where the text matrix moves (Td, TD, T*, Tm). A PDF without a text layer (a scan) is
# refused with that reason: no OCR. Encrypted or object-stream-only PDFs are refused as well.
_PDF_STREAM = re.compile(rb"<<(.*?)>>\s*stream\r?\n(.*?)\r?\nendstream", re.S)
_PDF_TOKEN = re.compile(rb"\((?:\\.|[^\\)])*\)|\[[^\]]*\]|-?\d*\.?\d+|T\*|TL|Td|TD|Tm|Tj|TJ|Tf|'|\"|BT|ET")
_PDF_NUMBER = re.compile(rb"-?\d*\.?\d+")


def _pdf_string(raw: bytes) -> str:
    out, i = bytearray(), 1
    while i < len(raw) - 1:
        c = raw[i]
        if c == 0x5C:  # backslash
            i += 1
            n = raw[i : i + 1]
            esc = {b"n": b"\n", b"r": b"", b"t": b" ", b"b": b"", b"f": b"", b"(": b"(", b")": b")", b"\\": b"\\"}
            if n in esc:
                out += esc[n]
            elif n.isdigit():
                j = i
                while j < i + 3 and raw[j : j + 1].isdigit():
                    j += 1
                out.append(int(raw[i:j], 8) & 0xFF)
                i = j - 1
        else:
            out.append(c)
        i += 1
    return out.decode("latin-1")


def _pdf_page_text(stream: bytes) -> str:
    """The page's text, line by line as it is laid out: every piece of text is placed where the text matrix puts it
    (Td, TD, Tm, T*, TL), pieces on one height form one line, read left to right and joined with two spaces (a
    statement's label and its figures stay apart)."""
    pieces: list[tuple[float, float, int, str]] = []  # (y, x, order, text)
    args: list[bytes] = []
    lx = ly = 0.0
    leading = 0.0
    inside = False
    for m in _PDF_TOKEN.finditer(stream):
        tok = m.group(0)
        if tok == b"BT":
            inside, lx, ly, args = True, 0.0, 0.0, []
            continue
        if tok == b"ET":
            inside, args = False, []
            continue
        if not inside:
            continue
        if _PDF_NUMBER.fullmatch(tok):
            args.append(tok)
            continue
        nums = [float(a) for a in args if _PDF_NUMBER.fullmatch(a)]
        if tok == b"TL" and nums:
            leading = nums[-1]
        elif tok in (b"Td", b"TD") and len(nums) >= 2:
            lx, ly = lx + nums[-2], ly + nums[-1]
            if tok == b"TD":
                leading = -nums[-1]
        elif tok == b"Tm" and len(nums) >= 6:
            lx, ly = nums[-2], nums[-1]
        elif tok == b"T*":
            ly -= leading
        elif tok.startswith(b"(") or tok.startswith(b"["):
            if tok.startswith(b"("):
                text = _pdf_string(tok)
            else:
                text = "".join(_pdf_string(x) for x in re.findall(rb"\((?:\\.|[^\\)])*\)", tok))
            args.append(b"(")  # the operator that follows (Tj, TJ, ' or ") shows it
            pieces.append((ly, lx, len(pieces), text))
            continue
        elif tok in (b"'", b'"'):
            ly -= leading
            if pieces and pieces[-1][2] == len(pieces) - 1:
                y0, x0, n, text = pieces[-1]
                pieces[-1] = (ly, lx, n, text)
        args = []
    lines: list[tuple[float, list[tuple[float, int, str]]]] = []
    for y, x, n, text in sorted(pieces, key=lambda p: (-p[0], p[1], p[2])):
        if lines and abs(lines[-1][0] - y) <= 2:
            lines[-1][1].append((x, n, text))
        else:
            lines.append((y, [(x, n, text)]))
    out = []
    for _y, parts in lines:
        parts.sort()
        row, last_x = "", None
        for x, _n, text in parts:
            row += text if last_x is None or abs(x - last_x) < 0.5 else "  " + text
            last_x = x
        if row.strip():
            out.append(row.rstrip())
    return "\n".join(out)


def _pdf(data: bytes) -> list[Section]:
    import zlib  # noqa: PLC0415

    if not data.startswith(b"%PDF"):
        raise Unsupported("not a PDF file")
    if b"/Encrypt" in data:
        raise Unsupported("encrypted PDF is not supported")
    pages: list[str] = []
    for m in _PDF_STREAM.finditer(data):
        head, body = m.group(1), m.group(2)
        if b"/Subtype /Image" in head or b"/Subtype/Image" in head:
            continue
        if b"/FlateDecode" in head:
            try:
                body = zlib.decompress(body)
            except zlib.error:
                continue
        if b"BT" not in body:
            continue
        text = _pdf_page_text(body)
        if text.strip():
            pages.append(text)
    if not pages:
        raise Unsupported("PDF has no text layer (a scan); OCR is not supported")
    return [Section(f"p. {n}", "page_section", "", t) for n, t in enumerate(pages, 1)]


def parse(filename: str, data: bytes) -> list[Section]:
    if len(data) > MAX_BYTES:
        raise Unsupported(f"file larger than {MAX_BYTES // (1024 * 1024)} MB")
    ext = _ext(filename)
    if ext in _TEXT_EXT:
        sections = _markdown(_decode(data))
    elif ext in _HTML_EXT:
        sections = _html(_decode(data))
    elif ext in _CSV_EXT:
        sections = _csv(_decode(data))
    elif ext in _PPTX_EXT:
        sections = _pptx(data)
    elif ext in _DOCX_EXT:
        sections = _docx(data)
    elif ext in _XLSX_EXT:
        sections = _xlsx(data)
    elif ext == ".pdf":
        sections = _pdf(data)
    elif ext == ".doc":
        raise Unsupported("legacy Word (.doc) is not supported; save as .docx")
    elif ext in (".xls", ".xlsm"):
        raise Unsupported(
            "legacy or macro-enabled Excel is not supported; save as .xlsx"
        )
    else:
        raise Unsupported(f"file type {ext or '(none)'} is not supported")
    if not sections:
        raise Unsupported("no extractable text")
    return sections
