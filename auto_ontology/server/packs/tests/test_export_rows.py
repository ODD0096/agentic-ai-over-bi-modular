"""PDF and Excel exports of dashboards: drawn from the tiles' own rows, with the as-of date on the face."""

import io
from datetime import date

import openpyxl

from auto_ontology.server.packs.reports import tile_table, to_pdf, to_xlsx

DOC = {
    "organisation": "Test Org",
    "as_of": "2026-10-31",
    "scope": "1 Jan 2026 – 31 Oct 2026",
    "dashboards": [
        {
            "title": "Executive Overview",
            "tiles": [
                {
                    "title": "Headline figures",
                    "columns": ["label", "value"],
                    "rows": [["EBITDA", 15008.0], ["Opex", 7082.0]],
                },
            ],
        },
        {
            "title": "Executive Overview",
            "tiles": [],
        },  # a second sheet with the same name gets a suffix
    ],
}


def test_tile_table_keeps_rows_and_drops_nested() -> None:
    cols, rows = tile_table(
        {
            "rows": [
                {"x": date(2026, 10, 1), "value": 1.5, "meta": {"a": 1}},
                {"x": "b", "value": None},
            ]
        }
    )
    assert cols == ["x", "value"]
    assert rows == [["2026-10-01", 1.5], ["b", None]]


def test_xlsx_has_rows_and_as_of() -> None:
    wb = openpyxl.load_workbook(io.BytesIO(to_xlsx(DOC)))
    assert len(wb.sheetnames) == 2
    ws = wb[wb.sheetnames[0]]
    assert "2026-10-31" in ws["A2"].value
    values = [c.value for row in ws.iter_rows() for c in row]
    assert "EBITDA" in values and 15008 in values


def test_pdf_is_a_pdf() -> None:
    body = to_pdf(DOC)
    assert body.startswith(b"%PDF") and b"2026-10-31" in body
