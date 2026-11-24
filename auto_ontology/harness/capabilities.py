"""The slice-1 capabilities, each an adapter over code that already exists.

- ``data.sql_read``      — the organisation's warehouse, read only (parser allow-list + READ ONLY transaction).
- ``ontology.search``    — the existing semantic index (``search_semantic_index``), always pinned to the caller's
                           own databases.
- ``knowledge.search``   — documents (``harness.rag``) + ontology, read only; behind ``FRONTIER_HARNESS_RAG_ENABLED``.
- ``knowledge.fetch_evidence`` — one excerpt, re-authorized at fetch time.
"""

from __future__ import annotations

import hashlib
import logging
import os
from typing import Any, Literal

import psycopg

from pydantic import BaseModel, Field

from auto_ontology.harness import flags
from auto_ontology.harness.contracts import EvidenceRef, ServerContext, StrictInput
from auto_ontology.harness.gateway import CapabilityError, CapabilitySpec, Gateway
from auto_ontology.harness.sql_guard import (
    MAX_PLAN_COST,
    QueryTimeout,
    ResultTooLarge,
    UnsafeSql,
    check_read_only,
    execute_read_only,
)

logger = logging.getLogger(__name__)

MAX_ROWS = 500
SQL_TIMEOUT_S = 20.0


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


# --------------------------------------------------------------------------- data.sql_read


class SqlReadIn(StrictInput):
    sql: str = Field(min_length=1, max_length=20_000)
    purpose: str = Field(default="", max_length=300)


class SqlReadOut(BaseModel):
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool


def _pool_for(database: str) -> Any:
    """The tenant warehouse's pool, PostgreSQL only: read-only execution is not guaranteed for other engines yet."""
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    platform = {
        os.environ.get("POSTGRES_DATABASE", "auto_ontology"),
        "platform_store",
        "ecl_narrator",
    }
    if database.casefold() in {p.casefold() for p in platform}:
        # a tenant warehouse must never be the platform's own database (users, ledger, document index)
        raise CapabilityError(
            "this organisation's warehouse is not a separate database", "not_configured"
        )
    from auto_ontology.connectors.postgres import _readonly_env_name  # noqa: PLC0415

    if not os.environ.get(_readonly_env_name(database)):
        # model-written SQL runs only as the warehouse's read-only login role, never as the configured (owner) login:
        # the parser's guard is not provably complete, the role is the layer that holds (review, 19 Nov 2026)
        raise CapabilityError(
            f"this organisation's warehouse has no read-only login ({_readonly_env_name(database)}; "
            "scripts/fpa_readonly_roles.sh)",
            "not_configured",
        )
    connector = tenantdb._connector(database)  # noqa: SLF001 — the existing per-database resolver
    pool = getattr(connector, "_pool", None)
    if getattr(connector, "dialect", None) != "postgres" or pool is None:
        raise CapabilityError(
            "read-only execution is only available for PostgreSQL warehouses",
            "not_configured",
        )
    return pool


def _data_version(database: str) -> str:
    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    try:
        return tenantdb.catalog_version(database)
    except Exception:  # noqa: BLE001 — a version we cannot read is reported as unknown, not guessed
        return "unknown"


def _relation_kinds(database: str, sql: str) -> dict[str, dict[str, Any]]:
    """Kind and columns of each relation a checked query reads, resolved like the query itself (same pool)."""
    import sqlglot  # noqa: PLC0415
    from sqlglot import exp  # noqa: PLC0415

    out: dict[str, dict[str, Any]] = {}
    try:
        tables = [
            t
            for t in sqlglot.parse_one(sql, read="postgres").find_all(exp.Table)
            if isinstance(t.this, exp.Identifier)
        ][:8]
        with pool_for(database).connection() as conn:
            for t in tables:
                name = exp.table_(
                    t.this, db=t.args.get("db"), catalog=t.args.get("catalog")
                ).sql("postgres")
                row = conn.execute(
                    "SELECT c.relkind::text, array(SELECT a.attname::text FROM pg_attribute a "
                    "WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped) "
                    "FROM pg_class c WHERE c.oid = to_regclass(%s)",
                    (name,),
                ).fetchone()
                out[name.casefold()] = (
                    {"kind": row[0], "columns": list(row[1])} if row else {}
                )
    except Exception:  # noqa: BLE001 — unknown kinds make verification 'unknown', never 'verified'
        return {}
    return out


# Seams the tests replace; production values are the functions above.
pool_for = _pool_for
data_version = _data_version
relation_kinds = _relation_kinds


class _SchemaOf:
    """The two facts the schema allow-list needs about a PostgreSQL warehouse."""

    dialect = "postgres"

    def __init__(self, database: str) -> None:
        self.database_name = database


def sql_read(
    ctx: ServerContext, inp: SqlReadIn
) -> tuple[SqlReadOut, list[EvidenceRef]]:
    from auto_ontology.server.packs.tenantdb import _plain  # noqa: PLC0415

    inv = ctx.invocation
    if inv.origin != "user_chat_turn" or not inv.data_question:
        # second line of ADR-14 (the gateway's open-turn record is the first): never reach the warehouse otherwise
        raise CapabilityError(
            "refused: SQL only for the user's chat question about the data", "denied"
        )
    try:
        checked = check_read_only(inp.sql)
    except UnsafeSql as exc:
        raise CapabilityError(f"refused: {exc}", "denied") from exc
    database = ctx.tenant.catalog_database
    try:
        from auto_ontology.retrieval.text_to_sql.chat_sql import check_schema_allowlist  # noqa: PLC0415

        checked = check_schema_allowlist(_SchemaOf(database), checked)  # S-4
    except UnsafeSql as exc:
        raise CapabilityError(f"refused: {exc}", "denied") from exc
    snap: list[str] = []
    try:
        columns, rows, truncated = execute_read_only(
            pool_for(database),
            checked,
            timeout_s=SQL_TIMEOUT_S,
            max_rows=MAX_ROWS,
            snapshot=snap,
            max_cost=MAX_PLAN_COST,  # model-written SQL: estimated-heavy queries are refused before they run
        )
    except ResultTooLarge as exc:
        raise CapabilityError(str(exc)) from exc
    except UnsafeSql as exc:  # QueryTooHeavy: the model can filter or aggregate and try again
        raise CapabilityError(f"refused: {exc}", "denied") from exc
    except (psycopg.errors.QueryCanceled, QueryTimeout) as exc:
        raise CapabilityError(
            f"query stopped after {SQL_TIMEOUT_S:g}s", "timeout"
        ) from exc
    except psycopg.Error as exc:
        # The tenant's own schema errors (undefined column, bad cast …) are useful to the caller and reveal nothing
        # beyond its own warehouse; anything else is reported by class only.
        state = (exc.sqlstate or "")[:2]
        primary = getattr(getattr(exc, "diag", None), "message_primary", None)
        if state in ("42", "22") and primary:
            raise CapabilityError(f"query error: {primary[:300]}") from exc
        raise CapabilityError(f"query error ({type(exc).__name__})") from exc
    records = [{c: _plain(v) for c, v in zip(columns, r)} for r in rows]
    relations = relation_kinds(database, checked)
    ref = EvidenceRef(
        kind="query_result",
        ref=f"sql:{_sha(checked)}",
        source=database,
        version=data_version(database),
        detail={
            "row_count": len(records),
            "truncated": truncated,
            "purpose": inp.purpose[:120],
            # the database snapshot the query read; the catalog version above is when metadata was last pulled
            "snapshot": snap[0] if snap else None,
            # relkind per relation read ('r' table, 'p' partitioned, 'v' view, 'm' materialized view) — ADR-15
            "relations": relations,
        },
    )
    return SqlReadOut(
        columns=columns, rows=records, row_count=len(records), truncated=truncated
    ), [ref]


# --------------------------------------------------------------------------- ontology.search

OntologyLabel = Literal[
    "Term", "ColumnAttribute", "SqlAttribute", "Column", "Table", "CustomAnalysis"
]
DEFAULT_ONTOLOGY_LABELS: list[str] = ["Term", "ColumnAttribute", "SqlAttribute"]


class OntologySearchIn(StrictInput):
    query: str = Field(min_length=2, max_length=500)
    labels: list[OntologyLabel] | None = None
    k: int = Field(default=5, ge=1, le=20)


class OntologyHit(BaseModel):
    id: str
    label: str | None
    name: str | None
    database_name: str
    distance: float
    text: str
    # where to read it: "schema.table: column, column, …" in the organisation's warehouse (the definition's own table,
    # or the warehouse's copy of a source table); empty when the catalogue links it to no readable table
    tables: list[str] = Field(default_factory=list)


class OntologySearchOut(BaseModel):
    hits: list[OntologyHit]


def _semantic_retriever() -> Any:
    from auto_ontology.utils.retriever import get_semantic_objects_retriever  # noqa: PLC0415

    return get_semantic_objects_retriever()


def _search_semantic_index(*args: Any, **kwargs: Any) -> list[dict]:
    from auto_ontology.retrieval.data_access.semantic_search import (
        search_semantic_index,
    )  # noqa: PLC0415

    return search_semantic_index(*args, **kwargs)


semantic_retriever = _semantic_retriever
search_semantic_index = _search_semantic_index


def ontology_hits(
    ctx: ServerContext, query: str, labels: list[str] | None, k: int
) -> list[OntologyHit]:
    retriever = semantic_retriever()
    hits: list[OntologyHit] = []
    for database in ctx.databases:
        if (
            not database
        ):  # never search unpinned: database_name=None searches every tenant (E7)
            raise CapabilityError("organisation database missing", "denied")
        rows = search_semantic_index(
            retriever,
            query,
            label_filter=labels or DEFAULT_ONTOLOGY_LABELS,
            per_label_k=k,
            database_name=database,
        )
        for row in rows:
            if str(row.get("database_name") or database) != database:
                continue  # defence in depth: a row from another database is dropped, never shown
            hits.append(
                OntologyHit(
                    id=str(row.get("id")),
                    label=None if row.get("label") is None else str(row.get("label")),
                    name=None if row.get("name") is None else str(row.get("name")),
                    database_name=database,
                    distance=float(row.get("score") or 0.0),
                    text=str(row.get("text") or "")[:400],
                )
            )
    hits.sort(key=lambda h: h.distance)
    hits = hits[:k]
    warehouse = str(getattr(ctx.tenant, "catalog_database", "") or "")
    if warehouse:
        try:
            where = warehouse_tables_of(hits, warehouse)
        except Exception:  # noqa: BLE001 — the definitions still help without their tables
            logger.warning("tables of the definitions not resolved", exc_info=True)
            where = {}
        for h in hits:
            h.tables = where.get(h.id, [])
    return hits


MAX_COLUMNS_SHOWN = 30


def warehouse_tables_of(hits: list[OntologyHit], warehouse: str) -> dict[str, list[str]]:
    """Hit id -> "schema.table: columns" in *warehouse* for every definition the catalogue links to a table.

    A term reaches its tables by REPRESENTS, a column attribute by its table, a SQL attribute by the tables its SQL
    reads. A table of a source database (``corvane_erp_finance.erp_fin.budget_code``) is shown as the warehouse's table
    of the same schema and name, which is what a query reads; one the warehouse does not hold is left out.
    """
    from sqlalchemy import func, select  # noqa: PLC0415

    from auto_ontology.dal import schema as s  # noqa: PLC0415
    from auto_ontology.dal.session import store  # noqa: PLC0415
    from auto_ontology.retrieval.text_to_sql.agents import information_tools as info  # noqa: PLC0415

    of = lambda label: [h.id for h in hits if h.label == label]  # noqa: E731
    linked: dict[str, set[str]] = {}
    for hid, tids in info.fetch_term_table_ids(of("Term")).items():
        linked.setdefault(hid, set()).update(tids)
    for hid, tids in info.fetch_sql_attribute_table_ids(of("SqlAttribute")).items():
        linked.setdefault(hid, set()).update(tids)
    for hid, tid in info.fetch_column_attribute_table_ids(of("ColumnAttribute")).items():
        if tid:
            linked.setdefault(hid, set()).add(tid)
    table_ids = sorted({t for tids in linked.values() for t in tids})
    if not table_ids:
        return {}
    joined = s.catalog_table.join(s.catalog_schema, s.catalog_schema.c.id == s.catalog_table.c.schema_id).join(
        s.catalog_database, s.catalog_database.c.id == s.catalog_schema.c.database_id
    )
    source = {
        str(r["id"]): (str(r["schema"]), str(r["name"]))
        for r in store().query_read(
            select(s.catalog_table.c.id, s.catalog_schema.c.name.label("schema"), s.catalog_table.c.name)
            .select_from(joined)
            .where(s.catalog_table.c.id.in_(table_ids))
        )
    }
    names = sorted(set(source.values()))
    columns = func.array_agg(s.catalog_column.c.name).label("columns")
    in_warehouse = {
        (str(r["schema"]), str(r["name"])): [str(c) for c in (r["columns"] or []) if c]
        for r in store().query_read(
            select(s.catalog_schema.c.name.label("schema"), s.catalog_table.c.name, columns)
            .select_from(joined.outerjoin(s.catalog_column, s.catalog_column.c.table_id == s.catalog_table.c.id))
            .where(s.catalog_database.c.name == warehouse)
            .where(func.concat(s.catalog_schema.c.name, ".", s.catalog_table.c.name).in_([f"{a}.{b}" for a, b in names]))
            .group_by(s.catalog_schema.c.name, s.catalog_table.c.name)
        )
    }
    out: dict[str, list[str]] = {}
    for hid, tids in linked.items():
        shown = []
        for key in sorted({source[t] for t in tids if t in source}):
            if key in in_warehouse:
                cols = sorted(in_warehouse[key])
                more = f", … ({len(cols)} columns)" if len(cols) > MAX_COLUMNS_SHOWN else ""
                shown.append(f"{key[0]}.{key[1]}: {', '.join(cols[:MAX_COLUMNS_SHOWN])}{more}")
        if shown:
            out[hid] = shown
    return out


def ontology_search(
    ctx: ServerContext, inp: OntologySearchIn
) -> tuple[OntologySearchOut, list[EvidenceRef]]:
    hits = ontology_hits(
        ctx, inp.query, list(inp.labels) if inp.labels else None, inp.k
    )
    refs = [
        EvidenceRef(
            kind="semantic_definition",
            ref=f"semantic:{h.database_name}:{h.id}",
            source=h.database_name,
            detail={"label": h.label},
        )
        for h in hits
    ]
    return OntologySearchOut(hits=hits), refs


# --------------------------------------------------------------------------- knowledge.search / fetch_evidence


class KnowledgeSearchIn(StrictInput):
    query: str = Field(min_length=2, max_length=500)
    k: int = Field(default=5, ge=1, le=10)
    include_ontology: bool = True
    rerank: bool = False


class KnowledgeHit(BaseModel):
    kind: Literal["document", "semantic_definition"]
    rank: int
    score: float
    title: str
    excerpt: str
    untrusted: bool = True
    injection_suspect: bool = False
    chunk_id: str | None = None
    document_id: str | None = None
    version: str | None = None
    anchor: str | None = None
    source_id: str | None = None
    source_name: str | None = None
    updated_at: str | None = None
    effective_date: str | None = None
    database_name: str | None = None
    semantic_id: str | None = None


class KnowledgeSearchOut(BaseModel):
    hits: list[KnowledgeHit]
    abstained: bool
    reason: str = ""
    reranked: bool = False


class FetchEvidenceIn(StrictInput):
    chunk_id: str = Field(pattern=r"^[0-9a-f]{32}$")


class FetchEvidenceOut(BaseModel):
    chunk_id: str
    document_id: str
    title: str
    version: str
    anchor: str
    excerpt: str
    untrusted: bool = True
    injection_suspect: bool
    source_id: str
    source_name: str
    updated_at: str
    effective_date: str | None = None


def _rag_availability(ctx: ServerContext) -> str | None:
    return (
        None
        if flags.rag_enabled()
        else "document knowledge is switched off (FRONTIER_HARNESS_RAG_ENABLED)"
    )


def knowledge_search(
    ctx: ServerContext, inp: KnowledgeSearchIn
) -> tuple[KnowledgeSearchOut, list[EvidenceRef]]:
    from auto_ontology.harness.rag import search as rag_search  # noqa: PLC0415

    found = rag_search.search_documents(ctx, inp.query, k=inp.k, rerank=inp.rerank)
    hits: list[KnowledgeHit] = [
        KnowledgeHit(
            kind="document",
            rank=0,
            score=h.score,
            title=h.title,
            excerpt=h.text,
            injection_suspect=h.injection_suspect,
            chunk_id=h.chunk_id,
            document_id=h.document_id,
            version=h.version,
            anchor=h.anchor,
            source_id=h.source_id,
            source_name=h.source_name,
            updated_at=h.updated_at,
            effective_date=h.effective_date,
        )
        for h in found.hits
    ]
    if inp.include_ontology:
        for o in ontology_hits(ctx, inp.query, None, min(inp.k, 5)):
            hits.append(
                KnowledgeHit(
                    kind="semantic_definition",
                    rank=0,
                    score=round(1.0 - o.distance, 4),
                    title=o.name or o.id,
                    excerpt=o.text,
                    database_name=o.database_name,
                    semantic_id=o.id,
                )
            )
    for i, h in enumerate(hits, start=1):
        h.rank = i
    refs: list[EvidenceRef] = []
    for h in hits:
        if h.kind == "document":
            refs.append(
                EvidenceRef(
                    kind="document",
                    ref=f"chunk:{h.chunk_id}",
                    source=h.source_id,
                    version=h.version,
                    anchor=h.anchor,
                    detail={"document_id": h.document_id},
                )
            )
        else:
            refs.append(
                EvidenceRef(
                    kind="semantic_definition",
                    ref=f"semantic:{h.database_name}:{h.semantic_id}",
                    source=h.database_name,
                )
            )
    if found.abstained:
        refs.append(
            EvidenceRef(
                kind="insufficient_evidence",
                ref="documents",
                detail={"reason": found.reason},
            )
        )
    return KnowledgeSearchOut(
        hits=hits,
        abstained=found.abstained,
        reason=found.reason,
        reranked=found.reranked,
    ), refs


def fetch_evidence(
    ctx: ServerContext, inp: FetchEvidenceIn
) -> tuple[FetchEvidenceOut, list[EvidenceRef]]:
    from auto_ontology.harness.rag import search as rag_search  # noqa: PLC0415

    hit = rag_search.fetch_chunk(ctx, inp.chunk_id)
    if (
        hit is None
    ):  # not found and not allowed look the same, so chunk ids cannot be probed
        raise CapabilityError("evidence not available", "denied")
    out = FetchEvidenceOut(
        chunk_id=hit.chunk_id,
        document_id=hit.document_id,
        title=hit.title,
        version=hit.version,
        anchor=hit.anchor,
        excerpt=hit.text,
        injection_suspect=hit.injection_suspect,
        source_id=hit.source_id,
        source_name=hit.source_name,
        updated_at=hit.updated_at,
        effective_date=hit.effective_date,
    )
    ref = EvidenceRef(
        kind="document",
        ref=f"chunk:{hit.chunk_id}",
        source=hit.source_id,
        version=hit.version,
        anchor=hit.anchor,
        detail={"document_id": hit.document_id},
    )
    return out, [ref]


# --------------------------------------------------------------------------- finance.verify (P3, ADR-15)


def _doc_fetcher(ctx: ServerContext, chunk_id: str) -> Any:
    from auto_ontology.harness.rag.search import fetch_chunk  # noqa: PLC0415
    from auto_ontology.harness.verify import DocumentsUnavailable  # noqa: PLC0415

    if not flags.rag_enabled():
        raise DocumentsUnavailable()
    return fetch_chunk(ctx, chunk_id)


def _measure_lookup(ctx: ServerContext, measure: str) -> Any:
    from auto_ontology.harness.measures import lookup  # noqa: PLC0415

    return lookup(ctx, measure)


# Seams the tests replace.
doc_fetcher = _doc_fetcher
# The authoritative measure definitions (server configuration, harness/measures/<tenant_id>.json; ADR-15).
measure_lookup: Any = _measure_lookup


def _record_verification(ctx: ServerContext, result: Any) -> None:
    from auto_ontology.harness.rag.store import record_verification  # noqa: PLC0415

    record_verification(ctx, result)


verification_recorder: Any = _record_verification


def finance_verify(
    gw: Gateway, ctx: ServerContext, inp: Any
) -> tuple[BaseModel, list[EvidenceRef]]:
    import logging  # noqa: PLC0415

    from auto_ontology.harness.verify import verify  # noqa: PLC0415

    result = verify(
        ctx,
        gw.evidence.for_ctx(ctx),
        inp.claims,
        fetch_doc=doc_fetcher,
        measures=measure_lookup,
    )
    if verification_recorder is not None:
        try:
            verification_recorder(ctx, result)
        except Exception:  # noqa: BLE001 — the result stands; the missing record is logged
            logging.getLogger(__name__).warning(
                "verification record failed for %s", result.verification_id
            )
    ref = EvidenceRef(
        kind="verification",
        ref=f"verification:{result.verification_id}",
        source="finance.verify",
        detail={"state": result.state, **result.summary},
    )
    return result, [ref]


# --------------------------------------------------------------------------- report.deck


class ReportDeckIn(StrictInput):
    dashboards: list[str] = Field(min_length=1, max_length=6, description="Dashboard ids of the organisation's pack")
    period: str | None = Field(None, description="A period of the pack (its default when left out)")
    slides: int = Field(10, ge=3, le=15, description="Slides in the deck")
    engine: Literal["opus", "slidepoise"] = Field(
        "opus", description="opus: Opus 5.5 writes the deck directly (minutes, the default); slidepoise: designed slide by slide (~30 min)")
    style: str | None = Field(None, max_length=40, description="A report skill key or prompt:<id> for the words")
    title: str | None = Field(None, max_length=120)


class ReportDeckOut(BaseModel):
    deck_id: int
    title: str
    status: str
    engine: str
    slides: int
    where: str = "Reports"


def _deck_availability(ctx: ServerContext) -> str | None:
    if getattr(ctx.tenant, "dashboard_kind", None) != "pack":
        return "Decks are made from dashboard packs; this organisation has none."
    from auto_ontology.server.packs import designed  # noqa: PLC0415

    if not designed.runner_status().get("ready"):
        return "The deck runner on the host is not reachable now."
    return None


def report_deck(ctx: ServerContext, inp: ReportDeckIn) -> tuple[BaseModel, list[EvidenceRef]]:
    """Ask for a PowerPoint deck of dashboards: it is made in the background, for the caller, and kept under Reports.
    The deck's figures come only from the dashboards' own queries and are checked against them when it is ready."""
    from fastapi import HTTPException  # noqa: PLC0415

    from auto_ontology.server.packs import designed  # noqa: PLC0415

    body = designed.DesignRequest(dashboards=inp.dashboards, period=inp.period, slides=inp.slides, engine=inp.engine,
                                  style=inp.style, title=inp.title)
    try:
        row = designed.request_deck(ctx.tenant, ctx.user_id, body)
    except HTTPException as e:  # the organisation switched the tool off, or two decks are in the making already
        raise CapabilityError(str(e.detail), "denied" if e.status_code in (403, 404) else "failed") from e
    out = ReportDeckOut(deck_id=int(row["id"]), title=row["title"], status=row["status"], engine=inp.engine, slides=inp.slides)
    return out, []  # a request, not evidence: the deck's figures are checked against the dashboards when it is ready


# --------------------------------------------------------------------------- registry


def register_all(gw: Gateway) -> Gateway:
    gw.register(
        CapabilitySpec(
            "data.sql_read",
            "1.0.0",
            "read",
            "One read-only SELECT on your organisation's warehouse (at most 500 rows).",
            SqlReadIn,
            SqlReadOut,
            sql_read,
            timeout_s=SQL_TIMEOUT_S + 5,
            chat_data_turn_only=True,  # ADR-14: only for the user's own chat question about the data
        )
    )
    gw.register(
        CapabilitySpec(
            "ontology.search",
            "1.0.0",
            "read",
            "Search your organisation's business glossary and column definitions.",
            OntologySearchIn,
            OntologySearchOut,
            ontology_search,
            timeout_s=30,
        )
    )
    gw.register(
        CapabilitySpec(
            "knowledge.search",
            "1.0.0",
            "read",
            "Search approved documents and definitions you may read; returns cited excerpts.",
            KnowledgeSearchIn,
            KnowledgeSearchOut,
            knowledge_search,
            timeout_s=45,
            availability=_rag_availability,
        )
    )
    gw.register(
        CapabilitySpec(
            "knowledge.fetch_evidence",
            "1.0.0",
            "read",
            "Open one cited excerpt again, re-checking that you may still read it.",
            FetchEvidenceIn,
            FetchEvidenceOut,
            fetch_evidence,
            timeout_s=15,
            availability=_rag_availability,
        )
    )
    from auto_ontology.harness.verify import VerificationResult, VerifyIn  # noqa: PLC0415

    gw.register(
        CapabilitySpec(
            "finance.verify",
            "1.0.0",
            "read",
            "Check figure claims against this run's own query results: recomputed, authoritative source, entity, "
            "period, currency, KPI formula, data version, cited passages. Only 'verified' may be shown as verified.",
            VerifyIn,
            VerificationResult,
            lambda ctx, inp: finance_verify(gw, ctx, inp),
            timeout_s=30,
        )
    )
    from auto_ontology.harness.sidekick.capabilities import register as register_sidekick  # noqa: PLC0415

    register_sidekick(gw)  # ADR-21: metric, forecast, scenario, memory, web
    if not gw._allow_propose:  # noqa: SLF001 — a read-only gateway (tests, tools) has no propose capabilities
        return gw
    gw.register(
        CapabilitySpec(
            "report.deck",
            "1.0.0",
            "propose",
            "Ask for a PowerPoint deck of one or more dashboards (by default 10 slides written by Opus 5.5); it is made "
            "in the background for the person and appears under Reports. Figures come only from the dashboards.",
            ReportDeckIn,
            ReportDeckOut,
            report_deck,
            timeout_s=120,  # the source deck is drawn from the dashboards' queries before the request is queued
            availability=_deck_availability,
        )
    )
    from auto_ontology.harness.sidekick.proposals import register as register_proposals  # noqa: PLC0415

    register_proposals(gw)  # ADR-21: drafts the person keeps or discards
    return gw
