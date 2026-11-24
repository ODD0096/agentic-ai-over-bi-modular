"""Corvane Energy Group (fictional): its peers' interim financial statements and an industry benchmark, as PDF documents.

The owner (19 Nov 2026): "create financial statements as PDF, put them in an unstructured repository, link them to the
ontology, show them in the catalog", and "they must be real financial statements I can open, and from the dashboard I
want to see the references and pop up the exact lines, with the calculations". Every company, analyst and figure here
is invented.

The pipeline, end to end:
  1. each peer's quarter is written as a three-page interim report (income statement, statement of financial position,
     statement of cash flows, notes; the quarter against the same quarter a year earlier) and each quarter's analyst
     benchmark as a report, in `data_demo/corvane_documents/` (the document repository on disk);
  2. each PDF is ingested into the platform's document store (harness_rag, source `peer-filings`), original file kept;
  3. each PDF is read back with the platform's own parser (`harness.rag.parse`) and every statement line becomes a row
     in the warehouse schema `peers` (peer_company, peer_statement_line, industry_benchmark), with its statement, its
     exact text as printed, its document and its page;
  4. the read-only role of the warehouse is granted the schema.
The dashboard reads step 3's rows; a figure on screen is a line of a document, and the pop-up shows that line.

Runs in the backend image against the stack (`scripts/corvane_daily_refresh.sh` calls it after the warehouse):

    docker run --rm --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres -e PYTHONPATH=/app \
      -v "$PWD":/app -w /app --entrypoint python auto-ontology:latest dev_tools/gen_corvane_peers.py
"""

from __future__ import annotations

import math
import re
from datetime import date
from pathlib import Path

from dev_tools.statement_pdf import LEFT, Page, figure, render

TENANT = "corvane_energy_group"
SOURCE = "peer-filings"
OUT = Path(__file__).resolve().parent.parent / "data_demo" / "corvane_documents"
YEAR = 2026
QUARTERS = [(YEAR - 1, q) for q in (1, 2, 3)] + [(YEAR, q) for q in (1, 2, 3)]
QUARTER_END = {1: "31 March", 2: "30 June", 3: "30 September"}
BAND_Y = 768  # the letterhead band's lower edge

# id, name, home, quarterly revenue (USD m), gross margin, operating cost and G&A as shares of revenue, depreciation
# and finance costs as shares of revenue, effective tax rate, capex share, growth a year, production (kboe/d)
PEERS = [
    ("nordvik", "Nordvik Petroleum ASA", "Stavanger, Norway - North Sea upstream", 3900, .80, .22, .030, .14, .015, .55,
     .16, .02, 312),
    ("aldara", "Aldara Energy PJSC", "Abu Dhabi - integrated, Gulf", 11200, .70, .18, .025, .09, .010, .30, .10, .05, 905),
    ("sabkhat", "Sabkhat Refining & Marketing", "Dammam - refining and retail, Gulf", 6800, .32, .14, .030, .05, .012,
     .20, .06, -.03, 0),
    ("qurain", "Qurain Integrated Energy", "Tripoli - integrated, North Africa", 8400, .74, .21, .028, .12, .020, .40,
     .13, .04, 455),
]
INCOME = ["Revenue", "Cost of sales", "Gross profit", "Operating cost", "General and administrative", "EBITDA",
          "Depreciation and amortisation", "Finance costs", "Profit before tax", "Income tax", "Net income"]
TOTALS = {"Gross profit", "EBITDA", "Profit before tax", "Net income", "Total assets", "Total equity and liabilities",
          "Net cash from operating activities", "Free cash flow", "Net debt"}
NOTES = {"Revenue": "3", "Cost of sales": "4", "Operating cost": "4", "Income tax": "5", "Capital expenditure": "6",
         "Borrowings": "7"}

ANALYST = "Halden Energy Analytics"
BENCH = [  # metric, unit, p25, median, p75, drift a quarter (where lower is better P25 is the higher number)
    ("Revenue growth, year on year", "%", -1.5, 2.8, 5.9, 0.2),
    ("Gross margin", "%", 48.0, 66.5, 76.0, 0.1),
    ("EBITDA margin", "%", 31.0, 42.5, 51.0, 0.3),
    ("Operating cost and G&A to revenue", "%", 25.5, 21.0, 16.5, -0.1),
    ("Net margin", "%", 9.5, 15.0, 21.5, 0.2),
    ("Effective tax rate", "%", 41.0, 33.0, 22.0, 0.0),
    ("Capex to revenue", "%", 14.0, 10.5, 7.0, 0.0),
]


def _qlabel(y: int, q: int) -> str:
    return f"Q{q} {y}"


def peer_quarter(p: tuple, y: int, q: int) -> dict[str, float | None]:
    """One peer's quarter, every line of its three statements and notes (deterministic: a gentle seasonal wave, its own
    growth, margins that move a little; the balance sheet follows the size of the business)."""
    pid, _n, _h, rev0, gm, opx, ga, da, fin, tax, cx, g, prod = p
    k = (y - YEAR) * 4 + q
    rev = rev0 * (1 + g) ** (y - YEAR) * (1 + 0.025 * math.sin(k * 1.3 + len(pid)))
    wob = 0.012 * math.sin(k * 0.9 + rev0 / 1000)
    v: dict[str, float | None] = {"Revenue": rev, "Cost of sales": -rev * (1 - gm - wob)}
    v["Gross profit"] = v["Revenue"] + v["Cost of sales"]
    v["Operating cost"] = -rev * opx * (1 + wob)
    v["General and administrative"] = -rev * ga
    v["EBITDA"] = v["Gross profit"] + v["Operating cost"] + v["General and administrative"]
    v["Depreciation and amortisation"] = -rev * da
    v["Finance costs"] = -rev * fin
    v["Profit before tax"] = v["EBITDA"] + v["Depreciation and amortisation"] + v["Finance costs"]
    v["Income tax"] = -max(v["Profit before tax"], 0) * tax
    v["Net income"] = v["Profit before tax"] + v["Income tax"]
    size = rev0 * (1 + g) ** (y - YEAR)
    v["Property, plant and equipment"] = size * 4.1
    v["Inventories"] = size * 0.22
    v["Trade and other receivables"] = size * 0.48
    v["Cash and cash equivalents"] = size * (0.35 + 0.02 * q)
    v["Total assets"] = sum(v[x] for x in ("Property, plant and equipment", "Inventories", "Trade and other receivables",
                                          "Cash and cash equivalents"))
    v["Borrowings"] = size * fin * 40
    v["Trade and other payables"] = size * 0.41
    v["Total equity"] = v["Total assets"] - v["Borrowings"] - v["Trade and other payables"]
    v["Total equity and liabilities"] = v["Total assets"]
    v["Cash generated from operations"] = v["EBITDA"] * 0.97
    v["Income tax paid"] = v["Income tax"] * 0.95
    v["Net cash from operating activities"] = v["Cash generated from operations"] + v["Income tax paid"]
    v["Capital expenditure"] = -rev * cx
    v["Free cash flow"] = v["Net cash from operating activities"] + v["Capital expenditure"]
    v["Production (kboe/d)"] = prod * (1 + 0.01 * q) if prod else None
    v["Net debt"] = v["Borrowings"] - v["Cash and cash equivalents"]
    return {key: (round(x, 1) if x is not None else None) for key, x in v.items()}


def _letterhead(page: Page, title: str, subtitle: str, heading: str, note: str, footer: str, n: int, of: int,
                colour: tuple[float, float, float]) -> None:
    page.band(BAND_Y, 74, colour)
    page.ops.append(f"BT 1 1 1 rg /F2 15 Tf 1 0 0 1 {LEFT} 800 Tm ({title}) Tj ET")
    page.ops.append(f"BT 0.85 0.88 0.93 rg /F1 8.5 Tf 1 0 0 1 {LEFT} 784 Tm ({subtitle}) Tj ET")
    page.text(LEFT, 735, heading, 10, bold=True)
    page.text(LEFT, 721, note, 8, grey=True)
    page.rule(52, grey=0.8)
    page.text(LEFT, 40, footer, 7, grey=True)
    page.right(539, 40, f"Page {n} of {of}", 7)
    page.y = 690


def statement_pdf(p: tuple, y: int, q: int) -> bytes:
    """The peer's interim report for one quarter: three pages, the quarter against the same quarter a year earlier."""
    pid, name, home = p[0], p[1], p[2]
    cur, prior = peer_quarter(p, y, q), peer_quarter(p, y - 1, q)
    heads = ["Note", _qlabel(y, q), _qlabel(y - 1, q)]

    def rows(keys: list[str], sign: int = 1) -> list[tuple[str, str, list[str], bool]]:
        return [(k, NOTES.get(k, ""), [figure(None if cur[k] is None else sign * cur[k]),
                                       figure(None if prior[k] is None else sign * prior[k])], k in TOTALS) for k in keys]

    def head(page: Page, n: int) -> None:
        _letterhead(page, name, home, f"Interim financial statements (unaudited) - quarter ended {QUARTER_END[q]} {y}",
                    "Condensed consolidated - USD millions unless stated otherwise - brackets denote a negative",
                    f"{name} - {pid.upper()}-{y}-Q{q} - a fictional company: every figure is synthetic", n, 3,
                    (0.13, 0.20, 0.33))

    p1, p2, p3 = Page(), Page(), Page()
    head(p1, 1)
    p1.table("Condensed consolidated income statement", heads, rows(INCOME))
    p1.paragraph(f"EBITDA is profit before depreciation and amortisation, finance costs and income tax. Gross profit is "
                 f"revenue less cost of sales. The quarter is compared with the same quarter of {y - 1}.")
    head(p2, 2)
    p2.table("Condensed consolidated statement of financial position", ["Note", f"{QUARTER_END[q]} {y}",
             f"{QUARTER_END[q]} {y - 1}"], rows(["Property, plant and equipment", "Inventories",
             "Trade and other receivables", "Cash and cash equivalents", "Total assets", "Total equity", "Borrowings",
             "Trade and other payables", "Total equity and liabilities"]))
    p2.table("Condensed consolidated statement of cash flows", heads, rows(["Cash generated from operations",
             "Income tax paid", "Net cash from operating activities", "Capital expenditure", "Free cash flow"]))
    head(p3, 3)
    p3.table("Notes - operating data and net debt", heads, rows(["Production (kboe/d)"]) + [
        ("Capital spending", "6", [figure(-cur["Capital expenditure"]), figure(-prior["Capital expenditure"])], False),
        *rows(["Net debt"])])
    for title, text in [
        ("1 Basis of preparation", f"These condensed interim statements of {name} are prepared for the quarter ended "
         f"{QUARTER_END[q]} {y}. They are unaudited. The company and every figure are fictional and synthetic."),
        ("3 Revenue", "Revenue is recognised when control of the crude, gas or products passes to the customer."),
        ("4 Costs", "Cost of sales covers crude and product purchases; operating cost covers lifting, plant and "
         "transport; general and administrative covers corporate functions."),
        ("5 Income tax", "Income tax is the expected tax on the quarter's profit before tax at the group's effective rate."),
        ("7 Net debt", "Net debt is borrowings less cash and cash equivalents."),
    ]:
        p3.text(LEFT, p3.y, title, 9, bold=True)
        p3.y -= 13
        p3.paragraph(text)
    return render([p1, p2, p3])


def benchmark_pdf(y: int, q: int) -> bytes:
    k = (y - YEAR) * 4 + q
    page = Page()
    _letterhead(page, ANALYST, "Sector research - oil and gas", f"Integrated oil and gas benchmark - {_qlabel(y, q)}",
                "Universe: 18 listed integrated and upstream-weighted companies in the Gulf, North Africa and the North Sea",
                f"{ANALYST} - HEA-BM-{y}-Q{q} - a fictional analyst house: every figure is synthetic", 1, 1,
                (0.18, 0.18, 0.20))
    rows = []
    for metric, unit, p25, med, p75, drift in BENCH:
        d = drift * k
        p10, p90 = p25 - (med - p25) * 0.8, p75 + (p75 - med) * 0.8
        rows.append((f"{metric} ({unit})", "", [f"{x + d:.1f}" for x in (p10, p25, med, p75, p90)], False))
    page.table("Distribution across the universe (the favourable end is P90)", ["", "P10", "P25", "Median", "P75", "P90"],
               rows, widths=(250, 250, 310, 370, 430, 490, 539))
    page.paragraph("Margins are on revenue. Where a lower value is better (cost, tax and capex shares) P90 is the lowest.")
    return render([page])


def documents() -> list[tuple[str, str, str, str, bytes]]:
    """(document id, filename, title, kind, PDF bytes) for every document."""
    docs = []
    for p in PEERS:
        for y, q in QUARTERS:
            docs.append((f"PEER-{p[0].upper()}-{y}Q{q}", f"{p[0]}_{y}_q{q}_interim.pdf",
                         f"{p[1]} - interim statements {_qlabel(y, q)}", "statement", statement_pdf(p, y, q)))
    for y, q in QUARTERS[3:]:
        docs.append((f"BENCH-HEA-{y}Q{q}", f"halden_benchmark_{y}_q{q}.pdf", f"{ANALYST} - benchmark {_qlabel(y, q)}",
                     "benchmark", benchmark_pdf(y, q)))
    return docs


_FIG = r"\(?-?[\d,]+\.\d\)?|-"
_ROW = re.compile(rf"^(?P<label>[A-Za-z][A-Za-z ,&()/'-]*?)(?:  (?P<note>\d{{1,2}}))?  (?P<cur>{_FIG})  (?P<prior>{_FIG})$")
_BENCH = re.compile(r"^(?P<label>.+?) \((?P<unit>[^)]+)\)  " + "  ".join(rf"(?P<v{i}>-?[\d.]+)" for i in range(5)) + "$")
_STATEMENTS = {"income statement": "Income statement", "financial position": "Balance sheet",
               "cash flows": "Cash flow statement", "notes - ": "Notes"}
_QUARTER = re.compile(r"quarter ended (\d+ \w+) (\d{4})|benchmark - Q([1-4]) (\d{4})")


def _amount(s: str) -> float | None:
    if s == "-":
        return None
    v = float(s.strip("()").replace(",", ""))
    return -v if s.startswith("(") else v


def extract(document_id: str, kind: str, sections: list) -> tuple[list[tuple], list[tuple]]:
    """Rows from a parsed PDF (the parser's sections, one per page): every statement line with its statement and its
    text as printed, or the benchmark's distribution per metric."""
    lines, bench = [], []
    quarter = None
    by_end = {v: k for k, v in QUARTER_END.items()}
    for sec in sections:
        statement = None
        for raw in sec.text.splitlines():
            line = raw.strip()
            if quarter is None and (m := _QUARTER.search(line)):
                quarter = f"{m.group(2)}-Q{by_end[m.group(1)]}" if m.group(1) else f"{m.group(4)}-Q{m.group(3)}"
            if not _ROW.match(line):
                for key, name in _STATEMENTS.items():
                    if key in line.lower():
                        statement = name
            if kind == "benchmark" and (m := _BENCH.match(line)):
                bench.append((quarter, m.group("label"), m.group("unit"), *(float(m.group(f"v{i}")) for i in range(5)),
                              document_id, sec.anchor, line))
            elif kind == "statement" and statement and (m := _ROW.match(line)):
                value = _amount(m.group("cur"))
                if value is not None:
                    lines.append((quarter, statement, m.group("label"), value, document_id, sec.anchor, line))
    return lines, bench


def main() -> None:
    import psycopg  # noqa: PLC0415

    from auto_ontology.harness.rag import embed as embed_mod  # noqa: PLC0415
    from auto_ontology.harness.rag import ingest  # noqa: PLC0415
    from auto_ontology.harness.rag.parse import parse  # noqa: PLC0415
    from dev_tools.gen_corvane_fpa import _dsn  # noqa: PLC0415

    OUT.mkdir(parents=True, exist_ok=True)
    dim = len(embed_mod.embed(["dimension probe"], "query")[0])
    ingest.register_source(TENANT, SOURCE, name="Peer filings and industry benchmarks",
                           owner="Noor Haldane (FP&A Manager)", connector="folder", synthetic=True, dim=dim)
    statements, benchmarks, outcomes = [], [], {}
    prefixes = {f"PEER-{p[0].upper()}-": p[0] for p in PEERS}
    for doc_id, filename, title, kind, data in documents():
        (OUT / filename).write_bytes(data)
        y, q = int(doc_id[-6:-2]), int(doc_id[-1])
        r = ingest.ingest_document(TENANT, SOURCE, doc_id, filename, data, acl=["tenant:*"], title=title,
                                   effective_date=date(y, 3 * q, 28))
        outcomes[r.action] = outcomes.get(r.action, 0) + 1
        ingest.keep_file(TENANT, doc_id, filename, data)
        # read back from the repository's file with the platform's parser, never from the figures above
        s, b = extract(doc_id, kind, parse(filename, (OUT / filename).read_bytes()))
        company = next((v for k, v in prefixes.items() if doc_id.startswith(k)), None)
        statements += [(company, *row) for row in s]
        benchmarks += b
    with psycopg.connect(_dsn(TENANT)) as pg:
        pg.execute("DROP SCHEMA IF EXISTS peers CASCADE")
        pg.execute("CREATE SCHEMA peers")
        pg.execute("COMMENT ON SCHEMA peers IS 'Peers and industry benchmarks, read from the PDF documents of the "
                   "peer-filings repository (synthetic, fictional companies)'")
        pg.execute("CREATE TABLE peers.peer_company (company_id text PRIMARY KEY, company_name text, profile text, "
                   "document_prefix text)")
        pg.execute("CREATE TABLE peers.peer_statement_line (company_id text REFERENCES peers.peer_company, "
                   "fiscal_quarter text, statement text, line text, amount_usd_m numeric(18,1), document_id text, "
                   "page text, line_text text, PRIMARY KEY (company_id, fiscal_quarter, statement, line))")
        pg.execute("CREATE TABLE peers.industry_benchmark (fiscal_quarter text, metric text, unit text, p10 numeric, "
                   "p25 numeric, median numeric, p75 numeric, p90 numeric, document_id text, page text, line_text text, "
                   "PRIMARY KEY (fiscal_quarter, metric))")
        with pg.cursor() as c:
            c.executemany("INSERT INTO peers.peer_company VALUES (%s, %s, %s, %s)",
                          [(p[0], p[1], p[2], f"PEER-{p[0].upper()}") for p in PEERS])
            c.executemany("INSERT INTO peers.peer_statement_line VALUES (%s, %s, %s, %s, %s, %s, %s, %s)", statements)
            c.executemany("INSERT INTO peers.industry_benchmark VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                          benchmarks)
        role = f"ro_{TENANT}"
        if pg.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
            pg.execute(f'GRANT USAGE ON SCHEMA peers TO "{role}"')
            pg.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA peers TO "{role}"')
    print(f"documents: {len(documents())} PDFs in {OUT} - repository: {outcomes} - "
          f"rows: {len(statements)} statement lines, {len(benchmarks)} benchmark rows")


if __name__ == "__main__":
    main()
