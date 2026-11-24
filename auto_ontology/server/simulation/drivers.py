"""Driver bindings, units, temporal profiles and adjustment validation (spec 01 §5, slice SIM-C).

A driver is **BOUND** only when the three-statement engine reads it for that entity in the pinned baseline (the
engine's own driver list and the frozen input decide, never the register's wording). Every other register entry —
Brent, crude production, lifting cost … — is **UNBOUND**: shown with its source and unit, disabled for impact, and an
adjustment to it is refused with ``UNBOUND`` and the next allowed action, never answered with a zero impact.

Adjustment methods (§5.3): ``SET_VALUE`` (the driver's unit), ``PCT_CHANGE`` (relative %, any driver),
``ABS_CHANGE`` (the driver's unit; not for a percentage driver), ``PP_CHANGE`` (percentage points, percentage drivers
only). A ``unit`` given with an adjustment must be the one the method expects, or it is refused (``UNIT_MISMATCH``).

Temporal profiles: ``PERMANENT`` (from ``period_from`` to the end of the window) compiles to one native engine
``Delta``; ``TEMPORARY`` (to ``period_to``, then back to the baseline value), ``RAMP`` (linear over ``ramp_months``)
and ``STEPPED`` (explicit month → value steps) compile to an ordered list of ``new_value`` deltas, one per entity-month
from ``period_from`` to the end of the window, in chronological order. Each delta applies from its month onward and the
next one overrides the months after it, so the final series is exactly the target series (tested).

Adjustments apply in the order given, each on the result of the previous ones.
"""

from __future__ import annotations

import math
from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import scenario as SC
from modules.budgeting_fpa.engine import statements as S

from auto_ontology.server.fpa import scope as sc

from . import store

METHODS = ("SET_VALUE", "PCT_CHANGE", "ABS_CHANGE", "PP_CHANGE")
PROFILES = ("PERMANENT", "TEMPORARY", "RAMP", "STEPPED")
ENGINE_DRIVERS = (
    frozenset(S.ENTITY_DRIVERS) | frozenset(S.WORKFORCE_DRIVERS) | {S.CAPEX_DRIVER}
)
# the engine-only drivers that have no register row: unit and the engine's own bounds
ENGINE_ONLY: dict[str, dict[str, Any]] = {
    "hires": {
        "name": "Hires per month",
        "unit": "FTE/month",
        "min": 0.0,
        "section": "workforce",
    },
    "exits": {
        "name": "Exits per month",
        "unit": "FTE/month",
        "min": 0.0,
        "section": "workforce",
    },
    "transfers_in": {
        "name": "Transfers in per month",
        "unit": "FTE/month",
        "min": 0.0,
        "section": "workforce",
    },
    "transfers_out": {
        "name": "Transfers out per month",
        "unit": "FTE/month",
        "min": 0.0,
        "section": "workforce",
    },
    "cost_per_fte_month": {
        "name": "Cost per FTE per month",
        "unit": "{ccy}/FTE/month",
        "min": 0.0,
        "section": "workforce",
    },
    "benefits_pct": {
        "name": "Benefits, share of salary",
        "unit": "%",
        "min": 0.0,
        "max": 100.0,
        "section": "workforce",
    },
    "bonus_pct": {
        "name": "Bonus accrual, share of salary",
        "unit": "%",
        "min": 0.0,
        "max": 100.0,
        "section": "workforce",
    },
    "capex": {
        "name": "Capital expenditure",
        "unit": "{ccy}/month",
        "min": 0.0,
        "section": "capex",
    },
}
LINE_METRIC = {
    "revenue": "revenue",
    "cogs": "cost_of_sales",
    "gross_profit": "gross_profit",
    "personnel": "personnel_cost",
    "other_opex": "opex",
    "ebitda": "ebitda",
    "depreciation": "depreciation",
    "ebit": "ebit",
    "net_profit": "net_profit",
    "closing_cash": "cash",
    "cash": "cash",
    "debt": "net_debt",
    "facility": "net_debt",
}
ASSUMPTION_KIND = {
    "operations": "plan",
    "revenue": "plan",
    "cost_inflation": "plan",
    "working_capital": "observed",
    "capital_financing": "policy",
    "workforce": "plan",
    "capex": "plan",
}


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def is_percent(unit: str | None) -> bool:
    return (unit or "").strip() == "%"


def _register(tenant_id: str) -> dict[tuple[str, str], dict[str, Any]]:
    return {
        (r["driver_id"], r["entity_id"]): r
        for r in store.q(
            "SELECT * FROM fpa_driver WHERE tenant_id=%s AND status='active'",
            (tenant_id,),
        )
    }


def definition(
    reg: dict[tuple[str, str], dict[str, Any]],
    driver_id: str,
    entity_id: str | None,
    ccy: str,
) -> dict[str, Any] | None:
    """The register row for (driver, entity), else its '*' row, else the engine-only definition, else None."""
    r = reg.get((driver_id, entity_id or "*")) or reg.get((driver_id, "*"))
    if r is None and entity_id is None:
        r = next((v for (d, _e), v in sorted(reg.items()) if d == driver_id), None)
    if r is not None:
        return {
            "name": r["name"],
            "unit": r["unit"],
            "min": r.get("min_value"),
            "max": r.get("max_value"),
            "section": r["section"],
            "source": r.get("source"),
            "owner_role": r.get("owner_role"),
            "exposure": r.get("exposure"),
            "registered": True,
        }
    e = ENGINE_ONLY.get(driver_id)
    if e is None:
        return None
    return {
        "name": e["name"],
        "unit": e["unit"].replace("{ccy}", ccy),
        "min": e.get("min"),
        "max": e.get("max"),
        "section": e["section"],
        "source": "engine input (workforce or capex plan of the baseline version)",
        "owner_role": None,
        "exposure": None,
        "registered": False,
    }


def _affects(driver_id: str) -> tuple[list[str], list[str]]:
    lines = S.line_dependencies().get(driver_id, [])
    metrics = sorted({LINE_METRIC[ln] for ln in lines if ln in LINE_METRIC})
    return lines, metrics


def catalog(
    tenant_id: str,
    s: sc.Scope,
    inp: S.ModelInput | None,
    allowed_entities: set[str] | None,
    ccy: str,
) -> list[dict[str, Any]]:
    """Every register driver and engine field, per entity, with its binding status. ``allowed_entities`` None = the
    whole group; values are shown only for entities in the reader's scope."""
    reg = _register(tenant_id)
    keys = set(reg)
    if inp is not None:
        for d in ENGINE_ONLY:
            for e in SC.driver_entities(inp, d):
                keys.add((d, e))
    out = []
    for driver_id, entity_id in sorted(keys):
        if (
            allowed_entities is not None
            and entity_id != "*"
            and entity_id not in allowed_entities
        ):
            continue
        df = definition(reg, driver_id, None if entity_id == "*" else entity_id, ccy)
        if df is None:
            continue
        carried = SC.driver_entities(inp, driver_id) if inp is not None else []
        if allowed_entities is not None:
            carried = [e for e in carried if e in allowed_entities]
        targets = (
            carried if entity_id == "*" else [e for e in carried if e == entity_id]
        )
        bound = driver_id in ENGINE_DRIVERS and bool(targets)
        lines, metrics = _affects(driver_id) if bound else ([], [])
        reason = None
        if not bound:
            reason = (
                "Register-only: the three-statement engine has no formula path from this driver to the "
                "statements, so it cannot move a simulated figure. Its effect reaches the plan only through "
                "the bound drivers (price, volume, cost share, opex) it informs."
                if driver_id not in ENGINE_DRIVERS
                else "The baseline version carries no values for this driver for this entity."
            )
        values: dict[str, float] = {}
        if bound and inp is not None and len(targets) == 1:
            values = {
                p: v
                for p in inp.periods
                if (v := SC._get(inp, targets[0], driver_id, p)) is not None
            }  # noqa: SLF001
        out.append(
            {
                "driver_ref": driver_id,
                "entity_id": None if entity_id == "*" else entity_id,
                "entities": targets,
                "business_name": df["name"],
                "physical_unit": df["unit"],
                "unit_kind": "percent" if is_percent(df["unit"]) else "absolute",
                "section": df["section"],
                "metric_refs": metrics,
                "affected_lines": lines,
                "source_ref": df["source"],
                "owner_role": df["owner_role"],
                "range": {"min": df["min"], "max": df["max"]},
                "periodicity": "monthly",
                "assumption_kind": ASSUMPTION_KIND.get(df["section"], "plan"),
                "binding_status": "BOUND" if bound else "UNBOUND",
                "unbound_reason": reason,
                "editable": bound and s.can("fpa:scenario:preview"),
                "sensitivity_enabled": bound,
                "methods": (
                    [m for m in METHODS if m != "ABS_CHANGE"]
                    if is_percent(df["unit"])
                    else [m for m in METHODS if m != "PP_CHANGE"]
                )
                if bound
                else [],
                "profiles": list(PROFILES) if bound else [],
                "effect_binding": (
                    {
                        "engine_driver": driver_id,
                        "engine_version": S.ENGINE_VERSION,
                        "timing": "from period_from to the end of the calculation window",
                        "transform": "replaces / scales / shifts the monthly input value; the engine "
                        "recomputes P&L, balance sheet and cash flow",
                    }
                    if bound
                    else None
                ),
                "baseline_values": values,
                "registered": df["registered"],
            }
        )
    return out


# ----------------------------------------------------------------------------------------------- adjustments

_KEYS = {
    "driver_ref",
    "entity_id",
    "period_from",
    "period_to",
    "method",
    "value",
    "unit",
    "profile",
    "reason",
}


def _finite(v: Any, what: str) -> float:
    if (
        isinstance(v, bool)
        or not isinstance(v, (int, float))
        or not math.isfinite(float(v))
    ):
        raise _err(422, "NONFINITE_VALUE", f"{what} must be a finite number.")
    return float(v)


def _target(method: str, base: float, value: float, factor: float = 1.0) -> float:
    if method == "SET_VALUE":
        return base + (value - base) * factor
    if method == "PCT_CHANGE":
        return base * (1.0 + value * factor / 100.0)
    return base + value * factor  # ABS_CHANGE, PP_CHANGE


def _check_unit(adj: dict[str, Any], df: dict[str, Any]) -> None:
    method, unit, du = adj["method"], adj.get("unit"), df["unit"]
    if method == "PP_CHANGE" and not is_percent(du):
        raise _err(
            422,
            "UNIT_MISMATCH",
            f"Percentage points apply to a percentage driver; {adj['driver_ref']} is "
            f"in {du}. Use ABS_CHANGE or PCT_CHANGE.",
            driver_ref=adj["driver_ref"],
        )
    if method == "ABS_CHANGE" and is_percent(du):
        raise _err(
            422,
            "UNIT_MISMATCH",
            f"{adj['driver_ref']} is a percentage: an absolute change is ambiguous. Use "
            "PP_CHANGE (percentage points) or PCT_CHANGE (relative %).",
            driver_ref=adj["driver_ref"],
        )
    if unit is None:
        return
    expected = {
        "SET_VALUE": du,
        "ABS_CHANGE": du,
        "PCT_CHANGE": "%",
        "PP_CHANGE": "pp",
    }[method]
    if unit.strip() != expected:
        raise _err(
            422,
            "UNIT_MISMATCH",
            f"{method} on {adj['driver_ref']} is in {expected}, not {unit}.",
            driver_ref=adj["driver_ref"],
            expected_unit=expected,
        )


def normalise(raw: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(raw) - _KEYS)
    if unknown:
        raise _err(
            422, "UNKNOWN_FIELD", f"Unknown adjustment fields: {', '.join(unknown)}."
        )
    method = str(raw.get("method") or "").upper()
    if method not in METHODS:
        raise _err(422, "UNKNOWN_METHOD", f"method is one of {', '.join(METHODS)}.")
    prof = raw.get("profile") or {"kind": "PERMANENT"}
    if (
        not isinstance(prof, dict)
        or str(prof.get("kind") or "").upper() not in PROFILES
    ):
        raise _err(
            422, "UNKNOWN_PROFILE", f"profile.kind is one of {', '.join(PROFILES)}."
        )
    prof = {**prof, "kind": str(prof["kind"]).upper()}
    out = {
        "driver_ref": str(raw.get("driver_ref") or ""),
        "entity_id": raw.get("entity_id") or None,
        "period_from": str(raw.get("period_from") or ""),
        "period_to": raw.get("period_to") or None,
        "method": method,
        "unit": raw.get("unit"),
        "profile": prof,
        "reason": str(raw.get("reason") or "").strip()[:500],
    }
    if prof["kind"] != "STEPPED":
        out["value"] = _finite(raw.get("value"), "value")
    if not out["driver_ref"]:
        raise _err(
            422, "UNKNOWN_DRIVER", "An adjustment needs a driver_ref from the catalog."
        )
    try:
        S.check_period(out["period_from"], "period_from")
        if out["period_to"]:
            S.check_period(out["period_to"], "period_to")
    except S.EngineInputError as exc:
        raise _err(422, "INVALID_PERIOD", str(exc)) from exc
    return out


def compile_adjustments(
    tenant_id: str,
    s: sc.Scope,
    inp: S.ModelInput,
    raw: list[dict[str, Any]],
    allowed_entities: set[str] | None,
    ccy: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], bool]:
    """Validate the adjustments against the pinned input and the reader's scope; return the ordered engine deltas,
    the normalised adjustments and whether any is group-wide. Every refusal is a typed error with the next action."""
    if len(raw or []) > 40:
        raise _err(422, "TOO_MANY_ADJUSTMENTS", "At most 40 adjustments per revision.")
    reg = _register(tenant_id)
    work = inp.copy()
    deltas: list[dict[str, Any]] = []
    norm: list[dict[str, Any]] = []
    group_wide = False
    bound_ids = sorted({d for d in ENGINE_DRIVERS if SC.driver_entities(inp, d)})
    for r in raw or []:
        a = normalise(r)
        did, eid = a["driver_ref"], a["entity_id"]
        df = definition(reg, did, eid, ccy) or definition(reg, did, None, ccy)
        if df is None:
            raise _err(
                422,
                "UNKNOWN_DRIVER",
                f"{did} is not in the driver catalog.",
                driver_ref=did,
            )
        if did not in ENGINE_DRIVERS:
            raise _err(
                422,
                "UNBOUND",
                f"{df['name']} ({did}) has no engine binding: a change to it cannot be "
                "simulated. Change a bound driver it informs instead, or ask the driver owner for a binding.",
                driver_ref=did,
                next_action="choose a BOUND driver",
                bound_drivers=bound_ids,
            )
        if eid is not None:
            if eid not in {e.entity_id for e in inp.entities}:
                raise _err(
                    422,
                    "UNKNOWN_ENTITY",
                    f"{eid} is not an entity of this baseline.",
                    entity_id=eid,
                )
            if allowed_entities is not None and eid not in allowed_entities:
                raise _err(
                    403,
                    "SCOPE_DENIED",
                    f"{eid} is outside your FP&A data scope.",
                    entity_id=eid,
                )
            targets = [eid] if eid in SC.driver_entities(inp, did) else []
        else:
            if allowed_entities is not None:
                raise _err(
                    403,
                    "GROUP_SCOPE_REQUIRED",
                    "A change for every entity (no entity_id) needs a group-wide "
                    "FP&A scope. Name one of your entities.",
                    driver_ref=did,
                )
            group_wide = True
            targets = SC.driver_entities(inp, did)
        if not targets:
            raise _err(
                422,
                "UNBOUND",
                f"The baseline carries no {did} values for {eid or 'any entity'}.",
                driver_ref=did,
                entity_id=eid,
                next_action="choose a BOUND driver for this entity",
            )
        if a["period_from"] <= inp.cutoff:
            raise _err(
                422,
                "CLOSED_PERIOD",
                f"{a['period_from']} is at or before the cutoff {inp.cutoff}: closed "
                "months are actuals and never change.",
                period=a["period_from"],
            )
        if a["period_from"] not in inp.periods:
            raise _err(
                422,
                "OUT_OF_HORIZON",
                f"{a['period_from']} is outside the calculation window "
                f"{inp.periods[0]}–{inp.periods[-1]}.",
                period=a["period_from"],
            )
        per = {e: definition(reg, did, e, ccy) or df for e in targets}
        units = sorted({x["unit"] for x in per.values()})
        if len(units) > 1 and a["method"] in ("SET_VALUE", "ABS_CHANGE"):
            raise _err(
                422,
                "UNIT_MISMATCH",
                f"{did} is in different units across entities ({', '.join(units)}): an "
                "absolute change needs one entity, or use PCT_CHANGE.",
                driver_ref=did,
            )
        for x in per.values():
            _check_unit(a, x)
        prof = a["profile"]
        months = [p for p in inp.periods if p >= a["period_from"]]
        native = prof["kind"] == "PERMANENT"
        targets_by: dict[tuple[str, str], float] = {}
        for e in targets:
            for i, p in enumerate(months):
                base = SC._get(work, e, did, p)  # noqa: SLF001
                if base is None:
                    if a["method"] == "SET_VALUE" and native:
                        continue
                    raise _err(
                        422,
                        "MISSING_INPUT",
                        f"{e}: {did} has no value for {p} to change.",
                        entity_id=e,
                        period=p,
                    )
                if prof["kind"] == "PERMANENT":
                    t = _target(a["method"], base, a["value"])
                elif prof["kind"] == "TEMPORARY":
                    end = a["period_to"] or ""
                    if not end or end < a["period_from"] or end not in inp.periods:
                        raise _err(
                            422,
                            "INVALID_PROFILE",
                            "A temporary change needs period_to inside the window, "
                            "on or after period_from.",
                        )
                    t = _target(a["method"], base, a["value"]) if p <= end else base
                elif prof["kind"] == "RAMP":
                    n = prof.get("ramp_months")
                    if (
                        isinstance(n, bool)
                        or not isinstance(n, int)
                        or not 1 <= n <= 24
                    ):
                        raise _err(
                            422,
                            "INVALID_PROFILE",
                            "A ramp needs ramp_months between 1 and 24.",
                        )
                    t = _target(a["method"], base, a["value"], min(1.0, (i + 1) / n))
                else:  # STEPPED: explicit (period -> value) steps, each holding until the next
                    steps = prof.get("steps") or []
                    if not steps or len(steps) > 24:
                        raise _err(
                            422,
                            "INVALID_PROFILE",
                            "A stepped change needs 1 to 24 steps.",
                        )
                    st = sorted(
                        (
                            (
                                str(x.get("period")),
                                _finite(x.get("value"), "step value"),
                            )
                            for x in steps
                        )
                    )
                    if st[0][0] != a["period_from"] or any(
                        q not in inp.periods for q, _ in st
                    ):
                        raise _err(
                            422,
                            "INVALID_PROFILE",
                            "Steps start at period_from and stay inside the window.",
                        )
                    val = [v for q, v in st if q <= p][-1]
                    t = _target(a["method"], base, val)
                if not math.isfinite(t):
                    raise _err(
                        422, "NONFINITE_VALUE", f"{did} would not be finite in {p}."
                    )
                lo, hi = per[e].get("min"), per[e].get("max")
                if (lo is not None and t < lo - 1e-9) or (
                    hi is not None and t > hi + 1e-9
                ):
                    raise _err(
                        422,
                        "OUT_OF_RANGE",
                        f"{did} would be {t:,.4g} {per[e]['unit']} for {e} in {p}, outside "
                        f"its valid range {lo if lo is not None else '−∞'}–{hi if hi is not None else '∞'}.",
                        driver_ref=did,
                        entity_id=e,
                        period=p,
                        value=t,
                        range={"min": lo, "max": hi},
                    )
                targets_by[(e, p)] = t
        if native:
            kind = {"SET_VALUE": "new_value", "PCT_CHANGE": "pct_change"}.get(
                a["method"], "abs_change"
            )
            step = [
                {
                    "driver_id": did,
                    "entity_id": eid,
                    "period_from": a["period_from"],
                    kind: a["value"],
                    "reason": a["reason"],
                }
            ]
        else:
            step = [
                {
                    "driver_id": did,
                    "entity_id": e,
                    "period_from": p,
                    "new_value": targets_by[(e, p)],
                    "reason": f"{a['reason']} [{prof['kind'].lower()} profile]".strip(),
                }
                for p in months
                for e in targets
                if (e, p) in targets_by
            ]
        try:
            work = SC.apply_deltas(work, step)
        except S.EngineInputError as exc:
            raise _err(
                422, getattr(exc, "code", "MISSING_INPUT") or "MISSING_INPUT", str(exc)
            ) from exc
        deltas += step
        norm.append(
            {
                **a,
                "binding": "BOUND",
                "physical_unit": units[0] if len(units) == 1 else units,
                "group_wide": eid is None,
            }
        )
    return deltas, norm, group_wide
