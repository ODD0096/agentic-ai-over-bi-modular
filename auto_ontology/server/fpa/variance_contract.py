"""One variance result for the Budgeting & FP&A cockpit (ROADMAP V3.1 M1 FF-V-04; variance review, "single
deterministic variance calculation contract").

The calculation lives in one place: the Performance & Variance dashboard's tiles (``fpa-performance.yaml``), read
through the pack engine (``packs.dashboards.dashboard``) exactly as the screen reads them, with the reader's access,
filters and period. This module computes nothing of its own: it names what each figure is — metric, unit, which
direction is favourable, scope, period, comparison and the plan version behind it, coverage, residual, checks and
evidence — so the dashboard, the Work widgets, the workspace evidence (WS4) and the agents read the same figures in
the same shape. A missing comparison stays missing (``variance: null`` with its coverage), never 0.

The four checks of the Upstream bridge follow the same rules as the screen (``frontend/components/packs/
varianceChecks.ts``); both are tested against one shared case file (``varianceChecks.cases.json``).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field

from auto_ontology.server import tenancy
from auto_ontology.server.packs import dashboards as D

DASH = "fpa-performance"
TILES = frozenset({"kpis", "tree", "investigation"})
CONTRACT = "fpa.variance/1"
TOL = 0.05  # USD m: the checks' tolerance, as on the screen

ComparisonKey = Literal["budget", "prior_year", "forecast"]
# the tree's comparison columns and how the contract names them
_CMP: dict[str, ComparisonKey] = {"vs_budget": "budget", "vs_prior": "prior_year", "vs_forecast": "forecast"}
_CMP_LABEL = {"budget": "Budget", "prior_year": "Prior year", "forecast": "Forecast"}
_NO = {"budget": "No budget", "prior_year": "No prior year", "forecast": "No forecast"}

VERSIONS_SQL = """
SELECT ver.bud AS bud_id, (SELECT version_name FROM plan_version WHERE version_id = ver.bud) AS bud_name,
       (SELECT status FROM plan_version WHERE version_id = ver.bud) AS bud_status,
       ver.le AS le_id, (SELECT version_name FROM plan_version WHERE version_id = ver.le) AS le_name,
       (SELECT status FROM plan_version WHERE version_id = ver.le) AS le_status,
       ver.laf AS laf_id, vname.laf AS laf_name, (SELECT status FROM plan_version WHERE version_id = ver.laf) AS laf_status
  FROM ver, vname
"""


class Version(BaseModel):
    id: str | None = None
    name: str | None = None
    status: str | None = None


class Comparison(BaseModel):
    key: ComparisonKey
    label: str
    version: Version | None = Field(default=None, description="the plan version compared with; none for the prior year")


class Coverage(BaseModel):
    lines: int | None = Field(description="the source lines behind the figure (GL account × cost centre)")
    missing: int = Field(description="lines without a row for this comparison")


class Variance(BaseModel):
    comparison: ComparisonKey
    variance: float | None = Field(description="actual − comparison, profit-signed; null when not available")
    coverage: Coverage
    text: str | None = Field(default=None, description="how a missing figure reads: 'No forecast', 'Partial · 6 of 8 lines'")


class Line(BaseModel):
    ref: str = Field(description="the row on the dashboard: fpa-performance#tree:<id>")
    id: str
    parent: str | None
    level: int = Field(description="0 entity · 1 cost centre or asset · 2 GL account")
    metric: str
    label: str
    unit: str
    favourable: Literal["up", "down"] = Field(description="the direction that is good news: every line is profit-signed")
    variances: list[Variance]


class Headline(BaseModel):
    ref: str
    label: str
    variance: float | None
    unit: str
    actual: float | None = None
    comparison: float | None = None
    scope: str


class Step(BaseModel):
    label: str
    value: float | None
    kind: Literal["start", "delta", "residual", "end"] = Field(description="residual: the rest no driver measures")


class Check(BaseModel):
    id: Literal["source", "ledger", "sum", "explained"]
    status: Literal["ok", "warn", "bad"]
    text: str


class Bridge(BaseModel):
    ref: str
    scope: str
    period: str
    unit: str
    steps: list[Step]
    residual: float | None = Field(description="'Unexplained': the part of the gap price, volume and lifting cost do not explain")
    materiality: float | None
    checks: list[Check]


class Evidence(BaseModel):
    dashboard: str
    tiles: list[str]
    data_version: str | None
    calculation: str = Field(description="a hash of the tiles' SQL: changes whenever a calculation changes")


class VarianceResult(BaseModel):
    contract: str = CONTRACT
    organisation: str
    period: dict[str, Any]
    filters: dict[str, str]
    sign: str = "actual − comparison; every line profit-signed, so a positive variance is favourable"
    comparisons: list[Comparison]
    headline: list[Headline]
    lines: list[Line]
    bridge: Bridge | None
    evidence: Evidence


# ----------------------------------------------------------------------------------------------- the checks


def _n(v: Any) -> float | None:
    return None if v is None or v == "" else float(v)


def _signed(v: float) -> str:
    return f"{'+' if v > 0 else '−' if v < 0 else ''}{abs(v):,.1f}"


def bridge_checks(rows: list[dict[str, Any]]) -> list[Check]:
    """The four checks of the Upstream bridge from the investigation tile's rows (the screen's rules, in the same words;
    ``varianceChecks.ts``). A missing input fails its check, never passes as 0."""
    def bridge(label: str) -> float | None:
        return next((_n(r.get("value")) for r in rows if r.get("part") == "bridge" and r.get("label") == label), None)

    def check(start: str) -> dict[str, Any] | None:
        return next((r for r in rows if r.get("part") == "check" and str(r.get("label", "")).startswith(start)), None)

    out: list[Check] = []
    f = check("Fields with") or {}
    n_y, n_f, left = _n(f.get("a")), _n(f.get("b")), f.get("kind") or ""
    if n_y is None or n_f is None:
        out.append(Check(id="source", status="bad", text="Field coverage not available"))
    elif n_f == 0:
        out.append(Check(id="source", status="bad", text="No Upstream field in the filter"))
    elif n_y < n_f:
        out.append(Check(id="source", status="bad", text=f"{n_y:g} of {n_f:g} fields · left out: {left or 'not named'}"))
    else:
        out.append(Check(id="source", status="ok", text=f"{n_y:g} of {n_f:g} fields complete"))

    led = check("Ledger") or {}
    l_a, l_b, act, bud = _n(led.get("a")), _n(led.get("b")), bridge("Actual"), bridge("Budget")
    if None in (l_a, l_b, act, bud):
        out.append(Check(id="ledger", status="bad", text="Ledger tie not available"))
    elif abs(act - l_a) < TOL and abs(bud - l_b) < TOL:  # type: ignore[operator]
        out.append(Check(id="ledger", status="ok", text="Ties to GL · difference 0.0 / 0.0"))
    else:
        out.append(Check(id="ledger", status="bad",
                         text=f"Off GL · actual {_signed(act - l_a)}, budget {_signed(bud - l_b)}"))  # type: ignore[operator]

    terms = ("Budget", "Price", "Volume", "Lifting cost", "Unexplained", "Actual")
    missing = [t for t in terms if bridge(t) is None]
    drivers = sum(bridge(d) or 0.0 for d in ("Price", "Volume", "Lifting cost"))
    other = bridge("Unexplained")
    if missing:
        out.append(Check(id="sum", status="bad", text=f"Bridge incomplete · {', '.join(missing).lower()} missing"))
    else:
        off = bud + drivers + other - act  # type: ignore[operator]
        out.append(Check(id="sum", status="ok", text="Bridge adds up") if abs(off) < TOL
                   else Check(id="sum", status="bad", text=f"Bridge off by {_signed(off)}"))

    mat = _n((check("Materiality") or {}).get("value"))
    if missing:
        out.append(Check(id="explained", status="bad", text="Explanation not available"))
    else:
        gap = act - bud  # type: ignore[operator]
        if abs(gap) < TOL:
            out.append(Check(id="explained", status="ok", text="No gap to explain"))
        elif mat is None:
            out.append(Check(id="explained", status="bad",
                             text=f"Drivers {_signed(drivers)} · unexplained {_signed(other)} · no materiality"))  # type: ignore[arg-type]
        elif abs(other) > mat:  # type: ignore[arg-type]
            out.append(Check(id="explained", status="warn",
                             text=f"Unexplained {_signed(other)} of the {_signed(gap)} gap · above materiality"))  # type: ignore[arg-type]
        else:
            out.append(Check(id="explained", status="ok",
                             text=f"Drivers {_signed(drivers)} · unexplained {_signed(other)}"))  # type: ignore[arg-type]
    return out


# ----------------------------------------------------------------------------------------------- the result


def _versions(tenant: tenancy.Tenant, uid: str | None, period: str, filters: dict[str, str]) -> dict[str, Any]:
    from modules._platform import registry  # noqa: PLC0415

    from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

    pack = D.pack_for(tenant)
    values = D.tile_values(tenant, pack, period, filters, uid)
    shared = registry.get("budgeting_fpa").shared_sql(tenant.tenant_id)
    rows = tenantdb.query(tenant.catalog_database, D.render(D.with_shared({"with": shared}, VERSIONS_SQL), values))
    return rows[0] if rows else {}


def _calculation(pack: dict[str, Any]) -> str:
    d = next((x for x in pack.get("dashboards", []) if x.get("id") == DASH), {})
    sql = {t["id"]: t.get("sql", "") for t in d.get("tiles", []) if t.get("id") in TILES}
    return hashlib.sha256(json.dumps(sql, sort_keys=True).encode()).hexdigest()[:12]


def _data_version(tenant: tenancy.Tenant) -> str | None:
    from auto_ontology.server import workspace  # noqa: PLC0415

    try:
        return str(workspace.data_version(tenant))
    except Exception:  # noqa: BLE001 — the version is evidence, not a figure: unknown is said as such
        return None


def _variance(r: dict[str, Any], col: str) -> Variance:
    key = _CMP[col]
    v = _n(r.get(col))
    lines = int(r["n_lines"]) if r.get("n_lines") is not None else None
    miss = int(r.get(f"miss_{col}") or 0)
    text = None
    if v is None:
        text = (f"Partial · {lines - miss} of {lines} lines" if lines and 0 < miss < lines else _NO[key])
    return Variance(comparison=key, variance=v, coverage=Coverage(lines=lines, missing=miss), text=text)


def result(tenant: tenancy.Tenant, uid: str | None, period: str | None = None,
           filters: dict[str, str] | None = None) -> VarianceResult:
    """The variance result of the Performance & Variance dashboard for this reader, period and filters."""
    filters = {k: v for k, v in (filters or {}).items() if v and v != "all"}
    pack = D.pack_for(tenant)
    period = period or D.default_period(pack)
    dash = D.dashboard(tenant, DASH, period, filters, uid, only=TILES)  # the reader's access: 404 when not open
    tiles = {t.get("id"): t for t in dash.get("tiles") or []}
    ver = _versions(tenant, uid, dash.get("period") or period, filters)
    comparisons = [
        Comparison(key="budget", label=_CMP_LABEL["budget"],
                   version=Version(id=ver.get("bud_id"), name=ver.get("bud_name"), status=ver.get("bud_status"))),
        Comparison(key="prior_year", label=_CMP_LABEL["prior_year"]),
        # the last approved forecast, never a working draft (owner decision 22 Nov 2026, VE-P1-01)
        Comparison(key="forecast", label=ver.get("laf_name") or _CMP_LABEL["forecast"],
                   version=Version(id=ver.get("laf_id"), name=ver.get("laf_name"), status=ver.get("laf_status"))),
    ]
    kpis = (tiles.get("kpis") or {}).get("rows") or []
    inv = (tiles.get("investigation") or {}).get("rows") or []
    # the last month's actual and budget of every segment in the filter: the investigation's scope row (the same SQL
    # as the KPI); the period KPI states only its variance
    group = next((r for r in inv if r.get("part") == "scope" and str(r.get("label", "")).startswith("All segments")), {})
    headline = []
    for label in ("Actual vs budget, last month", "Actual vs budget, period"):
        k = next((r for r in kpis if r.get("label") == label), None)
        if k is not None:
            last = "last month" in label
            headline.append(Headline(ref=f"{DASH}#kpis:{label}", label=label, variance=_n(k.get("value")),
                                     unit=str(k.get("unit") or "USD m"),
                                     actual=_n(group.get("a")) if last else None,
                                     comparison=_n(group.get("b")) if last else None,
                                     scope="every segment in the filter · EBITDA" + (" · the last closed month"
                                                                                    if last else "")))
    tree = (tiles.get("tree") or {}).get("rows") or []
    lines = [Line(ref=f"{DASH}#tree:{r['id']}", id=str(r["id"]), parent=r.get("parent"), level=int(r.get("level") or 0),
                  metric=str(r.get("metric")), label=str(r.get("label")), unit=str(r.get("unit") or ""),
                  favourable="up", variances=[_variance(r, c) for c in _CMP])
             for r in tree]
    steps = [Step(label=str(r["label"]), value=_n(r.get("value")), kind=r.get("kind"))
             for r in inv if r.get("part") == "bridge"]
    bridge = None
    if steps:
        mat = next((_n(r.get("value")) for r in inv if r.get("part") == "check"
                    and str(r.get("label", "")).startswith("Materiality")), None)
        bridge = Bridge(ref=f"{DASH}#investigation", scope="the Upstream segment's fields (a part of the group KPI)",
                        period="the last closed month", unit="USD m", steps=steps,
                        residual=next((s.value for s in steps if s.kind == "residual"), None),
                        materiality=mat, checks=bridge_checks(inv))
    w = dash.get("windows") or {}
    return VarianceResult(
        organisation=tenant.tenant_id,
        period={"key": dash.get("period") or period, "label": dash.get("period_label"), "from": w.get("cur_start"),
                "to": w.get("cur_end"), "as_of": w.get("asof")},
        filters={f["id"]: filters.get(f["id"], "all") for f in pack.get("filters", [])},
        comparisons=comparisons, headline=headline, lines=lines, bridge=bridge,
        evidence=Evidence(dashboard=DASH, tiles=sorted(TILES), data_version=_data_version(tenant),
                          calculation=_calculation(pack)),
    )


def facts(res: VarianceResult, limit: int = 6) -> list[str]:
    """Plain statements of the result, each citing its row (for agents and workspace evidence): the headline, the
    largest entity variances against the budget, and the Upstream bridge with its checks."""
    # the plan version and its status behind each comparison, said every time (business review FF-V-04: the forecast
    # may be a working draft, not an approved one)
    vers = "; ".join(f"{_CMP_LABEL[c.key].lower()}: {c.version.name or c.version.id} ({c.version.status or 'status unknown'})"
                     for c in res.comparisons if c.version)
    out = [f"Compared with {vers} [{DASH}#versions]"] if vers else []
    out += [f"{h.label}: {_signed(h.variance)} {h.unit} ({h.scope}) [{h.ref}]" for h in res.headline if h.variance is not None]
    ents = [ln for ln in res.lines if ln.level == 0 and ln.metric == "EBITDA"]
    for ln in sorted(ents, key=lambda x: -abs(x.variances[0].variance or 0))[:limit]:
        parts = []
        for v in ln.variances:
            label = _CMP_LABEL[v.comparison].lower() if v.comparison != "forecast" else "forecast"
            parts.append(f"vs {label} {_signed(v.variance)} {ln.unit}" if v.variance is not None else f"vs {label}: {v.text}")
        out.append(f"{ln.label} EBITDA, {res.period.get('label') or res.period['key']}: {', '.join(parts)} [{ln.ref}]")
    if res.bridge:
        b = res.bridge
        steps = ", ".join(f"{s.label} {_signed(s.value) if s.kind in ('delta', 'residual') else f'{s.value:,.1f}'}"
                          if s.value is not None else f"{s.label} n/a" for s in b.steps)
        out.append(f"Upstream bridge, {b.period}, {b.unit} ({b.scope}): {steps}. Checks: "
                   f"{'; '.join(c.text for c in b.checks)} [{b.ref}]")
    return out


def for_request(tenant: tenancy.Tenant, uid: str | None, period: str | None,
                filters: dict[str, str]) -> VarianceResult:
    try:
        return result(tenant, uid, period, filters)
    except HTTPException:
        raise
    except KeyError as exc:
        raise HTTPException(404, {"code": "NOT_FOUND", "message": "This organisation has no Performance & Variance "
                                                                  "dashboard."}) from exc
