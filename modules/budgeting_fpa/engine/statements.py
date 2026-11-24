"""Three-statement forward model: P&L, balance sheet, cash flow and workforce per entity and for the group.

DESIGN §5.1, ADR-FPA-006/-013, spec L3. Rules it keeps:

- Pure and deterministic: float64 arithmetic, no I/O; the same input gives the same result and the same hashes.
- Closed periods (<= cutoff) are history: echoed from the input, never recomputed (FIN-01).
- A missing required driver raises ``EngineInputError`` naming entity, driver and period: no silent zero (L3).
- The opening balance sheet must balance; every forward period ties out (``checks``) within 0.01 (ADR-FPA-013).
- Financing is the facility within its limit and the cash floor; a gap it cannot fund is ``unfunded_shortfall``
  (the month-end gap below the floor, a position reported again while it lasts), never plugged into cash (FIN-03).
- Ratios are recomputed from totals, never averaged over entities (L3).
- The group is the sum of the entities minus explicit, balanced elimination rules.

Sign conventions. P&L lines carry their effect on profit (income +, expense -), as the warehouse contract (§3), so
forward and actual months read the same way. Balance-sheet lines are positive on their normal side. Cash-flow gross
lines (``collections``, ``supplier_payments``, ``payroll_paid``, ``capex``, ``facility_draw`` ...) are positive
amounts; the net lines (``cfo``, ``cfi``, ``cff``, ``net_cash_movement``) are signed. Workforce cost lines are
positive amounts. Every ``*_pct`` value is a percentage (5 = 5 %); ``tax_rate`` and ``depreciation_rate_annual``
are fractions (0.25 = 25 %) and are refused outside [0, 1].

Calculation choices the model states rather than hides (DESIGN §5.1 unless noted):

- revenue = volume x price when an entity has both drivers, else its ``revenue`` driver;
- cogs = revenue x cogs_pct; other_opex = driver x inflation index, where the index compounds monthly by
  (1 + inflation_pct)^(1/12) from (and including) the first month ``inflation_pct`` is set;
- personnel = salary + benefits + bonus accrual, with salary = avg_fte x cost_per_fte_month; the bonus accrual is a
  monthly cost that builds ``accrued_payroll`` and is paid in cash, with the opening balance, in the calendar month
  ``bonus_payment_month`` (FIN-05);
- AR, inventory and AP follow the DSO / DIO / DPO bridges on actual calendar days;
- depreciation = (opening ppe + capex / 2) x rate / 12; interest on opening debt and opening facility;
- tax = max(0, monthly pbt) x tax_rate, paid in the month (no loss carry-forward, no tax payable line);
- other_assets and other_liabilities stay at their opening balances;
- the facility is one group facility of ``facility_limit`` shared by the entities: surplus entities repay first,
  then entities below their cash floor draw in input order from the remaining headroom;
- dividends (``dividend_schedule``: period -> amount) are paid by ``dividend_entity_id`` (default: the first
  entity, the group's parent).
"""

from __future__ import annotations

import calendar
import hashlib
import json
import math
import re
from collections import deque
from dataclasses import asdict, dataclass, field, fields, replace
from typing import Any

ENGINE_VERSION = "fpa-engine-1.0.0"
TOLERANCE = 0.01  # currency units per line (ADR-FPA-013)
FTE_TOLERANCE = 1e-6

# --------------------------------------------------------------------------- line catalogue

PL_LINES = ("revenue", "cogs", "personnel", "other_opex", "depreciation", "interest", "tax")
PL_SUBTOTALS = ("gross_profit", "ebitda", "ebit", "pbt", "net_profit")
RATIO_LINES = ("gross_margin_pct", "ebitda_margin_pct", "ebit_margin_pct", "net_margin_pct")
ASSET_LINES = ("cash", "ar", "inventory", "ppe", "other_assets")
LIABILITY_LINES = ("ap", "accrued_payroll", "debt", "facility", "other_liabilities")
EQUITY_LINES = ("equity",)
BS_LINES = ASSET_LINES + LIABILITY_LINES + EQUITY_LINES
CF_LINES = (
    "opening_cash", "collections", "supplier_payments", "payroll_paid", "other_opex_paid", "interest_paid",
    "tax_paid", "cfo", "capex", "cfi", "scheduled_repayment", "dividends", "cash_before_financing",
    "cash_pool", "facility_draw", "facility_repay", "unfunded_shortfall", "cff", "net_cash_movement", "closing_cash",
)
WORKFORCE_LINES = (
    "opening_fte", "hires", "exits", "transfers_in", "transfers_out", "closing_fte", "avg_fte",
    "salary_cost", "benefits_cost", "bonus_accrual", "bonus_paid", "personnel_cost",
)
MEMO_LINES = ("purchases", "inflation_index", "days_in_month", "cash_pool_balance", "cash_pool_elim")
ALL_LINES = PL_LINES + PL_SUBTOTALS + RATIO_LINES + BS_LINES + CF_LINES + WORKFORCE_LINES + MEMO_LINES

LINE_SECTIONS: dict[str, str] = {
    **{line: "pl" for line in PL_LINES + PL_SUBTOTALS},
    **{line: "ratio" for line in RATIO_LINES},
    **{line: "bs" for line in BS_LINES},
    **{line: "cf" for line in CF_LINES},
    **{line: "workforce" for line in WORKFORCE_LINES},
    **{line: "memo" for line in MEMO_LINES},
}
_EXPENSE_LINES = frozenset({"cogs", "personnel", "other_opex", "depreciation", "interest", "tax"})
_NON_ADDITIVE = frozenset(RATIO_LINES) | {"inflation_index", "days_in_month", "cash_pool_balance", "cash_pool_elim"}

# --------------------------------------------------------------------------- driver catalogue

REVENUE_DRIVERS = ("volume", "price", "revenue")
REQUIRED_DRIVERS = ("cogs_pct", "other_opex", "dso_days", "dio_days", "dpo_days")
OPTIONAL_DRIVERS = ("inflation_pct", "scheduled_repayment")
ENTITY_DRIVERS = REVENUE_DRIVERS + REQUIRED_DRIVERS + OPTIONAL_DRIVERS
WORKFORCE_FIELDS = ("hires", "exits", "transfers_in", "transfers_out", "cost_per_fte_month", "benefits_pct",
                    "bonus_pct")
WORKFORCE_DRIVERS = WORKFORCE_FIELDS  # the workforce fields a scenario delta may change
CAPEX_DRIVER = "capex"
_NON_NEGATIVE_DRIVERS = frozenset({"dso_days", "dio_days", "dpo_days", "other_opex", "scheduled_repayment"})
_NON_NEGATIVE_WORKFORCE = frozenset({"hires", "exits", "transfers_in", "transfers_out", "cost_per_fte_month"})

# Engine settings in a fixture's `policies` object that belong to other parts of the module (budget control).
NON_ENGINE_POLICY_KEYS = frozenset({"materiality_pct", "materiality_abs", "pr_reserves_budget"})

# What each line is computed from, within the period or from the previous period's balance ("driver:" = an input).
_LINE_INPUTS: dict[str, tuple[str, ...]] = {
    "revenue": ("driver:volume", "driver:price", "driver:revenue"),
    "cogs": ("revenue", "driver:cogs_pct"),
    "gross_profit": ("revenue", "cogs"),
    "inflation_index": ("driver:inflation_pct",),
    "other_opex": ("driver:other_opex", "inflation_index"),
    "opening_fte": ("closing_fte",),
    "hires": ("driver:hires",),
    "exits": ("driver:exits",),
    "transfers_in": ("driver:transfers_in",),
    "transfers_out": ("driver:transfers_out",),
    "closing_fte": ("opening_fte", "hires", "exits", "transfers_in", "transfers_out"),
    "avg_fte": ("opening_fte", "closing_fte"),
    "salary_cost": ("avg_fte", "driver:cost_per_fte_month"),
    "benefits_cost": ("salary_cost", "driver:benefits_pct"),
    "bonus_accrual": ("salary_cost", "driver:bonus_pct"),
    "bonus_paid": ("accrued_payroll", "bonus_accrual"),
    "personnel_cost": ("salary_cost", "benefits_cost", "bonus_accrual"),
    "personnel": ("personnel_cost",),
    "ebitda": ("gross_profit", "personnel", "other_opex"),
    "capex": ("driver:capex",),
    "depreciation": ("ppe", "capex"),
    "ebit": ("ebitda", "depreciation"),
    "interest": ("debt", "facility"),
    "pbt": ("ebit", "interest"),
    "tax": ("pbt",),
    "net_profit": ("pbt", "tax"),
    "gross_margin_pct": ("gross_profit", "revenue"),
    "ebitda_margin_pct": ("ebitda", "revenue"),
    "ebit_margin_pct": ("ebit", "revenue"),
    "net_margin_pct": ("net_profit", "revenue"),
    "ar": ("revenue", "driver:dso_days"),
    "collections": ("ar", "revenue"),
    "inventory": ("cogs", "driver:dio_days"),
    "purchases": ("inventory", "cogs"),
    "ap": ("purchases", "driver:dpo_days"),
    "supplier_payments": ("ap", "purchases"),
    "accrued_payroll": ("bonus_accrual", "bonus_paid"),
    "payroll_paid": ("salary_cost", "benefits_cost", "bonus_paid"),
    "other_opex_paid": ("other_opex",),
    "interest_paid": ("interest",),
    "tax_paid": ("tax",),
    "cfo": ("collections", "supplier_payments", "payroll_paid", "other_opex_paid", "interest_paid", "tax_paid"),
    "cfi": ("capex",),
    "scheduled_repayment": ("driver:scheduled_repayment",),
    "opening_cash": ("closing_cash",),
    "cash_before_financing": ("opening_cash", "cfo", "cfi", "scheduled_repayment", "dividends"),
    "facility_repay": ("cash_before_financing",),
    "facility_draw": ("cash_before_financing",),
    "cash_pool": ("cash_before_financing",),
    "unfunded_shortfall": ("cash_before_financing", "cash_pool", "facility_draw"),
    "cff": ("facility_draw", "facility_repay", "scheduled_repayment", "dividends"),
    "net_cash_movement": ("cfo", "cfi", "cff"),
    "closing_cash": ("cash_before_financing", "cash_pool", "facility_draw", "facility_repay"),
    "cash": ("closing_cash",),
    "ppe": ("capex", "depreciation"),
    "debt": ("scheduled_repayment",),
    "facility": ("facility_draw", "facility_repay"),
    "equity": ("net_profit", "dividends"),
}

# --------------------------------------------------------------------------- errors


class EngineInputError(ValueError):
    """An input the engine cannot compute from. The message names what is missing or wrong.

    ``code`` is the API error code: ``MISSING_INPUT`` for an absent value, ``INVALID_INPUT`` for a wrong one,
    ``CLOSED_PERIOD`` for a change at or before the cutoff, ``STALE_VERSION`` for a branch on another base.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "INVALID_INPUT",
        entity_id: str | None = None,
        driver_id: str | None = None,
        period: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.entity_id = entity_id
        self.driver_id = driver_id
        self.period = period

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": str(self), "entity_id": self.entity_id,
                "driver_id": self.driver_id, "period": self.period}


def _missing(entity_id: str, driver_id: str, period: str, what: str = "driver") -> EngineInputError:
    return EngineInputError(
        f"entity {entity_id}: {what} '{driver_id}' has no value for {period}",
        code="MISSING_INPUT", entity_id=entity_id, driver_id=driver_id, period=period,
    )


def _num(value: Any, what: str) -> float:
    """A finite float, or a clear error (booleans and text are not numbers here)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineInputError(f"{what} must be a number, got {value!r}")
    out = float(value)
    if not math.isfinite(out):
        raise EngineInputError(f"{what} must be finite, got {value!r}")
    return out


# --------------------------------------------------------------------------- periods

_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def check_period(period: Any, what: str = "period") -> str:
    """Return ``period`` when it is a ``YYYY-MM`` text, else raise."""
    if not isinstance(period, str) or not _PERIOD.match(period):
        raise EngineInputError(f"{what} must be YYYY-MM, got {period!r}")
    return period


def add_months(period: str, months: int) -> str:
    """The period ``months`` after ``period`` (negative goes back)."""
    check_period(period)
    index = int(period[:4]) * 12 + int(period[5:]) - 1 + months
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def forward_periods(cutoff: str, n: int = 12) -> list[str]:
    """The ``n`` months after the cutoff."""
    return [add_months(cutoff, i + 1) for i in range(n)]


def days_in_month(period: str) -> int:
    """Actual calendar days of the month."""
    check_period(period)
    return calendar.monthrange(int(period[:4]), int(period[5:]))[1]


# --------------------------------------------------------------------------- hashing


def canonical(obj: Any) -> Any:
    """A JSON-ready copy with sorted-key semantics: numbers as floats rounded to 6 dp, tuples as lists."""
    if isinstance(obj, bool) or obj is None or isinstance(obj, str):
        return obj
    if isinstance(obj, (int, float)):
        value = round(float(obj), 6)
        if not math.isfinite(value):
            raise EngineInputError(f"cannot hash a non-finite number {obj!r}")
        return value + 0.0  # -0.0 -> 0.0
    if isinstance(obj, dict):
        return {str(k): canonical(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [canonical(v) for v in obj]
    if hasattr(obj, "to_dict"):
        return canonical(obj.to_dict())
    raise EngineInputError(f"cannot hash a value of type {type(obj).__name__}")


def canonical_json(obj: Any) -> str:
    """Canonical JSON text: sorted keys, compact separators, floats rounded to 6 dp."""
    return json.dumps(canonical(obj), sort_keys=True, separators=(",", ":"), allow_nan=False)


def hash_obj(obj: Any) -> str:
    """sha256 hex of the canonical JSON of ``obj``."""
    return hashlib.sha256(canonical_json(obj).encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- inputs


@dataclass
class EntityBaseline:
    """One legal entity at the cutoff: opening balance sheet, closed-period actuals and forward drivers."""

    entity_id: str
    opening: dict[str, float]  # BS lines at the cutoff month end; must balance
    actuals: dict[str, dict[str, float]] = field(default_factory=dict)  # closed period -> line -> value
    drivers: dict[str, dict[str, float]] = field(default_factory=dict)  # driver_id -> forward period -> value

    def to_dict(self) -> dict[str, Any]:
        return {"entity_id": self.entity_id, "opening": dict(self.opening),
                "actuals": {p: dict(v) for p, v in self.actuals.items()},
                "drivers": {d: dict(v) for d, v in self.drivers.items()}}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EntityBaseline:
        eid = str(data.get("entity_id") or "")
        if not eid:
            raise EngineInputError("an entity needs an entity_id", code="MISSING_INPUT")
        return cls(
            entity_id=eid,
            opening={k: _num(v, f"entity {eid}: opening {k}") for k, v in (data.get("opening") or {}).items()},
            actuals={check_period(p, f"entity {eid}: actual period"):
                     {k: _num(v, f"entity {eid}: actual {k} {p}") for k, v in lines.items()}
                     for p, lines in (data.get("actuals") or {}).items()},
            drivers={d: {check_period(p, f"entity {eid}: driver {d} period"): _num(v, f"entity {eid}: {d} {p}")
                         for p, v in series.items()}
                     for d, series in (data.get("drivers") or {}).items()},
        )


@dataclass
class Policies:
    """Accounting and treasury policies. ``*_pct`` are percentages; ``tax_rate`` and the depreciation rate are
    fractions. ``entity_cash_floor``, ``dividend_entity_id`` and ``max_net_debt_to_ebitda`` are optional
    additions to DESIGN §5.1 (per-entity floors, the paying entity, the leverage limit for previews)."""

    cash_floor: float
    facility_limit: float
    facility_rate_pct: float
    debt_rate_pct: float
    tax_rate: float
    depreciation_rate_annual: float
    auto_repay_facility: bool = True
    bonus_payment_month: int = 3
    dividend_schedule: dict[str, float] = field(default_factory=dict)  # period -> amount
    entity_cash_floor: dict[str, float] = field(default_factory=dict)  # entity_id -> floor (else cash_floor)
    dividend_entity_id: str | None = None
    max_net_debt_to_ebitda: float | None = None
    # a group cash pool (zero-balancing): every other entity's cash above its floor goes to this entity each month and
    # a deficit is funded from it, as intercompany balances (other_assets / other_liabilities) eliminated in the group
    cash_pool_entity_id: str | None = None

    def floor_for(self, entity_id: str) -> float:
        """With a cash pool the group floor sits with the pool entity and the others keep their own floor (default
        0: their surplus is swept to the pool); without one every entity keeps ``cash_floor``."""
        if self.cash_pool_entity_id and entity_id != self.cash_pool_entity_id:
            return float(self.entity_cash_floor.get(entity_id, 0.0))
        return float(self.entity_cash_floor.get(entity_id, self.cash_floor))

    def to_dict(self) -> dict[str, Any]:
        out = asdict(self)
        out["dividend_schedule"] = dict(self.dividend_schedule)
        out["entity_cash_floor"] = dict(self.entity_cash_floor)
        return out

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Policies:
        known = {f.name for f in fields(cls)}
        unknown = sorted(set(data) - known - NON_ENGINE_POLICY_KEYS)
        if unknown:
            raise EngineInputError(f"unknown policy keys: {', '.join(unknown)}")
        required = ("cash_floor", "facility_limit", "facility_rate_pct", "debt_rate_pct", "tax_rate",
                    "depreciation_rate_annual")
        missing = [k for k in required if data.get(k) is None]
        if missing:
            raise EngineInputError(f"policies missing: {', '.join(missing)}", code="MISSING_INPUT")
        kwargs: dict[str, Any] = {k: _num(data[k], f"policy {k}") for k in required}
        if "auto_repay_facility" in data:
            if not isinstance(data["auto_repay_facility"], bool):
                raise EngineInputError("policy auto_repay_facility must be true or false")
            kwargs["auto_repay_facility"] = data["auto_repay_facility"]
        if data.get("bonus_payment_month") is not None:
            kwargs["bonus_payment_month"] = int(_num(data["bonus_payment_month"], "policy bonus_payment_month"))
        kwargs["dividend_schedule"] = {check_period(p, "dividend period"): _num(v, f"dividend {p}")
                                       for p, v in (data.get("dividend_schedule") or {}).items()}
        kwargs["entity_cash_floor"] = {str(e): _num(v, f"cash floor {e}")
                                       for e, v in (data.get("entity_cash_floor") or {}).items()}
        if data.get("dividend_entity_id") is not None:
            kwargs["dividend_entity_id"] = str(data["dividend_entity_id"])
        if data.get("max_net_debt_to_ebitda") is not None:
            kwargs["max_net_debt_to_ebitda"] = _num(data["max_net_debt_to_ebitda"], "policy max_net_debt_to_ebitda")
        if data.get("cash_pool_entity_id") is not None:
            kwargs["cash_pool_entity_id"] = str(data["cash_pool_entity_id"])
        return cls(**kwargs)


@dataclass
class ModelInput:
    """Everything one run needs. ``periods`` defaults to the 12 months after the cutoff.

    ``workforce``: entity -> forward period -> {opening_fte (first period), hires, exits, transfers_in,
    transfers_out, cost_per_fte_month, benefits_pct, bonus_pct}. ``capex``: entity -> period -> additions (sparse:
    no row is no addition). ``eliminations``: balanced intercompany rules, see ``validate_elimination``.
    """

    cutoff: str
    periods: list[str]
    entities: list[EntityBaseline]
    policies: Policies
    workforce: dict[str, dict[str, dict[str, float]]] = field(default_factory=dict)
    capex: dict[str, dict[str, float]] = field(default_factory=dict)
    eliminations: list[dict[str, Any]] = field(default_factory=list)
    # with a cash pool: each other entity's opening net receivable from the pool (part of its other_assets); the pool
    # entity's opening payable to them (part of its other_liabilities) is their sum
    pool_opening: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.periods:
            self.periods = forward_periods(check_period(self.cutoff, "cutoff"))

    def entity(self, entity_id: str) -> EntityBaseline:
        for ent in self.entities:
            if ent.entity_id == entity_id:
                return ent
        raise EngineInputError(f"unknown entity {entity_id}", entity_id=entity_id)

    def copy(self) -> ModelInput:
        """An independent copy (no nested dict is shared with this input)."""
        return ModelInput(
            cutoff=self.cutoff,
            periods=list(self.periods),
            entities=[EntityBaseline(e.entity_id, dict(e.opening), {p: dict(v) for p, v in e.actuals.items()},
                                     {d: dict(v) for d, v in e.drivers.items()}) for e in self.entities],
            policies=replace(self.policies, dividend_schedule=dict(self.policies.dividend_schedule),
                             entity_cash_floor=dict(self.policies.entity_cash_floor)),
            workforce={e: {p: dict(r) for p, r in rows.items()} for e, rows in self.workforce.items()},
            capex={e: dict(v) for e, v in self.capex.items()},
            eliminations=json.loads(json.dumps(self.eliminations)),
            pool_opening=dict(self.pool_opening),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "cutoff": self.cutoff,
            "periods": list(self.periods),
            "entities": [e.to_dict() for e in self.entities],
            "policies": self.policies.to_dict(),
            "workforce": {e: {p: dict(r) for p, r in rows.items()} for e, rows in self.workforce.items()},
            "capex": {e: dict(v) for e, v in self.capex.items()},
            "eliminations": json.loads(json.dumps(self.eliminations)),
            "pool_opening": dict(self.pool_opening),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelInput:
        if not data.get("cutoff"):
            raise EngineInputError("cutoff is required", code="MISSING_INPUT")
        if not data.get("entities"):
            raise EngineInputError("at least one entity is required", code="MISSING_INPUT")
        if data.get("policies") is None:
            raise EngineInputError("policies are required", code="MISSING_INPUT")
        return cls(
            cutoff=check_period(data["cutoff"], "cutoff"),
            periods=[check_period(p) for p in (data.get("periods") or [])],
            entities=[EntityBaseline.from_dict(e) for e in data["entities"]],
            policies=Policies.from_dict(data["policies"]),
            workforce={str(e): {check_period(p, f"workforce {e} period"):
                                {k: _num(v, f"workforce {e} {p} {k}") for k, v in row.items()}
                                for p, row in rows.items()}
                       for e, rows in (data.get("workforce") or {}).items()},
            capex={str(e): {check_period(p, f"capex {e} period"): _num(v, f"capex {e} {p}") for p, v in rows.items()}
                   for e, rows in (data.get("capex") or {}).items()},
            eliminations=list(data.get("eliminations") or []),
            pool_opening={str(e): _num(v, f"pool opening {e}") for e, v in (data.get("pool_opening") or {}).items()},
        )


def input_hash(inp: ModelInput) -> str:
    """sha256 of the canonical JSON of the input (sorted keys, floats rounded to 6 dp)."""
    return hash_obj(inp.to_dict())


# --------------------------------------------------------------------------- result

Lines = dict[str, dict[str, float | None]]  # line -> period -> value


@dataclass
class ModelResult:
    """Lines are ``line -> period -> value`` per entity and for the group (``LINE_SECTIONS`` says which statement
    each line belongs to). ``actuals`` echoes the closed periods (entity_id or "group" -> period -> line -> value;
    the group is the plain sum of the entities' accepted actuals)."""

    cutoff: str
    periods: list[str]
    entities: dict[str, Lines]
    group: Lines
    actuals: dict[str, dict[str, dict[str, float]]]
    checks: list[dict[str, Any]]
    input_hash: str
    engine_version: str = ENGINE_VERSION
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when every check passes."""
        return all(c["status"] == "PASS" for c in self.checks)

    def lines(self, entity_id: str | None = None) -> Lines:
        if entity_id is None:
            return self.group
        if entity_id not in self.entities:
            raise EngineInputError(f"unknown entity {entity_id}", entity_id=entity_id)
        return self.entities[entity_id]

    def value(self, line: str, period: str, entity_id: str | None = None) -> float | None:
        return self.lines(entity_id)[line][period]

    def series(self, line: str, entity_id: str | None = None) -> list[float | None]:
        rows = self.lines(entity_id)[line]
        return [rows[p] for p in self.periods]

    def check(self, control_id: str) -> dict[str, Any]:
        for c in self.checks:
            if c["control_id"] == control_id:
                return c
        raise KeyError(control_id)

    def kpi(self, name: str) -> float | None:
        return kpi_value(self.group, self.periods, name)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cutoff": self.cutoff, "periods": list(self.periods),
            "entities": {e: {ln: dict(v) for ln, v in lines.items()} for e, lines in self.entities.items()},
            "group": {ln: dict(v) for ln, v in self.group.items()},
            "actuals": {e: {p: dict(v) for p, v in rows.items()} for e, rows in self.actuals.items()},
            "checks": json.loads(json.dumps(self.checks)),
            "input_hash": self.input_hash, "engine_version": self.engine_version, "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ModelResult:
        return cls(
            cutoff=data["cutoff"], periods=list(data["periods"]),
            entities={e: {ln: dict(v) for ln, v in lines.items()} for e, lines in data["entities"].items()},
            group={ln: dict(v) for ln, v in data["group"].items()},
            actuals={e: {p: dict(v) for p, v in rows.items()} for e, rows in data.get("actuals", {}).items()},
            checks=list(data.get("checks", [])), input_hash=data["input_hash"],
            engine_version=data.get("engine_version", ENGINE_VERSION), warnings=list(data.get("warnings", [])),
        )


def result_hash(result: ModelResult) -> str:
    """sha256 of the canonical JSON of the result."""
    return hash_obj(result.to_dict())


# --------------------------------------------------------------------------- KPIs

KPI_NAMES = ("revenue_fy", "ebitda_fy", "net_profit_fy", "ebitda_margin_fy_pct", "closing_cash_end",
             "min_closing_cash", "facility_end", "unfunded_shortfall_peak")


def kpi_value(lines: Lines, periods: list[str], name: str) -> float | None:
    """A headline figure of one set of lines. ``*_fy`` = sum over the forward periods; ``*_end`` = the last
    forward period; ``min_closing_cash`` = lowest closing cash; ``ebitda_margin_fy_pct`` = ebitda_fy / revenue_fy
    (from totals); ``unfunded_shortfall_peak`` = the largest month-end gap below the floor that the facility
    could not fund (``unfunded_shortfall`` is a position at the month end, so it is not summed over months)."""
    def total(line: str) -> float:
        return float(sum(lines[line][p] or 0.0 for p in periods))

    if name == "revenue_fy":
        return total("revenue")
    if name == "ebitda_fy":
        return total("ebitda")
    if name == "net_profit_fy":
        return total("net_profit")
    if name == "ebitda_margin_fy_pct":
        revenue = total("revenue")
        return None if abs(revenue) < 1e-12 else total("ebitda") / revenue * 100.0
    if name == "closing_cash_end":
        return lines["closing_cash"][periods[-1]]
    if name == "min_closing_cash":
        return min(lines["closing_cash"][p] for p in periods)
    if name == "facility_end":
        return lines["facility"][periods[-1]]
    if name == "unfunded_shortfall_peak":
        return max(lines["unfunded_shortfall"][p] for p in periods)
    raise EngineInputError(f"unknown KPI {name!r}; known: {', '.join(KPI_NAMES)}")


# --------------------------------------------------------------------------- dependencies


def _dependents() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line, inputs in _LINE_INPUTS.items():
        for src in inputs:
            out.setdefault(src, []).append(line)
    for children in out.values():
        children.sort()
    return out


def line_dependencies() -> dict[str, list[str]]:
    """driver_id -> every output line it can move (same period or later via balances), sorted."""
    deps = _dependents()
    drivers = sorted({s for inputs in _LINE_INPUTS.values() for s in inputs if s.startswith("driver:")})
    out: dict[str, list[str]] = {}
    for node in drivers:
        seen: set[str] = set()
        queue = deque(deps.get(node, []))
        while queue:
            line = queue.popleft()
            if line in seen:
                continue
            seen.add(line)
            queue.extend(deps.get(line, []))
        out[node.removeprefix("driver:")] = sorted(seen)
    return out


def dependency_path(driver_id: str, target: str) -> list[str] | None:
    """The shortest chain of lines from a driver to a target line, e.g. dso_days -> ar -> collections -> cfo ->
    cash_before_financing -> closing_cash; None when the driver cannot move the target."""
    deps = _dependents()
    start = f"driver:{driver_id}"
    previous: dict[str, str] = {}
    queue = deque([start])
    seen = {start}
    while queue:
        node = queue.popleft()
        if node == target:
            path = [node]
            while path[-1] != start:
                path.append(previous[path[-1]])
            return [driver_id] + list(reversed(path[:-1]))
        for nxt in deps.get(node, []):
            if nxt not in seen:
                seen.add(nxt)
                previous[nxt] = node
                queue.append(nxt)
    return None


# --------------------------------------------------------------------------- validation

_ELIMINATION_LINES: dict[str, tuple[str, int]] = {  # line -> (section, side); each section must net to zero
    "revenue": ("pl", 1), "cogs": ("pl", -1), "personnel": ("pl", -1), "other_opex": ("pl", -1),
    "interest": ("pl", -1),
    "ar": ("bs", 1), "other_assets": ("bs", 1), "ap": ("bs", -1), "other_liabilities": ("bs", -1),
    "debt": ("bs", -1),
    "collections": ("cf", 1), "supplier_payments": ("cf", -1), "other_opex_paid": ("cf", -1),
    "interest_paid": ("cf", -1),
}


def validate_elimination(rule: dict[str, Any], inp: ModelInput) -> None:
    """An elimination rule: ``{"rule_id", "lines": [...], "amount": x}`` or ``{"rule_id", "lines": [...],
    "pct": p, "entity_id": e, "base_line": line}`` (pct % of that entity's line), optional ``"periods"``.
    The amount reduces each named line's size (income, balances and gross flows go down, expenses toward zero).
    Each statement section in a rule must balance (e.g. revenue with cogs, ar with ap, collections with
    supplier_payments), so an elimination never changes group profit, net assets or net cash flow on its own."""
    rid = rule.get("rule_id") or "?"
    lines = rule.get("lines")
    if not isinstance(lines, list) or not lines:
        raise EngineInputError(f"elimination {rid}: needs a non-empty list of lines")
    unknown = [ln for ln in lines if ln not in _ELIMINATION_LINES]
    if unknown:
        raise EngineInputError(f"elimination {rid}: lines {unknown} cannot be eliminated; "
                               f"allowed: {', '.join(sorted(_ELIMINATION_LINES))}")
    sides: dict[str, int] = {}
    for ln in lines:
        section, side = _ELIMINATION_LINES[ln]
        sides[section] = sides.get(section, 0) + side
    unbalanced = [s for s, total in sides.items() if total != 0]
    if unbalanced:
        raise EngineInputError(f"elimination {rid}: not balanced in {', '.join(unbalanced)} "
                               "(pair income with expense, assets with liabilities, inflows with outflows)")
    has_amount, has_pct = rule.get("amount") is not None, rule.get("pct") is not None
    if has_amount == has_pct:
        raise EngineInputError(f"elimination {rid}: give exactly one of amount or pct")
    if has_amount and _num(rule["amount"], f"elimination {rid} amount") < 0:
        raise EngineInputError(f"elimination {rid}: amount must be >= 0")
    if has_pct:
        _num(rule["pct"], f"elimination {rid} pct")
        inp.entity(str(rule.get("entity_id")))
        if rule.get("base_line") not in ALL_LINES:
            raise EngineInputError(f"elimination {rid}: base_line must be an output line")
    for p in rule.get("periods") or []:
        if p not in inp.periods:
            raise EngineInputError(f"elimination {rid}: period {p} is not a forward period")


def _validate(inp: ModelInput) -> list[str]:
    """Raise on any input the engine cannot compute from; return warnings for inputs it does not use."""
    warnings: list[str] = []
    check_period(inp.cutoff, "cutoff")
    if not inp.periods:
        raise EngineInputError("no forward periods")
    expected = add_months(inp.cutoff, 1)
    for p in inp.periods:
        if check_period(p) != expected:
            raise EngineInputError(f"forward periods must be consecutive months from {add_months(inp.cutoff, 1)}; "
                                   f"got {p} where {expected} was expected", period=p)
        expected = add_months(p, 1)
    if not inp.entities:
        raise EngineInputError("at least one entity is required", code="MISSING_INPUT")
    ids = [e.entity_id for e in inp.entities]
    if len(set(ids)) != len(ids):
        raise EngineInputError("entity ids must be unique")
    pol = inp.policies
    for name in ("tax_rate", "depreciation_rate_annual"):
        value = _num(getattr(pol, name), f"policy {name}")
        if not 0.0 <= value <= 1.0:
            raise EngineInputError(f"policy {name} is a fraction in [0, 1] (0.25 = 25 %), got {value}")
    for name in ("cash_floor", "facility_limit", "facility_rate_pct", "debt_rate_pct"):
        _num(getattr(pol, name), f"policy {name}")
    if pol.facility_limit < 0:
        raise EngineInputError("policy facility_limit must be >= 0")
    if not 1 <= int(pol.bonus_payment_month) <= 12:
        raise EngineInputError("policy bonus_payment_month must be a calendar month 1..12")
    if pol.cash_pool_entity_id is not None:
        if pol.cash_pool_entity_id not in ids:
            raise EngineInputError(f"cash_pool_entity_id {pol.cash_pool_entity_id} is not an entity")
        for e in inp.pool_opening:
            if e not in ids or e == pol.cash_pool_entity_id:
                raise EngineInputError(f"pool_opening names {e}: only the entities other than the pool entity")
    elif inp.pool_opening:
        raise EngineInputError("pool_opening needs a cash_pool_entity_id policy")
    payer = pol.dividend_entity_id or ids[0]
    if payer not in ids:
        raise EngineInputError(f"dividend_entity_id {payer} is not an entity")
    for p, amount in pol.dividend_schedule.items():
        check_period(p, "dividend period")
        if _num(amount, f"dividend {p}") < 0:
            raise EngineInputError(f"dividend {p} must be >= 0")
        if p not in inp.periods:
            warnings.append(f"dividend for {p} is outside the forward periods and is not modelled")
    for eid in pol.entity_cash_floor:
        if eid not in ids:
            raise EngineInputError(f"entity_cash_floor names unknown entity {eid}")
    for ent in inp.entities:
        _validate_entity(inp, ent, warnings)
    for eid in inp.workforce:
        if eid not in ids:
            raise EngineInputError(f"workforce names unknown entity {eid}")
    for eid, rows in inp.capex.items():
        if eid not in ids:
            raise EngineInputError(f"capex names unknown entity {eid}")
        for p, amount in rows.items():
            if _num(amount, f"capex {eid} {p}") < 0:
                raise EngineInputError(f"entity {eid}: capex must be >= 0 in {p}", entity_id=eid,
                                       driver_id=CAPEX_DRIVER, period=p)
    for rule in inp.eliminations:
        validate_elimination(rule, inp)
    return warnings


def _validate_entity(inp: ModelInput, ent: EntityBaseline, warnings: list[str]) -> None:
    eid = ent.entity_id
    missing = [ln for ln in BS_LINES if ln not in ent.opening]
    if missing:
        raise EngineInputError(f"entity {eid}: opening balance sheet misses {', '.join(missing)}",
                               code="MISSING_INPUT", entity_id=eid)
    assets = sum(ent.opening[ln] for ln in ASSET_LINES)
    claims = sum(ent.opening[ln] for ln in LIABILITY_LINES + EQUITY_LINES)
    if abs(assets - claims) > TOLERANCE:
        raise EngineInputError(f"entity {eid}: opening balance sheet does not balance "
                               f"(assets {assets:.2f} vs liabilities + equity {claims:.2f})", entity_id=eid)
    for p in ent.actuals:
        if check_period(p, f"entity {eid}: actual period") > inp.cutoff:
            raise EngineInputError(f"entity {eid}: actuals for {p} are after the cutoff {inp.cutoff}",
                                   entity_id=eid, period=p)
    for d, series in ent.drivers.items():
        if d not in ENTITY_DRIVERS:
            warnings.append(f"entity {eid}: driver '{d}' is not used by the engine")
        for p in series:
            if check_period(p, f"entity {eid}: {d} period") <= inp.cutoff:
                raise EngineInputError(f"entity {eid}: driver '{d}' has a value for closed period {p}",
                                       code="CLOSED_PERIOD", entity_id=eid, driver_id=d, period=p)
    if eid not in inp.workforce:
        raise EngineInputError(f"entity {eid}: no workforce plan (give zero rows for an entity without staff)",
                               code="MISSING_INPUT", entity_id=eid, driver_id="workforce")


# --------------------------------------------------------------------------- the model


class _State:
    """An entity's balances carried from one month to the next."""

    def __init__(self, ent: EntityBaseline) -> None:
        self.bs = {ln: float(ent.opening[ln]) for ln in BS_LINES}
        self.fte: float | None = None
        self.inflation_index = 1.0
        # with a cash pool, an entity other than the pool's: its signed net receivable from the pool and the balance
        # sheet side it sits on (other_assets when it opened as a receivable, other_liabilities as a payable)
        self.pool_balance = 0.0
        self.pool_side = "other_assets"


def _driver(ent: EntityBaseline, driver_id: str, period: str) -> float:
    series = ent.drivers.get(driver_id)
    if series is None or period not in series:
        raise _missing(ent.entity_id, driver_id, period)
    value = _num(series[period], f"entity {ent.entity_id}: {driver_id} {period}")
    if driver_id in _NON_NEGATIVE_DRIVERS and value < 0:
        raise EngineInputError(f"entity {ent.entity_id}: {driver_id} must be >= 0 in {period}",
                               entity_id=ent.entity_id, driver_id=driver_id, period=period)
    return value


def _revenue(ent: EntityBaseline, period: str) -> float:
    if "volume" in ent.drivers and "price" in ent.drivers:
        return _driver(ent, "volume", period) * _driver(ent, "price", period)
    if "revenue" in ent.drivers:
        return _driver(ent, "revenue", period)
    raise EngineInputError(f"entity {ent.entity_id}: no revenue driver (volume and price, or revenue) for {period}",
                           code="MISSING_INPUT", entity_id=ent.entity_id, driver_id="revenue", period=period)


def _inflation_rate(ent: EntityBaseline, period: str) -> float | None:
    """The annual rate for the month, or None before the first month it is set."""
    series = ent.drivers.get("inflation_pct")
    if not series or period < min(series):
        return None
    return _driver(ent, "inflation_pct", period)


def _workforce(inp: ModelInput, eid: str, period: str, st: _State, issues: list[tuple[str, str, float]],
               first: bool) -> dict[str, float]:
    row = inp.workforce[eid].get(period)
    if row is None:
        raise _missing(eid, "workforce", period, "plan")
    values: dict[str, float] = {}
    for name in WORKFORCE_FIELDS:
        if name not in row:
            raise _missing(eid, name, period, "workforce field")
        values[name] = _num(row[name], f"workforce {eid} {period} {name}")
        if name in _NON_NEGATIVE_WORKFORCE and values[name] < 0:
            raise EngineInputError(f"entity {eid}: {name} must be >= 0 in {period}",
                                   entity_id=eid, driver_id=name, period=period)
    if first:
        if "opening_fte" not in row:
            raise _missing(eid, "opening_fte", period, "workforce field")
        opening = _num(row["opening_fte"], f"workforce {eid} {period} opening_fte")
    else:
        opening = float(st.fte)  # next opening = previous closing
        if "opening_fte" in row and abs(float(row["opening_fte"]) - opening) > FTE_TOLERANCE:
            issues.append((eid, period, float(row["opening_fte"]) - opening))
    closing = opening + values["hires"] - values["exits"] + values["transfers_in"] - values["transfers_out"]
    if closing < -FTE_TOLERANCE:
        raise EngineInputError(f"entity {eid}: closing FTE would be {closing:.2f} in {period}",
                               entity_id=eid, driver_id="exits", period=period)
    avg = (opening + closing) / 2.0
    salary = avg * values["cost_per_fte_month"]
    benefits = salary * values["benefits_pct"] / 100.0
    bonus_accrual = salary * values["bonus_pct"] / 100.0
    accrued = st.bs["accrued_payroll"]
    pays_bonus = int(period[5:]) == int(inp.policies.bonus_payment_month)
    bonus_paid = accrued + bonus_accrual if pays_bonus else 0.0
    st.fte = closing
    return {
        "opening_fte": opening, "hires": values["hires"], "exits": values["exits"],
        "transfers_in": values["transfers_in"], "transfers_out": values["transfers_out"],
        "closing_fte": closing, "avg_fte": avg, "salary_cost": salary, "benefits_cost": benefits,
        "bonus_accrual": bonus_accrual, "bonus_paid": bonus_paid,
        "personnel_cost": salary + benefits + bonus_accrual,
        "accrued_payroll": accrued + bonus_accrual - bonus_paid,
    }


def _scheduled_repayment(ent: EntityBaseline, period: str, debt: float) -> float:
    if "scheduled_repayment" not in ent.drivers:
        return 0.0  # no amortisation schedule: term debt stays outstanding over the horizon
    amount = _driver(ent, "scheduled_repayment", period)
    if amount > debt + TOLERANCE:
        raise EngineInputError(f"entity {ent.entity_id}: scheduled_repayment {amount:.2f} exceeds debt "
                               f"{debt:.2f} in {period}", entity_id=ent.entity_id,
                               driver_id="scheduled_repayment", period=period)
    return amount


def _operate(inp: ModelInput, ent: EntityBaseline, st: _State, period: str,
             issues: list[tuple[str, str, float]], first: bool) -> dict[str, float]:
    """Everything of one entity-month up to cash before financing (positive magnitudes, signed in `_record`)."""
    pol = inp.policies
    eid = ent.entity_id
    bs = st.bs
    days = days_in_month(period)
    revenue = _revenue(ent, period)
    cogs = revenue * _driver(ent, "cogs_pct", period) / 100.0
    rate = _inflation_rate(ent, period)
    if rate is not None:
        st.inflation_index *= (1.0 + rate / 100.0) ** (1.0 / 12.0)
    opex = _driver(ent, "other_opex", period) * st.inflation_index
    wf = _workforce(inp, eid, period, st, issues, first)
    capex = float(inp.capex.get(eid, {}).get(period, 0.0))
    depreciation = (bs["ppe"] + capex / 2.0) * pol.depreciation_rate_annual / 12.0
    interest = bs["debt"] * pol.debt_rate_pct / 1200.0 + bs["facility"] * pol.facility_rate_pct / 1200.0
    ebitda = revenue - cogs - wf["personnel_cost"] - opex
    pbt = ebitda - depreciation - interest
    tax = max(0.0, pbt) * pol.tax_rate
    ar = revenue * _driver(ent, "dso_days", period) / days
    inventory = cogs * _driver(ent, "dio_days", period) / days
    purchases = inventory - bs["inventory"] + cogs
    ap = purchases * _driver(ent, "dpo_days", period) / days
    collections = bs["ar"] + revenue - ar
    supplier_payments = bs["ap"] + purchases - ap
    payroll_paid = wf["salary_cost"] + wf["benefits_cost"] + wf["bonus_paid"]
    cfo = collections - supplier_payments - payroll_paid - opex - interest - tax
    scheduled = _scheduled_repayment(ent, period, bs["debt"])
    payer = pol.dividend_entity_id or inp.entities[0].entity_id
    dividends = float(pol.dividend_schedule.get(period, 0.0)) if eid == payer else 0.0
    return {
        **wf,
        "revenue": revenue, "cogs": cogs, "other_opex": opex, "depreciation": depreciation, "interest": interest,
        "tax": tax, "ebitda": ebitda, "pbt": pbt, "net_profit": pbt - tax,
        "ar": ar, "inventory": inventory, "purchases": purchases, "ap": ap,
        "collections": collections, "supplier_payments": supplier_payments, "payroll_paid": payroll_paid,
        "cfo": cfo, "capex": capex, "scheduled_repayment": scheduled, "dividends": dividends,
        "opening_cash": bs["cash"],
        "cash_before_financing": bs["cash"] + cfo - capex - scheduled - dividends,
        "inflation_index": st.inflation_index, "days_in_month": float(days),
    }


def _finance(pol: Policies, order: list[str], states: dict[str, _State], ops: dict[str, dict[str, float]]) -> None:
    """The cash pool first (others to their own floor, the rest to or from the pool entity), then repay from
    surpluses and draw for gaps in entity order within the shared limit; the rest is shortfall (never plugged)."""
    pool = pol.cash_pool_entity_id
    for eid in order:
        ops[eid]["cash_pool"] = 0.0
    if pool:
        swept = 0.0
        for eid in order:
            if eid == pool:
                continue
            sweep = ops[eid]["cash_before_financing"] - pol.floor_for(eid)
            ops[eid]["cash_pool"] = -sweep
            ops[eid]["pool_sweep"] = sweep
            swept += sweep
        ops[pool]["cash_pool"] = swept
    for eid in order:
        op, floor = ops[eid], pol.floor_for(eid)
        surplus = op["cash_before_financing"] + op["cash_pool"] - floor
        repay = min(states[eid].bs["facility"], surplus) if pol.auto_repay_facility and surplus > 0 else 0.0
        op["facility_repay"] = max(0.0, repay)
    used = sum(states[eid].bs["facility"] - ops[eid]["facility_repay"] for eid in order)
    headroom = max(0.0, pol.facility_limit - used)
    for eid in order:
        op = ops[eid]
        available = op["cash_before_financing"] + op["cash_pool"]
        need = max(0.0, pol.floor_for(eid) - available)
        draw = min(need, headroom)
        headroom -= draw
        op["facility_draw"] = draw
        op["unfunded_shortfall"] = need - draw
        op["cff"] = op["cash_pool"] + draw - op["facility_repay"] - op["scheduled_repayment"] - op["dividends"]
        op["closing_cash"] = available + draw - op["facility_repay"]


def _close(st: _State, op: dict[str, float], is_pool: bool = False) -> None:
    """Roll the balance sheet to the month end. Other assets and liabilities stay as opened, except the cash-pool
    balances: a sweep to the pool is a receivable from it (other_assets), on the pool entity a payable (other_liabilities)."""
    bs = st.bs
    if is_pool:
        # the pool's side of every sweep: payables to entities that hold a receivable, receivables from those that owe
        bs["other_liabilities"] += op.get("pool_liability_change", 0.0)
        bs["other_assets"] += op.get("pool_asset_change", 0.0)
    elif op.get("pool_sweep"):
        sweep = op["pool_sweep"]
        st.pool_balance += sweep
        if st.pool_side == "other_assets":
            bs["other_assets"] += sweep
        else:
            bs["other_liabilities"] -= sweep
    bs["cash"] = op["closing_cash"]
    bs["ar"] = op["ar"]
    bs["inventory"] = op["inventory"]
    bs["ppe"] = bs["ppe"] + op["capex"] - op["depreciation"]
    bs["ap"] = op["ap"]
    bs["accrued_payroll"] = op["accrued_payroll"]
    bs["debt"] = bs["debt"] - op["scheduled_repayment"]
    bs["facility"] = bs["facility"] + op["facility_draw"] - op["facility_repay"]
    bs["equity"] = bs["equity"] + op["net_profit"] - op["dividends"]


def _clean(value: float | None) -> float | None:
    return None if value is None else value + 0.0  # -0.0 -> 0.0


def _margin(numerator: float | None, revenue: float | None) -> float | None:
    if numerator is None or revenue is None or abs(revenue) < 1e-12:
        return None
    return numerator / revenue * 100.0


def _record(lines: Lines, period: str, op: dict[str, float], bs: dict[str, float]) -> None:
    """Write one entity-month in the published sign conventions."""
    signed = {
        "revenue": op["revenue"], "cogs": -op["cogs"], "personnel": -op["personnel_cost"],
        "other_opex": -op["other_opex"], "depreciation": -op["depreciation"], "interest": -op["interest"],
        "tax": -op["tax"],
    }
    values: dict[str, float | None] = dict(signed)
    _subtotals(values)
    values.update({ln: bs[ln] for ln in BS_LINES})
    values.update({ln: op[ln] for ln in WORKFORCE_LINES})
    values.update({
        "opening_cash": op["opening_cash"], "collections": op["collections"],
        "supplier_payments": op["supplier_payments"], "payroll_paid": op["payroll_paid"],
        "other_opex_paid": op["other_opex"], "interest_paid": op["interest"], "tax_paid": op["tax"],
        "cfo": op["cfo"], "capex": op["capex"], "cfi": -op["capex"],
        "scheduled_repayment": op["scheduled_repayment"], "dividends": op["dividends"],
        "cash_before_financing": op["cash_before_financing"], "facility_draw": op["facility_draw"],
        "facility_repay": op["facility_repay"], "unfunded_shortfall": op["unfunded_shortfall"], "cff": op["cff"],
        "cash_pool": op.get("cash_pool", 0.0), "cash_pool_balance": op.get("cash_pool_balance", 0.0),
        "cash_pool_elim": op.get("cash_pool_elim", 0.0),
        "net_cash_movement": op["cfo"] - op["capex"] + op["cff"], "closing_cash": op["closing_cash"],
        "purchases": op["purchases"], "inflation_index": op["inflation_index"],
        "days_in_month": op["days_in_month"],
    })
    for line, value in values.items():
        lines[line][period] = _clean(value)


def _subtotals(v: dict[str, float | None]) -> None:
    """P&L subtotals and margins from the signed P&L lines (margins from totals, never averaged)."""
    v["gross_profit"] = v["revenue"] + v["cogs"]
    v["ebitda"] = v["gross_profit"] + v["personnel"] + v["other_opex"]
    v["ebit"] = v["ebitda"] + v["depreciation"]
    v["pbt"] = v["ebit"] + v["interest"]
    v["net_profit"] = v["pbt"] + v["tax"]
    v["gross_margin_pct"] = _margin(v["gross_profit"], v["revenue"])
    v["ebitda_margin_pct"] = _margin(v["ebitda"], v["revenue"])
    v["ebit_margin_pct"] = _margin(v["ebit"], v["revenue"])
    v["net_margin_pct"] = _margin(v["net_profit"], v["revenue"])


def _group(inp: ModelInput, out: dict[str, Lines]) -> Lines:
    """Sum of the entities, minus the elimination rules, with subtotals, net flows and ratios recomputed."""
    order = [e.entity_id for e in inp.entities]
    group: Lines = {line: {} for line in ALL_LINES}
    for p in inp.periods:
        for line in ALL_LINES:
            if line not in _NON_ADDITIVE:
                group[line][p] = sum(out[eid][line][p] for eid in order)
        group["days_in_month"][p] = float(days_in_month(p))
        group["inflation_index"][p] = None  # an entity index; no group meaning
        group["cash_pool_balance"][p] = None
        if inp.policies.cash_pool_entity_id:
            # intercompany cash-pool balances (each entity's position and the pool's counterpart) leave the group
            elim = sum(out[eid]["cash_pool_elim"][p] or 0.0 for eid in order if eid != inp.policies.cash_pool_entity_id)
            group["other_assets"][p] -= elim
            group["other_liabilities"][p] -= elim
            group["cash_pool_elim"][p] = elim
        else:
            group["cash_pool_elim"][p] = None
    for rule in inp.eliminations:
        for p in rule.get("periods") or inp.periods:
            if rule.get("amount") is not None:
                amount = float(rule["amount"])
            else:
                amount = abs(out[str(rule["entity_id"])][rule["base_line"]][p] or 0.0) * float(rule["pct"]) / 100.0
            for line in rule["lines"]:
                sign = -1.0 if line in _EXPENSE_LINES else 1.0
                group[line][p] -= amount * sign
    for p in inp.periods:
        v = {line: group[line][p] for line in PL_LINES}
        _subtotals(v)
        g = {line: group[line][p] for line in CF_LINES}
        cfo = (g["collections"] - g["supplier_payments"] - g["payroll_paid"] - g["other_opex_paid"]
               - g["interest_paid"] - g["tax_paid"])
        cff = g["facility_draw"] - g["facility_repay"] - g["scheduled_repayment"] - g["dividends"]
        v.update({
            "cfo": cfo, "cfi": -g["capex"], "cff": cff, "net_cash_movement": cfo - g["capex"] + cff,
            "cash_before_financing": g["opening_cash"] + cfo - g["capex"] - g["scheduled_repayment"]
            - g["dividends"],
        })
        for line, value in v.items():
            group[line][p] = _clean(value)
    return group


# --------------------------------------------------------------------------- checks


def _check(control_id: str, diffs: list[tuple[str, str, float]], tolerance: float) -> dict[str, Any]:
    max_abs = max((abs(d) for _, _, d in diffs), default=0.0)
    where = [{"scope": s, "period": p, "diff": round(d, 6)} for s, p, d in diffs if abs(d) > tolerance]
    return {"control_id": control_id, "status": "FAIL" if where else "PASS", "max_abs_diff": round(max_abs, 6),
            "tolerance": tolerance, "where": where[:50]}


def _checks(inp: ModelInput, out: dict[str, Lines], group: Lines, actuals: dict[str, dict[str, dict[str, float]]],
            fte_issues: list[tuple[str, str, float]]) -> list[dict[str, Any]]:
    scopes = [(e.entity_id, out[e.entity_id], e.opening) for e in inp.entities]
    group_opening = {ln: sum(e.opening[ln] for e in inp.entities) for ln in BS_LINES}
    scopes.append(("group", group, group_opening))
    bs_diffs, cash_diffs, fte_diffs = [], [], list(fte_issues)
    for scope, lines, opening in scopes:
        previous_cash = opening["cash"]
        previous_fte: float | None = None
        for p in inp.periods:
            assets = sum(lines[ln][p] for ln in ASSET_LINES)
            claims = sum(lines[ln][p] for ln in LIABILITY_LINES + EQUITY_LINES)
            bs_diffs.append((scope, p, assets - claims))
            flows = lines["opening_cash"][p] + lines["cfo"][p] + lines["cfi"][p] + lines["cff"][p]
            cash_diffs.append((scope, p, lines["closing_cash"][p] - flows))
            cash_diffs.append((scope, p, lines["opening_cash"][p] - previous_cash))
            cash_diffs.append((scope, p, lines["cash"][p] - lines["closing_cash"][p]))
            previous_cash = lines["closing_cash"][p]
            moves = (lines["opening_fte"][p] + lines["hires"][p] - lines["exits"][p] + lines["transfers_in"][p]
                     - lines["transfers_out"][p])
            fte_diffs.append((scope, p, lines["closing_fte"][p] - moves))
            if previous_fte is not None:
                fte_diffs.append((scope, p, lines["opening_fte"][p] - previous_fte))
            previous_fte = lines["closing_fte"][p]
    closed_diffs: list[tuple[str, str, float]] = []
    for ent in inp.entities:
        echoed = actuals[ent.entity_id]
        for p, row in ent.actuals.items():
            for line, value in row.items():
                closed_diffs.append((ent.entity_id, p, echoed[p][line] - value))
    return [
        _check("bs_balances", bs_diffs, TOLERANCE),
        _check("cash_ties", cash_diffs, TOLERANCE),
        _check("fte_rollforward", fte_diffs, FTE_TOLERANCE),
        _check("no_closed_period_change", closed_diffs, 0.0),
    ]


def _actuals_echo(inp: ModelInput) -> dict[str, dict[str, dict[str, float]]]:
    echo = {e.entity_id: {p: dict(row) for p, row in sorted(e.actuals.items())} for e in inp.entities}
    group: dict[str, dict[str, float]] = {}
    for ent in inp.entities:
        for p, row in ent.actuals.items():
            target = group.setdefault(p, {})
            for line, value in row.items():
                target[line] = target.get(line, 0.0) + value
    echo["group"] = {p: group[p] for p in sorted(group)}
    return echo


def run(inp: ModelInput, *, compute_hash: bool = True) -> ModelResult:
    """Compute the forward three statements for every entity and the group, with tie-out checks.

    ``compute_hash=False`` skips the input hash (used inside simulation loops); the result then carries "".
    """
    warnings = _validate(inp)
    order = [e.entity_id for e in inp.entities]
    entities = {e.entity_id: e for e in inp.entities}
    states = {eid: _State(entities[eid]) for eid in order}
    pool = inp.policies.cash_pool_entity_id
    if pool:
        for eid in order:
            if eid != pool:
                states[eid].pool_balance = float(inp.pool_opening.get(eid, 0.0))
                states[eid].pool_side = "other_assets" if states[eid].pool_balance >= 0 else "other_liabilities"
    out: dict[str, Lines] = {eid: {line: {} for line in ALL_LINES} for eid in order}
    fte_issues: list[tuple[str, str, float]] = []
    for index, period in enumerate(inp.periods):
        ops = {eid: _operate(inp, entities[eid], states[eid], period, fte_issues, index == 0) for eid in order}
        _finance(inp.policies, order, states, ops)
        for eid in order:
            if pool and eid == pool:
                others = [x for x in order if x != pool]
                ops[eid]["pool_liability_change"] = sum(ops[x].get("pool_sweep", 0.0) for x in others
                                                        if states[x].pool_side == "other_assets")
                ops[eid]["pool_asset_change"] = -sum(ops[x].get("pool_sweep", 0.0) for x in others
                                                     if states[x].pool_side == "other_liabilities")
            _close(states[eid], ops[eid], is_pool=bool(pool) and eid == pool)
            if pool and eid != pool:
                st = states[eid]
                ops[eid]["cash_pool_balance"] = st.pool_balance
                # what the group eliminates on both sides: the receivable, or the payable (minus the signed balance)
                ops[eid]["cash_pool_elim"] = st.pool_balance if st.pool_side == "other_assets" else -st.pool_balance
            _record(out[eid], period, ops[eid], states[eid].bs)
    group = _group(inp, out)
    actuals = _actuals_echo(inp)
    return ModelResult(
        cutoff=inp.cutoff, periods=list(inp.periods), entities=out, group=group, actuals=actuals,
        checks=_checks(inp, out, group, actuals, fte_issues),
        input_hash=input_hash(inp) if compute_hash else "", warnings=warnings,
    )
