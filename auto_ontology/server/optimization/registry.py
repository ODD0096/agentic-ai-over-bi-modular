"""The registered objectives, levers and constraints (spec 02 §5.2–§5.4). Nothing outside these tables can be solved:
no client- or model-supplied expression, SQL or code reaches the solver (§5.1).

Each entry says its maturity; only ``P0`` entries are offered, and a P1 entry is listed as ``NOT_ENABLED`` with its
gate. The levers map to the engine fields the kernel moves (``capex`` per entity-month; ``other_opex`` per
entity-month) — a lever without that binding is ``UNBOUND`` and never contributes a zero.
"""

from __future__ import annotations

from typing import Any

from . import flags

OBJECTIVES: dict[str, dict[str, Any]] = {
    "min_intervention_amount": {
        "label": "Minimum intervention",
        "meaning": "Least weighted amount of lever changes. A quantity of currency units moved, not an economic "
        "cost: no monetary cost model is defined.",
        "direction": "minimize",
        "metric_ref": None,
        "unit": "currency_units",
        "aggregation": "sum of lever values (capex deferred + opex reduced)",
        "maturity": "P0",
        "kernel": "min_intervention_amount",
        "mode": "CASH_PROTECTION",
    },
    "min_ebitda_disruption": {
        "label": "Protect operating performance",
        "meaning": "Least absolute EBITDA change over the reporting months, measured by re-running the engine. "
        "Deferring capex moves no EBITDA in the engine, so this prefers deferral to opex reductions.",
        "direction": "minimize",
        "metric_ref": "ebitda",
        "unit": "currency_units",
        "aggregation": "abs(sum of group EBITDA over the reporting months, candidate − base)",
        "maturity": "P0",
        "kernel": "min_ebitda_disruption",
        "mode": "EBITDA_PRESERVATION",
    },
    "max_net_cash_end": {
        "label": "Maximise net cash",
        "meaning": "Most group closing cash net of the facility at the last modelled month.",
        "direction": "maximize",
        "metric_ref": "cash",
        "unit": "currency_units",
        "aggregation": "group closing cash − group facility at the last modelled month",
        "maturity": "P0",
        "kernel": "max_net_cash_end",
        "mode": "CASH_MAXIMIZATION",
    },
    "min_intervention_cost": {
        "label": "Minimum intervention cost",
        "meaning": "Needs a validated monetary cost model per lever.",
        "maturity": "P1",
        "gate": "a signed lever cost model (spec §5.2)",
    },
    "min_facility_utilization": {
        "label": "Least facility use",
        "maturity": "P1",
        "gate": "objective validation",
    },
    "max_risk_adjusted_cash": {
        "label": "Risk-adjusted cash",
        "maturity": "P1",
        "gate": "a formal robust formulation over a scenario set (spec §6.6)",
    },
    "max_npv_project_portfolio": {
        "label": "Project portfolio NPV",
        "maturity": "P1",
        "gate": "MILP slice + project cash-flow records (FF_OPTIMIZATION_P1_MILP_ENABLED)",
    },
}

#: candidate key per objective (spec §6.3): the alternatives a run produces on one frozen input
CANDIDATE_KEYS = {
    "min_intervention_amount": "MIN_INTERVENTION",
    "min_ebitda_disruption": "PROTECT_OPERATING",
    "max_net_cash_end": "MAX_NET_CASH",
}

LEVERS: dict[str, dict[str, Any]] = {
    "capex_defer": {
        "label": "Defer capex",
        "engine_field": "capex",
        "kernel": "capex_deferral",
        "unit": "currency_units per month",
        "consequence": "Moves the payment later inside the modelled months; the obligation stays (never a "
        "cancellation). Cash timing, possible project delay; no EBITDA effect in the engine.",
        "eligibility_basis": "CONTRACTUALLY_DEFERRABLE",
        "maturity": "P0",
    },
    "discretionary_opex_reduce": {
        "label": "Reduce discretionary opex",
        "engine_field": "other_opex",
        "kernel": "opex_cut",
        "unit": "currency_units per month",
        "consequence": "Lowers other operating expense in the month. Only the documented discretionary, "
        "uncommitted amount; never payroll, safety, required maintenance or contracted spend.",
        "eligibility_basis": "DISCRETIONARY_UNCOMMITTED",
        "maturity": "P0",
    },
    "capex_cancel": {
        "label": "Cancel capex",
        "maturity": "P1",
        "gate": "cancellation authority, contract status and penalty model (FF_OPTIMIZATION_P1_CAPEX_CANCEL_ENABLED)",
    },
    "working_capital_improve": {
        "label": "Working capital (DSO/DPO/DIO)",
        "maturity": "P1",
        "gate": "registered driver formulas and bounds",
    },
    "facility_draw_or_repay": {
        "label": "Facility draw / repay",
        "maturity": "P1",
        "gate": "lending contract terms",
    },
    "project_select": {
        "label": "Project selection",
        "maturity": "P1",
        "gate": "MILP slice",
    },
    "headcount_change": {
        "label": "Headcount change",
        "maturity": "NOT_IN_P0",
        "gate": "HR ownership and employment-law review; never a default lever",
    },
}
ELIGIBILITY_BASES = {"CONTRACTUALLY_DEFERRABLE", "DISCRETIONARY_UNCOMMITTED"}

CONSTRAINTS: dict[str, dict[str, Any]] = {
    "FIN_CASH_FLOOR": {
        "level": "HARD",
        "definition": "Closing cash ≥ the approved floor for every entity and modelled month",
    },
    "FIN_FACILITY_LIMIT": {
        "level": "HARD",
        "definition": "Group facility drawn ≤ the cap (policy limit, or a tighter problem cap) every month",
    },
    "FIN_NO_UNFUNDED": {
        "level": "HARD",
        "definition": "Unfunded shortfall ≤ tolerance every month",
    },
    "FIN_BS_TIES": {
        "level": "HARD",
        "definition": "Assets = liabilities + equity within tolerance",
    },
    "FIN_CF_TIES": {
        "level": "HARD",
        "definition": "Opening cash + net flows = closing cash",
    },
    "FIN_CUTOFF_LOCK": {
        "level": "HARD",
        "definition": "Closed actuals and opening balances unchanged",
    },
    "FIN_TENANT_SCOPE": {
        "level": "HARD",
        "definition": "Data and lever scope authorised",
    },
    "FIN_COVENANT_LIMIT": {
        "level": "HARD_WHERE_DEFINED",
        "definition": "Net debt / EBITDA ≤ the approved ratio when configured; NOT_SET is never PASS",
    },
    "OPS_PROTECTED_SPEND": {
        "level": "HARD",
        "definition": "Only spend with an approved eligibility record moves; everything else is untouched",
    },
    "PLAN_CAPEX_TIMING": {
        "level": "HARD",
        "definition": "Every deferral lands inside the modelled months",
    },
    "GOV_EVIDENCE_COMPLETE": {
        "level": "HARD_FOR_SUBMISSION",
        "definition": "Every lever value rests on an approved eligibility record with evidence",
    },
    "FIN_GROUP_CONSOLIDATION": {
        "level": "QUALIFICATION",
        "definition": "Group figures certified only with intercompany eliminations; otherwise NOT_CERTIFIED",
    },
    "OPS_PRODUCTION_MIN": {
        "level": "NOT_MODELLED",
        "definition": "No signed operational capacity model: operational feasibility is not certified",
    },
    "BUS_TARGET_ADHERENCE": {
        "level": "ADVISORY",
        "definition": "EBITDA/revenue target deviation: explained, never silently waived",
    },
}


def objective(oid: str) -> dict[str, Any] | None:
    o = OBJECTIVES.get(oid)
    return o if o and o.get("maturity") == "P0" else None


def lever(kind: str) -> dict[str, Any] | None:
    lv = LEVERS.get(kind)
    return lv if lv and lv.get("maturity") == "P0" else None


def catalog() -> dict[str, Any]:
    def avail(d: dict[str, Any]) -> str:
        return "AVAILABLE" if d.get("maturity") == "P0" else "NOT_ENABLED"

    return {
        "schema_version": "optimization.catalog.v1",
        "objectives": [
            {"id": k, **v, "availability": avail(v)} for k, v in OBJECTIVES.items()
        ],
        "levers": [
            {"kind": k, **v, "availability": avail(v)} for k, v in LEVERS.items()
        ],
        "constraints": [{"id": k, **v} for k, v in CONSTRAINTS.items()],
        "modes": [
            "CASH_PROTECTION",
            "CASH_MAXIMIZATION",
            "EBITDA_PRESERVATION",
            "NO_ACTION_CHECK",
        ],
        "methods": {
            "available": "LP surrogate (finite differences on the three-statement engine, HiGHS via scipy) with "
            "an independent engine re-run verification",
            "not_enabled": [
                "MILP project selection",
                "robust / stochastic optimisation",
                "nonlinear programming",
            ],
        },
        "flags": flags.state(),
    }
