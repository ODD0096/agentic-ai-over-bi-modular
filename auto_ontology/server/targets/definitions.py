"""The target metric catalog (Step 06 §5.1, §4.5): what a target IS — its unit, its basis, how it aggregates and what it
may be compared with. These ids are aliases over registered metrics (``metric_ref``), not new metric definitions.

Aggregation semantics decide what the server allows:
  * ``SUM_FLOW`` — an annual flow; a group target may be allocated to business units (cent-exact, signed allowed);
  * ``LAST_STOCK`` — a closing position (cash at year end): never summed over months, never split over units;
  * ``WEIGHTED_RATIO`` — derived from totals (EBITDA margin = EBITDA / revenue): never set, never averaged.

Accounting convention (§6.1): revenue positive, costs negative in the source; EBITDA = revenue + cogs + personnel +
other opex; OPEX is shown as a positive spend = −(personnel + other opex). Nothing here changes a ledger sign.
"""

from __future__ import annotations

from typing import Any

from auto_ontology.server.baseline import calc as bcalc

METRIC_SET_ID = "ff.targets.metrics.v1"

CATALOG: dict[str, dict[str, Any]] = {
    "REV_FY": {
        "label": "Revenue",
        "metric_ref": "revenue",
        "unit": "currency_units",
        "basis": "annual_flow",
        "aggregation": "SUM_FLOW",
        "direction": "higher_is_better",
        "growth_allowed": True,
        "settable": True,
        "baseline_kpi": "revenue",
        "budget_lines": ("revenue",),
        "sign": 1,
    },
    "EBITDA_FY": {
        "label": "EBITDA",
        "metric_ref": "ebitda",
        "unit": "currency_units",
        "basis": "annual_flow",
        "aggregation": "SUM_FLOW",
        "direction": "higher_is_better",
        "growth_allowed": True,
        "settable": True,
        "baseline_kpi": "ebitda",
        "budget_lines": ("revenue", "cogs", "personnel", "other_opex"),
        "sign": 1,
        "signed_children": True,  # corporate units may carry a negative EBITDA (§6.3)
    },
    "OPEX_FY": {
        "label": "Operating costs",
        "metric_ref": "opex",
        "unit": "currency_units",
        "basis": "annual_flow",
        "aggregation": "SUM_FLOW",
        "direction": "lower_is_better",
        "growth_allowed": True,
        "settable": True,
        "baseline_kpi": "operating_costs",
        "budget_lines": ("personnel", "other_opex"),
        "sign": -1,  # shown as a positive spend: −(personnel + other opex)
        "optional": True,
    },
    "CAPEX_FY": {
        "label": "Capital expenditure",
        "metric_ref": "capex",
        "unit": "currency_units",
        "basis": "annual_flow",
        "aggregation": "SUM_FLOW",
        "direction": "context",
        "growth_allowed": False,  # no certifiable historical CAPEX paid (Step 05): no growth figure
        "settable": True,
        "baseline_kpi": None,
        "budget_lines": (),
        "sign": 1,
    },
    "CASH_YE": {
        "label": "Closing cash",
        "metric_ref": "cash",
        "unit": "currency_units",
        "basis": "closing_stock",
        "aggregation": "LAST_STOCK",
        "direction": "higher_is_better",
        "growth_allowed": False,
        "settable": True,
        "baseline_kpi": None,
        "budget_lines": (),
        "sign": 1,
    },
    "EBITDA_MARGIN": {
        "label": "EBITDA margin",
        "metric_ref": "ebitda_margin",
        "unit": "percent",
        "basis": "derived_ratio",
        "aggregation": "WEIGHTED_RATIO",
        "direction": "higher_is_better",
        "growth_allowed": False,
        "settable": False,
        "baseline_kpi": "ebitda_margin_pct",
        "budget_lines": (),
        "sign": 1,
        "derived_from": ("EBITDA_FY", "REV_FY"),
    },
}
#: the four headline targets of the Target Studio and the G1 brief (§5.1)
HEADLINE = ("REV_FY", "EBITDA_FY", "CASH_YE", "CAPEX_FY")
SETTABLE = tuple(k for k, v in CATALOG.items() if v["settable"])
ALLOCATABLE = tuple(k for k, v in CATALOG.items() if v["aggregation"] == "SUM_FLOW")


def label(metric_id: str, fiscal_year: int | None = None) -> str:
    m = CATALOG.get(metric_id) or {}
    base = m.get("label", metric_id)
    if metric_id == "CASH_YE" and fiscal_year:
        return f"{base} at Dec {fiscal_year}"
    if m.get("basis") == "annual_flow" and fiscal_year:
        return f"{base} FY{fiscal_year}"
    return base


def metric_set_hash() -> str:
    """The hash of the catalog in force (in every revision: a changed definition makes a draft stale)."""
    return bcalc.chash(
        {
            k: {f: v for f, v in d.items() if f != "label"}
            for k, d in sorted(CATALOG.items())
        }
    )


def public(fiscal_year: int | None = None) -> list[dict[str, Any]]:
    return [
        {
            "metric_id": k,
            "label": label(k, fiscal_year),
            "metric_ref": v["metric_ref"],
            "unit": v["unit"],
            "basis": v["basis"],
            "aggregation": v["aggregation"],
            "direction": v["direction"],
            "settable": v["settable"],
            "allocatable": v["aggregation"] == "SUM_FLOW",
            "headline": k in HEADLINE,
            "optional": bool(v.get("optional")),
        }
        for k, v in CATALOG.items()
    ]
