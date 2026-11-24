"""Assembling the organisation's flow graph from its own records (Gates 03–05).

* **Business ETL** — ``data_pipeline_run``: the Qarnet GL pipeline (``data_ops.etl``: SAP-sim BKPF/BSEG → raw → silver →
  candidate ``pl_actual``, with its recorded checks and hashes) and the daily feeds (``data_ops.daily_feed``: each source
  system's ``src.<table>`` → the warehouse's ``daily_feed.<table>``). A run that loaded something is an observed
  materialisation; a pipeline with no known lineage contract is drawn alone and says so.
* **Data products** — a contract entity of a module as the organisation binds it (Finance Actuals = ``pl_actual``).
  There is no product registry yet: every product is ``NOT_CERTIFIED`` with ``registry_not_available``.
* **Metrics** — the metric registry in force (``metrics.registry``) and, for a module with a binding that is not
  switched on, its shipped definitions as declared only. Source tables come from ``metrics.lineage`` (computed
  columns stay unresolved).
* **Modules** — the canonical catalogue (``modules/_platform/catalogue.yaml``, 9 modules / 52 features); a module folder
  reaches a catalogue module only through its own ``implements:`` list.
* **Dashboards, predictions, agents** — declared consumers (``shown_on``, module dashboards, spec targets, the Chief of
  Staff's team by module); observed reads only from the capability ledger's ``observed_resources`` of linked calls.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import model as M
from .graph import Graph
from .model import Node, edge, iso, node_id
from .sources import Reader, Unavailable

logger = logging.getLogger(__name__)

GL_PIPELINE = "qarnet.sap_gl_to_pl_actual"
PRODUCT_LABEL = {"pl_actual": "Finance Actuals"}
ACRONYMS = {
    "bs",
    "pl",
    "gl",
    "fx",
    "hr",
    "bu",
    "cc",
    "le",
    "ppe",
    "ar",
    "ap",
    "ecl",
    "kpi",
}


def entity_label(entity: str) -> str:
    """A contract entity's name as people write it: ``bs_balance`` → "BS balance", ``gl_line`` → "GL line"."""
    if entity in PRODUCT_LABEL:
        return PRODUCT_LABEL[entity]
    words = [w.upper() if w in ACRONYMS else w for w in entity.split("_") if w]
    if not words:
        return entity
    return " ".join([words[0][:1].upper() + words[0][1:], *words[1:]])


NO_REGISTRY = "registry_not_available"
# the GL pipeline's recorded checks, grouped as the reference draws them (a presentation of the run's own results)
GL_CHECKS = {
    "Source integrity": (
        "FIN-DQ-03_balanced_documents",
        "unique_source_record_id",
        "unmapped_codes",
    ),
    "Finance reconciliation": (
        "source_to_candidate_count",
        "source_to_candidate_amount",
        "equivalent_to_warehouse",
    ),
}
CHECK_LABEL = {
    "FIN-DQ-03_balanced_documents": "FIN-DQ-03 · every source document balances",
    "unique_source_record_id": "Unique source record id",
    "unmapped_codes": "Every SAP code maps to a master record",
    "source_to_candidate_count": "Source ↔ candidate line count",
    "source_to_candidate_amount": "Source ↔ candidate amount",
    "equivalent_to_warehouse": "Candidate content equals the warehouse pl_actual (hash)",
    "source_to_warehouse_count": "Source ↔ warehouse row count",
    "no_negative_measures": "No negative measure",
}
TOOL_STATUS = {
    "completed": "TOOL_SUCCEEDED",
    "denied": "TOOL_DENIED",
    "not_configured": "TOOL_DENIED",
    "not_available": "TOOL_DENIED",
    "failed": "TOOL_FAILED",
    "timeout": "TOOL_FAILED",
    "blocked": "TOOL_FAILED",
}


@dataclass
class Ctx:
    """The caller as the server resolved it, and what the build learned about its sources."""

    tenant: Any
    user_id: str
    reader: Reader
    cutoff: str | None = (
        None  # ISO date: only runs started on or before it count (a temporal cut, never a rewrite)
    )
    warnings: list[dict[str, str]] = field(default_factory=list)
    coverage: dict[str, Any] = field(default_factory=dict)
    sensitive: set[str] | None = None
    _settings: dict[str, Any] | None = None

    @property
    def tid(self) -> str:
        return self.tenant.tenant_id

    def warn(self, code: str, message: str) -> None:
        if not any(
            w["code"] == code and w["message"] == message for w in self.warnings
        ):
            self.warnings.append({"code": code, "message": message})

    def nid(self, kind: str, key: str) -> str:
        return node_id(self.tid, kind, key)

    def settings(self) -> dict[str, Any]:
        if self._settings is None:
            try:
                from auto_ontology.harness.sidekick import settings as sk  # noqa: PLC0415

                self._settings = sk.values(self.tid)
            except Exception:  # noqa: BLE001 — the shipped defaults
                self._settings = {}
        return self._settings


# ----------------------------------------------------------------------------------------------- helpers


def _ok(v: Any) -> bool | None:
    """A recorded check result as True / False / None (not a check result)."""
    if isinstance(v, bool):
        return v
    if isinstance(v, list):
        return not v  # a list of offending keys: empty is a pass
    if isinstance(v, dict):
        if "ok" in v:
            return bool(v["ok"])
        if "unbalanced" in v:
            return not v["unbalanced"]
    return None


def _check_row(
    name: str, value: Any, run: dict[str, Any], scope: str = ""
) -> dict[str, Any]:
    ok = _ok(value)
    shown = (
        {k: v for k, v in value.items() if k != "ok"}
        if isinstance(value, dict)
        else value
    )
    if isinstance(shown, list):
        shown = {"offending": len(shown)}
    return {
        "id": name,
        "label": CHECK_LABEL.get(name, name.replace("_", " "))
        + (f" · {scope}" if scope else ""),
        "result": "PASS" if ok else "FAILED" if ok is False else "UNKNOWN",
        "observed": shown,
        "run_id": run["run_id"],
        "observed_at": iso(run.get("ended_at") or run.get("started_at")),
        "source": "data_pipeline_run.checks",
    }


def _quality(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "NOT_RUN"
    if any(r["result"] == "FAILED" for r in rows):
        return "FAILED"
    if any(r["result"] == "UNKNOWN" for r in rows):
        return "UNKNOWN"
    return "PASS"


def _run_public(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "run_id": r["run_id"],
        "status": r["status"],
        "batch_id": r.get("batch_id"),
        "pipeline_version": r.get("pipeline_version"),
        "watermark_from": iso(r.get("watermark_from")),
        "watermark_to": iso(r.get("watermark_to")),
        "source_checksum": r.get("source_checksum"),
        "candidate_hash": r.get("candidate_hash"),
        "counts": r.get("counts") or {},
        "started_at": iso(r.get("started_at")),
        "ended_at": iso(r.get("ended_at")),
        "source": "platform_store.data_pipeline_run",
    }


def _ref(kind: str, rid: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": kind,
        "id": rid,
        **{k: v for k, v in extra.items() if v is not None},
    }


def _table_node(
    ctx: Ctx,
    database: str,
    relation: str,
    *,
    kind: str = "WAREHOUSE_TABLE",
    subtitle: str = "",
) -> Node:
    rel = relation.lower()
    restricted = (
        database == ctx.tenant.catalog_database
        and ctx.sensitive is not None
        and rel in ctx.sensitive
    )
    n = Node(
        id=ctx.nid(kind, f"{database}.{rel}"),
        kind=kind,
        key=f"{database}.{rel}",
        label="Restricted table" if restricted else rel,
        subtitle="classified PII · name withheld"
        if restricted
        else (subtitle or database),
        evidence_state="REDACTED" if restricted else "DECLARED",
        resource_ref={}
        if restricted
        else {"source_type": "table", "database": database, "relation": rel},
        redacted=restricted,
    )
    if restricted:
        n.reasons.append(
            "Tagged PII in Admin → Sensitive data: its name and columns are not shown here."
        )
    return n


# ----------------------------------------------------------------------------------------------- business ETL


def add_pipelines(ctx: Ctx, g: Graph) -> None:
    try:
        runs = ctx.reader.pipeline_runs(ctx.tid)
    except Unavailable:
        ctx.warn(
            "SOURCE_NOT_AVAILABLE",
            "The pipeline run history (data_pipeline_run) cannot be read now.",
        )
        ctx.coverage["pipelines"] = "UNAVAILABLE"
        return
    if ctx.cutoff:
        runs = [r for r in runs if (iso(r["started_at"]) or "")[:10] <= ctx.cutoff]
    by: dict[str, list[dict[str, Any]]] = {}
    for r in runs:
        by.setdefault(r["pipeline"], []).append(r)
    ctx.coverage["pipelines"] = len(by)
    ctx.coverage["orchestrator"] = "NOT_CONFIGURED"
    for pipe, rs in sorted(by.items()):
        rs = sorted(
            rs, key=lambda r: (iso(r["started_at"]) or "", r["run_id"]), reverse=True
        )
        if pipe == GL_PIPELINE:
            _gl(ctx, g, rs)
        elif pipe.startswith("feed."):
            _feed(ctx, g, pipe, rs)
        else:
            p = _pipeline_node(ctx, g, pipe, rs)
            p.reasons.append(
                "No lineage contract is known for this pipeline: its inputs and outputs are not drawn."
            )
            p.evidence_state = "PARTIAL"


def add_connections(ctx: Ctx, g: Graph) -> None:
    """The source systems Admin → Sources and pipelines lists (screen audit 20 Nov 2026: the explorer said 0 source
    systems while that page listed 6 connections): every database of the organisation's scope other than its
    warehouse, as a source system node — DECLARED (connected), OBSERVED only where a pipeline run read it (drawn by
    add_pipelines). And the orchestrator as Data operations reports it."""
    try:
        dbs = [d for d in (ctx.tenant.databases() or []) if d and d != getattr(ctx.tenant, "catalog_database", None)]
    except Exception:  # noqa: BLE001 — a tenant without a scope: nothing to add
        dbs = []
    for db in sorted(set(dbs)):
        nid = ctx.nid("SOURCE_SYSTEM", db)
        if nid in g.nodes:
            continue
        n = g.add(
            Node(
                id=nid,
                kind="SOURCE_SYSTEM",
                key=db,
                label=db,
                subtitle=f"{db} · source database (connected)",
                evidence_state="DECLARED",
                resource_ref={"source_type": "database", "database": db},
            )
        )
        n.reasons.append("Connected in Admin → Sources and pipelines; no pipeline run that read it is recorded.")
    ctx.coverage["source_systems"] = sum(1 for x in g.nodes.values() if x.kind == "SOURCE_SYSTEM")
    try:
        from auto_ontology.data_ops import dagster_client  # noqa: PLC0415

        ctx.coverage["orchestrator"] = "DAGSTER_UP" if dagster_client.up() else "DAGSTER_UNREACHABLE"
    except Exception:  # noqa: BLE001 — no orchestrator client: keep what add_pipelines said
        pass


def _pipeline_node(
    ctx: Ctx,
    g: Graph,
    pipe: str,
    rs: list[dict[str, Any]],
    label: str = "",
    sub: str = "",
) -> Node:
    latest = rs[0]
    n = g.add(
        Node(
            id=ctx.nid("PIPELINE", pipe),
            kind="PIPELINE",
            key=pipe,
            label=label or pipe,
            subtitle=sub
            or f"v{latest.get('pipeline_version')} · {len(rs)} recorded runs",
            processing_status=latest["status"]
            if latest["status"] in M.PROCESSING
            else "UNKNOWN",
            evidence_state="OBSERVED",
            last_observed_at=iso(latest.get("ended_at") or latest.get("started_at")),
            resource_ref={
                "source_type": "pipeline",
                "source_id": pipe,
                "version": latest.get("pipeline_version"),
            },
            runs=[_run_public(r) for r in rs[:50]],
        )
    )
    n.facts += [
        {
            "label": "Latest run",
            "value": f"{latest['run_id']} · {latest['status']}",
            "source": "data_pipeline_run",
        },
        {
            "label": "Schedule owner",
            "value": "none (manual / CLI)"
            if pipe == GL_PIPELINE
            else "Dagster: on demand, or its daily schedule"
            if pipe.startswith("copy.")
            else "the daily refresh on the host (Dagster schedule stopped)"
            if pipe.startswith("reconcile.")
            else "the hourly daily-feed job",
            "source": "data_ops",
        },
        {
            "label": "Orchestrator",
            # Dagster (orchestration/dagster, 20 Nov 2026) runs the pipelines built in Admin → Data operations and
            # the reconciliations; the daily feeds and the Qarnet ETL keep their own jobs
            "value": "Dagster (job and asset graph in its UI)"
            if pipe.startswith(("copy.", "reconcile."))
            else "none: the platform's own job runs it (not in Dagster)",
            "source": "orchestration/dagster",
        },
        {
            "label": "Freshness SLA",
            "value": "SLA_NOT_DEFINED",
            "source": "no freshness policy is configured",
        },
    ]
    n.reasons.append(
        "No freshness SLA is configured, so staleness is not judged (SLA_NOT_DEFINED)."
    )
    ctx.warn(
        "SLA_NOT_DEFINED",
        "No freshness SLA is configured for any pipeline; nothing is marked fresh or stale.",
    )
    return n


def _gl(ctx: Ctx, g: Graph, rs: list[dict[str, Any]]) -> None:
    from auto_ontology.data_ops import etl  # noqa: PLC0415

    pipe = _pipeline_node(
        ctx,
        g,
        GL_PIPELINE,
        rs,
        "Extract & refresh · SAP GL",
        "qarnet_sap_sim → qarnet_etl",
    )
    mat = next(
        (
            r
            for r in rs
            if r["status"] in ("SUCCEEDED", "BLOCKED") and r.get("batch_id")
        ),
        None,
    )
    src_db = "qarnet_sap_sim"
    system = g.add(
        Node(
            id=ctx.nid("SOURCE_SYSTEM", src_db),
            kind="SOURCE_SYSTEM",
            key=src_db,
            label="SAP FI/CO journals (simulated)",
            subtitle=f"{src_db} · source database",
            evidence_state="OBSERVED" if mat else "DECLARED",
            resource_ref={"source_type": "database", "database": src_db},
            last_observed_at=iso(mat["started_at"]) if mat else None,
        )
    )
    system.facts.append(
        {
            "label": "Provenance",
            "value": "synthetic SAP-like source (sap_sim)",
            "source": "data_ops",
        }
    )
    if not mat:
        pipe.reasons.append(
            "No run has materialised a batch yet: nothing downstream is observed."
        )
        return
    at = iso(mat.get("ended_at") or mat["started_at"])
    run_ref = _ref(
        "pipeline_run",
        mat["run_id"],
        batch=mat.get("batch_id"),
        checksum=mat.get("source_checksum"),
    )
    for tbl, label in (
        ("sap.bkpf", "Journal headers (BKPF)"),
        ("sap.bseg", "Journal lines (BSEG)"),
    ):
        a = g.add(_table_node(ctx, src_db, tbl, kind="SOURCE_ASSET", subtitle=label))
        a.evidence_state = "OBSERVED"
        a.last_observed_at = at
        g.link(
            edge(
                system.id,
                a.id,
                "CONTAINS",
                M.DECLARED_CONFIG,
                note="source schema of the simulated SAP system",
            )
        )
        g.link(
            edge(
                a.id,
                pipe.id,
                "EXTRACTS_FROM",
                M.OBSERVED_EXECUTION,
                evidence_refs=[run_ref],
                observed_at=at,
            )
        )
    counts = mat.get("counts") or {}
    raw = g.add(
        _table_node(
            ctx,
            etl.TARGET_DB,
            "raw.bkpf+bseg",
            kind="RAW_ASSET",
            subtitle="append-only batches",
        )
    )
    raw.label, raw.evidence_state, raw.last_observed_at = (
        "Raw journal batch",
        "OBSERVED",
        at,
    )
    raw.processing_status = "SUCCEEDED"
    raw.facts += [
        {
            "label": "Batch",
            "value": mat.get("batch_id"),
            "source": "data_pipeline_run.batch_id",
        },
        {
            "label": "Source checksum",
            "value": mat.get("source_checksum"),
            "source": "data_pipeline_run",
        },
        {
            "label": "Documents / lines",
            "value": f"{counts.get('documents')} / {counts.get('lines')}",
            "source": "data_pipeline_run.counts",
        },
    ]
    g.link(
        edge(
            pipe.id,
            raw.id,
            "MATERIALIZES",
            M.OBSERVED_EXECUTION,
            evidence_refs=[run_ref],
            observed_at=at,
        )
    )
    silver = g.add(
        _table_node(
            ctx,
            etl.TARGET_DB,
            "silver.gl_line",
            kind="STANDARDIZED_ASSET",
            subtitle="mapped to contract ids",
        )
    )
    silver.label, silver.evidence_state, silver.last_observed_at = (
        "Map & standardise · GL lines",
        "OBSERVED",
        at,
    )
    silver.processing_status = "SUCCEEDED"
    silver.facts.append(
        {
            "label": "Silver lines",
            "value": counts.get("silver_lines"),
            "source": "data_pipeline_run.counts",
        }
    )
    g.link(
        edge(
            raw.id,
            silver.id,
            "TRANSFORMS_INTO",
            M.OBSERVED_EXECUTION,
            evidence_refs=[
                run_ref,
                _ref(
                    "transform",
                    "data_ops.etl.to_silver",
                    version=mat.get("pipeline_version"),
                ),
            ],
            observed_at=at,
            note="master-data mapping and debit/credit sign, as the pipeline's code defines",
        )
    )
    cand = g.add(
        _table_node(
            ctx,
            etl.TARGET_DB,
            "candidate.pl_actual",
            kind="CANDIDATE_DATASET",
            subtitle="contract shape pl_actual",
        )
    )
    cand.label, cand.evidence_state, cand.last_observed_at = (
        "Finance Actuals candidate",
        "OBSERVED",
        at,
    )
    cand.processing_status = (
        mat["status"] if mat["status"] in M.PROCESSING else "UNKNOWN"
    )
    cand.certification_state = (
        "BLOCKED" if mat["status"] == "BLOCKED" else "NOT_CERTIFIED"
    )
    cand.resource_ref.update(
        content_hash=mat.get("candidate_hash"), snapshot_id=mat.get("batch_id")
    )
    cand.facts += [
        {
            "label": "Candidate rows",
            "value": counts.get("candidate_rows"),
            "source": "data_pipeline_run.counts",
        },
        {
            "label": "Content hash",
            "value": mat.get("candidate_hash"),
            "source": "data_pipeline_run.candidate_hash",
        },
        {
            "label": "Built by run",
            "value": mat["run_id"],
            "source": "data_pipeline_run",
        },
    ]
    cand.reasons.append(
        "A candidate, not a published product: no certification registry or sign-off exists."
    )
    g.link(
        edge(
            silver.id,
            cand.id,
            "PRODUCES_CANDIDATE",
            M.OBSERVED_EXECUTION,
            evidence_refs=[run_ref],
            observed_at=at,
        )
    )
    checks = mat.get("checks") or {}
    all_rows: list[dict[str, Any]] = []
    for group, names in GL_CHECKS.items():
        rows = [_check_row(n, checks[n], mat) for n in names if n in checks]
        all_rows += rows
        q = g.add(
            Node(
                id=ctx.nid("QUALITY_CHECK", f"{GL_PIPELINE}:{group}"),
                kind="QUALITY_CHECK",
                key=f"{GL_PIPELINE}:{group}",
                label=group,
                subtitle=f"{len(rows)} recorded checks · run {mat['run_id']}",
                quality_status=_quality(rows),
                evidence_state="OBSERVED" if rows else "UNKNOWN",
                last_observed_at=at,
                checks=rows,
            )
        )
        if not rows:
            q.reasons.append(
                "This run recorded none of these checks: NOT_RUN, never a pass."
            )
        g.link(
            edge(
                cand.id,
                q.id,
                "VALIDATED_BY",
                M.OBSERVED_EXECUTION,
                evidence_refs=[run_ref],
                observed_at=at,
            )
        )
    cand.checks = all_rows
    cand.quality_status = _quality(all_rows)
    product = _product(ctx, g, "budgeting_fpa", "pl_actual")
    if product is None:
        ctx.warn(
            "LINEAGE_PARTIAL",
            "The GL candidate has no bound data product here (no budgeting_fpa binding).",
        )
        return
    eq = checks.get("equivalent_to_warehouse") or {}
    if _ok(eq) and mat["status"] == "SUCCEEDED":
        g.link(
            edge(
                cand.id,
                product.id,
                "EQUIVALENT_CONTENT",
                M.OBSERVED_EXECUTION,
                evidence_refs=[
                    _ref(
                        "check",
                        "equivalent_to_warehouse",
                        run=mat["run_id"],
                        hash=eq.get("candidate_hash"),
                    )
                ],
                observed_at=at,
                note="same content hash as the warehouse pl_actual the app reads, at this run",
            )
        )
    else:
        g.link(
            edge(
                cand.id,
                product.id,
                "EQUIVALENT_CONTENT",
                M.NOT_VERIFIED,
                missing="the equivalence check did not pass in the latest materialising run",
            )
        )
    for group in GL_CHECKS:
        q = g.nodes[ctx.nid("QUALITY_CHECK", f"{GL_PIPELINE}:{group}")]
        g.link(
            edge(
                q.id,
                product.id,
                "EVIDENCE_FOR",
                M.OBSERVED_EXECUTION,
                evidence_refs=[run_ref],
                observed_at=at,
            )
        )


def _feed(ctx: Ctx, g: Graph, pipe: str, rs: list[dict[str, Any]]) -> None:
    src_db = pipe.split(".", 1)[1]
    try:
        from auto_ontology.data_ops.daily_feed.profiles import profile_for  # noqa: PLC0415

        prof = profile_for(ctx.tenant.tenant_id)
        system = next(
            (s for s in (prof.systems if prof else ()) if s.database == src_db), None
        )
    except Exception:  # noqa: BLE001
        system = None
    label = getattr(system, "label", None) or src_db
    p = _pipeline_node(
        ctx, g, pipe, rs, f"Daily feed · {label}", f"{src_db} → daily_feed"
    )
    s = g.add(
        Node(
            id=ctx.nid("SOURCE_SYSTEM", src_db),
            kind="SOURCE_SYSTEM",
            key=src_db,
            label=label,
            subtitle=f"{src_db} · source database",
            resource_ref={"source_type": "database", "database": src_db},
        )
    )
    s.facts.append(
        {
            "label": "Provenance",
            "value": "SYNTHETIC_MARKET_LINKED (generated business days)",
            "source": "data_ops.daily_feed",
        }
    )
    loaded = [r for r in rs if r["status"] == "SUCCEEDED" and r.get("batch_id")]
    tables = sorted(
        {t for r in rs for t in (r.get("counts") or {})}
        | {t.name for t in getattr(system, "tables", ())}
    )
    wh = ctx.tenant.catalog_database
    for t in tables:
        mat = next((r for r in loaded if (r.get("counts") or {}).get(t)), None)
        src = g.add(_table_node(ctx, src_db, f"src.{t}", kind="SOURCE_ASSET"))
        g.link(edge(s.id, src.id, "CONTAINS", M.DECLARED_CONFIG))
        dst = g.add(_table_node(ctx, wh, f"daily_feed.{t}"))
        if mat is None:
            g.link(
                edge(
                    src.id,
                    p.id,
                    "EXTRACTS_FROM",
                    M.DECLARED_CONFIG,
                    note="declared by the feed profile",
                )
            )
            g.link(
                edge(
                    p.id,
                    dst.id,
                    "MATERIALIZES",
                    M.NOT_VERIFIED,
                    missing="no succeeded run loaded this table",
                )
            )
            continue
        at = iso(mat.get("ended_at") or mat["started_at"])
        ref = _ref(
            "pipeline_run",
            mat["run_id"],
            batch=mat.get("batch_id"),
            rows=(mat.get("counts") or {}).get(t),
        )
        src.evidence_state = dst.evidence_state = "OBSERVED"
        src.last_observed_at = dst.last_observed_at = at
        dst.processing_status = "SUCCEEDED"
        g.link(
            edge(
                src.id,
                p.id,
                "EXTRACTS_FROM",
                M.OBSERVED_EXECUTION,
                evidence_refs=[ref],
                observed_at=at,
            )
        )
        g.link(
            edge(
                p.id,
                dst.id,
                "MATERIALIZES",
                M.OBSERVED_EXECUTION,
                evidence_refs=[ref],
                observed_at=at,
            )
        )
        rows = [
            _check_row(k, v, mat, t)
            for k, v in ((mat.get("checks") or {}).get(t) or {}).items()
        ]
        q = g.add(
            Node(
                id=ctx.nid("QUALITY_CHECK", f"{pipe}:{t}"),
                kind="QUALITY_CHECK",
                key=f"{pipe}:{t}",
                label=f"Load reconciliation · {t}",
                subtitle=f"{len(rows)} recorded checks · run {mat['run_id']}",
                quality_status=_quality(rows),
                evidence_state="OBSERVED" if rows else "UNKNOWN",
                last_observed_at=at,
                checks=rows,
            )
        )
        dst.checks, dst.quality_status = rows, _quality(rows)
        g.link(
            edge(
                dst.id,
                q.id,
                "VALIDATED_BY",
                M.OBSERVED_EXECUTION,
                evidence_refs=[ref],
                observed_at=at,
            )
        )


# ----------------------------------------------------------------------------------------------- products, metrics, modules


def _modules() -> dict[str, Any]:
    from modules._platform import registry as mreg  # noqa: PLC0415

    return mreg.modules()


def _product(ctx: Ctx, g: Graph, module_id: str, entity: str) -> Node | None:
    """A contract entity as the organisation binds it, with the warehouse table its rows come from."""
    from auto_ontology.server.metrics import lineage  # noqa: PLC0415

    mod = _modules().get(module_id)
    binding = mod.binding(ctx.tid) if mod else None
    if not binding:
        return None
    key = f"{module_id}.{entity}"
    nid = ctx.nid("DATA_PRODUCT", key)
    if nid in g.nodes:
        return g.nodes[nid]
    n = g.add(
        Node(
            id=nid,
            kind="DATA_PRODUCT",
            key=key,
            label=entity_label(entity),
            subtitle=f"contract {entity} · {module_id}",
            certification_state="NOT_CERTIFIED",
            evidence_state="DERIVED",
            resource_ref={
                "source_type": "finance_data_contract",
                "source_id": entity,
                "module": module_id,
                "version": None,
                "snapshot_id": None,
                "published_snapshot_id": None,
                "reason": NO_REGISTRY,
            },
        )
    )
    n.reasons.append(
        "No data-product registry or certification sign-off exists: NOT_CERTIFIED (registry_not_available)."
    )
    n.facts.append(
        {
            "label": "Binding",
            "value": f"modules/{module_id}/data/bindings/{ctx.tid}.yaml",
            "source": "module binding",
        }
    )
    table = lineage.source_table(str(binding.get("with") or ""), entity)
    if table:
        t = g.add(_table_node(ctx, ctx.tenant.catalog_database, table))
        g.link(
            edge(
                t.id,
                n.id,
                "BINDS",
                M.DERIVED_FROM_DEFINITION,
                evidence_refs=[
                    _ref("binding", f"{module_id}/{ctx.tid}", entity=entity)
                ],
                note="the binding's FROM table for this entity",
            )
        )
    else:
        n.reasons.append(
            "The binding's source table for this entity cannot be resolved to one table (unknown)."
        )
    return n


def _catalogue() -> dict[str, Any]:
    from modules._platform import catalogue  # noqa: PLC0415

    return catalogue.catalogue()


def folder_map() -> dict[str, list[str]]:
    """module folder id -> the catalogue modules it implements part of (from its own implements: list)."""
    out: dict[str, list[str]] = {}
    for m in _catalogue()["modules"]:
        for f in m["features"]:
            for folder in f["implemented_by"]:
                if m["id"] not in out.setdefault(folder, []):
                    out[folder].append(m["id"])
    return out


def add_modules(ctx: Ctx, g: Graph) -> None:
    cat = _catalogue()
    fmap = folder_map()
    active = set(getattr(ctx.tenant, "modules", ()) or ())
    for m in cat["modules"]:
        feats = m["features"]
        n = g.add(
            Node(
                id=ctx.nid("MODULE", m["id"]),
                kind="MODULE",
                key=m["id"],
                # one name for the module everywhere (screen audit 20 Nov 2026): the catalogue's, "Budgeting & FP&A"
                label=m["name"],
                subtitle=f"{m.get('domain')}",
                evidence_state="DECLARED",
                resource_ref={"source_type": "catalogue", "source_id": m["id"]},
            )
        )
        n.facts += [
            {
                "label": "Canonical id",
                "value": m["id"],
                "source": "modules/_platform/catalogue.yaml",
            },
            {
                "label": "Features",
                "value": f"{len(feats)} catalogued · "
                f"{sum(1 for f in feats if f['status'] == 'PARTIAL')} with code (PARTIAL)",
                "source": "catalogue.py",
            },
            {
                "label": "Module folders",
                "value": ", ".join(
                    sorted({x for f in feats for x in f["implemented_by"]})
                )
                or "no module folder implements this module's features",
                "source": "module.yaml implements",
            },
            {
                "label": "Switched on here",
                "value": ", ".join(
                    sorted(active & {x for f in feats for x in f["implemented_by"]})
                )
                or "no",
                "source": "the organisation's modules",
            },
        ]
    for folder in sorted(active):
        if fmap.get(folder):
            continue
        mod = _modules().get(folder)
        n = g.add(
            Node(
                id=ctx.nid("MODULE", f"folder:{folder}"),
                kind="MODULE",
                key=f"folder:{folder}",
                label=getattr(mod, "title", folder),
                subtitle=f"module folder {folder} · not mapped to a product module",
                evidence_state="DECLARED",
                resource_ref={"source_type": "module_folder", "source_id": folder},
            )
        )
        n.reasons.append(
            f"modules/{folder}/module.yaml implements no product feature, so it is not placed under a catalogue module."
        )
    _metrics(ctx, g, fmap, active)
    _agents_declared(ctx, g)


def module_nodes_for_folder(
    ctx: Ctx, fmap: dict[str, list[str]], folder: str
) -> list[str]:
    ids = [ctx.nid("MODULE", m) for m in fmap.get(folder, [])]
    return ids or [ctx.nid("MODULE", f"folder:{folder}")]


def _metrics(ctx: Ctx, g: Graph, fmap: dict[str, list[str]], active: set[str]) -> None:
    from auto_ontology.server.metrics import registry  # noqa: PLC0415
    from auto_ontology.server.metrics.definition import formula_metrics  # noqa: PLC0415

    try:
        org = registry.for_tenant(ctx.tenant)
    except Exception:  # noqa: BLE001
        ctx.warn("SOURCE_NOT_AVAILABLE", "The metric registry cannot be read now.")
        return
    if org.store_state != "ok":
        ctx.warn(
            "LINEAGE_PARTIAL",
            f"The metric version store is {org.store_state}: the shipped definitions are in force.",
        )
    defs: list[tuple[Any, Any, bool]] = [
        (v.metric, v, True) for v in org.in_force().values()
    ]
    # a module with a binding that is not switched on: its shipped definitions, declared only (not in force)
    for folder, mod in _modules().items():
        if folder in active or not fmap.get(folder) or not mod.binding(ctx.tid):
            continue
        try:
            seeds = registry.seed_definitions(mod)
        except Exception:  # noqa: BLE001
            continue
        defs += [(m, None, False) for m in seeds.values() if m.id not in org.versions]
    ctx.coverage["metrics_in_force"] = sum(1 for d in defs if d[2])
    for m, ver, in_force in defs:
        n = g.add(
            Node(
                id=ctx.nid("METRIC", m.id),
                kind="METRIC",
                key=m.id,
                label=m.name,
                subtitle=(
                    f"v{ver.version} · {ver.status}"
                    if ver
                    else "shipped definition · not in force"
                ),
                evidence_state="DERIVED" if in_force else "DECLARED",
                resource_ref={
                    "source_type": "metric",
                    "source_id": m.id,
                    "version": ver.version if ver else None,
                    "module": m.module,
                },
            )
        )
        if ver:
            n.owner = {
                "display_name": ver.owner,
                "unassigned_reason": None if ver.owner else "not_configured",
            }
            n.facts += [
                {
                    "label": "Version",
                    "value": f"v{ver.version} ({ver.origin}), approved by {ver.approver}",
                    "source": "metric registry",
                },
                {
                    "label": "Definition",
                    "value": registry.readable(org, m),
                    "source": "metric registry",
                },
            ]
        else:
            n.reasons.append(
                f"Module {m.module} has a binding here but is not switched on: this definition is not in force."
            )
        if not m.derived and m.entity:
            p = _product(ctx, g, m.module, m.entity)
            if p is not None:
                g.link(
                    edge(
                        p.id,
                        n.id,
                        "DEFINED_OVER",
                        M.DERIVED_FROM_DEFINITION,
                        evidence_refs=[
                            _ref(
                                "metric_definition",
                                m.id,
                                version=ver.version if ver else None,
                            )
                        ],
                    )
                )
            for d in m.dimensions.values():
                if d.via:
                    dp = _product(ctx, g, m.module, d.via.entity)
                    if dp is not None:
                        g.link(
                            edge(
                                dp.id,
                                n.id,
                                "DIMENSION_FROM",
                                M.DERIVED_FROM_DEFINITION,
                                evidence_refs=[_ref("metric_definition", m.id)],
                            )
                        )
        for mod_id in module_nodes_for_folder(ctx, fmap, m.module):
            if mod_id in g.nodes:
                g.link(
                    edge(
                        n.id,
                        mod_id,
                        "DECLARED_CONSUMER",
                        M.DECLARED_CONFIG,
                        evidence_refs=[_ref("metric_module", m.module)],
                        note="the metric's module",
                    )
                )
        for s in m.shown_on:
            dash = s.split("/")[0]
            d = _dashboard(ctx, g, m.module, dash)
            g.link(
                edge(
                    n.id,
                    d.id,
                    "DECLARED_CONSUMER",
                    M.DECLARED_CONFIG,
                    evidence_refs=[_ref("shown_on", s)],
                )
            )
    # a derived metric's parts, once every metric node exists (the order of the definitions does not matter)
    for m, ver, _ in defs:
        for mid in formula_metrics(m) if m.derived else []:
            g.link(
                edge(
                    ctx.nid("METRIC", mid),
                    ctx.nid("METRIC", m.id),
                    "DERIVED_FROM",
                    M.DERIVED_FROM_DEFINITION,
                    evidence_refs=[
                        _ref(
                            "metric_definition",
                            m.id,
                            version=ver.version if ver else None,
                        )
                    ],
                )
            )
    for folder in sorted(active):
        mod = _modules().get(folder)
        for dash in (mod.manifest.get("dashboards") or []) if mod else []:
            d = _dashboard(ctx, g, folder, dash)
            for mod_id in module_nodes_for_folder(ctx, fmap, folder):
                if mod_id in g.nodes:
                    g.link(
                        edge(
                            mod_id,
                            d.id,
                            "MODULE_HAS_DASHBOARD",
                            M.DECLARED_CONFIG,
                            evidence_refs=[_ref("module_manifest", folder)],
                        )
                    )
    ctx.warn(
        "DASHBOARD_USAGE_NOT_OBSERVED",
        "Dashboard links are configured consumers; no dashboard access is logged.",
    )


def _dashboard(ctx: Ctx, g: Graph, folder: str, dash: str) -> Node:
    nid = ctx.nid("DASHBOARD", f"{folder}/{dash}")
    if nid in g.nodes:
        return g.nodes[nid]
    mod = _modules().get(folder)
    title = (
        ((mod.manifest.get("dashboard_meta") or {}).get(dash) or {}).get("title")
        if mod
        else None
    )
    if not title and mod:
        p = Path(mod.path) / "dashboards" / f"{dash}.yaml"
        try:
            title = (
                (yaml.safe_load(p.read_text()) or {}).get("title")
                if p.exists()
                else None
            )
        except Exception:  # noqa: BLE001
            title = None
    return g.add(
        Node(
            id=nid,
            kind="DASHBOARD",
            key=f"{folder}/{dash}",
            label=title or dash,
            subtitle=f"dashboard · {folder}",
            evidence_state="DECLARED",
            resource_ref={
                "source_type": "dashboard",
                "source_id": dash,
                "module": folder,
            },
        )
    )


def add_predictions(ctx: Ctx, g: Graph) -> None:
    try:
        specs = ctx.reader.prediction_models(ctx.tid)
    except Unavailable:
        ctx.warn("SOURCE_NOT_AVAILABLE", "The prediction registry cannot be read now.")
        return
    full = ctx.reader.prediction_roles(ctx.tid, ctx.user_id)
    for s in specs:
        deployed = s.get("model_version_id") is not None
        n = g.add(
            Node(
                id=ctx.nid("PREDICTION_MODEL", str(s["spec_id"])),
                kind="PREDICTION_MODEL",
                key=str(s["spec_id"]),
                # two specifications may share a name (a 3-month and a 12-month one): the horizon tells them apart
                label=f"{s['name']} · {s['horizon']} months" if s.get("horizon") else s["name"],
                subtitle=(
                    f"{s['version_label']} · deployed (official)"
                    if deployed
                    else f"spec {s['spec_status']} · not deployed"
                ),
                evidence_state="DECLARED",
                processing_status="NOT_APPLICABLE",
                last_observed_at=iso(s.get("deployed_at")),
                resource_ref={
                    "source_type": "prediction_spec",
                    "source_id": s["spec_id"],
                    "model_version_id": s.get("model_version_id"),
                    # the version whose lineage the node shows: the deployed one, else the newest trained one
                    "lineage_version_id": s.get("model_version_id") or s.get("latest_version_id"),
                    "mlflow_run_id": s.get("mlflow_run_id") if full else None,
                },
            )
        )
        n.facts += [
            {
                "label": "Specification",
                "value": f"#{s['spec_id']} · {s['spec_status']}",
                "source": "pi_spec",
            },
            {
                "label": "Deployment",
                "value": (
                    f"model version {s['model_version_id']} ({s['engine']}), active"
                    if deployed
                    else "none active"
                ),
                "source": "pi_deployment",
            },
        ]
        n.reasons.append(
            "Attribution (SHAP) shares say what the model leans on, not what causes the outcome."
        )
        target = (s.get("target") or {}).get("table")
        if target:
            t = g.add(_table_node(ctx, ctx.tenant.catalog_database, target))
            g.link(
                edge(
                    t.id,
                    n.id,
                    "TRAINS_ON",
                    M.DECLARED_CONFIG,
                    evidence_refs=[_ref("prediction_spec", str(s["spec_id"]))],
                    note="the specification's target",
                )
            )
        drivers = s.get("drivers") or []
        if not full:
            if drivers:
                n.reasons.append(
                    f"{len(drivers)} driver inputs; their sources are shown only to a predictions role "
                    "(predict.lineage redaction)."
                )
            continue
        for d in drivers:
            dt = (d or {}).get("table")
            if dt:
                t = g.add(_table_node(ctx, ctx.tenant.catalog_database, dt))
                g.link(
                    edge(
                        t.id,
                        n.id,
                        "DRIVER_INPUT",
                        M.DECLARED_CONFIG,
                        evidence_refs=[_ref("prediction_spec", str(s["spec_id"]))],
                    )
                )


# ----------------------------------------------------------------------------------------------- agents


LEAD_ID = "cos.chief_of_staff"


def agent_catalogue(ctx: Ctx) -> list[dict[str, Any]]:
    """The Chief of Staff and its team as the organisation configured them (Admin → Agents): id, name, module,
    avatar, configured tools (declared, never proof of use)."""
    from auto_ontology.harness.sidekick import team  # noqa: PLC0415

    cfg = ctx.settings()
    out = [
        {
            "id": LEAD_ID,
            "name": "Chief of Staff",
            "module": "chat",
            "figure": "salma",
            "enabled": True,
            "tools": [{"name": k, **v} for k, v in team.TOOL_RIGHTS.items()]
            + [
                {
                    "name": "call_agents",
                    "capability": "team",
                    "action": "read",
                    "data": "the team's findings",
                },
                {
                    "name": "draft_*",
                    "capability": "sidekick.propose",
                    "action": "propose",
                    "data": "a draft the person keeps or discards",
                },
            ],
        }
    ]
    for m in team.TEAM:
        e = team.effective(m, cfg)
        out.append(
            {
                "id": f"cos.{m.id}",
                "name": m.name,
                "module": m.module,
                "figure": m.figure,
                "enabled": bool(cfg.get(f"team.{m.id}", True)),
                "role": m.role,
                "skills": list(e.skills)[:5],
                "tools": [{"name": t, **team.TOOL_RIGHTS[t]} for t in e.tools],
            }
        )
    return out


def agent_entry(cat: dict[str, dict[str, Any]], key: str) -> dict[str, Any]:
    """The catalogue entry of the agent a run recorded (``chief_of_staff``, ``data_config``, a module agent such as
    ``budgeting_fpa.scenario_agent``): an agent outside the static team is its own node, never folded into the lead."""
    hit = cat.get(f"cos.{key}") or cat.get(key)
    if hit:
        return hit
    try:
        from auto_ontology.server import agents_registry  # noqa: PLC0415

        name = agents_registry.name_of(key)
    except Exception:  # noqa: BLE001
        name = key
    return {
        "id": f"cos.{key}",
        "name": name,
        "module": key.split(".")[0] if "." in key else "",
        "figure": None,
        "enabled": True,
        "tools": [],
    }


def _agent_node(ctx: Ctx, g: Graph, a: dict[str, Any]) -> Node:
    n = g.add(
        Node(
            id=ctx.nid("AGENT", a["id"]),
            kind="AGENT",
            key=a["id"],
            # the person and the role, as Admin → Agents names them (one name per agent everywhere)
            label=f"{a['figure'].capitalize()} · {a['name']}" if a.get("figure") and a["id"] != LEAD_ID else a["name"],
            subtitle=(
                "coordinator · read & propose"
                if a["id"] == LEAD_ID
                else f"team agent · {a['module']}"
            )
            + ("" if a.get("enabled", True) else " · switched off"),
            evidence_state="DECLARED",
            avatar=a.get("figure"),
            resource_ref={"source_type": "agent", "source_id": a["id"]},
        )
    )
    if not n.access:
        n.access = [
            {
                "label": t["name"],
                "value": f"{t['action']} · {t['data']}",
                "source": "configured (Admin → Agents)",
            }
            for t in a["tools"]
        ]
        n.facts.append(
            {
                "label": "Authority",
                "value": "read and propose only; never approves, publishes or changes a figure",
                "source": "agents_registry",
            }
        )
    return n


def _agents_declared(ctx: Ctx, g: Graph) -> None:
    fmap = folder_map()
    for a in agent_catalogue(ctx):
        if a["id"] == LEAD_ID or a["module"] not in fmap:
            continue
        n = _agent_node(ctx, g, a)
        for mod_id in module_nodes_for_folder(ctx, fmap, a["module"]):
            if mod_id in g.nodes:
                g.link(
                    edge(
                        mod_id,
                        n.id,
                        "MODULE_HAS_AGENT",
                        M.DECLARED_CONFIG,
                        evidence_refs=[
                            _ref("team_member", a["id"], module=a["module"])
                        ],
                    )
                )


def add_observed_reads(ctx: Ctx, g: Graph, runs: int = 30) -> None:
    """Tables the agents actually read in their recent linked runs (capability ledger, observed_resources)."""
    try:
        recent = ctx.reader.agent_runs(ctx.tid, agent_id=None, limit=runs, before=None)
    except Unavailable:
        ctx.warn(
            "NO_AGENT_EVENTS", "The Chief of Staff's run history cannot be read now."
        )
        return
    linked = 0
    agents = {a["id"]: a for a in agent_catalogue(ctx)}
    try:  # one query for all the runs, not one per run
        by_run = ctx.reader.tool_calls_for(ctx.tid, [r["thread_id"] for r in recent])
    except Unavailable:
        ctx.warn("NO_AGENT_EVENTS", "The capability ledger cannot be read now.")
        return
    for r in recent:
        calls = by_run.get(r["thread_id"], [])
        linked += bool(calls)
        for c in calls:
            for res in c.get("observed_resources") or []:
                if res.get("kind") != "relation":
                    continue
                agent = _agent_node(ctx, g, agent_entry(agents, c["agent"]))
                t = g.add(
                    _table_node(
                        ctx,
                        res.get("database") or ctx.tenant.catalog_database,
                        res["relation"],
                    )
                )
                at = iso(c["created_at"])
                ref = _ref(
                    "capability_call",
                    c["execution_id"],
                    run=r["thread_id"],
                    query=res.get("query_fingerprint"),
                )
                e = g.link(
                    edge(
                        t.id,
                        agent.id,
                        "OBSERVED_READ",
                        M.OBSERVED_DATA_ACCESS,
                        observed_at=at,
                        evidence_refs=[ref],
                    )
                )
                if e is None:
                    continue
                if ref not in e.evidence_refs and len(e.evidence_refs) < 5:
                    e.evidence_refs.append(ref)
                e.last_observed_at = max(e.last_observed_at or "", at or "") or None
                e.first_observed_at = min(e.first_observed_at or "9", at or "9")
    ctx.coverage["linked_agent_runs"] = linked
    if recent and not linked:
        ctx.warn(
            "NO_AGENT_EVENTS",
            "None of the recent Chief of Staff runs has linked tool calls yet (runs before "
            "19 Nov 2026 were not linked); agent data reads are not drawn.",
        )
