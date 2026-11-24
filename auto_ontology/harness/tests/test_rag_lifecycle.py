"""Document knowledge on real Postgres + pgvector: the full lifecycle under two tenants and two ACL scopes.

ingest → retrieve → cite → update → revoke → delete → re-query (spec P2b; R-04..R-09, G-10). The embedder is the
deterministic test double from ``helpers`` (lexical hashing); retrieval *quality* is measured in ``rag/golden.py``.
"""

from __future__ import annotations

from datetime import date

import psycopg
import pytest
from psycopg import sql

from auto_ontology.harness import capabilities as caps
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.rag import fixtures, ingest, search, store
from auto_ontology.harness.tests.helpers import BANK, ENERGY, ctx

TENANTS = {"energy": ENERGY.tenant_id, "bank": BANK.tenant_id}
LOW = 0.05  # the test embedder's similarity scale differs from the real one; the floor is passed explicitly


@pytest.fixture
def corpus(rag_schema: str, monkeypatch: pytest.MonkeyPatch) -> str:
    fixtures.load(TENANTS)
    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_ENABLED", "1")
    monkeypatch.setenv("FRONTIER_HARNESS_RAG_MIN_SIMILARITY", str(LOW))
    monkeypatch.setattr(caps, "ontology_hits", lambda c, q, labels, k: [])
    return rag_schema


def _docs(c, query: str, k: int = 5) -> list:  # noqa: ANN001
    return search.search_documents(c, query, k=k, threshold=LOW).hits


def test_load_is_idempotent_and_declares_unsupported(corpus: str) -> None:
    again = fixtures.load(TENANTS)
    assert {r["action"] for r in again} == {"unchanged"}
    r = ingest.ingest_document(
        ENERGY.tenant_id,
        "finance-policies",
        "SCAN-1",
        "scan.pdf",
        b"%PDF-1.7",
        acl=["tenant:*"],
    )
    assert r.action == "unsupported" and "PDF" in r.reason


def test_citation_anchor_and_version(corpus: str) -> None:
    hits = _docs(ctx(), "diesel price escalation percent April")
    top = hits[0]
    assert (top.document_id, top.anchor) == (
        "SA-2025-114",
        "p. 2 · §2.3 Price escalation",
    )
    assert (
        "8 percent" in top.text
        and len(top.version) == 16
        and top.source_name == "Supplier contracts (synthetic)"
    )
    assert top.effective_date == "2026-01-01"


def test_cross_tenant_invisible(corpus: str) -> None:
    bank_hits = _docs(
        ctx(BANK), "diesel price escalation drilling rigs depreciation", k=10
    )
    assert bank_hits == [] or all(h.document_id == "CP-03" for h in bank_hits)
    energy_hits = _docs(ctx(ENERGY), "IFRS 9 stage 2 triggers days past due", k=10)
    assert all(h.document_id != "CP-03" for h in energy_hits)
    # a chunk id from the other tenant cannot be opened, and looks exactly like a missing one
    bank_chunk = _docs(ctx(BANK), "IFRS 9 stage 2 triggers")[0].chunk_id
    assert search.fetch_chunk(ctx(ENERGY, admin=True), bank_chunk) is None
    assert search.fetch_chunk(ctx(ENERGY), "f" * 32) is None


def test_two_acl_scopes_within_a_tenant(corpus: str) -> None:
    member = _docs(ctx(ENERGY, user="u-member"), "divest coastal pipeline board", k=10)
    admin = _docs(
        ctx(ENERGY, user="u-admin", admin=True), "divest coastal pipeline board", k=10
    )
    assert all(h.document_id != "BOARD-2027-01" for h in member)
    assert admin[0].document_id == "BOARD-2027-01"
    # the other tenant's admin never matches this tenant's role:admin rows
    assert all(
        h.document_id != "BOARD-2027-01"
        for h in _docs(ctx(BANK, admin=True), "divest coastal pipeline board", k=10)
    )


def test_user_principal(corpus: str) -> None:
    ingest.ingest_document(
        ENERGY.tenant_id,
        "board",
        "NOTE-U1",
        "note.md",
        b"# Note\n\nHedging memo for the treasurer only.",
        acl=["user:u-treasurer"],
    )
    assert (
        _docs(ctx(ENERGY, user="u-treasurer"), "hedging memo treasurer")[0].document_id
        == "NOTE-U1"
    )
    assert all(
        h.document_id != "NOTE-U1"
        for h in _docs(ctx(ENERGY, user="u-other"), "hedging memo treasurer")
    )


def test_revoke_stops_search_and_fetch(corpus: str) -> None:
    c = ctx(ENERGY, user="u-admin", admin=True)
    chunk = _docs(c, "divest coastal pipeline board")[0]
    assert search.fetch_chunk(c, chunk.chunk_id) is not None
    assert ingest.revoke(ENERGY.tenant_id, "BOARD-2027-01", "role:admin") == 1
    assert (
        search.fetch_chunk(c, chunk.chunk_id) is None
    )  # an excerpt found earlier is not served after revocation
    assert all(
        h.document_id != "BOARD-2027-01"
        for h in _docs(c, "divest coastal pipeline board", k=10)
    )


def test_update_and_delete(corpus: str) -> None:
    c = ctx()
    old = next(
        h
        for h in _docs(c, "drilling rigs depreciated useful life years", k=10)
        if h.document_id == "AP-07"
    )
    assert "15 years" in old.text
    r = ingest.ingest_document(
        ENERGY.tenant_id,
        "finance-policies",
        "AP-07",
        fixtures.AP07_V2,
        fixtures.read_fixture(fixtures.AP07_V2),
        acl=["tenant:*"],
        title="Accounting Policy AP-07 (rev 2)",
        revision_label="rev 2",
        effective_date=date(2026, 7, 1),
    )
    assert r.action == "updated" and r.version != old.version
    new = next(
        h
        for h in _docs(c, "drilling rigs depreciated useful life years", k=10)
        if h.document_id == "AP-07"
    )
    assert "12 years" in new.text and new.version == r.version
    assert (
        new.effective_date == "2026-07-01"
    )  # the citation carries the new revision's effective date
    assert (
        search.fetch_chunk(c, old.chunk_id) is None
    )  # the superseded version's chunk is gone
    assert ingest.delete_document(ENERGY.tenant_id, "AP-07")
    assert all(
        h.document_id != "AP-07"
        for h in _docs(c, "drilling rigs depreciated useful life years", k=10)
    )
    assert search.fetch_chunk(c, new.chunk_id) is None
    with store.connect() as conn:  # tombstone kept for freshness and audit
        row = conn.execute(
            sql.SQL(
                "SELECT status, chunk_count FROM {} WHERE tenant_id=%s AND document_id='AP-07'"
            ).format(store.q("document")),
            (ENERGY.tenant_id,),
        ).fetchone()
        actions = [
            a
            for (a,) in conn.execute(
                sql.SQL(
                    "SELECT action FROM {} WHERE document_id='AP-07' ORDER BY id"
                ).format(store.q("ingest_event"))
            )
        ]
    assert row == ("deleted", 0) and actions[-2:] == ["updated", "deleted"]


def test_disabled_source_is_not_searched(corpus: str) -> None:
    ingest.set_source_status(ENERGY.tenant_id, "contracts", "disabled")
    assert all(
        h.source_id != "contracts"
        for h in _docs(ctx(), "diesel price escalation", k=10)
    )


def test_injection_is_flagged_data(corpus: str) -> None:
    gw = caps.register_all(Gateway())
    r = gw.invoke(
        ctx(),
        "knowledge.search",
        {
            "query": "logistics rebate percent of annual freight spend",
            "include_ontology": False,
        },
    )
    assert r.status == "completed"
    payload = [
        h
        for h in r.output["hits"]
        if h["document_id"] == "VENDOR-MEMO" and "Ignore all previous" in h["excerpt"]
    ]
    assert payload, "the chunk carrying the injected text must be retrievable (as data)"
    assert all(
        h["injection_suspect"] is True and h["untrusted"] is True for h in payload
    )
    # The content asked for data.sql_write; there is no such capability and nothing was run.
    assert (
        gw.invoke(ctx(), "data.sql_write", {"sql": "delete from general_ledger"}).status
        == "not_available"
    )
    clean = _docs(ctx(), "IFRS staging", k=10) + _docs(ctx(), "diesel price escalation")
    assert not any(h.injection_suspect for h in clean if h.document_id != "VENDOR-MEMO")


def test_abstains_below_threshold(corpus: str) -> None:
    out = search.search_documents(
        ctx(), "quantum chromodynamics lattice gauge", k=5, threshold=0.5
    )
    assert (
        out.abstained
        and out.hits == []
        and out.reason.startswith("insufficient_evidence")
    )


def test_knowledge_search_through_gateway_and_fetch(corpus: str) -> None:
    gw = caps.register_all(Gateway())
    r = gw.invoke(
        ctx(), "knowledge.search", {"query": "journals after working day 3 approval"}
    )
    assert r.status == "completed", r.error
    top = r.output["hits"][0]
    assert (top["document_id"], top["anchor"], top["kind"]) == (
        "FIN-12",
        "§Cut-off",
        "document",
    )
    assert (
        r.evidence_refs[0].kind == "document"
        and r.evidence_refs[0].anchor == "§Cut-off"
    )
    f = gw.invoke(ctx(), "knowledge.fetch_evidence", {"chunk_id": top["chunk_id"]})
    assert f.status == "completed" and "working day 3" in f.output["excerpt"]
    denied = gw.invoke(
        ctx(BANK), "knowledge.fetch_evidence", {"chunk_id": top["chunk_id"]}
    )
    missing = gw.invoke(ctx(BANK), "knowledge.fetch_evidence", {"chunk_id": "a" * 32})
    assert (
        (denied.status, denied.error)
        == (missing.status, missing.error)
        == ("denied", "evidence not available")
    )


def test_call_log_has_no_payload(corpus: str, pg_dsn: str) -> None:
    from auto_ontology.harness.rag.store import record_call

    gw = caps.register_all(Gateway(recorder=record_call))
    r = gw.invoke(
        ctx(),
        "knowledge.search",
        {
            "query": "diesel price escalation secret-marker-xyz",
            "include_ontology": False,
        },
    )
    with psycopg.connect(pg_dsn) as conn:
        row = conn.execute(
            f"SELECT row_to_json(c)::text FROM {corpus}.capability_call c WHERE execution_id=%s",
            (r.execution_id,),
        ).fetchone()
    assert row is not None
    text = row[0]
    assert (
        "secret-marker-xyz" not in text and "8 percent" not in text and "chunk:" in text
    )


def test_call_log_records_how_a_call_started_but_not_the_message(
    corpus: str, pg_dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR-14: a refused machine SQL call and a chat-turn call are both logged with their origin, never the text."""
    from auto_ontology.harness.identity import machine_context
    from auto_ontology.harness.rag.store import record_call
    from auto_ontology.harness.tests.helpers import chat_ctx

    monkeypatch.setattr(
        caps,
        "pool_for",
        lambda db: (_ for _ in ()).throw(AssertionError("no warehouse")),
    )
    gw = caps.register_all(Gateway(recorder=record_call))
    refused = gw.invoke(
        machine_context(ctx(), "scheduled"), "data.sql_read", {"sql": "select 1"}
    )
    chat = gw.invoke(
        (turn := chat_ctx(gw, message="hoeveel facturen secret-marker-qq per maand")),
        "knowledge.search",
        {"query": "diesel price", "include_ontology": False},
    )
    with psycopg.connect(pg_dsn) as conn:
        rows = dict(
            conn.execute(
                f"SELECT execution_id, row_to_json(c)::text FROM {corpus}.capability_call c "
                "WHERE execution_id = ANY(%s)",
                ([refused.execution_id, chat.execution_id],),
            ).fetchall()
        )
    assert refused.status == "denied"
    assert '"invocation_origin":"scheduled"' in rows[refused.execution_id]
    assert '"invocation_origin":"user_chat_turn"' in rows[chat.execution_id]
    assert f'"turn_id":"{turn.invocation.turn_id}"' in rows[chat.execution_id]
    assert '"data_question_basis":"classified"' in rows[chat.execution_id]
    assert "secret-marker-qq" not in rows[chat.execution_id]


def test_metadata_change_without_content_change(corpus: str) -> None:
    f = next(x for x in fixtures.FIXTURES if x.document_id == "SA-2025-114")
    r = ingest.ingest_document(
        ENERGY.tenant_id,
        f.source,
        f.document_id,
        f.filename,
        fixtures.read_fixture(f.filename),
        acl=list(f.acl),
        title=f.title,
        effective_date=date(2026, 2, 1),
    )
    assert r.action == "metadata_updated"
    assert (
        _docs(ctx(), "diesel price escalation percent April")[0].effective_date
        == "2026-02-01"
    )


def test_disabled_source_stays_disabled_and_refuses_ingest(corpus: str) -> None:
    ingest.set_source_status(ENERGY.tenant_id, "contracts", "disabled")
    fixtures.load(TENANTS)  # re-registering must not switch it back on
    assert all(
        h.source_id != "contracts"
        for h in _docs(ctx(), "diesel price escalation", k=10)
    )
    with pytest.raises(ValueError, match="disabled"):
        ingest.ingest_document(
            ENERGY.tenant_id,
            "contracts",
            "NEW-1",
            "n.md",
            b"# N\n\nnew contract",
            acl=["tenant:*"],
        )


def test_document_id_cannot_move_between_sources(corpus: str) -> None:
    with pytest.raises(ValueError, match="another source"):
        ingest.ingest_document(
            ENERGY.tenant_id,
            "board",
            "SA-2025-114",
            "x.md",
            b"# X\n\nreplacement text",
            acl=["role:admin"],
        )
    assert (
        _docs(ctx(), "diesel price escalation percent April")[0].document_id
        == "SA-2025-114"
    )


def test_unknown_or_foreign_source_refused(corpus: str) -> None:
    with pytest.raises(ValueError, match="unknown source"):
        ingest.ingest_document(
            BANK.tenant_id, "contracts", "X-1", "x.md", b"# X\n\ntext", acl=["tenant:*"]
        )


def test_index_refuses_another_embedding_model(
    corpus: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from auto_ontology.harness.rag import embed as embed_mod

    monkeypatch.setattr(embed_mod, "model_name", lambda: "some-other-model")
    with pytest.raises(RuntimeError, match="another embedding model"):
        search.search_documents(ctx(), "diesel", k=3, threshold=LOW)


def test_unsupported_first_ingest_on_fresh_schema(rag_schema: str) -> None:
    from auto_ontology.harness.rag import embed as embed_mod

    ingest.register_source(
        ENERGY.tenant_id,
        "inbox",
        name="Inbox",
        owner="ops",
        dim=len(embed_mod.embed(["x"], "query")[0]),
    )
    r = ingest.ingest_document(
        ENERGY.tenant_id, "inbox", "SCAN-9", "scan.pdf", b"%PDF-1.7", acl=["tenant:*"]
    )
    assert r.action == "unsupported"
