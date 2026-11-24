"""Deterministic sensitivities on the three-statement engine: one-way (tornado), two-way grid and stress tests.

DESIGN §5.3, spec L2 C02 (M05-F02). Rules it keeps:

- Every figure is a full engine run on the base input with scenario deltas: no shortcut arithmetic, no sampling,
  so the same input gives identical output (reproducible grids, stable tornado order).
- Shocks start at the first forward period unless a ``period_from`` is given; closed periods are never touched.
- KPIs (``statements.kpi_value``) are group figures: ``*_fy`` = sum over the forward periods, ``*_end`` = the last
  forward period, ``min_closing_cash`` = the lowest group closing cash, ``ebitda_margin_fy_pct`` from totals.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .scenario import (
    Delta,
    apply_deltas,
    as_delta,
    driver_entities,
    driver_values,
    evaluate_constraints,
    is_feasible,
)
from .statements import (
    ENGINE_VERSION,
    KPI_NAMES,
    EngineInputError,
    ModelInput,
    ModelResult,
    hash_obj,
    input_hash,
    kpi_value,
    run,
)

DEFAULT_KPIS = ("ebitda_fy", "closing_cash_end", "net_profit_fy")


def kpis_of(result: ModelResult, kpis: Sequence[str]) -> dict[str, float | None]:
    """The named group KPIs of a result (see the module docstring for their definitions)."""
    return {k: kpi_value(result.group, result.periods, k) for k in kpis}


def _check_kpis(kpis: Sequence[str]) -> list[str]:
    unknown = [k for k in kpis if k not in KPI_NAMES]
    if unknown or not kpis:
        raise EngineInputError(f"unknown KPIs {unknown}; known: {', '.join(KPI_NAMES)}")
    return list(kpis)


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _sub(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else a - b


def one_way(inp: ModelInput, driver_ids: Sequence[str], pct: float = 10.0,
            kpis: Sequence[str] = DEFAULT_KPIS, period_from: str | None = None) -> dict[str, Any]:
    """Shock each driver by -pct % and +pct % (all entities that have it, from ``period_from`` or the first
    forward period) and report the KPI impacts. Rows are sorted by the swing of the first KPI (|high - low|),
    largest first, ties by driver id: the tornado order."""
    kpis = _check_kpis(kpis)
    if pct <= 0:
        raise EngineInputError("pct must be > 0")
    start = period_from or inp.periods[0]
    base = run(inp)
    base_kpis = kpis_of(base, kpis)
    rows = []
    for driver_id in dict.fromkeys(driver_ids):
        if not driver_entities(inp, driver_id):
            raise EngineInputError(f"no entity has driver {driver_id}", code="MISSING_INPUT", driver_id=driver_id)
        sides: dict[str, Any] = {}
        for side, sign in (("low", -1.0), ("high", 1.0)):
            shocked = apply_deltas(inp, [Delta(driver_id=driver_id, period_from=start, pct_change=sign * pct,
                                               reason=f"one-way sensitivity {sign * pct:+g} %")])
            sides[side] = (shocked, kpis_of(run(shocked, compute_hash=False), kpis))
        impacts = {}
        for k in kpis:
            low, high = sides["low"][1][k], sides["high"][1][k]
            impacts[k] = {"base": base_kpis[k], "low": low, "high": high, "impact_low": _sub(low, base_kpis[k]),
                          "impact_high": _sub(high, base_kpis[k]),
                          "swing": None if low is None or high is None else abs(high - low)}
        rows.append({
            "driver_id": driver_id, "pct": pct, "period_from": start,
            "base_value": _mean(driver_values(inp, driver_id, period_from=start)),
            "low_value": _mean(driver_values(sides["low"][0], driver_id, period_from=start)),
            "high_value": _mean(driver_values(sides["high"][0], driver_id, period_from=start)),
            "kpis": impacts,
        })
    primary = kpis[0]
    rows.sort(key=lambda r: (-(r["kpis"][primary]["swing"] or 0.0), r["driver_id"]))
    out = {"kind": "one_way", "pct": pct, "period_from": start, "kpis": kpis, "sort_kpi": primary,
           "base": base_kpis, "rows": rows, "values_note": "driver values are means over the shocked entity-months",
           "base_hash": base.input_hash, "engine_version": ENGINE_VERSION, "is_official": False}
    out["result_hash"] = hash_obj({k: v for k, v in out.items() if k != "result_hash"})
    return out


def two_way(inp: ModelInput, d1: str, d2: str, steps1: Sequence[float], steps2: Sequence[float],
            kpi: str = "ebitda_fy", mode: str = "pct_change", period_from: str | None = None) -> dict[str, Any]:
    """A grid of one KPI over two drivers' shocks: ``grid[i][j]`` is the KPI with ``d1`` moved by ``steps1[i]``
    and ``d2`` by ``steps2[j]`` (``mode`` = ``pct_change`` in percent, or ``abs_change`` in the driver's unit)."""
    _check_kpis([kpi])
    if mode not in ("pct_change", "abs_change"):
        raise EngineInputError("mode must be pct_change or abs_change")
    if d1 == d2:
        raise EngineInputError("two_way needs two different drivers")
    if not steps1 or not steps2:
        raise EngineInputError("steps1 and steps2 must not be empty")
    for driver_id in (d1, d2):
        if not driver_entities(inp, driver_id):
            raise EngineInputError(f"no entity has driver {driver_id}", code="MISSING_INPUT", driver_id=driver_id)
    start = period_from or inp.periods[0]
    base = run(inp)
    base_value = kpi_value(base.group, base.periods, kpi)
    grid: list[list[float | None]] = []
    for s1 in steps1:
        row: list[float | None] = []
        for s2 in steps2:
            deltas = [Delta(driver_id=d, period_from=start, **{mode: float(s)}, reason="two-way sensitivity")
                      for d, s in ((d1, s1), (d2, s2)) if float(s) != 0.0]
            result = run(apply_deltas(inp, deltas), compute_hash=False) if deltas else base
            row.append(kpi_value(result.group, result.periods, kpi))
        grid.append(row)
    out = {"kind": "two_way", "driver_1": d1, "driver_2": d2, "steps_1": [float(s) for s in steps1],
           "steps_2": [float(s) for s in steps2], "mode": mode, "period_from": start, "kpi": kpi,
           "base": base_value, "grid": grid, "delta_grid": [[_sub(v, base_value) for v in row] for row in grid],
           "base_hash": base.input_hash, "engine_version": ENGINE_VERSION, "is_official": False}
    out["result_hash"] = hash_obj({k: v for k, v in out.items() if k != "result_hash"})
    return out


def stress(inp: ModelInput, shocks: Sequence[Sequence[Delta | Mapping[str, Any]]],
           kpis: Sequence[str] = DEFAULT_KPIS, names: Sequence[str] | None = None) -> dict[str, Any]:
    """Run each shock (a list of deltas applied together) and report KPIs, the change against the base, the
    constraints and feasibility per shock."""
    kpis = _check_kpis(kpis)
    if names is not None and len(names) != len(shocks):
        raise EngineInputError("names must match shocks one to one")
    base = run(inp)
    base_kpis = kpis_of(base, kpis)
    results = []
    for i, shock in enumerate(shocks):
        deltas = [as_delta(d) for d in shock]
        shocked_inp = apply_deltas(inp, deltas)
        shocked = run(shocked_inp)
        constraints = evaluate_constraints(shocked_inp, shocked)
        values = kpis_of(shocked, kpis)
        results.append({
            "index": i, "name": names[i] if names else f"shock {i + 1}", "deltas": [d.to_dict() for d in deltas],
            "kpis": values, "delta_vs_base": {k: _sub(values[k], base_kpis[k]) for k in kpis},
            "constraints": {cid: c["status"] for cid, c in constraints.items()},
            "feasible": is_feasible(constraints) and shocked.ok, "checks_pass": shocked.ok,
            "input_hash": shocked.input_hash,
        })
    out = {"kind": "stress", "kpis": kpis, "base": base_kpis, "results": results, "base_hash": input_hash(inp),
           "engine_version": ENGINE_VERSION, "is_official": False}
    out["result_hash"] = hash_obj({k: v for k, v in out.items() if k != "result_hash"})
    return out
