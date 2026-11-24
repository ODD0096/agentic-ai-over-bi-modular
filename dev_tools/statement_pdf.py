"""A small writer for financial-statement PDFs: A4 pages with a letterhead, headings, tables with right-aligned figures,
rules and a footer, in Helvetica, with a real text layer (so the platform's parser can read every line back).

Used by dev_tools/gen_corvane_peers.py. Only the standard library: the page is drawn with PDF operators.
"""

from __future__ import annotations

from dataclasses import dataclass, field

W, H = 595, 842  # A4 in points
LEFT, RIGHT = 56, 539
# Helvetica advance widths (per 1000 units) for the characters a figure uses; letters fall back to an average
_WIDTH = {**{d: 556 for d in "0123456789"}, ",": 278, ".": 278, "(": 333, ")": 333, "-": 333, "%": 889, " ": 278}


def text_width(text: str, size: float) -> float:
    return sum(_WIDTH.get(c, 520) for c in text) * size / 1000


def _esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)").encode("latin-1", "replace").decode("latin-1")


def figure(v: float | None, decimals: int = 1) -> str:
    """A statement figure: thousands separated, a negative in brackets, an empty value as a dash."""
    if v is None:
        return "-"
    s = f"{abs(v):,.{decimals}f}"
    return f"({s})" if v < 0 else s


@dataclass
class Page:
    ops: list[str] = field(default_factory=list)
    y: float = H - 60

    def text(self, x: float, y: float, s: str, size: float = 9, bold: bool = False, grey: bool = False) -> None:
        colour = "0.42 0.44 0.48 rg" if grey else "0.11 0.11 0.12 rg"
        self.ops.append(f"BT {colour} /{'F2' if bold else 'F1'} {size} Tf 1 0 0 1 {x:.1f} {y:.1f} Tm ({_esc(s)}) Tj ET")

    def right(self, x: float, y: float, s: str, size: float = 9, bold: bool = False) -> None:
        self.text(x - text_width(s, size), y, s, size, bold)

    def rule(self, y: float, x1: float = LEFT, x2: float = RIGHT, width: float = 0.5, grey: float = 0.75) -> None:
        self.ops.append(f"{grey} G {width} w {x1} {y:.1f} m {x2} {y:.1f} l S")

    def band(self, y: float, h: float, rgb: tuple[float, float, float]) -> None:
        self.ops.append(f"{rgb[0]} {rgb[1]} {rgb[2]} rg 0 {y:.1f} {W} {h:.1f} re f")

    def table(self, title: str, columns: list[str], rows: list[tuple[str, str, list[str], bool]],
              widths: tuple[float, ...] = (330, 380, 460, 539)) -> None:
        """A statement table: a title, column heads (note and the periods), then rows (label, note, figures, bold)."""
        self.text(LEFT, self.y, title, 11, bold=True)
        self.y -= 18
        for x, head in zip(widths[1:], columns):
            self.right(x, self.y, head, 8, bold=True)
        self.rule(self.y - 5, width=0.8, grey=0.2)
        self.y -= 18
        for label, note, figures, bold in rows:
            if bold:
                self.rule(self.y + 11, x1=widths[0], grey=0.55)
            self.text(LEFT, self.y, label, 9, bold=bold)
            if note:
                self.right(widths[1], self.y, note, 8)
            for x, v in zip(widths[2:], figures):
                self.right(x, self.y, v, 9, bold=bold)
            self.y -= 15
        self.y -= 14

    def paragraph(self, text: str, size: float = 8.5, width_chars: int = 105) -> None:
        import textwrap  # noqa: PLC0415

        for line in textwrap.wrap(text, width_chars):
            self.text(LEFT, self.y, line, size, grey=True)
            self.y -= size + 3.5
        self.y -= 6


def render(pages: list[Page]) -> bytes:
    """The pages as one PDF 1.4 file (uncompressed content streams, Helvetica and Helvetica-Bold)."""
    n = len(pages)
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: f"<< /Type /Pages /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}] /Count {n} >>".encode(),
    }
    font_regular, font_bold = 3 + 2 * n, 4 + 2 * n
    for i, page in enumerate(pages):
        stream = "\n".join(page.ops).encode("latin-1")
        objects[3 + 2 * i] = f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        objects[4 + 2 * i] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Contents {3 + 2 * i} 0 R "
            f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> >>"
        ).encode()
    objects[font_regular] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    objects[font_bold] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for k in sorted(objects):
        offsets[k] = len(out)
        out += f"{k} 0 obj\n".encode() + objects[k] + b"\nendobj\n"
    xref = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    for k in range(1, size):
        out += f"{offsets[k]:010d} 00000 n \n".encode()
    out += f"trailer << /Size {size} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
