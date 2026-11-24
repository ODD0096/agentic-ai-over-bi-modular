"""Before/after comparison of a screen change (dev_tools/screen_compare.py)."""

from pathlib import Path

from PIL import Image

from dev_tools import screen_compare


def _png(path: Path, colour: str, box: tuple[int, int, int, int] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (100, 50), "white")
    if box:
        img.paste(Image.new("RGB", (box[2] - box[0], box[3] - box[1]), colour), box[:2])
    img.save(path)


def test_a_changed_area_is_measured_and_drawn(tmp_path: Path):
    _png(tmp_path / "before/x-1440x900.png", "white")
    _png(tmp_path / "after/x-1440x900.png", "black", (0, 0, 10, 50))
    rows = screen_compare.run(tmp_path)
    assert rows == [("x-1440x900.png", 0.1)]
    sheet = Image.open(tmp_path / "compare/x-1440x900.png")
    assert sheet.width == 3 * 100 + 2 * screen_compare.GAP
    assert "10.0%" in (tmp_path / "README.md").read_text()


def test_identical_screens_show_no_change_and_a_lone_image_is_reported(tmp_path: Path):
    _png(tmp_path / "before/a.png", "white")
    _png(tmp_path / "after/a.png", "white")
    _png(tmp_path / "after/b.png", "white")
    assert screen_compare.run(tmp_path) == [("a.png", 0.0), ("b.png", None)]
    assert "only one side" in (tmp_path / "README.md").read_text()
