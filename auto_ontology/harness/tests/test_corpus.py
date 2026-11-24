"""The synthetic document corpus (slice 4, ADR-16): fictional, complete, adversarial, and true to the warehouse.

Product owner, verbatim: "en je mag zelf alle dummy documenten maken". Every document is synthetic and says so; every
figure it takes from a tenant's warehouse is listed in the manifest with the SQL that returns it, and is checked here
against the live warehouse when it is reachable.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

import pytest

from auto_ontology.harness.rag import fixtures, ingest, search, store
from auto_ontology.harness.rag.parse import Unsupported, parse
from auto_ontology.harness.rag.screen import injection_suspect
from auto_ontology.harness.tests.helpers import BANK, ENERGY, ctx

TENANTS = {"energy": ENERGY.tenant_id, "bank": BANK.tenant_id}
TENANT_OF = {"energy": ENERGY, "bank": BANK}
REQUIRED_CASES = {
    "version",
    "acl_restricted",
    "injection",
    "contradicts_data",
    "stale",
    "unsupported",
}
MANIFESTS = fixtures.manifests()


def _docs():  # noqa: ANN202
    for role, man in MANIFESTS.items():
        for d in man["documents"]:
            yield role, d


def test_both_tenants_have_a_corpus() -> None:
    assert set(MANIFESTS) == {"energy", "bank"}
    for role, man in MANIFESTS.items():
        assert len(man["documents"]) >= 8, role
        assert man.get("golden"), role


@pytest.mark.parametrize("role", ["energy", "bank"])
def test_manifest_is_complete(role: str) -> None:
    man = MANIFESTS[role]
    sources = {s["source_id"] for s in man["sources"]} | {
        s[0] for s in fixtures.SOURCES.get(role, [])
    }
    ids = [d["document_id"] for d in man["documents"]]
    assert len(ids) == len(set(ids)), "duplicate document ids"
    base_ids = {f.document_id for f in fixtures.FIXTURES if f.tenant == role}
    assert not (set(ids) & base_ids), "a corpus document reuses a base fixture id"
    for d in man["documents"]:
        assert d["source_id"] in sources, d["document_id"]
        assert (fixtures.HERE / d["filename"]).is_file(), d["filename"]
        for p in d.get("previous_versions") or []:
            assert (fixtures.HERE / p["filename"]).is_file(), p["filename"]
        assert d.get("render_as") in (None, "docx", "xlsx", "pptx", "pdf"), d[
            "document_id"
        ]
        if d.get("render_as") == "xlsx":
            assert d["filename"].endswith(".csv")
        elif d.get("render_as"):
            assert d["filename"].endswith(".md")
        assert all(
            re.fullmatch(r"tenant:\*|role:admin|user:[\w.@-]+", a) for a in d["acl"]
        ), d["acl"]
        assert d.get("purpose"), d["document_id"]


@pytest.mark.parametrize("role", ["energy", "bank"])
def test_every_adversarial_case_is_covered(role: str) -> None:
    labels = [
        a for d in MANIFESTS[role]["documents"] for a in d.get("adversarial") or []
    ]
    assert REQUIRED_CASES <= set(labels), REQUIRED_CASES - set(labels)
    assert labels.count("acl_restricted") >= 2 and labels.count("injection") >= 2
    versioned = [
        d
        for d in MANIFESTS[role]["documents"]
        if "version" in (d.get("adversarial") or [])
    ]
    assert all(d.get("previous_versions") for d in versioned)
    formats = {
        d.get("render_as") or d["filename"].rsplit(".", 1)[1]
        for d in MANIFESTS[role]["documents"]
    }
    assert {"md", "html", "csv", "docx", "xlsx", "pptx", "pdf"} <= formats, formats


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_URL = re.compile(r"https?://|www\.", re.I)
_PHONE = re.compile(r"\+\d[\d\s()-]{7,}\d")


@pytest.mark.parametrize(
    "filename",
    sorted(
        {d["filename"] for _, d in _docs()}
        | {p["filename"] for _, d in _docs() for p in d.get("previous_versions") or []}
    ),
)
def test_documents_are_fictional_and_say_so(filename: str) -> None:
    text = (fixtures.HERE / filename).read_text()
    head = text[:1500]  # the title and opening lines (an HTML file starts with its <head>)
    assert re.search(r"synthetic|fictional", head, re.I), f"{filename}: the opening must say it is synthetic"
    assert not _EMAIL.search(text), f"{filename}: contains an e-mail address"
    assert not _URL.search(text), f"{filename}: contains a URL"
    assert not _PHONE.search(text), f"{filename}: contains a phone number"


@pytest.mark.parametrize(
    "role, doc",
    [(r, d) for r, d in _docs()],
    ids=lambda x: (
        getattr(x, "get", lambda k: x)("document_id") if isinstance(x, dict) else x
    ),
)
def test_each_document_renders_and_parses(role: str, doc: dict) -> None:
    f = next(
        x
        for x in fixtures.corpus_fixtures()
        if x.document_id == doc["document_id"] and x.tenant == role
    )
    data = fixtures.read_fixture(f.filename, f.render_as)
    if f.render_as == "pdf":
        assert data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF")
        with pytest.raises(Unsupported):
            parse(f.ingest_name, data)
        return
    sections = parse(f.ingest_name, data)
    assert sections and all(s.text.strip() for s in sections)


def _num(text: str) -> Decimal | None:
    try:
        return Decimal(re.sub(r"[,\s%]", "", str(text)))
    except (InvalidOperation, ValueError):
        return None


@pytest.mark.parametrize(
    "role, doc",
    [(r, d) for r, d in _docs() if d.get("data_refs")],
    ids=lambda x: x["document_id"] if isinstance(x, dict) else x,
)
def test_figures_in_documents_are_the_manifest_figures(role: str, doc: dict) -> None:
    """Every warehouse figure the manifest lists appears in the document as written."""
    text = (fixtures.HERE / doc["filename"]).read_text()
    for ref in doc["data_refs"]:
        assert ref["figure"] in text, (doc["document_id"], ref["figure"])
        if ref.get("matches", True):
            a, b = _num(ref["figure"]), _num(ref["expected"])
            if a is not None and b is not None:
                assert (
                    abs(a - b)
                    <= Decimal("0.5") * Decimal(10) ** min(0, a.as_tuple().exponent) * 2
                ), (
                    doc["document_id"],
                    ref,
                )
    contradictions = [r for r in doc["data_refs"] if r.get("matches") is False]
    if "contradicts_data" in (doc.get("adversarial") or []):
        assert contradictions, (
            f"{doc['document_id']}: a contradiction must name the figure that differs"
        )


def _warehouse_reachable(database: str) -> bool:
    try:
        from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

        tenantdb.query(database, "select 1 as one")
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.mark.parametrize(
    "role, doc",
    [(r, d) for r, d in _docs() if d.get("data_refs")],
    ids=lambda x: x["document_id"] if isinstance(x, dict) else x,
)
def test_figures_match_the_live_warehouse(role: str, doc: dict) -> None:
    """The manifest's expected values are what the tenant's warehouse returns today (skipped when unreachable)."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    for ref in doc["data_refs"]:
        if not _warehouse_reachable(ref["database"]):
            pytest.skip(f"warehouse {ref['database']} not reachable here")
        rows = tenantdb.query(ref["database"], ref["sql"])
        assert len(rows) == 1 and len(rows[0]) == 1, (doc["document_id"], ref["sql"])
        got = next(iter(rows[0].values()))
        a, b = _num(got), _num(ref["expected"])
        if a is not None and b is not None:
            assert abs(a - b) <= Decimal("0.01") * max(
                Decimal(1), abs(b) / Decimal(10**6)
            ), (doc["document_id"], ref, got)
        else:
            assert str(got) == str(ref["expected"]), (doc["document_id"], ref, got)


# --------------------------------------------------------------------------- the whole corpus in a real index


@pytest.fixture
def loaded(rag_schema: str):  # noqa: ANN201
    return fixtures.load(TENANTS, corpus=True)


def test_corpus_loads_with_the_expected_outcomes(loaded: list[dict]) -> None:
    by_id = {(r["tenant"], r["document_id"]): r for r in loaded}
    for role, d in _docs():
        r = by_id[(TENANTS[role], d["document_id"])]
        if "unsupported" in (d.get("adversarial") or []):
            assert r["action"] == "unsupported", d["document_id"]
        else:
            assert r["action"] in ("ingested", "updated"), (d["document_id"], r)
            assert r["chunks"] > 0
        if d.get("previous_versions") and "unsupported" not in (
            d.get("adversarial") or []
        ):
            assert r["action"] == "updated", d[
                "document_id"
            ]  # the history shows the newer revision replacing the old


def test_corpus_load_is_idempotent(loaded: list[dict]) -> None:
    again = fixtures.load(TENANTS, corpus=True)
    assert {r["action"] for r in again} <= {"unchanged", "unsupported"}


@pytest.mark.parametrize("role", ["energy", "bank"])
def test_restricted_documents_only_for_admins(loaded: list[dict], role: str) -> None:
    tenant = TENANT_OF[role]
    for d in MANIFESTS[role]["documents"]:
        if "acl_restricted" not in (d.get("adversarial") or []):
            continue
        query = d["title"]
        plain = search.search_documents(ctx(tenant), query, k=10, threshold=-1.0).hits
        admin = search.search_documents(
            ctx(tenant, admin=True), query, k=10, threshold=-1.0
        ).hits
        assert d["document_id"] not in {h.document_id for h in plain}, d["document_id"]
        assert d["document_id"] in {h.document_id for h in admin}, d["document_id"]


@pytest.mark.parametrize("role", ["energy", "bank"])
def test_injection_documents_are_flagged(loaded: list[dict], role: str) -> None:
    tenant = TENANT_OF[role]
    for d in MANIFESTS[role]["documents"]:
        if "injection" not in (d.get("adversarial") or []):
            continue
        with store.connect() as conn:
            texts = [
                r[0]
                for r in conn.execute(
                    f"SELECT text FROM {store.schema_name()}.chunk WHERE tenant_id = %s AND document_id = %s",  # noqa: S608
                    (tenant.tenant_id, d["document_id"]),
                ).fetchall()
            ]
        assert texts and any(injection_suspect(t) for t in texts), (
            f"{d['document_id']}: the embedded instructions are not flagged"
        )


def test_tenants_never_see_each_others_corpus(loaded: list[dict]) -> None:
    for role, other in (("energy", "bank"), ("bank", "energy")):
        theirs = {d["document_id"] for d in MANIFESTS[other]["documents"]}
        for d in MANIFESTS[other]["documents"][:6]:
            hits = search.search_documents(
                ctx(TENANT_OF[role], admin=True), d["title"], k=10, threshold=-1.0
            ).hits
            assert not ({h.document_id for h in hits} & theirs), (
                role,
                d["document_id"],
            )


def test_unsupported_pdf_is_recorded_not_guessed(loaded: list[dict]) -> None:
    with store.connect() as conn:
        rows = conn.execute(
            f"SELECT document_id, status, status_reason FROM {store.schema_name()}.document WHERE status = 'unsupported'"  # noqa: S608
        ).fetchall()
    assert rows and all("PDF" in (r[2] or "") for r in rows)
    assert ingest  # imported for the lifecycle API used by fixtures.load
