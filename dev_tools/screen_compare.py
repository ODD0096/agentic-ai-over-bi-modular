"""Before/after images of a screen change (CLAUDE.md, "Screenshots of every screen change").

For every ``before/<name>.png`` with an ``after/<name>.png`` in the folder it writes ``compare/<name>.png``: the before
image, the after image, and the after image faded with every changed pixel in red, side by side. It then writes the
folder's ``README.md`` table: each screen and size with the share of pixels that changed.

    uv run python -m dev_tools.screen_compare docs/verification/<date>-<subject>
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

GAP, HEAD = 16, 28


def compare(before: Path, after: Path, out: Path) -> float:
    """Writes the side-by-side image; returns the share of pixels that changed (0..1)."""
    a, b = Image.open(before).convert("RGB"), Image.open(after).convert("RGB")
    w, h = max(a.width, b.width), max(a.height, b.height)
    pa, pb = Image.new("RGB", (w, h), "white"), Image.new("RGB", (w, h), "white")
    pa.paste(a), pb.paste(b)
    mask = (
        ImageChops.difference(pa, pb).convert("L").point(lambda v: 255 if v > 24 else 0)
    )
    changed = sum(mask.histogram()[255:]) / (w * h)
    diff = Image.blend(pb, Image.new("RGB", (w, h), "white"), 0.7)
    diff.paste(Image.new("RGB", (w, h), (220, 30, 30)), mask=mask)
    sheet = Image.new("RGB", (3 * w + 2 * GAP, h + HEAD), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (img, title) in enumerate(
        ((pa, "before"), (pb, "after"), (diff, f"changed: {changed:.1%}"))
    ):
        x = i * (w + GAP)
        draw.text((x + 4, 8), title, fill="black")
        sheet.paste(img, (x, HEAD))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return changed


def run(folder: Path) -> list[tuple[str, float | None]]:
    """Compares every pair in the folder and writes its README table; a screen without a partner is listed as such."""
    names = sorted(
        {p.name for p in (folder / "before").glob("*.png")}
        | {p.name for p in (folder / "after").glob("*.png")}
    )
    rows: list[tuple[str, float | None]] = []
    for n in names:
        b, a = folder / "before" / n, folder / "after" / n
        rows.append(
            (
                n,
                compare(b, a, folder / "compare" / n)
                if b.exists() and a.exists()
                else None,
            )
        )
    lines = [
        f"# {folder.name}",
        "",
        "Screens before and after the change, at 1440, 1280 and 390 px. `compare/` shows before, after, and the",
        "after image with every changed pixel in red.",
        "",
        "| Screen | Changed | Compare |",
        "|---|---|---|",
    ]
    for n, c in rows:
        lines.append(
            f"| {n} | {'only one side' if c is None else f'{c:.1%}'} | {'—' if c is None else f'[compare/{n}](compare/{n})'} |"
        )
    (folder / "README.md").write_text("\n".join(lines) + "\n")
    return rows


if __name__ == "__main__":
    for name, share in run(Path(sys.argv[1])):
        print(f"{name}: {'only one side' if share is None else f'{share:.1%} changed'}")
