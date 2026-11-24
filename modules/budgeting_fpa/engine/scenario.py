"""Scenario branches, previews and comparison on the three-statement engine.

DESIGN §5.2, spec L2 (C01 setup, C03 integrated impact, C04 constraints and review; M05-F01, -F08), M4. Rules:

- A scenario is the immutable base input plus ordered deltas. ``apply_deltas`` returns a new input and never
  mutates the base; a ``ScenarioBranch`` hash changes whenever its deltas change (M05-F01).
- A delta changes forward periods >= ``period_from`` only. ``period_from`` at or before the cutoff is refused, so
  closed actuals are never rewritten (FIN-01).
- A preview is never official (``is_official: False``); it carries the base input hash and its own result hash.
- Constraints are evaluated and reported, never relaxed. A scenario is feasible only when no constraint is
  breached and nothing is left unfunded; infeasible scenarios are ranked after feasible ones and flagged (M05-F08).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .statements import (
    CAPEX_DRIVER,
    ENGINE_VERSION,
    ENTITY_DRIVERS,
    TOLERANCE,
    WORKFORCE_DRIVERS,
    EngineInputError,
    Lines,
    ModelInput,
    ModelResult,
    add_months,
    check_period,
    dependency_path,
    hash_obj,
    input_hash,
    kpi_value,
    line_dependencies,
    result_hash,
    run,
)

HEADLINE_LINES = ("ebitda", "net_profit", "closing_cash")
OBJECTIVES = {"ebitda": "ebitda_fy", "net_profit": "net_profit_fy", "closing_cash": "closing_cash_end"}
COMPARE_KPIS = ("revenue_fy", "ebitda_fy", "net_profit_fy", "ebitda_margin_fy_pct", "closing_cash_end",
                "min_closing_cash", "facility_end", "unfunded_shortfall_peak")

# --------------------------------------------------------------------------- deltas


@dataclass(frozen=True, kw_only=True)
class Delta:
    """One what-if change: a driver, its entity (None = every entity that has the driver), the first forward
    period it applies to, and exactly one of ``new_value`` / ``pct_change`` (percent) / ``abs_change``."""

    driver_id: str
    period_from: str
    entity_id: str | None = None
    new_value: float | None = None
    pct_change: float | None = None
    abs_change: float | None = None
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.driver_id, str) or not self.driver_id:
            raise EngineInputError("a delta needs a driver_id", code="MISSING_INPUT")
        check_period(self.period_from, f"delta {self.driver_id} period_from")
        given = [k for k in ("new_value", "pct_change", "abs_change") if getattr(self, k) is not None]
        if len(given) != 1:
            raise EngineInputError(f"delta {self.driver_id}: give exactly one of new_value, pct_change, abs_change",
                                   driver_id=self.driver_id)
        value = getattr(self, given[0])
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            raise EngineInputError(f"delta {self.driver_id}: {given[0]} must be a finite number",
                                   driver_id=self.driver_id)

    @property
    def kind(self) -> str:
        return next(k for k in ("new_value", "pct_change", "abs_change") if getattr(self, k) is not None)

    def to_dict(self) -> dict[str, Any]:
        return {"driver_id": self.driver_id, "entity_id": self.entity_id, "period_from": self.period_from,
                self.kind: float(getattr(self, self.kind)), "reason": self.reason}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Delta:
        allowed = {"driver_id", "entity_id", "period_from", "new_value", "pct_change", "abs_change", "reason", "unit"}
        unknown = sorted(set(data) - allowed)
        if unknown:
            raise EngineInputError(f"unknown delta keys: {', '.join(unknown)}")
        return cls(driver_id=data.get("driver_id", ""), period_from=data.get("period_from", ""),
                   entity_id=data.get("entity_id"), new_value=data.get("new_value"),
                   pct_change=data.get("pct_change"), abs_change=data.get("abs_change"),
                   reason=str(data.get("reason") or ""))


def as_delta(value: Delta | Mapping[str, Any]) -> Delta:
    return value if isinstance(value, Delta) else Delta.from_dict(value)


def driver_entities(inp: ModelInput, driver_id: str) -> list[str]:
    """The entities that have a driver, in input order."""
    if driver_id in WORKFORCE_DRIVERS:
        return [e.entity_id for e in inp.entities if e.entity_id in inp.workforce]
    if driver_id == CAPEX_DRIVER:
        return [e.entity_id for e in inp.entities if inp.capex.get(e.entity_id)]
    return [e.entity_id for e in inp.entities if driver_id in e.drivers]


def driver_values(inp: ModelInput, driver_id: str, entity_id: str | None = None,
                  period_from: str | None = None) -> list[float]:
    """The driver's forward values (entity order, then period), for the targeted entities and periods."""
    targets = [entity_id] if entity_id else driver_entities(inp, driver_id)
    periods = [p for p in inp.periods if period_from is None or p >= period_from]
    out: list[float] = []
    for eid in targets:
        for p in periods:
            value = _get(inp, eid, driver_id, p)
            if value is not None:
                out.append(value)
    return out


def _get(inp: ModelInput, eid: str, driver_id: str, period: str) -> float | None:
    if driver_id in WORKFORCE_DRIVERS:
        row = inp.workforce.get(eid, {}).get(period)
        return None if row is None or driver_id not in row else float(row[driver_id])
    if driver_id == CAPEX_DRIVER:
        return float(inp.capex.get(eid, {}).get(period, 0.0))
    series = inp.entity(eid).drivers.get(driver_id)
    return None if series is None or period not in series else float(series[period])


def _set(inp: ModelInput, eid: str, driver_id: str, period: str, value: float) -> None:
    if driver_id in WORKFORCE_DRIVERS:
        row = inp.workforce.get(eid, {}).get(period)
        if row is None:
            raise EngineInputError(f"entity {eid}: no workforce row for {period}", code="MISSING_INPUT",
                                   entity_id=eid, driver_id=driver_id, period=period)
        row[driver_id] = value
    elif driver_id == CAPEX_DRIVER:
        inp.capex.setdefault(eid, {})[period] = value
    else:
        inp.entity(eid).drivers.setdefault(driver_id, {})[period] = value


def _apply_one(inp: ModelInput, delta: Delta) -> None:
    if delta.period_from <= inp.cutoff:
        raise EngineInputError(
            f"delta on {delta.driver_id} starts {delta.period_from}, at or before the cutoff {inp.cutoff}: "
            "closed periods are never changed", code="CLOSED_PERIOD", driver_id=delta.driver_id,
            period=delta.period_from)
    periods = [p for p in inp.periods if p >= delta.period_from]
    if not periods:
        raise EngineInputError(f"delta on {delta.driver_id} starts {delta.period_from}, after the last forward "
                               f"period {inp.periods[-1]}", driver_id=delta.driver_id, period=delta.period_from)
    known = set(ENTITY_DRIVERS) | set(WORKFORCE_DRIVERS) | {CAPEX_DRIVER}
    if delta.driver_id not in known and not driver_entities(inp, delta.driver_id):
        raise EngineInputError(f"unknown driver {delta.driver_id}", driver_id=delta.driver_id)
    if delta.entity_id is not None:
        inp.entity(delta.entity_id)
        targets = [delta.entity_id]
    else:
        targets = driver_entities(inp, delta.driver_id)
        if not targets:
            raise EngineInputError(f"no entity has driver {delta.driver_id}", code="MISSING_INPUT",
                                   driver_id=delta.driver_id)
    for eid in targets:
        for p in periods:
            if delta.new_value is not None:
                _set(inp, eid, delta.driver_id, p, float(delta.new_value))
                continue
            base = _get(inp, eid, delta.driver_id, p)
            if base is None:
                raise EngineInputError(f"entity {eid}: driver '{delta.driver_id}' has no value for {p} to change",
                                       code="MISSING_INPUT", entity_id=eid, driver_id=delta.driver_id, period=p)
            if delta.pct_change is not None:
                _set(inp, eid, delta.driver_id, p, base * (1.0 + float(delta.pct_change) / 100.0))
            else:
                _set(inp, eid, delta.driver_id, p, base + float(delta.abs_change))


def apply_deltas(inp: ModelInput, deltas: Sequence[Delta | Mapping[str, Any]]) -> ModelInput:
    """A new input with the deltas applied in order; the base input is not touched (deep copy)."""
    out = inp.copy()
    for delta in deltas:
        _apply_one(out, as_delta(delta))
    return out


# --------------------------------------------------------------------------- branches


@dataclass(frozen=True)
class ScenarioBranch:
    """An immutable scenario: the hash of its base input plus its ordered deltas. ``branch_hash`` identifies the
    content; any change of deltas is a new branch with a new hash, and the base is never written."""

    base_hash: str
    deltas: tuple[Delta, ...] = ()
    name: str = ""
    branch_hash: str = field(init=False)

    def __post_init__(self) -> None:
        deltas = tuple(as_delta(d) for d in self.deltas)
        object.__setattr__(self, "deltas", deltas)
        object.__setattr__(self, "branch_hash",
                           hash_obj({"base_hash": self.base_hash, "deltas": [d.to_dict() for d in deltas]}))

    @classmethod
    def from_input(cls, inp: ModelInput, deltas: Sequence[Delta | Mapping[str, Any]] = (),
                   name: str = "") -> ScenarioBranch:
        return cls(base_hash=input_hash(inp), deltas=tuple(as_delta(d) for d in deltas), name=name)

    def with_deltas(self, deltas: Sequence[Delta | Mapping[str, Any]]) -> ScenarioBranch:
        """A new branch on the same base with these deltas."""
        return ScenarioBranch(base_hash=self.base_hash, deltas=tuple(as_delta(d) for d in deltas), name=self.name)

    def add(self, delta: Delta | Mapping[str, Any]) -> ScenarioBranch:
        """A new branch with one more delta."""
        return self.with_deltas((*self.deltas, as_delta(delta)))

    def materialise(self, inp: ModelInput) -> ModelInput:
        """The branch's input; refuses a base other than the one the branch was made on."""
        if input_hash(inp) != self.base_hash:
            raise EngineInputError("the base input changed since this branch was made", code="STALE_VERSION")
        return apply_deltas(inp, self.deltas)

    def preview(self, inp: ModelInput) -> dict[str, Any]:
        if input_hash(inp) != self.base_hash:
            raise EngineInputError("the base input changed since this branch was made", code="STALE_VERSION")
        out = preview(inp, self.deltas)
        out["branch_hash"] = self.branch_hash
        return out

    def to_dict(self) -> dict[str, Any]:
        return {"base_hash": self.base_hash, "deltas": [d.to_dict() for d in self.deltas], "name": self.name,
                "branch_hash": self.branch_hash}

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> ScenarioBranch:
        branch = cls(base_hash=str(data["base_hash"]), deltas=tuple(as_delta(d) for d in data.get("deltas", [])),
                     name=str(data.get("name") or ""))
        if data.get("branch_hash") and data["branch_hash"] != branch.branch_hash:
            raise EngineInputError("branch_hash does not match the base and deltas", code="STALE_VERSION")
        return branch


# --------------------------------------------------------------------------- constraints


def _trailing_ebitda(result: ModelResult, index: int) -> tuple[float | None, str]:
    """Group EBITDA over the 12 months ending at forward period ``index``: trailing 12 months from actuals and
    forward months when 12 are available, else the available months annualised (the basis says which)."""
    period = result.periods[index]
    months = [add_months(period, -k) for k in range(12)]
    total, count, actual_count = 0.0, 0, 0
    for m in months:
        if m > result.cutoff:
            total += result.group["ebitda"][m]
            count += 1
            continue
        row = result.actuals.get("group", {}).get(m)
        if not row:
            continue
        if "ebitda" in row:
            value = row["ebitda"]
        elif all(k in row for k in ("revenue", "cogs", "personnel", "other_opex")):
            value = row["revenue"] + row["cogs"] + row["personnel"] + row["other_opex"]
        else:
            continue
        total += value
        count += 1
        actual_count += 1
    if count == 0:
        return None, "unavailable"
    if count == 12:
        return total, "trailing_12m"
    return total * 12.0 / count, f"annualised_from_{count}m ({actual_count} actual, {count - actual_count} forward)"


def evaluate_constraints(inp: ModelInput, result: ModelResult) -> dict[str, dict[str, Any]]:
    """Cash floor (per entity), facility headroom, net debt / EBITDA and unfunded shortfall; each with
    ``status`` PASS | BREACH (NOT_SET when no limit is configured), ``worst_period``, ``value``, ``limit``."""
    pol = inp.policies
    periods = result.periods
    # cash floor: the worst entity-month of closing cash against that entity's floor
    worst: tuple[float, str, str] | None = None
    per_period: dict[str, float] = {}
    for p in periods:
        gaps = []
        for ent in inp.entities:
            cash = result.entities[ent.entity_id]["closing_cash"][p]
            gap = cash - pol.floor_for(ent.entity_id)
            gaps.append(gap)
            if worst is None or gap < worst[0]:
                worst = (gap, p, ent.entity_id)
        per_period[p] = min(gaps)
    gap, worst_p, worst_e = worst  # type: ignore[misc]
    cash_floor = {
        "status": "BREACH" if gap < -TOLERANCE else "PASS", "worst_period": worst_p, "worst_entity": worst_e,
        "value": result.entities[worst_e]["closing_cash"][worst_p], "limit": pol.floor_for(worst_e),
        "headroom": gap, "per_period_min_headroom": per_period,
    }
    # facility headroom against the shared group limit
    headroom = {p: pol.facility_limit - result.group["facility"][p] for p in periods}
    worst_h = min(periods, key=lambda p: (headroom[p], p))
    facility = {
        "status": "BREACH" if headroom[worst_h] < -TOLERANCE else "PASS", "worst_period": worst_h,
        "value": headroom[worst_h], "limit": pol.facility_limit, "per_period": headroom,
        "peak_drawn": max(result.group["facility"][p] for p in periods),
    }
    # net debt / EBITDA at group level
    limit = pol.max_net_debt_to_ebitda
    ratios: dict[str, dict[str, Any]] = {}
    worst_ratio: tuple[float, str] | None = None
    breach_periods: list[str] = []
    for i, p in enumerate(periods):
        g = result.group
        net_debt = g["debt"][p] + g["facility"][p] - g["cash"][p]
        ebitda, basis = _trailing_ebitda(result, i)
        ratio = None if ebitda is None or ebitda <= 0 else net_debt / ebitda
        ratios[p] = {"value": ratio, "net_debt": net_debt, "ebitda_12m": ebitda, "basis": basis}
        if limit is not None:
            breached = (ratio is None and net_debt > 0) or (ratio is not None and ratio > limit + 1e-9)
            if breached:
                breach_periods.append(p)
        rank = math.inf if ratio is None and net_debt > 0 else (ratio if ratio is not None else -math.inf)
        if worst_ratio is None or rank > worst_ratio[0]:
            worst_ratio = (rank, p)
    worst_rp = worst_ratio[1]  # type: ignore[index]
    leverage = {
        "status": "NOT_SET" if limit is None else ("BREACH" if breach_periods else "PASS"),
        "worst_period": breach_periods[0] if breach_periods else worst_rp,
        "value": ratios[worst_rp]["value"], "limit": limit, "basis": ratios[worst_rp]["basis"],
        "per_period": ratios,
        "note": "EBITDA <= 0 with positive net debt is a breach (ratio undefined)" if limit is not None else
                "no max_net_debt_to_ebitda policy configured",
    }
    # unfunded shortfall (never plugged into cash)
    shortfall = {p: result.group["unfunded_shortfall"][p] for p in periods}
    worst_s = max(periods, key=lambda p: (shortfall[p], p))
    months = [p for p in periods if shortfall[p] > TOLERANCE]
    unfunded = {"status": "BREACH" if months else "PASS", "worst_period": worst_s, "value": shortfall[worst_s],
                "limit": 0.0, "months_short": months, "per_period": shortfall}
    return {"cash_floor": cash_floor, "facility_headroom": facility, "net_debt_to_ebitda": leverage,
            "unfunded_shortfall": unfunded}


def is_feasible(constraints: Mapping[str, Mapping[str, Any]]) -> bool:
    return all(c["status"] != "BREACH" for c in constraints.values())


# --------------------------------------------------------------------------- preview


def _view(result: ModelResult) -> dict[str, Any]:
    return {"group": result.group, "entities": result.entities}


def _diff_lines(base: Lines, adjusted: Lines) -> Lines:
    out: Lines = {}
    for line, series in adjusted.items():
        out[line] = {p: (None if v is None or base[line][p] is None else v - base[line][p]) for p, v in series.items()}
    return out


def changed_drivers(base: ModelInput, adjusted: ModelInput, deltas: Sequence[Delta]) -> list[dict[str, Any]]:
    """Every (entity, driver, period) whose value differs between the two inputs, with the deltas' reasons."""
    ids = sorted({d.driver_id for d in deltas})
    out: list[dict[str, Any]] = []
    for ent in base.entities:
        eid = ent.entity_id
        for driver_id in ids:
            reasons = [d.reason for d in deltas if d.driver_id == driver_id and d.entity_id in (None, eid) and d.reason]
            for p in base.periods:
                before, after = _get(base, eid, driver_id, p), _get(adjusted, eid, driver_id, p)
                if before != after:
                    out.append({"driver_id": driver_id, "entity_id": eid, "period": p, "baseline": before,
                                "adjusted": after, "reason": "; ".join(reasons)})
    return out


def _closed_period_check(base_inp: ModelInput, adj_inp: ModelInput, base: ModelResult, adj: ModelResult,
                         changes: list[dict[str, Any]]) -> dict[str, Any]:
    """Actuals identical in input and result, and no changed driver at or before the cutoff (FIN-01)."""
    where: list[dict[str, Any]] = []
    for b, a in zip(base_inp.entities, adj_inp.entities, strict=True):
        if b.actuals != a.actuals:
            where.append({"scope": b.entity_id, "period": None, "diff": None, "what": "input actuals differ"})
    if base.actuals != adj.actuals:
        where.append({"scope": "result", "period": None, "diff": None, "what": "result actuals differ"})
    for change in changes:
        if change["period"] <= base_inp.cutoff:
            where.append({"scope": change["entity_id"], "period": change["period"], "diff": None,
                          "what": f"driver {change['driver_id']} changed in a closed period"})
    own = adj.check("no_closed_period_change")
    status = "PASS" if not where and own["status"] == "PASS" else "FAIL"
    return {"control_id": "no_closed_period_change", "status": status, "max_abs_diff": own["max_abs_diff"],
            "tolerance": 0.0, "where": where + own["where"]}


def preview(inp: ModelInput, deltas: Sequence[Delta | Mapping[str, Any]], *,
            base_result: ModelResult | None = None) -> dict[str, Any]:
    """Run base and adjusted inputs and report every line's baseline, adjusted and delta per period (group and
    entities), the changed drivers, the dependency paths, the checks, the constraints and feasibility."""
    deltas = [as_delta(d) for d in deltas]
    if base_result is not None and base_result.input_hash != input_hash(inp):
        raise EngineInputError("base_result was computed from another input", code="STALE_VERSION")
    base = base_result or run(inp)
    adjusted_inp = apply_deltas(inp, deltas)
    adjusted = run(adjusted_inp)
    changes = changed_drivers(inp, adjusted_inp, deltas)
    deps = line_dependencies()
    delta_view = {"group": _diff_lines(base.group, adjusted.group),
                  "entities": {e: _diff_lines(base.entities[e], adjusted.entities[e]) for e in adjusted.entities}}
    paths = [{"driver_id": driver_id, "affected_lines": deps.get(driver_id, []),
              "paths": {t: path for t in HEADLINE_LINES if (path := dependency_path(driver_id, t)) is not None}}
             for driver_id in sorted({d.driver_id for d in deltas})]
    moved = sorted(line for line, series in delta_view["group"].items()
                   if any(v is not None and abs(v) > 1e-9 for v in series.values()))
    checks = [c for c in adjusted.checks if c["control_id"] != "no_closed_period_change"]
    checks.append(_closed_period_check(inp, adjusted_inp, base, adjusted, changes))
    constraints = evaluate_constraints(adjusted_inp, adjusted)
    return {
        "cutoff": inp.cutoff,
        "periods": list(inp.periods),
        "baseline": _view(base),
        "adjusted": _view(adjusted),
        "delta": delta_view,
        "kpis": {k: {"baseline": base.kpi(k), "adjusted": adjusted.kpi(k)} for k in COMPARE_KPIS},
        "changed_drivers": changes,
        "dependency_path": paths,
        "changed_lines": moved,
        "checks": checks,
        "constraints": constraints,
        "feasible": is_feasible(constraints) and all(c["status"] == "PASS" for c in checks),
        "is_official": False,
        "deltas": [d.to_dict() for d in deltas],
        "base_hash": base.input_hash,
        "adjusted_input_hash": adjusted.input_hash,
        "result_hash": result_hash(adjusted),
        "engine_version": ENGINE_VERSION,
        "warnings": adjusted.warnings,
    }


# --------------------------------------------------------------------------- compare


def compare(results: Mapping[str, Mapping[str, Any]], objective: str = "ebitda",
            nonfinancial: Mapping[str, Sequence[str]] | None = None) -> list[dict[str, Any]]:
    """Rank previews by an objective (``ebitda`` = FY EBITDA, ``net_profit`` = FY net profit, ``closing_cash`` =
    closing cash at the horizon end; higher is better). Feasible scenarios rank before infeasible ones, which are
    flagged with their reasons. ``tradeoffs`` gives every KPI against the leader; ``nonfinancial`` notes given by
    people are echoed per scenario (M05-F08)."""
    if objective not in OBJECTIVES:
        raise EngineInputError(f"objective must be one of {', '.join(OBJECTIVES)}")
    if not results:
        raise EngineInputError("nothing to compare", code="MISSING_INPUT")
    kpi = OBJECTIVES[objective]
    rows = []
    for name, res in results.items():
        periods = list(res["periods"])
        lines = res["adjusted"]["group"]
        kpis = {k: kpi_value(lines, periods, k) for k in COMPARE_KPIS}
        reasons = [f"{cid}: {c['status']} in {c['worst_period']}" for cid, c in res["constraints"].items()
                   if c["status"] == "BREACH"]
        reasons += [f"check {c['control_id']} FAIL" for c in res["checks"] if c["status"] != "PASS"]
        rows.append({"name": name, "feasible": bool(res["feasible"]), "objective": objective,
                     "objective_kpi": kpi, "objective_value": kpis[kpi], "kpis": kpis,
                     "infeasible_reasons": reasons, "notes": list((nonfinancial or {}).get(name, [])),
                     "result_hash": res.get("result_hash")})
    rows.sort(key=lambda r: (not r["feasible"], -(r["objective_value"] or 0.0), r["name"]))
    leader = rows[0]["kpis"]
    for rank, row in enumerate(rows, start=1):
        row["rank"] = rank
        row["tradeoffs"] = {k: (None if v is None or leader[k] is None else v - leader[k])
                            for k, v in row["kpis"].items()}
    return rows
