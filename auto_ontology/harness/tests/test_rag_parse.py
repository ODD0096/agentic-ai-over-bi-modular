"""Parsing and chunking (D-1, D-2): structure kept, anchors stable, unsupported types declared."""

from __future__ import annotations

import pytest

from auto_ontology.harness.rag.chunk import MAX_CHARS, make_chunks
from auto_ontology.harness.rag.fixtures import read_fixture
from auto_ontology.harness.rag.parse import Unsupported, parse


def test_markdown_pages_and_sections() -> None:
    secs = parse(
        "energy_diesel_supply_agreement.md",
        read_fixture("energy_diesel_supply_agreement.md"),
    )
    anchors = [s.anchor for s in secs]
    assert "p. 2 · §2.3 Price escalation" in anchors
    assert "p. 3 · §3 Payment terms" in anchors
    esc = next(s for s in secs if s.title == "2.3 Price escalation")
    assert "8 percent" in esc.text


def test_html_drops_script_and_keeps_headings() -> None:
    secs = parse("x.html", read_fixture("energy_month_end_close_sop.html"))
    assert [s.anchor for s in secs if s.title] == [
        "§SOP FIN-12 Month-end close",
        "§Accruals",
        "§Cut-off",
        "§Review",
    ]
    assert all("tracking" not in s.text for s in secs)


def test_csv_rows_with_header() -> None:
    secs = parse("x.csv", read_fixture("energy_cost_centre_owners.csv"))
    assert (
        secs[0].anchor == "rows 2-6"
        and "owner_role: Supply Chain Manager" in secs[0].text
    )


def test_pptx_slides_and_tables() -> None:
    secs = parse("deck.pptx", read_fixture("energy_q3_review.pptx"))
    assert [s.anchor for s in secs] == [
        "slide 1 · Q3 2026 cost review",
        "slide 2 · Cost drivers",
        "slide 3 · Actions",
    ]
    assert "Renegotiate fuel index cap | Supply Chain Manager" in secs[2].text


@pytest.mark.parametrize(
    "name,data",
    [
        ("report.pdf", b"%PDF-1.7 ..."),
        ("letter.docx", b"PK\x03\x04..."),
        ("book.xlsx", b"PK\x03\x04..."),
        ("scan.png", b"\x89PNG"),
        ("fake.pptx", b"%PDF-1.7 not a deck"),
        ("binary.txt", b"\x00\x01\x02"),
        ("big.md", b"a" * (5 * 1024 * 1024 + 1)),
    ],
)
def test_pdf_unsupported(name: str, data: bytes) -> None:
    with pytest.raises(Unsupported):
        parse(name, data)


def test_chunk_ids_stable() -> None:
    data = read_fixture("energy_depreciation_policy_v1.md")
    a = make_chunks(
        parse("p.md", data), tenant_id="t", document_id="AP-07", version="v1"
    )
    b = make_chunks(
        parse("p.md", data), tenant_id="t", document_id="AP-07", version="v1"
    )
    assert [c.chunk_id for c in a] == [c.chunk_id for c in b]
    other_tenant = make_chunks(
        parse("p.md", data), tenant_id="t2", document_id="AP-07", version="v1"
    )
    assert not {c.chunk_id for c in a} & {c.chunk_id for c in other_tenant}
    assert any(c.anchor == "§3 Useful lives" and "Drilling rigs" in c.text for c in a)


def test_long_section_split_within_limit() -> None:
    text = "# Big\n\n" + " ".join(
        f"Sentence number {i} about pipelines." for i in range(400)
    )
    chunks = make_chunks(
        parse("b.md", text.encode()), tenant_id="t", document_id="d", version="v"
    )
    assert len(chunks) > 3 and all(len(c.text) <= MAX_CHARS + 20 for c in chunks)
    assert {c.anchor for c in chunks} == {"§Big"}


# --------------------------------------------------------------------------- slice 4: DOCX / XLSX / PDF (ADR-16)


def test_docx_round_trip_keeps_heading_anchors() -> None:
    from auto_ontology.harness.rag.render import markdown_to_docx

    secs = parse(
        "x.docx",
        markdown_to_docx(read_fixture("energy_diesel_supply_agreement.md").decode()),
    )
    anchors = [s.anchor for s in secs]
    assert "§2.3 Price escalation" in anchors and "§3 Payment terms" in anchors
    assert any(
        "8 percent" in s.text for s in secs if s.anchor == "§2.3 Price escalation"
    )


def test_xlsx_round_trip_reads_rows_and_numbers() -> None:
    from auto_ontology.harness.rag.render import csv_to_xlsx

    secs = parse(
        "x.xlsx",
        csv_to_xlsx("cost_centre,amount\nCC-110,1250.5\nCC-210,99\n", sheet="Owners"),
    )
    assert [s.anchor for s in secs] == ["sheet Owners · rows 2-3"]
    assert "cost_centre: CC-110, amount: 1250.5" in secs[0].text


def test_a_scanned_pdf_is_refused_with_a_reason() -> None:
    from auto_ontology.harness.rag.render import markdown_to_pdf

    data = markdown_to_pdf("# Title\n\nSome text.", scan=True)
    assert data.startswith(b"%PDF-1.4")
    with pytest.raises(Unsupported, match="PDF has no text layer"):
        parse("x.pdf", data)


def test_a_pdf_with_a_text_layer_is_read_page_by_page() -> None:
    from auto_ontology.harness.rag.render import markdown_to_pdf

    data = markdown_to_pdf("# Income statement\n\nRevenue (Q3 2026): 9,412.5\n\nNet income: 2,101.0 (a \\(b\\))")
    sections = parse("statement.pdf", data)
    assert sections[0].anchor == "p. 1"
    assert "Revenue (Q3 2026): 9,412.5" in sections[0].text and "Net income" in sections[0].text


@pytest.mark.parametrize("name", ["x.doc", "x.xls", "x.xlsm"])
def test_legacy_office_formats_are_refused(name: str) -> None:
    with pytest.raises(Unsupported):
        parse(name, b"\xd0\xcf\x11\xe0 legacy")


def test_ooxml_with_entities_is_refused() -> None:
    import io
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY a "aaaa">]><d>&a;</d>',
        )
    with pytest.raises(Unsupported, match="entities"):
        parse("x.docx", buf.getvalue())


def test_ooxml_zip_bomb_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.harness.rag import parse as parse_mod
    from auto_ontology.harness.rag.render import csv_to_xlsx

    monkeypatch.setattr(parse_mod, "MAX_UNPACKED_BYTES", 100)
    with pytest.raises(Unsupported, match="size limit"):
        parse("x.xlsx", csv_to_xlsx("a,b\n1,2\n"))
