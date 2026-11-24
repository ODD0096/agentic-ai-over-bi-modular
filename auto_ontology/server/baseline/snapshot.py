"""The pinned inputs of a baseline (Step 05 §4.2, §7.4): what was read, from where, with which hashes.

Reads go through the module's binding (``fpa/data.py``, the read-only connector) — the same SQL the app and the Step
01 checker run. A snapshot holds the rows for the duration of one calculation and the **hashes** of the exact rows
in scope; only the hashes and versions are stored with a package. Re-reading later and comparing the hashes is how a
changed source (a late journal, a corrected balance) is detected: the old package is kept, the new data is a new
vintage, and acceptance is refused with ``409 STALE_BASELINE`` (BL-050, BL-053).

Provenance (§4.3) is never raised by a label: the warehouse tier comes from ``fpa/provenance.py`` (Qarnet:
``DIRECT_WAREHOUSE_FIXTURE`` → shown as **Synthetic demo dataset**), and the only extra evidence is a recorded ETL run
(``platform_store.data_pipeline_run``) whose candidate reproduced today's ``pl_actual`` exactly (same business hash,
``auto_ontology/data_ops/etl.py``). That proves the pipeline is equivalent for a *simulated* SAP source; it never makes
the data a live source (``LIVE_SOURCE_VERIFIED`` is not reachable for a fixture, BL-011/BL-012).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from auto_ontology.data_ops import etl
from auto_ontology.server.fpa import data, plans, provenance

from . import calc, store

log = logging.getLogger(__name__)

SPEC_TIERS = {
    provenance.DIRECT_WAREHOUSE_FIXTURE: "SYNTHETIC_DEMO",
    provenance.SOURCE_ERP_SIMULATED: "SYNTHETIC_DEMO",
    provenance.DERIVED_VALIDATED: "SYNTHETIC_DEMO",
    provenance.UNVERIFIED: "UNKNOWN",
    provenance.SOURCE_DOCUMENT: "UNKNOWN",
    provenance.APPROVED_FINANCE: "WAREHOUSE_VERIFIED",
}
TIER_LABELS = {
    "LIVE_SOURCE_VERIFIED": "Source verified",
    "WAREHOUSE_VERIFIED": "Warehouse verified — upstream lineage unverified",
    "SYNTHETIC_DEMO": "Synthetic demo dataset",
    "UNKNOWN": "Not verified",
}
SYNTHETIC_TENANTS = {
    "qarnet_energy_group",
    "cedarline_group",
    "demo_mena_energy_001",
    "sahra_gulf_bank",
}
METRICS = (
    "revenue",
    "cost_of_sales",
    "gross_profit",
    "personnel_cost",
    "opex",
    "ebitda",
    "ebitda_margin",
    "depreciation",
    "ebit",
    "net_profit",
    "cash",
    "net_debt",
)


@dataclass
class Sources:
    tenant_id: str
    company: dict[str, Any]
    calendar: list[dict[str, Any]]
    hierarchy: dict[str, Any]
    accounts: dict[str, dict[str, Any]]
    pl: list[dict[str, Any]]
    bs: list[dict[str, Any]]
    drivers: list[dict[str, Any]]
    read_at: str
    errors: list[str] = field(default_factory=list)


def read(tenant_id: str, *, fresh: bool = False) -> Sources:
    """Every source entity the baseline needs, in one pass (``fresh`` bypasses the read cache: used before a human
    act, so a decision is checked against what the warehouse holds now)."""
    if fresh:
        data.clear(tenant_id)
    return Sources(
        tenant_id=tenant_id,
        company=data.company(tenant_id),
        calendar=data.periods(tenant_id),
        hierarchy=data.hierarchy(tenant_id),
        accounts=data.accounts(tenant_id),
        pl=list(data.read(tenant_id, "pl_actual")),
        bs=list(data.read(tenant_id, "bs_balance")),
        drivers=list(data.read(tenant_id, "driver_actual")),
        read_at=datetime.now(timezone.utc).isoformat(),
    )


def _scoped(
    rows: list[dict[str, Any]], entities: set[str], periods: set[str]
) -> list[dict[str, Any]]:
    return [
        r for r in rows if r.get("entity_id") in entities and r.get("period") in periods
    ]


def _plain(rows: list[dict[str, Any]], amount: str) -> list[dict[str, Any]]:
    """Rows with their amount as an exact Decimal (the reader may hand floats): hashes are over exact amounts."""
    out = []
    for r in rows:
        try:
            out.append(
                {**r, amount: calc.dec(r[amount])}
                if r.get(amount) is not None
                else dict(r)
            )
        except calc.CalcError:
            out.append(
                {**r, amount: f"non-finite:{r[amount]!r}"}
            )  # hashed as it is; DQ-B13 blocks it
    return out


def hashes(src: Sources, entities: set[str], periods: set[str]) -> dict[str, str]:
    """Content hashes of the exact in-scope rows a package reads (the order-free Step 01 normalisation)."""
    ents = {e: v for e, v in src.hierarchy["entities"].items() if e in entities}
    bus = {
        b: v for b, v in src.hierarchy["bus"].items() if v.get("entity_id") in entities
    }
    ccs = {
        c: v for c, v in src.hierarchy["cost_centers"].items() if v.get("bu_id") in bus
    }
    return {
        "pl_actual": calc.rows_hash(
            _plain(_scoped(src.pl, entities, periods), "amount"),
            [
                "period",
                "entity_id",
                "bu_id",
                "cost_center_id",
                "account_id",
                "source_record_id",
            ],
        ),
        "bs_balance": calc.rows_hash(
            _plain(_scoped(src.bs, entities, periods), "balance"),
            ["period", "entity_id", "account_id", "source_record_id"],
        ),
        "driver_actual": calc.rows_hash(
            _plain(_scoped(src.drivers, entities, periods), "value"),
            ["period", "entity_id", "driver_code"],
        ),
        "fiscal_period": calc.rows_hash(
            [
                {k: r.get(k) for k in ("period", "fiscal_year", "status", "closed_at")}
                for r in src.calendar
                if r["period"] in periods
            ],
            ["period"],
        ),
        "hierarchy": calc.chash({"entities": ents, "bus": bus, "cost_centers": ccs}),
        "gl_account": calc.chash(src.accounts),
        "company": calc.chash(src.company),
    }


def source_hash(h: dict[str, str]) -> str:
    return calc.chash(h)


def warehouse_pl_hash(src: Sources) -> str:
    """The pipeline's own business hash over the whole ``pl_actual`` (``etl.business_hash``), comparable with the
    ``warehouse_hash`` and ``candidate_hash`` a pipeline run recorded."""
    return etl.business_hash(_plain(src.pl, "amount"))


def pipeline_evidence(tenant_id: str, src: Sources) -> dict[str, Any]:
    """The latest recorded ETL run of this organisation and whether it reproduces today's ``pl_actual``."""
    try:
        r = store.q(
            "SELECT run_id, pipeline, pipeline_version, status, batch_id, provenance_tier, candidate_hash, "
            "warehouse_hash, counts, ended_at FROM data_pipeline_run WHERE tenant_id=%s "
            "AND status IN ('SUCCEEDED', 'NO_CHANGE') ORDER BY ended_at DESC LIMIT 1",
            (tenant_id,),
            one=True,
        )
    except Exception:  # noqa: BLE001 — no pipeline table is "no run", never an error page
        log.info("no data_pipeline_run for %s", tenant_id)
        r = None
    if not r:
        return {
            "status": "NO_RUN",
            "detail": "No ETL run is recorded for this organisation's ledger.",
        }
    now = warehouse_pl_hash(src)
    proven = (
        r.get("candidate_hash") is not None
        and r["candidate_hash"] == r.get("warehouse_hash") == now
    )
    return {
        "status": "EQUIVALENT"
        if proven
        else ("NO_CHANGE_RUN" if r["status"] == "NO_CHANGE" else "DIFFERS"),
        "run_id": r["run_id"],
        "pipeline": r["pipeline"],
        "pipeline_version": r["pipeline_version"],
        "batch_id": r["batch_id"],
        "run_tier": r["provenance_tier"],
        "ended_at": r["ended_at"],
        "candidate_hash": r.get("candidate_hash"),
        "warehouse_hash_at_run": r.get("warehouse_hash"),
        "warehouse_hash_now": now,
        "detail": (
            "The pipeline's candidate pl_actual equals today's warehouse pl_actual (same business hash): a "
            "simulated SAP source reproduces the ledger. It is not a live source."
            if proven
            else "The latest run does not prove today's pl_actual (no candidate, or the hashes "
            "differ)."
        ),
    }


def provenance_of(tenant_id: str, pipe: dict[str, Any]) -> dict[str, Any]:
    tier = provenance.warehouse_tier(tenant_id)
    spec = SPEC_TIERS.get(tier, "UNKNOWN")
    if tenant_id in SYNTHETIC_TENANTS:
        spec = (
            "SYNTHETIC_DEMO"  # a fixture is a fixture, whatever a run proves (BL-011)
        )
    return {
        "tier": spec,
        "label": TIER_LABELS[spec],
        "warehouse_tier": tier,
        "warehouse_label": provenance.LABELS.get(tier, tier),
        "pipeline": pipe,
        "live_source_verified": False,
        "note": "Synthetic Qarnet demo: deterministic fixtures, not a live SAP extract."
        if spec == "SYNTHETIC_DEMO"
        else None,
    }


def metric_versions(tenant_id: str) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """The approved registry versions in force for the baseline's metrics, pinned by a definition hash, and their
    definitions (for the conflict check). A missing registry is recorded as such, never filled in."""
    try:
        from auto_ontology.server.metrics import registry  # noqa: PLC0415

        t = registry.tenant_by_id(tenant_id)
        org = registry.for_tenant(t) if t else None
    except Exception:  # noqa: BLE001 — an unreadable registry pins nothing
        log.warning("metric registry unreadable for %s", tenant_id, exc_info=True)
        org = None
    out: dict[str, Any] = {}
    defs: dict[str, dict[str, Any]] = {}
    for mid in METRICS:
        v = org.current(mid) if org else None
        if v is None:
            out[mid] = {"status": "NOT_REGISTERED"}
            continue
        pub = v.metric.public()
        defs[mid] = {"where": pub.get("where"), "expression": pub.get("expression")}
        out[mid] = {
            "version": v.version,
            "status": v.status,
            "origin": v.origin,
            "definition_hash": calc.chash(pub),
            "name": pub.get("name") or mid,
        }
    return out, defs


def approved_budget(tenant_id: str, fiscal_year: int) -> dict[str, Any] | None:
    """The approved/published budget of the year with its frozen hash and whether its lines still equal it."""
    p = plans.budget_for_year(tenant_id, fiscal_year, ("approved", "published"))
    if not p:
        return None
    now = plans.plan_hash(tenant_id, p["id"])
    return {
        "plan_id": p["id"],
        "name": p["name"],
        "status": p["status"],
        "frozen_hash": p.get("frozen_hash"),
        "hash_now": now,
        "intact": bool(p.get("frozen_hash")) and p["frozen_hash"] == now,
        "approved_by": p.get("approved_by"),
        "approved_at": p.get("approved_at"),
        "synthetic": p.get("synthetic"),
        "lines": plans.lines(tenant_id, p["id"]),
    }


def draft_budgets(tenant_id: str, fiscal_year: int) -> list[str]:
    return [
        p["id"]
        for p in plans.plans(tenant_id, "budget")
        if p.get("fiscal_year") == fiscal_year
        and p["status"] not in ("approved", "published")
    ]


def outlook(tenant_id: str, missing: list[str]) -> dict[str, Any]:
    """Official forecast and released outlook readiness, never conflated (§5.9): status NOT_AVAILABLE unless a
    business-released outlook exists; an official model run alone stays OFFICIAL_RUN_NOT_RELEASED."""
    try:
        from auto_ontology.server.fpa import forecast  # noqa: PLC0415

        r = forecast.readiness(tenant_id)
    except Exception as exc:  # noqa: BLE001 — unreadable readiness is not a forecast
        r = {"state": "UNKNOWN", "detail": type(exc).__name__}
    released = r.get("state") == "OUTLOOK_RELEASED"
    return {
        "status": "RELEASED" if released else "NOT_AVAILABLE",
        "forecast_readiness": r.get("state"),
        "official_runs": len(r.get("official_runs") or []),
        "missing_periods": [] if released else list(missing),
        "business_released_ref": (
            (r.get("released_outlooks") or [{}])[0].get("id") if released else None
        ),
        "label": "Released year-end outlook"
        if released
        else "No approved year-end outlook",
    }


def zero(v: Any) -> bool:
    try:
        return calc.dec(v) == Decimal(0)
    except calc.CalcError:
        return False
