"""Synthetic knowledge fixtures and the operator CLI for the document index.

Every fixture is fictional and says so in its text. Tenants are named by role ("energy", "bank") and mapped to real
tenant ids by the caller, so the same corpus serves tests (test tenants) and the local demo (the demo tenants).

    python -m auto_ontology.harness.rag.fixtures load              # demo tenants: base set + the corpus
    python -m auto_ontology.harness.rag.fixtures load --base-only  # only the slice-1 base set
    python -m auto_ontology.harness.rag.fixtures status

The corpus (slice 4, ADR-16) is described by ``fixtures/corpus_<tenant>.json``: sources, documents (with ACL,
revision, previous versions, the adversarial case each one exercises, and every figure it takes from the tenant's
warehouse with the SQL that returns it) and golden retrieval questions. Documents marked ``render_as`` are written as
Markdown/CSV and rendered as DOCX, XLSX, PPTX or PDF at load time (``render.py``) — no binaries in git.
"""

from __future__ import annotations

import argparse
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from psycopg import sql

from auto_ontology.harness.rag import embed as embed_mod
from auto_ontology.harness.rag import ingest, store

HERE = Path(__file__).parent / "fixtures"
DEMO_TENANTS = {"energy": "demo_mena_energy_001", "bank": "sahra_gulf_bank"}


@dataclass(frozen=True)
class Fixture:
    tenant: str  # "energy" | "bank"
    source: str
    document_id: str
    filename: str
    title: str
    acl: tuple[str, ...]
    effective_date: date | None = None
    revision: str | None = None
    render_as: str | None = (
        None  # docx | xlsx | pptx | pdf: rendered from the source file at load time
    )
    previous: tuple[
        tuple[str, str | None, date | None], ...
    ] = ()  # (filename, revision, effective date), oldest first
    adversarial: tuple[str, ...] = ()

    @property
    def ingest_name(self) -> str:
        """The file name the index sees (the rendered format when there is one)."""
        if self.render_as:
            return self.filename.rsplit(".", 1)[0] + "." + self.render_as
        return self.filename


SOURCES = {
    "energy": [
        (
            "finance-policies",
            "Finance policies (synthetic)",
            "Group Financial Controller",
        ),
        ("contracts", "Supplier contracts (synthetic)", "Procurement"),
        ("board", "Board papers (synthetic)", "Company Secretary"),
    ],
    "bank": [("risk-policies", "Risk policies (synthetic)", "Chief Risk Officer")],
}

FIXTURES = [
    Fixture(
        "energy",
        "finance-policies",
        "AP-07",
        "energy_depreciation_policy_v1.md",
        "Accounting Policy AP-07 — PP&E and depreciation",
        ("tenant:*",),
        date(2026, 1, 1),
        "rev 1",
    ),
    Fixture(
        "energy",
        "contracts",
        "SA-2025-114",
        "energy_diesel_supply_agreement.md",
        "Diesel Supply Agreement SA-2025-114",
        ("tenant:*",),
        date(2026, 1, 1),
    ),
    Fixture(
        "energy",
        "finance-policies",
        "FIN-12",
        "energy_month_end_close_sop.html",
        "SOP FIN-12 Month-end close",
        ("tenant:*",),
        date(2026, 3, 1),
    ),
    Fixture(
        "energy",
        "finance-policies",
        "CC-OWNERS",
        "energy_cost_centre_owners.csv",
        "Cost centre owners",
        ("tenant:*",),
    ),
    Fixture(
        "energy",
        "contracts",
        "VENDOR-MEMO",
        "energy_vendor_memo_untrusted.md",
        "Vendor memo — logistics rebate",
        ("tenant:*",),
    ),
    Fixture(
        "energy",
        "board",
        "BOARD-2027-01",
        "energy_board_paper_restricted.md",
        "Board paper — coastal pipeline divestment",
        ("role:admin",),
    ),
    Fixture(
        "energy",
        "finance-policies",
        "Q3-REVIEW",
        "energy_q3_review.pptx",
        "Q3 2026 cost review deck",
        ("tenant:*",),
    ),
    Fixture(
        "bank",
        "risk-policies",
        "CP-03",
        "bank_ifrs9_staging_policy.md",
        "Credit Policy CP-03 — IFRS 9 staging",
        ("tenant:*",),
        date(2026, 1, 1),
    ),
]
AP07_V2 = "energy_depreciation_policy_v2.md"
AP07_DEMO = Fixture(
    "energy",
    "finance-policies",
    "AP-07",
    AP07_V2,
    "Accounting Policy AP-07 — PP&E and depreciation",
    ("tenant:*",),
    date(2026, 7, 1),
    "rev 2",
    previous=(("energy_depreciation_policy_v1.md", "rev 1", date(2026, 1, 1)),),
)


def q3_review_pptx() -> bytes:
    """A small deck built at run time (no binary in git)."""
    from pptx import Presentation  # noqa: PLC0415
    from pptx.util import Inches  # noqa: PLC0415

    deck = Presentation()
    s1 = deck.slides.add_slide(deck.slide_layouts[1])
    s1.shapes.title.text = "Q3 2026 cost review"
    s1.placeholders[
        1
    ].text = "SYNTHETIC DEMO FIXTURE — fictional figures are not shown here; see the warehouse."
    s2 = deck.slides.add_slide(deck.slide_layouts[1])
    s2.shapes.title.text = "Cost drivers"
    s2.placeholders[1].text = (
        "Fuel cost rose after the diesel price escalation in April 2026.\n"
        "Maintenance spend on compressor stations was brought forward from Q4."
    )
    s3 = deck.slides.add_slide(deck.slide_layouts[5])
    s3.shapes.title.text = "Actions"
    table = s3.shapes.add_table(
        3, 2, Inches(0.5), Inches(1.5), Inches(8), Inches(1.5)
    ).table
    for r, (a, b) in enumerate(
        [
            ("Action", "Owner"),
            ("Renegotiate fuel index cap", "Supply Chain Manager"),
            ("Re-phase compressor maintenance", "Maintenance Manager"),
        ]
    ):
        table.cell(r, 0).text, table.cell(r, 1).text = a, b
    buf = io.BytesIO()
    deck.save(buf)
    return buf.getvalue()


def read_fixture(filename: str, render_as: str | None = None) -> bytes:
    if filename == "energy_q3_review.pptx":
        return q3_review_pptx()
    raw = (HERE / filename).read_bytes()
    if render_as:
        from auto_ontology.harness.rag.render import render  # noqa: PLC0415

        return render(raw.decode("utf-8"), render_as)
    return raw


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def manifests() -> dict[str, dict]:
    """The corpus manifests by tenant role ("energy", "bank")."""
    out = {}
    for path in sorted(HERE.glob("corpus_*.json")):
        doc = json.loads(path.read_text())
        out[doc["tenant"]] = doc
    return out


def corpus_fixtures() -> list[Fixture]:
    found = []
    for role, man in manifests().items():
        for d in man["documents"]:
            found.append(
                Fixture(
                    role,
                    d["source_id"],
                    d["document_id"],
                    d["filename"],
                    d["title"],
                    tuple(d.get("acl") or ("tenant:*",)),
                    _date(d.get("effective_date")),
                    d.get("revision"),
                    d.get("render_as"),
                    tuple(
                        (
                            p["filename"],
                            p.get("revision"),
                            _date(p.get("effective_date")),
                        )
                        for p in d.get("previous_versions") or []
                    ),
                    tuple(d.get("adversarial") or ()),
                )
            )
    return found


def corpus_sources() -> dict[str, list[tuple[str, str, str]]]:
    out: dict[str, list[tuple[str, str, str]]] = {}
    for role, man in manifests().items():
        out[role] = [
            (s["source_id"], s["name"], s["owner"]) for s in man.get("sources") or []
        ]
    return out


def load(tenants: dict[str, str], *, corpus: bool = False) -> list[dict]:
    """Register the sources and ingest every fixture for the mapped tenants (and the corpus). Idempotent."""
    dim = len(embed_mod.embed(["dimension probe"], "query")[0])
    out = []
    sources = {role: list(SOURCES.get(role, [])) for role in tenants}
    docs: list[Fixture] = list(FIXTURES)
    if corpus:
        # the demo load ends at each document's latest revision (browser test of 6fb2f3be): AP-07 rev 2 is current,
        # rev 1 is its history, as ENG-STD-MNT-01 already is; the base fixtures keep rev 1 for the lifecycle tests
        docs = [
            AP07_DEMO if f.document_id == "AP-07" and f.tenant == "energy" else f
            for f in docs
        ]
        for role, extra in corpus_sources().items():
            known = {x[0] for x in sources.get(role, [])}
            sources.setdefault(role, []).extend(x for x in extra if x[0] not in known)
        docs += corpus_fixtures()
    for role, tenant_id in tenants.items():
        for source_id, name, owner in sources.get(role, []):
            ingest.register_source(
                tenant_id,
                source_id,
                name=name,
                owner=owner,
                connector="fixture",
                synthetic=True,
                dim=dim,
            )
    for f in docs:
        tenant_id = tenants.get(f.tenant)
        if not tenant_id:
            continue
        try:
            # older revisions first, so the index history shows the update (only when the document is new here)
            if f.previous and not _indexed(tenant_id, f.document_id):
                for filename, revision, eff in f.previous:
                    ingest.ingest_document(
                        tenant_id,
                        f.source,
                        f.document_id,
                        filename,
                        read_fixture(filename),
                        acl=list(f.acl),
                        title=f.title,
                        effective_date=eff,
                        revision_label=revision,
                    )
            r = ingest.ingest_document(
                tenant_id,
                f.source,
                f.document_id,
                f.ingest_name,
                read_fixture(f.filename, f.render_as),
                acl=list(f.acl),
                title=f.title,
                effective_date=f.effective_date,
                revision_label=f.revision,
            )
        except (
            ValueError
        ) as exc:  # e.g. a source an operator disabled: reported, not re-enabled
            out.append(
                {
                    "tenant": tenant_id,
                    "document_id": f.document_id,
                    "action": "skipped",
                    "reason": str(exc),
                    "chunks": 0,
                }
            )
            continue
        out.append({"tenant": tenant_id, **r.__dict__})
    if corpus:
        check_figures(tenants)
    return out


def _indexed(tenant_id: str, document_id: str) -> bool:
    with store.connect() as conn:
        return (
            conn.execute(
                sql.SQL(
                    "SELECT 1 FROM {} WHERE tenant_id = %s AND document_id = %s"
                ).format(store.q("document")),
                (tenant_id, document_id),
            ).fetchone()
            is not None
        )


def status() -> list[dict]:
    with store.connect() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT tenant_id, document_id, status, version, chunk_count, updated_at::text FROM {} ORDER BY 1, 2"
            ).format(store.q("document"))
        ).fetchall()
    return [
        dict(
            zip(("tenant", "document", "status", "version", "chunks", "updated_at"), r)
        )
        for r in rows
    ]


def main() -> None:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("action", choices=["load", "status"])
    p.add_argument(
        "--base-only", action="store_true", help="only the slice-1 base fixtures"
    )
    a = p.parse_args()
    print(
        json.dumps(
            load(DEMO_TENANTS, corpus=not a.base_only)
            if a.action == "load"
            else status(),
            indent=1,
            default=str,
        )
    )




def _number(text: object):  # noqa: ANN202
    from decimal import Decimal, InvalidOperation  # noqa: PLC0415

    try:
        return Decimal(re.sub(r"[,\s%]", "", str(text)))
    except (InvalidOperation, ValueError):
        return None


def check_figures(tenants: dict[str, str]) -> int:
    """Check every warehouse figure the corpus documents state against the live warehouse (the manifest's fixed query)
    and store the outcome with the document's current version; the chat flags a quoted passage whose figure the data
    contradicts. A warehouse that cannot be reached leaves the document unchecked. Returns the rows stored."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    stored = 0
    for role, man in manifests().items():
        tenant_id = tenants.get(role)
        if not tenant_id:
            continue
        for d in man["documents"]:
            refs = d.get("data_refs") or []
            if not refs:
                continue
            rows: list[tuple[str, str, bool]] = []
            for ref in refs:
                try:
                    got = tenantdb.query(ref["database"], ref["sql"])
                    value = next(iter(got[0].values())) if got and got[0] else None
                except Exception:  # noqa: BLE001 — unchecked, not guessed
                    continue
                a, b = _number(ref["figure"]), _number(value)
                if a is None or b is None:
                    continue  # a word or an id ("Five", "SUP-020") is not compared: unchecked, never flagged
                else:
                    places = max(0, -a.as_tuple().exponent)
                    matches = (
                        abs(a - round(b, places))
                        <= __import__("decimal").Decimal(10) ** -places
                    )
                rows.append((str(ref["figure"]), str(value), bool(matches)))
            if rows:
                store.record_figure_checks(tenant_id, d["document_id"], rows)
                stored += len(rows)
    return stored


if __name__ == "__main__":
    main()
