"""The three views, node detail, impact, a run's events, facets and export — all from one tenant graph per request.

Every function takes a :class:`build.Ctx` whose tenant and user were resolved by the server; a node, run or subject id
that is not in *this* organisation's graph is simply not found (``LookupError``), whatever organisation it may belong
to. Nothing is cached across requests or users.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime, timezone
from typing import Any

from . import build
from . import model as M
from .build import LEAD_ID, Ctx
from .graph import Graph
from .model import Node, edge, iso
from .sources import Unavailable

POLICY_VERSION = "flow-explorer/1"
# a module's metrics back to their source systems: GL source → asset → pipeline → raw → silver → candidate → product →
# metric is eight hops; the module view walks up to twelve (still bounded), the person-chosen lineage depth up to six
MODULE_DEPTH = 12
LEGEND = {
    M.OBSERVED_EXECUTION: "Observed — a recorded execution (pipeline run, model call, tool call)",
    M.OBSERVED_DATA_ACCESS: "Observed read — the executing tool resolved this resource",
    M.DECLARED_CONFIG: "Configured — declared in configuration; not proof of use",
    M.DERIVED_FROM_DEFINITION: "Derived — from a versioned definition or binding",
    M.CANDIDATE_PROPOSAL: "Candidate — proposed, not approved or observed",
    M.NOT_VERIFIED: "Unknown — not enough evidence to assert the link",
}


def load_classification(ctx: Ctx) -> None:
    """The PII-tagged tables, read once per request before any table name is drawn."""
    if ctx.sensitive is not None or any(
        w["code"] == "CLASSIFICATION_UNAVAILABLE" for w in ctx.warnings
    ):
        return
    try:
        ctx.sensitive = ctx.reader.sensitive_tables(ctx.tenant.catalog_database)
    except Unavailable:
        ctx.warn(
            "CLASSIFICATION_UNAVAILABLE",
            "The PII classification could not be read; table names are shown "
            "as catalogued.",
        )


def base(ctx: Ctx) -> Graph:
    g = Graph()
    load_classification(ctx)
    build.add_pipelines(ctx, g)
    build.add_connections(ctx, g)
    build.add_modules(ctx, g)
    build.add_predictions(ctx, g)
    build.add_observed_reads(ctx, g)
    return g


def _observed(node: Node, at: str | None) -> None:
    """A table a recorded call read: observed in this view (a hidden table stays hidden)."""
    if not node.redacted:
        node.evidence_state = "OBSERVED"
    node.last_observed_at = max(node.last_observed_at or "", at or "") or None


def _restage(node: Node, stage: str) -> Node:
    return dataclasses.replace(node, stage=stage) if node.stage != stage else node


# ----------------------------------------------------------------------------------------------- module view


def module_graph(ctx: Ctx, module_id: str) -> tuple[Graph, list[str]]:
    g = base(ctx)
    key = module_id if not module_id.startswith("folder:") else module_id
    start = ctx.nid("MODULE", key)
    if start not in g.nodes:
        raise LookupError("No such module.")
    keep = {start}
    metrics = [e.src for e in g.in_edges(start) if g.nodes[e.src].kind == "METRIC"]
    keep |= set(metrics)
    for m in metrics:
        keep |= set(g.walk(m, "upstream", MODULE_DEPTH, cap=MODULE_DEPTH))
        keep |= {e.dst for e in g.out_edges(m) if g.nodes[e.dst].kind == "DASHBOARD"}
    keep |= {
        e.dst
        for e in g.out_edges(start)
        if g.nodes[e.dst].kind in ("DASHBOARD", "AGENT")
    }
    agents = [n for n in keep if g.nodes[n].kind == "AGENT"]
    for a in agents:  # the tables the module's agents actually read
        keep |= {
            e.src for e in g.in_edges(a) if e.evidence_class == M.OBSERVED_DATA_ACCESS
        }
    tables = [n for n in keep if g.nodes[n].kind == "WAREHOUSE_TABLE"]
    for t in tables:  # declared prediction consumers of the same tables
        keep |= {
            e.dst for e in g.out_edges(t) if g.nodes[e.dst].kind == "PREDICTION_MODEL"
        }
    sub = g.subgraph(keep)
    if not metrics and not [
        n for n in keep if g.nodes[n].kind in ("PIPELINE", "DATA_PRODUCT")
    ]:
        ctx.warn(
            "NO_EVIDENCE_YET",
            "No traced dependencies yet: no metric, data product or pipeline of this "
            "organisation is linked to this module.",
        )
    return sub, [start]


# ----------------------------------------------------------------------------------------------- lineage view


def lineage_graph(
    ctx: Ctx, subject_id: str, depth: int
) -> tuple[Graph, list[str], dict[str, Any]]:
    g = base(ctx)
    if subject_id not in g.nodes:
        raise LookupError("No such subject.")
    up = g.walk(subject_id, "upstream", depth)
    down = g.walk(subject_id, "downstream", depth)
    reach = {
        **{k: {**v, "direction": "upstream"} for k, v in up.items()},
        **{k: {**v, "direction": "downstream"} for k, v in down.items()},
    }
    sub = g.subgraph({subject_id, *up, *down})
    if not up:
        ctx.warn("LINEAGE_PARTIAL", "No upstream source is recorded for this subject.")
    return sub, [subject_id], reach


# ----------------------------------------------------------------------------------------------- agent view


def _find_agent(ctx: Ctx, agent_id: str) -> dict[str, Any]:
    a = next((x for x in build.agent_catalogue(ctx) if x["id"] == agent_id), None)
    if a is None:
        raise LookupError("No such agent.")
    return a


def _scope_node(ctx: Ctx, g: Graph, data: str) -> Node:
    return g.add(
        Node(
            id=ctx.nid("DATA_RESOURCE", f"scope:{data}"),
            kind="DATA_RESOURCE",
            key=f"scope:{data}",
            label=data[:1].upper() + data[1:],
            subtitle="permitted scope · not proof of access",
            evidence_state="DECLARED",
        )
    )


def agent_graph(
    ctx: Ctx, agent_id: str, run_id: str | None
) -> tuple[Graph, list[str], dict[str, Any]]:
    load_classification(ctx)
    a = _find_agent(ctx, agent_id)
    if run_id:
        return _run_graph(ctx, a, run_id)
    g = Graph()
    cat = {x["id"]: x for x in build.agent_catalogue(ctx)}
    me = build._agent_node(ctx, g, a)  # noqa: SLF001
    lead = build._agent_node(ctx, g, cat[LEAD_ID])  # noqa: SLF001
    req = g.add(
        Node(
            id=ctx.nid("USER_REQUEST", "chat"),
            kind="USER_REQUEST",
            key="chat",
            label="A person's chat question",
            subtitle="origin user_chat_turn · scoped to the person",
            evidence_state="DECLARED",
        )
    )
    g.link(
        edge(
            req.id,
            lead.id,
            "INVOKES",
            M.DECLARED_CONFIG,
            note="the only origin the Chief of Staff runs from",
        )
    )
    if me.id == lead.id:
        for x in cat.values():
            if x["id"] != LEAD_ID and x.get("enabled", True):
                g.link(
                    edge(
                        lead.id,
                        build._agent_node(ctx, g, x).id,
                        "MAY_DELEGATE_TO",
                        M.DECLARED_CONFIG,
                    )
                )  # noqa: SLF001
    else:
        g.link(edge(lead.id, me.id, "MAY_DELEGATE_TO", M.DECLARED_CONFIG))
    for t in a["tools"]:
        cap = g.add(
            Node(
                id=ctx.nid("CAPABILITY", t["capability"]),
                kind="TOOL_INVOCATION",
                key=f"cap:{t['capability']}",
                label=t["capability"],
                subtitle=f"configured tool {t['name']} · {t['action']}",
                evidence_state="DECLARED",
                stage="TOOLS",
            )
        )
        g.link(
            edge(
                me.id,
                cap.id,
                "CONFIGURED_TOOL",
                M.DECLARED_CONFIG,
                evidence_refs=[{"kind": "tool", "id": t["name"]}],
            )
        )
        g.link(
            edge(
                cap.id, _scope_node(ctx, g, t["data"]).id, "MAY_READ", M.DECLARED_CONFIG
            )
        )
    # what it actually read over its recent linked runs (observed, separate from the permitted scopes above)
    full = base(ctx)
    for e in full.in_edges(me.id):
        if e.evidence_class == M.OBSERVED_DATA_ACCESS:
            t = g.add(_restage(full.nodes[e.src], "DATA_ACCESS"))
            _observed(t, e.last_observed_at)
            g.link(
                edge(
                    me.id,
                    t.id,
                    "READS_DATASET",
                    M.OBSERVED_DATA_ACCESS,
                    evidence_refs=e.evidence_refs,
                    observed_at=e.last_observed_at,
                )
            )
    return g, [me.id], {}


def _tool_label(cap: str) -> str:
    return {
        "data.sql_read": "Read the data",
        "ontology.search": "Looked up definitions",
        "metric.read": "Read metrics",
        "forecast.read": "Read a forecast",
        "variance.read": "Read the variances",
        "scenario.preview": "What-if preview",
        "knowledge.search": "Searched documents",
        "knowledge.fetch_evidence": "Opened a passage",
        "memory.read": "Recalled memories",
        "web.search": "Searched the web",
        "sidekick.propose": "Proposed a draft",
        "finance.verify": "Verified figures",
    }.get(cap, cap)


def _run_graph(
    ctx: Ctx, a: dict[str, Any], run_id: str
) -> tuple[Graph, list[str], dict[str, Any]]:
    run = ctx.reader.agent_run(ctx.tid, run_id)
    if run is None:
        raise LookupError("No such run.")
    cat = {x["id"]: x for x in build.agent_catalogue(ctx)}
    g = Graph()
    started, ended = iso(run["created_at"]), iso(run["updated_at"])
    run_ref = {"kind": "sidekick_run", "id": run_id}
    req = g.add(
        Node(
            id=ctx.nid("USER_REQUEST", run_id),
            kind="USER_REQUEST",
            key=run_id,
            label="Chat question",
            subtitle="the person's message is not shown here",
            evidence_state="OBSERVED",
            last_observed_at=started,
        )
    )
    rn = g.add(
        Node(
            id=ctx.nid("AGENT_RUN", run_id),
            kind="AGENT_RUN",
            key=run_id,
            label=f"Run {run_id[:11]}…",
            subtitle=f"{run['status']} · times in the replay",
            processing_status={
                "answered": "SUCCEEDED",
                "failed": "FAILED",
                "running": "RUNNING",
                "waiting": "RUNNING",
            }.get(run["status"], "UNKNOWN"),
            evidence_state="OBSERVED",
            last_observed_at=ended,
            resource_ref={"source_type": "sidekick_run", "source_id": run_id},
        )
    )
    g.link(
        edge(
            req.id,
            rn.id,
            "STARTED",
            M.OBSERVED_EXECUTION,
            evidence_refs=[run_ref],
            observed_at=started,
        )
    )
    try:
        calls = ctx.reader.model_calls(ctx.tid, [run_id]).get(run_id, [])
    except Unavailable:
        calls = []
        ctx.warn(
            "SOURCE_NOT_AVAILABLE",
            "The agent registry's run record (ai_agent_run) cannot be read now.",
        )
    lead = None
    for c in calls:
        x = cat.get(c["agent_id"])
        if x is None:
            continue
        n = build._agent_node(ctx, g, x)  # noqa: SLF001
        n.evidence_state, n.last_observed_at = "OBSERVED", iso(c["started_at"])
        ref = {"kind": "ai_agent_run", "id": str(c["id"]), "model": c.get("model")}
        if c["agent_id"] == LEAD_ID:
            lead = n
            g.link(
                edge(
                    rn.id,
                    n.id,
                    "EXECUTED_BY",
                    M.OBSERVED_EXECUTION,
                    evidence_refs=[ref],
                    observed_at=iso(c["started_at"]),
                )
            )
    if lead is None and calls:
        ctx.warn(
            "LINEAGE_PARTIAL",
            "The coordinator's own model call is not recorded for this run.",
        )
    for c in calls:
        if c["agent_id"] != LEAD_ID and c["agent_id"] in cat:
            n = g.nodes[ctx.nid("AGENT", c["agent_id"])]
            g.link(
                edge(
                    (lead or rn).id,
                    n.id,
                    "DELEGATED_TO",
                    M.OBSERVED_EXECUTION,
                    evidence_refs=[{"kind": "ai_agent_run", "id": str(c["id"])}],
                    observed_at=iso(c["started_at"]),
                )
            )
    try:
        tools = ctx.reader.tool_calls(ctx.tid, run_id)
    except Unavailable:
        tools = []
        ctx.warn("SOURCE_NOT_AVAILABLE", "The capability ledger cannot be read now.")
    completeness = "LINKED" if tools else "NOT_AVAILABLE"
    for c in tools:
        owner = build._agent_node(ctx, g, build.agent_entry(cat, c["agent"]))  # noqa: SLF001
        status = build.TOOL_STATUS.get(c["status"], "TOOL_FAILED")
        at = iso(c["created_at"])
        stage = "VERIFICATION" if c["capability_id"] == "finance.verify" else "TOOLS"
        tn = g.add(
            Node(
                id=ctx.nid("TOOL_INVOCATION", c["execution_id"]),
                kind="TOOL_INVOCATION",
                key=c["execution_id"],
                label=_tool_label(c["capability_id"]),
                subtitle=f"{c['capability_id']} · {status}",
                stage=stage,
                processing_status="SUCCEEDED"
                if status == "TOOL_SUCCEEDED"
                else "FAILED",
                evidence_state="OBSERVED",
                last_observed_at=at,
                resource_ref={
                    "source_type": "capability_call",
                    "source_id": c["execution_id"],
                },
            )
        )
        tn.facts += [
            {"label": "Outcome", "value": status, "source": "capability_call.status"},
            {
                "label": "Policy",
                "value": (c.get("policy_reason") or "")[:160],
                "source": "capability_call",
            },
            {
                "label": "Duration",
                "value": f"{c.get('duration_ms')} ms",
                "source": "capability_call",
            },
        ]
        cref = {"kind": "capability_call", "id": c["execution_id"]}
        g.link(
            edge(
                owner.id,
                tn.id,
                "INVOKED_TOOL",
                M.OBSERVED_EXECUTION,
                evidence_refs=[cref],
                observed_at=at,
            )
        )
        res = c.get("observed_resources")
        if status != "TOOL_SUCCEEDED":
            tn.reasons.append("Not completed: no data access is claimed for this call.")
            continue
        if c["capability_id"] == "sidekick.propose":
            d = g.add(
                Node(
                    id=ctx.nid("OUTPUT_ARTIFACT", c["execution_id"]),
                    kind="OUTPUT_ARTIFACT",
                    key=f"draft:{c['execution_id']}",
                    label="Draft proposed",
                    evidence_state="OBSERVED",
                    subtitle="proposed · the person keeps or discards it",
                    certification_state="DRAFT",
                    last_observed_at=at,
                )
            )
            g.link(
                edge(
                    tn.id,
                    d.id,
                    "PRODUCES_DRAFT",
                    M.OBSERVED_EXECUTION,
                    evidence_refs=[cref],
                    observed_at=at,
                )
            )
            continue
        if res is None:
            tn.reasons.append(
                "Recorded before the ledger kept observed resources: which tables it read is unknown."
            )
            continue
        if c["capability_id"] == "data.sql_read" and not res:
            tn.reasons.append(
                "Completed, but the tables it read could not be resolved: no read is claimed."
            )
        for r in res:
            if r.get("kind") == "relation":
                t = g.add(
                    _restage(
                        build._table_node(
                            ctx,
                            r.get("database") or ctx.tenant.catalog_database,  # noqa: SLF001
                            r["relation"],
                        ),
                        "DATA_ACCESS",
                    )
                )
                _observed(t, at)
                g.link(
                    edge(
                        tn.id,
                        t.id,
                        "READS_DATASET",
                        M.OBSERVED_DATA_ACCESS,
                        observed_at=at,
                        evidence_refs=[
                            {
                                **cref,
                                "query": r.get("query_fingerprint"),
                                "snapshot": r.get("snapshot"),
                            }
                        ],
                    )
                )
            elif r.get("kind") == "document":
                dn = g.add(
                    Node(
                        id=ctx.nid("DATA_RESOURCE", f"doc:{r['ref']}"),
                        kind="DATA_RESOURCE",
                        key=f"doc:{r['ref']}",
                        label="Document passage",
                        subtitle=f"version {r.get('version')}",
                        evidence_state="OBSERVED",
                        last_observed_at=at,
                    )
                )
                g.link(
                    edge(
                        tn.id,
                        dn.id,
                        "FETCHES_DOCUMENT",
                        M.OBSERVED_DATA_ACCESS,
                        observed_at=at,
                        evidence_refs=[{**cref, "document": r["ref"]}],
                    )
                )
    if not tools:
        completeness = _recorded_steps(ctx, g, run_id, cat, lead or rn)
    if run["status"] == "answered":
        ans = g.add(
            Node(
                id=ctx.nid("OUTPUT_ARTIFACT", f"answer:{run_id}"),
                kind="OUTPUT_ARTIFACT",
                key=f"answer:{run_id}",
                label="Answer",
                subtitle="advisory · not an approval or a published figure",
                evidence_state="OBSERVED",
                last_observed_at=ended,
            )
        )
        g.link(
            edge(
                (lead or rn).id,
                ans.id,
                "PRODUCED",
                M.OBSERVED_EXECUTION,
                evidence_refs=[run_ref],
                observed_at=ended,
            )
        )
    if completeness == "NOT_AVAILABLE":
        ctx.warn(
            "TRACE_NOT_AVAILABLE",
            "No tool events are recorded for this run; nothing is replayed in their place.",
        )
    elif completeness == "PARTIAL":
        ctx.warn(
            "TRACE_PARTIAL",
            "This run's tool calls were not linked to the capability ledger (runs before "
            "19 Nov 2026). Its steps come from the chat's saved step list; no data reads are drawn.",
        )
    focus = ctx.nid("AGENT", a["id"])
    return (
        g,
        [rn.id] + ([focus] if focus in g.nodes else []),
        {"trace_completeness": completeness},
    )


def _recorded_steps(
    ctx: Ctx, g: Graph, run_id: str, cat: dict[str, Any], lead: Node
) -> str:
    row = ctx.reader.recorded_steps(ctx.tid, run_id)
    info = (row or {}).get("info") or {}
    at = iso((row or {}).get("created_at"))
    groups = [("chief_of_staff", info.get("steps") or [])] + [
        (t.get("id"), t.get("steps") or []) for t in info.get("team") or []
    ]
    n = 0
    for agent_key, steps in groups:
        owner = (
            build._agent_node(ctx, g, build.agent_entry(cat, agent_key))
            if agent_key
            else lead
        )  # noqa: SLF001
        for s in steps:
            if not s.get("tool") or not s.get("id"):
                continue
            n += 1
            status = {"done": "TOOL_SUCCEEDED", "refused": "TOOL_DENIED"}.get(
                s.get("status"), "TOOL_FAILED"
            )
            tn = g.add(
                Node(
                    id=ctx.nid("TOOL_INVOCATION", f"{run_id}:{s['id']}"),
                    kind="TOOL_INVOCATION",
                    key=f"{run_id}:{s['id']}",
                    label=_tool_label(s["tool"]),
                    subtitle=f"{s['tool']} · {status}",
                    evidence_state="PARTIAL",
                    last_observed_at=at,
                )
            )
            tn.reasons.append(
                "From the chat's saved step list; not linked to the capability ledger. No data read is "
                "derived from it."
            )
            g.link(
                edge(
                    owner.id,
                    tn.id,
                    "INVOKED_TOOL",
                    M.OBSERVED_EXECUTION,
                    certainty="possible",
                    observed_at=at,
                    evidence_refs=[
                        {
                            "kind": "ui_step_record",
                            "id": s["id"],
                            "table": "sidekick_message",
                        }
                    ],
                )
            )
    return "PARTIAL" if n else "NOT_AVAILABLE"


# ----------------------------------------------------------------------------------------------- events (replay)


def run_events(ctx: Ctx, run_id: str, cursor: int, limit: int) -> dict[str, Any]:
    load_classification(ctx)
    run = ctx.reader.agent_run(ctx.tid, run_id)
    if run is None:
        raise LookupError("No such run.")
    ev: list[dict[str, Any]] = [
        {
            "type": "RUN_STARTED",
            "at": iso(run["created_at"]),
            "agent": "Chief of Staff",
            "source": "sidekick_run",
            "ref": run_id,
        }
    ]
    cat = {x["id"]: x for x in build.agent_catalogue(ctx)}
    for c in ctx.reader.model_calls(ctx.tid, [run_id]).get(run_id, []):
        ev.append(
            {
                "type": "MODEL_INVOKED",
                "at": iso(c["started_at"]),
                "agent": (cat.get(c["agent_id"]) or {}).get("name", c["agent_id"]),
                "agent_id": c["agent_id"],
                "status": "FAILED" if c["failed"] else "SUCCEEDED",
                "duration_ms": c.get("duration_ms"),
                "tokens_estimated": bool(c.get("estimated")),
                "source": "ai_agent_run",
                "ref": str(c["id"]),
            }
        )
    tools = ctx.reader.tool_calls(ctx.tid, run_id)
    for c in tools:
        refs = c.get("observed_resources")
        ev.append(
            {
                "type": build.TOOL_STATUS.get(c["status"], "TOOL_FAILED"),
                "at": iso(c["created_at"]),
                "agent": build.agent_entry(cat, c["agent"])["name"],
                "tool": c["capability_id"],
                "observed_resources": None
                if refs is None
                else [
                    {
                        k: v
                        for k, v in r.items()
                        if k in ("kind", "database", "relation", "ref", "version")
                    }
                    for r in refs
                    if not _restricted(ctx, r)
                ],
                "query_fingerprint": next(
                    (
                        r["ref"]
                        for r in c.get("evidence_refs") or []
                        if r.get("kind") == "query_result"
                    ),
                    None,
                ),
                "policy": (c.get("policy_reason") or "")[:160],
                "duration_ms": c.get("duration_ms"),
                "source": "capability_call",
                "ref": c["execution_id"],
            }
        )
    if run["status"] in ("answered", "failed"):
        ev.append(
            {
                "type": "RUN_FINISHED",
                "at": iso(run["updated_at"]),
                "status": run["status"],
                "source": "sidekick_run",
                "ref": run_id,
            }
        )
    ev.sort(key=lambda e: (e["at"] or "", e["type"] != "RUN_STARTED", e["ref"]))
    seen, ordered = set(), []
    for e in ev:  # a retried write of the same event is shown once
        k = (e["type"], e["ref"])
        if k not in seen:
            seen.add(k)
            ordered.append(e)
    page = ordered[cursor : cursor + limit]
    return {
        "run_id": run_id,
        "events": page,
        "trace_completeness": "LINKED" if tools else "NOT_AVAILABLE",
        "missing": None
        if tools
        else "This run's tool calls were not linked to the capability ledger; model "
        "invocations only. Nothing is replayed in their place.",
        "pagination": {
            "cursor": cursor + limit if cursor + limit < len(ordered) else None,
            "has_more": cursor + limit < len(ordered),
        },
        "replay": "read-only: nothing is re-executed",
    }


def _restricted(ctx: Ctx, r: dict[str, Any]) -> bool:
    return (
        r.get("kind") == "relation"
        and ctx.sensitive is not None
        and (r.get("relation") or "").lower() in ctx.sensitive
    )


# ----------------------------------------------------------------------------------------------- shared output


def respond(
    ctx: Ctx,
    view: str,
    scope: dict[str, Any],
    g: Graph,
    pinned: list[str],
    limit: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    out = g.serialise(view, limit=limit, pinned=pinned)
    if out["truncated"]:
        ctx.warn(
            "GRAPH_TRUNCATED",
            f"Showing {len(out['nodes'])} of {out['total_nodes']} nodes; narrow the scope.",
        )
    nodes = out["nodes"]
    kinds: dict[str, int] = {}
    for n in nodes:
        kinds[n["kind"]] = kinds.get(n["kind"], 0) + 1
    stages = M.STAGES[view]
    return {
        "view": view,
        "scope": scope,
        "graph_version": out["graph_version"],
        "as_of": datetime.now(timezone.utc).isoformat(),
        "data_as_of": out["data_as_of"],
        "policy_version": POLICY_VERSION,
        "coverage": {
            "orchestrator": "NOT_CONFIGURED",
            "entity_lineage": "NOT_RECORDED",
            **ctx.coverage,
        },
        "stages": [
            {
                "id": s,
                "label": M.STAGE_LABELS[s],
                "count": sum(1 for n in nodes if n["stage"] == s),
            }
            for s in stages
        ],
        "nodes": nodes,
        "edges": out["edges"],
        "focus": [p for p in pinned if any(n["id"] == p for n in nodes)],
        "summary": {
            "node_count": len(nodes),
            "edge_count": len(out["edges"]),
            "observed_node_count": sum(
                1 for n in nodes if n["evidence_state"] == "OBSERVED"
            ),
            "observed_edge_count": sum(
                1 for e in out["edges"] if e["evidence_class"] in M.OBSERVED
            ),
            "declared_edge_count": sum(
                1 for e in out["edges"] if e["evidence_class"] == M.DECLARED_CONFIG
            ),
            "unverified_links": sum(
                1
                for e in out["edges"]
                if e["evidence_class"] in (M.NOT_VERIFIED, M.CANDIDATE_PROPOSAL)
            ),
            "by_kind": kinds,
        },
        "warnings": ctx.warnings,
        "legend": LEGEND,
        "pagination": {"cursor": None, "has_more": out["truncated"]},
        **(extra or {}),
    }


def view_graph(
    ctx: Ctx,
    view: str,
    *,
    module_id: str | None,
    agent_id: str | None,
    run_id: str | None,
    subject_id: str | None,
    depth: int,
) -> tuple[Graph, list[str], dict[str, Any], dict[str, Any]]:
    if view == "module":
        if not module_id:
            raise ValueError("module_id is required for the module view")
        g, pin = module_graph(ctx, module_id)
        return g, pin, {"module_id": module_id}, {}
    if view == "agent":
        g, pin, extra = agent_graph(ctx, agent_id or LEAD_ID, run_id)
        return g, pin, {"agent_id": agent_id or LEAD_ID, "run_id": run_id}, extra
    if view == "lineage":
        if not subject_id:
            raise ValueError("subject_id is required for the lineage view")
        g, pin, reach = lineage_graph(ctx, subject_id, depth)
        return g, pin, {"subject_id": subject_id, "depth": depth}, {"reach": reach}
    raise ValueError("view must be module, agent or lineage")


def node_detail(ctx: Ctx, g: Graph, nid: str) -> dict[str, Any]:
    n = g.nodes.get(nid)
    if n is None:
        raise LookupError("No such node.")

    def side(e: M.Edge, other: str) -> dict[str, Any]:
        o = g.nodes[other]
        return {
            **e.public(),
            "node": {
                "id": o.id,
                "label": o.label,
                "kind": o.kind,
                "redacted": o.redacted,
            },
        }

    ins = [side(e, e.src) for e in g.in_edges(nid)]
    outs = [side(e, e.dst) for e in g.out_edges(nid)]
    d = n.public(detail=True)
    if n.redacted:
        d["resource_ref"] = {}
    runs = list(n.runs)
    if n.kind == "AGENT" and not runs:
        try:
            rows = ctx.reader.agent_runs(ctx.tid, agent_id=n.key, limit=10, before=None)
            runs = [
                {
                    "run_id": r["thread_id"],
                    "status": r["status"],
                    "started_at": iso(r["created_at"]),
                    "agents": r["agents"],
                    "source": "sidekick_run + ai_agent_run",
                }
                for r in rows
            ]
        except Unavailable:
            runs = []
    return {
        "node": d,
        "stage_label": M.STAGE_LABELS.get(n.stage, n.stage),
        "tabs": {
            "overview": {
                "facts": d["facts"],
                "reasons": d["reasons"],
                "owner": d["owner"],
                "resource_ref": d["resource_ref"],
            },
            "quality": {
                "status": n.quality_status,
                "checks": n.checks,
                "note": None
                if n.checks
                else (
                    "No deterministic check is recorded for this node."
                    if n.quality_status in ("NOT_RUN", "UNKNOWN")
                    else "Quality checks do not apply to this kind of node."
                ),
            },
            "lineage": {"upstream": ins, "downstream": outs},
            "runs": {
                "runs": runs,
                "note": None if runs else "No recorded run for this node.",
            },
            "usage": {
                "observed": [x for x in outs if x["evidence_class"] in M.OBSERVED],
                "declared": [
                    x for x in outs if x["evidence_class"] == M.DECLARED_CONFIG
                ],
                "derived": [
                    x for x in outs if x["evidence_class"] == M.DERIVED_FROM_DEFINITION
                ],
                "unverified": [
                    x
                    for x in outs
                    if x["evidence_class"] in (M.NOT_VERIFIED, M.CANDIDATE_PROPOSAL)
                ],
            },
            "access": {
                "rights": d["access"],
                "visible_to": f"Administrators of {ctx.tenant.display_name} (this view); never another organisation",
                "classification": "PII · name withheld"
                if n.redacted
                else (
                    "not classified PII"
                    if ctx.sensitive is not None
                    else "classification unavailable"
                ),
                "note": "Rights and scopes are what is permitted, not proof that anything was read.",
            },
        },
    }


def impact(g: Graph, nid: str, direction: str, depth: int) -> dict[str, Any]:
    if nid not in g.nodes:
        raise LookupError("No such node.")
    reached = g.walk(nid, direction, depth)
    rows = sorted(
        (
            {"id": k, "label": g.nodes[k].label, "kind": g.nodes[k].kind, **v}
            for k, v in reached.items()
        ),
        key=lambda r: (r["depth"], r["label"].lower()),
    )
    return {
        "node_id": nid,
        "direction": direction,
        "max_depth": depth,
        "affected": rows,
        "confirmed": sum(1 for r in rows if r["certainty"] == "confirmed"),
        "possible": sum(1 for r in rows if r["certainty"] == "possible"),
        "unknown": sum(1 for r in rows if r["certainty"] == "unknown"),
        "note": "Confirmed: every link on the path is recorded or defined. Possible: at least one link is a candidate "
        "or a partial record. No business loss is inferred.",
    }


def facets(ctx: Ctx) -> dict[str, Any]:
    g = base(ctx)
    fmap = build.folder_map()
    mods = []
    for m in build._catalogue()["modules"]:  # noqa: SLF001
        nid = ctx.nid("MODULE", m["id"])
        metrics = [e for e in g.in_edges(nid) if g.nodes[e.src].kind == "METRIC"]
        in_force = [e for e in metrics if g.nodes[e.src].evidence_state == "DERIVED"]
        mods.append(
            {
                "id": m["id"],
                "label": g.nodes[nid].label,
                "domain": m.get("domain"),
                "metrics": len(metrics),
                "metrics_in_force": len(in_force),
                "evidence": "EVIDENCE" if metrics else "NO_EVIDENCE_YET",
            }
        )
    folders = [
        {"id": n.key, "label": n.label, "evidence": "EVIDENCE"}
        for n in g.nodes.values()
        if n.kind == "MODULE" and n.key.startswith("folder:")
    ]
    subjects = sorted(
        (
            {
                "id": n.id,
                "label": n.label,
                "kind": n.kind,
                "subtitle": n.subtitle,
                # a subject with recorded evidence behind it first (the default trace is one that shows something)
                "observed": any(
                    e.evidence_class in M.OBSERVED for e in g.in_edges(n.id)
                ),
            }
            for n in g.nodes.values()
            if n.kind
            in (
                "METRIC",
                "DATA_PRODUCT",
                "CANDIDATE_DATASET",
                "PREDICTION_MODEL",
                "WAREHOUSE_TABLE",
                "SOURCE_ASSET",
            )
        ),
        key=lambda s: (
            [
                "DATA_PRODUCT",
                "METRIC",
                "CANDIDATE_DATASET",
                "PREDICTION_MODEL",
                "WAREHOUSE_TABLE",
                "SOURCE_ASSET",
            ].index(s["kind"]),
            not s["observed"],
            s["label"].lower(),
        ),
    )[:300]
    agents = [
        {
            "id": a["id"],
            "name": a["name"],
            "module": a["module"],
            "figure": a["figure"],
            "enabled": a.get("enabled", True),
            "skills": a.get("skills", [])[:5],
        }
        for a in build.agent_catalogue(ctx)
    ]
    return {
        "organisation": ctx.tenant.display_name,
        "modules": mods,
        "unmapped_module_folders": folders,
        "agents": agents,
        "lineage_subjects": subjects,
        "entities": [],
        "entities_reason": "Lineage is not recorded per legal entity; the graph is organisation-wide.",
        "period": {
            "kind": "cutoff_date",
            "note": "Only pipeline runs started on or before the date count.",
        },
        "adapters": {
            "pipelines": ctx.coverage.get("pipelines"),
            "orchestrator": ctx.coverage.get("orchestrator", "NOT_CONFIGURED"),
            "metrics_in_force": ctx.coverage.get("metrics_in_force"),
            "linked_agent_runs": ctx.coverage.get("linked_agent_runs"),
            "document_sync": "NOT_CONFIGURED",
            "folder_map": {k: v for k, v in fmap.items()},
        },
        "warnings": ctx.warnings,
        "policy_version": POLICY_VERSION,
    }
