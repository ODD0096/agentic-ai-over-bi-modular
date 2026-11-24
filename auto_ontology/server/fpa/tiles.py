"""Budgeting & FP&A dashboards in the platform's dashboard engine (packs/dashboards.py, ``provider`` dashboards).

The module's dashboards are served like every other organisation's dashboards: the same catalog, switcher, KPI strip,
interactive charts and ✦ Analyse pop-up. Their tiles are not SQL. They are read from the FP&A views the API serves
(the planning engine, the budget store, the control position, the variance view, the peer benchmark) within the
reader's FP&A data scope. Nothing is computed here except a stated difference of two rows (a gap, a variance), which
the tile names.

The module's own tools (the budget table, the scenario builder, transfers, variance explanations, peer review) stay
under the tiles on the same page (frontend/components/fpa/Workbench.tsx).
"""

from __future__ import annotations

import calendar
import hashlib
import logging
import re
from typing import Any, Callable

from . import control, data, model, overview, peers, plans, scenarios, store, variance
from . import scope as sc

log = logging.getLogger(__name__)

MODULE = "budgeting_fpa"
SYMBOL = {"EUR": "€", "USD": "$", "GBP": "£", "AED": "AED ", "SAR": "SAR ", "QAR": "QAR ", "KWD": "KWD "}
SYSTEM = "system:dashboards"

# The dashboards in the order the switcher shows them. ``key`` is the FP&A dashboard whose audience and settings
# decide who sees it (overview.allowed); the overview is seen by anyone who sees one of the others.
DASHBOARDS: list[dict[str, Any]] = [
    {"id": "planning", "key": "planning", "title": "Planning",
     "question": "Where will the year land against budget, and what moves it?"},
    {"id": "budget-control", "key": "budget_control", "title": "Budget Control",
     "question": "How much budget is still available after actuals and commitments?"},
    {"id": "actuals-variance", "key": "actuals_variance", "title": "Actuals & Variance",
     "question": "Which material variances are open, and what explains them?"},
    {"id": "peer-benchmarking", "key": "peer_benchmarking", "title": "Peer Benchmarking",
     "question": "How do we compare with peers on reported KPIs?"},
]
BY_ID = {d["id"]: d for d in DASHBOARDS}

# the tiles of each dashboard (id, type, title): the catalog, the AI refresh and the Analyse pop-up know them by id
TILES: dict[str, list[tuple[str, str, str]]] = {
    "fpa-overview": [("kpis", "kpis", "Headline figures"),
                     ("revenue_path", "line", "Revenue: actual, forecast and budget"),
                     ("ebitda_by_unit", "columns", "EBITDA by business unit"),
                     ("budget_use", "donut", "Where the budget stands"),
                     ("available_by_unit", "bars", "Budget still available by business unit")],
    "planning": [("kpis", "kpis", "Headline figures"),
                 ("revenue_path", "line", "Revenue: actual, forecast and budget"),
                 ("ebitda_path", "line", "EBITDA: actual and forecast"),
                 ("cash_path", "line", "Closing cash against the minimum cash policy"),
                 ("target_gaps", "columns", "Budget proposal by business unit"),
                 ("scenario_ebitda", "bars", "EBITDA over the next 12 months, each saved scenario")],
    "budget-control": [("kpis", "kpis", "Headline figures"),
                       ("budget_use", "donut", "Where the budget stands"),
                       ("available_by_unit", "bars", "Budget still available by business unit"),
                       ("utilisation", "bars", "Budget used by budget code"),
                       ("exceptions", "table", "Budget codes that need attention")],
    "actuals-variance": [("kpis", "kpis", "Headline figures"),
                         ("revenue_months", "line", "Revenue by month: actual, budget and last year"),
                         ("ebitda_months", "line", "EBITDA by month: actual and budget"),
                         ("ebitda_bridge", "waterfall", "EBITDA: from budget to actual"),
                         ("ebitda_by_unit", "columns", "EBITDA by business unit"),
                         ("open_cases", "table", "Open material variances")],
    "peer-benchmarking": [("kpis", "kpis", "Headline figures"),
                          ("vs_median", "bars", "Our KPIs against the peer median"),
                          ("kpi_table", "table", "KPIs, the peer median and our rank")],
}

SOURCES = {
    "plan": [{"table": "fpa_plan", "label": "Plan versions"}, {"table": "fpa_plan_line", "label": "Budget lines"}],
    "engine": [{"table": "fpa_engine", "label": "Planning engine (3-statement forecast)"}],
    "actuals": [{"table": "pl_actual", "label": "Closed actuals"}],
    "control": [{"table": "budget_control", "label": "Budget, actuals and open commitments"}],
    "variance": [{"table": "fpa_variance_case", "label": "Variance cases"}],
    "peers": [{"table": "fpa_peer_fact", "label": "Peer filings (SEC EDGAR)"}],
    "scenarios": [{"table": "fpa_scenario", "label": "Saved scenarios"}],
}

# The periods each dashboard offers: values the dashboard engine knows (packs/dashboards.PERIODS), each a window of
# closed months ending at the last closed month (the fiscal year is the calendar year, as in the variance view).
# A dashboard that is forward-looking or a point-in-time position by nature keeps the one window it has.
_FLOW = [{"value": "month", "label": "Month"}, {"value": "qtd", "label": "Quarter to date"},
         {"value": "ytd", "label": "Year to date"}, {"value": "year", "label": "Last 12 months"}]
PERIODS: dict[str, list[dict[str, str]]] = {
    "fpa-overview": _FLOW,
    "actuals-variance": _FLOW,
    # budget control is a fiscal-year position: a window across two fiscal years has no single budget
    "budget-control": _FLOW[:3],
    # the working forecast's twelve months after the last closed month
    "planning": [{"value": "next12", "label": "Next 12 months"}],
    # the peer filings of the latest fiscal year with enough filings
    "peer-benchmarking": [{"value": "fy", "label": "Latest filed year"}],
}
DEFAULT_PERIOD = {"planning": "next12", "peer-benchmarking": "fy"}  # the others open on year to date
# how a KPI label names the window ("EBITDA, year to date"); the exact months are on its comparison or sub-line
WINDOW_NAME = {"month": "last closed month", "qtd": "quarter to date", "ytd": "year to date", "year": "last 12 months"}
INDEPENDENT = "independent of the period"


# ----------------------------------------------------------------------------------------------- the pack


def _month_end(period: str) -> str:
    y, m = int(period[:4]), int(period[5:7])
    return f"{period[:7]}-{calendar.monthrange(y, m)[1]:02d}"


def currency(tenant_id: str) -> dict[str, str]:
    try:
        code = (data.company(tenant_id).get("reporting_currency") or "").upper()
    except data.NeedsSetup:
        code = ""
    code = code or (sc.tenant_of(tenant_id).reporting_currency or "USD").upper()
    return {"code": code, "symbol": SYMBOL.get(code, f"{code} ")}


def pack(tenant: Any) -> dict[str, Any] | None:
    """The module's part of the organisation's dashboard pack: its dashboards (tiles named, rows read per reader),
    the as-of date (the last closed month) and the currency. None when the organisation has not bound its data."""
    tid = tenant.tenant_id
    try:
        cut = data.cutoff(tid)
    except data.NeedsSetup:
        return None
    if not cut:
        return None
    t = sc.tenant_of(tid)
    seen: dict[str, dict[str, str]] = {}
    for d in DASHBOARDS:
        for p in PERIODS[d["id"]]:
            seen.setdefault(p["value"], p)
    return {
        "asof": _month_end(cut),
        # every period one of the dashboards offers; each dashboard lists its own (``periods``) and opens on its own
        "periods": list(seen.values()),
        "default_period": "ytd",
        "currency": currency(tid),
        "filters": _filters(tid),
        "notice": t.data_banner if t.synthetic else None,
        "dashboards": [{"id": d["id"], "title": d["title"], "question": d["question"], "module": MODULE,
                        "provider": "fpa", "periods": PERIODS[d["id"]],
                        "default_period": DEFAULT_PERIOD.get(d["id"], "ytd"), "currency": currency(tid),
                        "notice": "Synthetic data" if t.synthetic else None,
                        "tiles": [{"id": i, "type": ty, "title": ti} for i, ty, ti in TILES[d["id"]]]}
                       for d in DASHBOARDS],
    }


def _filters(tenant_id: str) -> list[dict[str, Any]]:
    """The dashboards' filters: a legal entity and a business unit (each narrows every tile to that part of the
    reader's own data scope; never wider than it)."""
    h = data.hierarchy(tenant_id)
    return [{"id": "entity", "label": "Entity", "all_label": "All entities",
             "options": [{"value": e, "label": v.get("entity_name") or e} for e, v in sorted(h["entities"].items())]},
            {"id": "unit", "label": "Business unit", "all_label": "All business units",
             "options": [{"value": b, "label": v.get("bu_name") or b} for b, v in sorted(h["bus"].items())]}]


def _narrow(s: sc.Scope, values: dict[str, Any]) -> sc.Scope:
    """The reader's scope narrowed by the chosen entity or business unit (a choice outside it sees nothing)."""
    ent, unit = values.get("entity", "all"), values.get("unit", "all")
    if ent in (None, "all") and unit in (None, "all"):
        return s
    h = data.hierarchy(s.tenant_id)
    if unit not in (None, "all"):
        ok = s.allows(bu_id=unit, h=h)
        return sc.Scope(s.tenant_id, s.user_id, s.perms, s.roles, bus={unit} if ok else set())
    ok = s.allows(entity_id=ent, h=h)
    return sc.Scope(s.tenant_id, s.user_id, s.perms, s.roles, entities={ent} if ok else set())


def _scope(tenant_id: str, uid: str | None) -> sc.Scope:
    """The reader's FP&A scope; the background AI refresh (no reader) reads at group level, and its analyses are
    stored under the group-scope key only (see scope_key), so a narrower reader never sees them."""
    if not uid or uid == SYSTEM:
        return sc.Scope(tenant_id, SYSTEM, {"fpa:read"}, set(), all=True)
    return sc.of(tenant_id, uid)


def scope_key(tenant: Any, uid: str | None) -> str:
    """A short key for the reader's data scope: "all" for group scope, else a hash of what they may see. Stored AI
    analyses of these dashboards carry it, so an analysis written for one scope is never shown to another."""
    s = _scope(tenant.tenant_id, uid)
    if s.all:
        return "all"
    raw = "|".join([*sorted(f"e:{x}" for x in s.entities), *sorted(f"b:{x}" for x in s.bus),
                    *sorted(f"c:{x}" for x in s.cost_centers)])
    return hashlib.sha256(raw.encode()).hexdigest()[:12]


def visible(tenant: Any, uid: str | None, dash_id: str) -> bool:
    d = BY_ID.get(dash_id)
    if d is None:
        return False
    if not uid:
        return True
    try:
        s = sc.of(tenant.tenant_id, uid)
        if "fpa:read" not in s.perms or s.empty:
            return False
        mine = overview.allowed(tenant.tenant_id, s)
    except Exception:  # noqa: BLE001 — a dashboard whose access cannot be read is not shown
        log.warning("FP&A dashboard access could not be read for %s", dash_id, exc_info=True)
        return False
    return bool(mine) if d["key"] is None else d["key"] in mine


# ----------------------------------------------------------------------------------------------- tile helpers


def _x(period: str) -> str:
    return f"{period[:7]}-01"


def _kpi(label: str, value: Any, fmt: str = "money", *, prev: Any = None, how: str = "", better: str = "up",
         metric: str | None = None, sub: str | None = None) -> dict[str, Any]:
    """A headline figure: its value, what it is compared with (prev, read "vs … budget"), or one short sub-line."""
    return {"label": label, "value": value, "prev": prev, "format": fmt, "how": how, "better": better,
            "metric_id": metric, "vs": how if prev is not None else None, "sub": sub}


def _tile(dash_id: str, tile_id: str, rows: list[dict[str, Any]], sources: str | list[str], **kw: Any) -> dict[str, Any]:
    ty, title = next((ty, ti) for i, ty, ti in TILES[dash_id] if i == tile_id)
    keys = [sources] if isinstance(sources, str) else sources
    labels = [x for k in keys for x in SOURCES.get(k, [])]
    out = {"id": tile_id, "type": ty, "title": title, "format": "money", "rows": rows,
           "sources": [x["table"] for x in labels], "source_labels": labels}
    if ty == "table":
        out["span"] = 2  # a table needs room to be read without scrolling
    out.update(kw)
    # columns draw heights, not signs: a negative value (a loss, an overspend) is drawn as bars around zero instead
    if out["type"] == "columns" and any((r.get("value") or 0) < 0 for r in rows):
        out["type"] = "bars"
    return out


def _err(dash_id: str, tile_id: str, msg: str) -> dict[str, Any]:
    """A tile with nothing to draw yet, and why (shown quietly on the tile; never a made-up zero)."""
    t = _tile(dash_id, tile_id, [], [])
    t["empty"] = msg
    return t


def _series_rows(series: dict[str, dict[str, float | None]]) -> list[dict[str, Any]]:
    """{series: {period: value}} → line rows {x, series, value}, skipping missing months (never drawn as zero)."""
    return [{"x": _x(p), "series": name, "value": round(float(v), 2)}
            for name, by in series.items() for p, v in sorted(by.items()) if v is not None]


def _line(res_lines: list[dict[str, Any]], line: str) -> dict[str, Any] | None:
    return next((x for x in res_lines if x["line"] == line), None)


# ----------------------------------------------------------------------------------------------- the window


def _shift(period: str, n: int) -> str:
    """The month n months after (negative: before) a 'YYYY-MM' period."""
    k = int(period[:4]) * 12 + int(period[5:7]) - 1 + n
    return f"{k // 12}-{k % 12 + 1:02d}"


def _span(months: list[str]) -> str:
    """'Oct 2026', 'Jan – Oct 2026' or 'Nov 2025 – Oct 2026' for a run of months."""
    if not months:
        return ""
    a, b = months[0], months[-1]
    if a == b:
        return _month_label(a)
    if a[:4] == b[:4]:
        return f"{calendar.month_abbr[int(a[5:7])]} – {_month_label(b)}"
    return f"{_month_label(a)} – {_month_label(b)}"


def window(period: str, cut: str) -> dict[str, Any]:
    """The months of a period, ending at the last closed month (``next12``: the twelve months after it), and how the
    window reads on a screen ("Oct 2026", "Q4 2026 to date", "Jan – Oct 2026", "Nov 2025 – Oct 2026")."""
    y, m = int(cut[:4]), int(cut[5:7])
    if period == "month":
        months = [cut]
    elif period == "qtd":
        months = [f"{y}-{i:02d}" for i in range(3 * ((m - 1) // 3) + 1, m + 1)]
    elif period == "year":
        months = [_shift(cut, -n) for n in range(11, -1, -1)]
    elif period == "next12":
        months = [_shift(cut, n) for n in range(1, 13)]
    else:  # ytd: the fiscal year's closed months
        months = [f"{y}-{i:02d}" for i in range(1, m + 1)]
    label = f"Q{(m - 1) // 3 + 1} {y} to date" if period == "qtd" else _span(months)
    return {"period": period, "months": months, "label": label, "name": WINDOW_NAME.get(period, label),
            "dates": {"cur_start": f"{months[0]}-01", "cur_end": _month_end(months[-1]), "asof": _month_end(cut)}}


# ----------------------------------------------------------------------------------------------- the readers
#
# Each reader returns its rows from one FP&A view; a view that needs data the organisation has not bound raises
# data.NeedsSetup, which becomes the tile's message instead of a made-up zero.


class _Views:
    """The FP&A views one dashboard needs, each read once per request."""

    def __init__(self, tenant_id: str, s: sc.Scope, w: dict[str, Any] | None = None) -> None:
        self.t, self.s = tenant_id, s
        self.w: dict[str, Any] = w or {}  # the chosen period's window (see window())
        self._memo: dict[str, Any] = {}

    def _get(self, k: str, fn: Callable[[], Any]) -> Any:
        if k not in self._memo:
            self._memo[k] = fn()
        return self._memo[k]

    def forecast(self) -> dict[str, Any] | None:
        def go() -> dict[str, Any] | None:
            pid = model.working_plan_id(self.t)
            if not pid or not self.s.all:  # the group statements need a group scope (as on the Forecast tab)
                return None
            inp, res = model.run(self.t, pid)
            plan = store.q("SELECT id, name, status FROM fpa_plan WHERE tenant_id=%s AND id=%s", (self.t, pid), one=True)
            return {"inp": inp, "kpis": model.kpis(res), "st": model.statements(res, None), "plan": plan}
        return self._get("forecast", go)

    def variance(self) -> dict[str, Any]:
        return self._get("variance", lambda: variance.view(self.t, self.s))

    def control(self) -> dict[str, Any]:
        return self._get("control", lambda: control.position(self.t, self.s))

    def budget(self) -> dict[str, Any]:
        return self._get("budget", lambda: plans.budget_view(self.t, self.s))

    def scenarios(self) -> dict[str, Any]:
        return self._get("scenarios", lambda: scenarios.scenarios_view(self.t, self.s))

    # the P&L rows a windowed figure sums: closed actuals and the approved budget of each fiscal year, in the reader's
    # scope, on the EBITDA lines the variance view uses (amounts are profit effects: EBITDA is their sum)

    def h(self) -> dict[str, Any]:
        return self._get("h", lambda: data.hierarchy(self.t))

    def actuals(self) -> list[dict[str, Any]]:
        return self._get("actuals", lambda: self.s.filter(
            [r for r in data.read(self.t, "pl_actual") if r["line"] in variance.LINES], self.h()))

    def closed(self) -> set[str]:
        """The months the warehouse holds actuals for (any scope): a month without them is never read as zero."""
        return self._get("closed", lambda: {str(r["period"]) for r in data.read(self.t, "pl_actual")})

    def budget_rows(self, fy: int) -> list[dict[str, Any]] | None:
        """The approved budget's lines of a fiscal year in the reader's scope; None when the year has none."""
        def go() -> list[dict[str, Any]] | None:
            plan = plans.budget_for_year(self.t, fy, ("approved", "published"))
            if not plan:
                return None
            return self.s.filter([r for r in plans.lines(self.t, plan["id"]) if r["line"] in variance.LINES], self.h())
        return self._get(f"budget:{fy}", go)


def _act(v: _Views, months: list[str], line: str | None = None, bu: str | None = None) -> float:
    ms = set(months)
    return sum(float(r["amount"]) for r in v.actuals()
               if r["period"] in ms and (line is None or r["line"] == line) and (bu is None or r["bu_id"] == bu))


def _no_budget(v: _Views, months: list[str]) -> list[str]:
    return [m for m in months if v.budget_rows(int(m[:4])) is None]


def _bud(v: _Views, months: list[str], line: str | None = None, bu: str | None = None) -> float | None:
    """The approved budget of these months; None when one of them has no approved budget (never a partial sum)."""
    if _no_budget(v, months):
        return None
    ms = set(months)
    return sum(float(r["amount"]) for fy in sorted({int(m[:4]) for m in months}) for r in v.budget_rows(fy) or []
               if str(r["period"]) in ms and (line is None or r["line"] == line) and (bu is None or r["bu_id"] == bu))


def _compare(v: _Views, w: dict[str, Any]) -> dict[str, Any]:
    """What a windowed figure is compared with: the approved budget of the same months; where one of them has no
    approved budget, the same months a year earlier (when their actuals are closed); else nothing, and why."""
    miss = _no_budget(v, w["months"])
    if not miss:
        return {"kind": "budget", "vs": f"budget, {w['label']}", "label": "budget"}
    ly = [_shift(m, -12) for m in w["months"]]
    if all(m in v.closed() for m in ly):
        return {"kind": "last_year", "months": ly, "vs": f"a year earlier, {_span(ly)}", "label": "a year earlier"}
    return {"kind": None, "why": f"no approved budget for {_span(miss)}"}


def _against(v: _Views, w: dict[str, Any], c: dict[str, Any], line: str | None = None,
             bu: str | None = None) -> float | None:
    if c["kind"] == "budget":
        return _bud(v, w["months"], line, bu)
    if c["kind"] == "last_year":
        return _act(v, c["months"], line, bu)
    return None


def _flow_kpi(v: _Views, w: dict[str, Any], what: str, metric: str, line: str | None) -> dict[str, Any]:
    """Revenue or EBITDA over the window's closed months, with its comparison; the window is on the label's
    comparison (or on the sub-line when there is nothing to compare with)."""
    c = _compare(v, w)
    prev = _against(v, w, c, line)
    label = f"{what}, {w['name']}"
    val = round(_act(v, w["months"], line), 2)
    if prev is None:
        return _kpi(label, val, metric=metric, sub=f"{w['label']} · {c['why']}")
    return _kpi(label, val, prev=round(prev, 2), how=c["vs"], metric=metric)


def _revenue_path(v: _Views, dash: str) -> dict[str, Any]:
    f = v.forecast()
    var = v.variance()
    series: dict[str, dict[str, float | None]] = {}
    if not var.get("needs"):
        rv = var["series"]["revenue"]
        series["Actual"] = dict(zip(rv["periods"], rv["actual"]))
        series["Budget"] = dict(zip(rv["periods"], rv["budget"]))
    if f:
        fl = _line(f["st"]["sections"]["pl"], "revenue") or {}
        series["Forecast"] = dict(fl.get("forecast") or {})
    if not series:
        return _err(dash, "revenue_path", "No closed actuals or working forecast in your scope yet.")
    name = f["plan"]["name"] if f and f.get("plan") else "the working forecast"
    return _tile(dash, "revenue_path", _series_rows(series), ["actuals", "plan", "engine"], span=2,
                 order=["Actual", "Forecast", "Budget"], dashed=["Forecast", "Budget"], x_type="month",
                 subtitle=f"Closed months, then {name}; budget is the approved budget of the year"
                          + (f" · {INDEPENDENT}." if len(PERIODS[dash]) > 1 else "."),
                 period_independent=len(PERIODS[dash]) > 1,
                 ask="Where will revenue land for the year against budget, and why?")


def _ebitda_by_unit(v: _Views, dash: str) -> dict[str, Any]:
    """EBITDA of each business unit over the window's closed months, against the same months' budget (or a year
    earlier where the window has a month without an approved budget)."""
    var = v.variance()
    if var.get("needs"):
        return _err(dash, "ebitda_by_unit", var["needs"])
    w = v.w
    c = _compare(v, w)
    ms = set(w["months"])
    names = {b: x.get("bu_name") or b for b, x in v.h()["bus"].items()}
    rows = []
    for bu in sorted({r["bu_id"] for r in v.actuals() if r["period"] in ms}):
        prev = _against(v, w, c, bu=bu)
        rows.append({"label": names.get(bu, bu), "value": round(_act(v, w["months"], bu=bu), 2),
                     **({"prev": round(prev, 2)} if prev is not None else {})})
    rows.sort(key=lambda r: -r["value"])
    if not rows:
        return _err(dash, "ebitda_by_unit", f"No closed actuals in your scope for {w['label']}.")
    against = f" · against {c['vs']}" if c["kind"] else f" · {c['why']}"
    return _tile(dash, "ebitda_by_unit", rows, ["actuals", "plan"], better="up",
                 prev_label=c.get("label") or None, subtitle=f"Actual, {w['label']}{against}",
                 ask="Which business units are furthest from their EBITDA budget, and why?")


def _budget_use(v: _Views, dash: str) -> dict[str, Any]:
    pos = v.control()
    if pos.get("needs"):
        return _err(dash, "budget_use", pos["needs"])
    t = {x["id"]: float(x["value"]) for x in pos["tiles"] if x.get("value") is not None}
    rows = [{"label": "Booked actuals", "value": round(t.get("booked_actuals", 0.0), 2)},
            {"label": "Open commitments", "value": round(t.get("open_commitments", 0.0), 2)},
            {"label": "Still available", "value": round(max(t.get("available", 0.0), 0.0), 2)}]
    return _tile(dash, "budget_use", rows, "control", center_label="approved budget",
                 subtitle=f"Approved budget FY{pos['fiscal_year']} incl. transfers · {INDEPENDENT}",
                 period_independent=True,
                 caption="Booked + committed + still available = the approved budget incl. transfers.",
                 ask="How much of the budget is used, committed and still free?")


def _available_by_unit(v: _Views, dash: str) -> dict[str, Any]:
    pos = v.control()
    if pos.get("needs"):
        return _err(dash, "available_by_unit", pos["needs"])
    by: dict[str, float] = {}
    for r in pos["rows"]:
        by[r["bu_name"]] = by.get(r["bu_name"], 0.0) + float(r["available"])
    rows = sorted(({"label": k, "value": round(x, 2)} for k, x in by.items()), key=lambda r: r["value"])
    return _tile(dash, "available_by_unit", rows, "control", better="up",
                 subtitle=f"FY{pos['fiscal_year']} budget incl. approved transfers, minus booked actuals and open "
                          f"commitments · {INDEPENDENT}.",
                 period_independent=True,
                 ask="Where is budget running out, and what is committed but not yet booked?")


def _overview(v: _Views) -> list[dict[str, Any]]:
    d = "fpa-overview"
    kp: list[dict[str, Any]] = []
    f = v.forecast()
    if f:
        kp.append(_kpi("Revenue, next 12 months", round(f["kpis"]["revenue_fy"], 2), metric="revenue_fy",
                       sub=f"{_months(f['inp'].periods)} · {INDEPENDENT}"))
        kp.append(_kpi("EBITDA, next 12 months", round(f["kpis"]["ebitda_fy"], 2), metric="ebitda_fy",
                       sub=f"{_months(f['inp'].periods)} · {INDEPENDENT}"))
    var = v.variance()
    if not var.get("needs"):
        kp.append(_flow_kpi(v, v.w, "EBITDA", "ebitda_period", None))
    pos = v.control()
    if not pos.get("needs"):
        t = {x["id"]: x for x in pos["tiles"]}
        kp.append(_kpi("Budget still available", round(float(t["available"]["value"]), 2), metric="available",
                       sub=f"FY{pos['fiscal_year']}, after actuals and commitments · {INDEPENDENT}"))
    return [_tile(d, "kpis", kp, ["engine", "actuals", "control"]), _revenue_path(v, d), _ebitda_by_unit(v, d),
            _budget_use(v, d), _available_by_unit(v, d)]


def _planning(v: _Views) -> list[dict[str, Any]]:
    d = "planning"
    out: list[dict[str, Any]] = []
    f = v.forecast()
    kp: list[dict[str, Any]] = []
    if f:
        k = f["kpis"]
        months = _months(f["inp"].periods)
        kp += [_kpi("Revenue, next 12 months", round(k["revenue_fy"], 2), metric="revenue_fy", sub=months),
               _kpi("EBITDA, next 12 months", round(k["ebitda_fy"], 2), metric="ebitda_fy", sub=months),
               _kpi("EBITDA margin", round(k["ebitda_margin_fy_pct"] / 100, 4), "pct", metric="ebitda_margin",
                    sub="of revenue, next 12 months"),
               _kpi("Lowest month-end cash", round(k["min_closing_cash"], 2), metric="min_cash",
                    sub="group, forecast months")]
    bv = v.budget()
    sub_t = next((t for t in bv.get("tiles", []) if t["id"] == "submitted_proposal"), None)
    if sub_t and sub_t.get("value") is not None and sub_t.get("units_total") and len(kp) < 5:
        # P6: what is in against the whole target, and how many units are in: never a gap that mixes complete and
        # incomplete units
        sym = currency(v.t)["symbol"]
        kp.append(_kpi("Budget submitted", round(float(sub_t["value"]), 2), metric="target_gap",
                       sub=f"of {sym}{float(sub_t['of_target']) / 1e6:,.1f}M target · "
                           f"{sub_t['units_in']} of {sub_t['units_total']} units in"))
    out.append(_tile(d, "kpis", kp, ["engine", "plan"]))
    out.append(_revenue_path(v, d))
    if f:
        el = _line(f["st"]["sections"]["pl"], "ebitda") or {}
        out.append(_tile(d, "ebitda_path", _series_rows({"Actual": el.get("actual") or {},
                                                          "Forecast": el.get("forecast") or {}}),
                         "engine", order=["Actual", "Forecast"], dashed=["Forecast"], x_type="month",
                         ask="What drives EBITDA over the forecast months?"))
        cl = _line(f["st"]["sections"]["bs"], "cash") or {}
        floor = f["inp"].policies.cash_floor
        months = sorted({*(cl.get("actual") or {}), *(cl.get("forecast") or {})})
        rows = _series_rows({"Cash": cl.get("actual") or {}, "Forecast cash": cl.get("forecast") or {}})
        if floor:
            rows += [{"x": _x(p), "series": "Minimum cash", "value": float(floor)} for p in months]
        out.append(_tile(d, "cash_path", rows, "engine", order=["Cash", "Forecast cash", "Minimum cash"],
                         dashed=["Forecast cash", "Minimum cash"], x_type="month",
                         subtitle="Minimum cash is the organisation's cash floor in the FP&A settings.",
                         ask="When does cash come closest to the minimum, and why?"))
    elif v.s.all:
        for tid in ("ebitda_path", "cash_path"):
            out.append(_err(d, tid, "No working forecast yet: the statements appear once one is set up."))
    # a reader without group scope does not get the group statements (as on the Forecast tab): no tile, not an error
    gaps = bv.get("gaps") or []
    missing = bv.get("not_submitted") or []
    out.append(_tile(d, "target_gaps", [{"label": g["bu_name"], "value": round(float(g["bottom_up"]), 2),
                                         "prev": round(float(g["target"]), 2)} for g in gaps],
                     "plan", better="up", prev_label="target",
                     subtitle=f"Submitted bottom-up FY{bv.get('fiscal_year')} · against the target",
                     # P6: the units that are not in are named, not silently left out of the chart
                     caption=("Not submitted: " + ", ".join(m["bu_name"] for m in missing) + ".") if missing else None,
                     ask="Which units are furthest from their budget target, and why?")
               if gaps else _err(d, "target_gaps", bv.get("needs") or "No unit has submitted against a target yet."))
    sv = v.scenarios()
    base = (sv.get("base_kpis") or {}).get("ebitda_fy")
    rows = [{"label": x["name"], "value": round(float(x["summary"]["kpis"]["ebitda_fy"]["adjusted"]), 2),
             "prev": round(float(x["summary"]["kpis"]["ebitda_fy"]["baseline"]), 2)}
            for x in sv.get("scenarios", []) if (x.get("summary") or {}).get("kpis", {}).get("ebitda_fy")]
    out.append(_tile(d, "scenario_ebitda", rows, ["scenarios", "engine"], better="up", prev_label="base forecast",
                     subtitle="Each saved scenario run on the working forecast; the tick is the base forecast.",
                     ask="What do the saved scenarios do to EBITDA and cash?")
               if rows and base is not None else _err(d, "scenario_ebitda", "No saved scenario yet."))
    return out


def _control(v: _Views) -> list[dict[str, Any]]:
    d = "budget-control"
    pos = v.control()
    if pos.get("needs"):
        return [_err(d, i, pos["needs"]) for i, _, _ in TILES[d]]
    t = {x["id"]: x for x in pos["tiles"]}
    fy = pos["fiscal_year"]
    kp = [_kpi("Approved budget", round(float(t["approved_incl_transfers"]["value"]), 2), metric="approved",
               sub=f"FY{fy}, incl. transfers · {INDEPENDENT}"),
          _booked(v, pos),
          _kpi("Open commitments", round(float(t["open_commitments"]["value"]), 2), metric="committed",
               better="down", sub=f"orders not yet booked, now · {INDEPENDENT}"),
          _kpi("Still available", round(float(t["available"]["value"]), 2), metric="available",
               sub=f"FY{fy}, after actuals and commitments · {INDEPENDENT}")]
    util = sorted(({"label": f"{r['description']} · {r['bu_name']}", "value": round(float(r["utilisation_pct"]) / 100, 4)}
                   for r in pos["rows"] if r.get("utilisation_pct") is not None), key=lambda r: -r["value"])[:8]
    names = {r["budget_code"]: r for r in pos["rows"]}
    exc = [{"code": e["budget_code"], "what": (names.get(e["budget_code"]) or {}).get("description") or "",
            "unit": (names.get(e["budget_code"]) or {}).get("bu_name") or "", "status": e["status"].replace("_", " "),
            "over": round(float(e["exception_amount"]), 2), "used": round(float(e["utilisation_pct"]) / 100, 4)}
           for e in pos["exceptions"]]
    return [_tile(d, "kpis", kp, "control"), _budget_use(v, d), _available_by_unit(v, d),
            _tile(d, "utilisation", util, "control", format="pct", better="down",
                  subtitle=f"Booked actuals and open commitments as a share of the budget, FY{pos['fiscal_year']}"
                           f" · {INDEPENDENT}.",
                  period_independent=True,
                  ask="Which budget codes are nearly used up, and what is still committed?"),
            _tile(d, "exceptions", exc, "control", format="text", span=3, period_independent=True,
                  subtitle=f"Overspent or nearly used up, FY{pos['fiscal_year']} position · {INDEPENDENT}.",
                  columns=[{"key": "code", "label": "Budget code"}, {"key": "what", "label": "For"},
                           {"key": "unit", "label": "Unit"}, {"key": "status", "label": "Status"},
                           {"key": "over", "label": "Amount", "format": "money"},
                           {"key": "used", "label": "Used", "format": "pct"}],
                  ask="Which budget codes are overspent or nearly exhausted, and what can be done?")]


def _booked(v: _Views, pos: dict[str, Any]) -> dict[str, Any]:
    """Spend booked on the reader's budget codes over the window's closed months, against the approved budget phased
    on the same months (before transfers, which are not phased). Year to date it is the control view's booked
    actuals."""
    w, t = v.w, v.t
    codes = data.read(t, "budget_code")
    by_key = {(c["cost_center_id"], c["account_id"]): c["budget_code"] for c in codes}
    seen = {c["budget_code"] for c in codes if v.s.allows(cost_center_id=c["cost_center_id"], h=v.h())}
    ms = set(w["months"])
    mine = lambda r: str(r["period"]) in ms and r["line"] in control.EXPENSE_LINES and \
        by_key.get((r["cost_center_id"], r["account_id"])) in seen  # noqa: E731
    booked = -sum(float(r["amount"]) for r in data.read(t, "pl_actual") if mine(r))
    phased = None
    plan = plans.budget_for_year(t, pos["fiscal_year"], ("approved", "published"))
    if plan and all(m[:4] == str(pos["fiscal_year"]) for m in w["months"]):
        phased = -sum(float(r["amount"]) for r in plans.lines(t, plan["id"]) if mine(r))
    label = f"Booked actuals, {w['name']}"
    if phased is None:
        return _kpi(label, round(booked, 2), metric="booked", better="down", sub=w["label"])
    return _kpi(label, round(booked, 2), prev=round(phased, 2), how=f"phased budget, {w['label']}", metric="booked",
                better="down")


def _variance(v: _Views) -> list[dict[str, Any]]:
    d = "actuals-variance"
    var = v.variance()
    if var.get("needs"):
        return [_err(d, i, var["needs"]) for i, _, _ in TILES[d]]
    w = v.w
    t = {x["id"]: x for x in var["tiles"]}
    open_cases = [c for c in var["cases"] if c["state"] == "open"]
    closing = _month_label(var["period"])
    kp = [_flow_kpi(v, w, "Revenue", "revenue_period", "revenue"),
          _flow_kpi(v, w, "EBITDA", "ebitda_period", None),
          _kpi("Open material variances", len(open_cases), "number", better="down", metric="open_cases",
               sub=f"closing {closing} · {INDEPENDENT}"),
          _kpi("Entities reconciled", t["reconciliation"]["value"], "text", metric="reconciled",
               sub=f"balance sheet ties at {closing} · {INDEPENDENT}")]
    # a trend needs months: a window shorter than three months is drawn from the start of its fiscal year
    months = w["months"] if len(w["months"]) >= 3 else window("ytd", w["months"][-1])["months"]
    shown = _span(months) + ("" if months == w["months"] else f" by month; the period is {w['label']}")

    def by_month(fn: Callable[[str], float | None]) -> dict[str, float | None]:
        return {m: fn(m) for m in months}

    def ly(line: str | None) -> Callable[[str], float | None]:
        return lambda m: _act(v, [_shift(m, -12)], line) if _shift(m, -12) in v.closed() else None

    def bud(line: str | None) -> Callable[[str], float | None]:
        return lambda m: _bud(v, [m], line)

    def act(line: str | None) -> Callable[[str], float | None]:
        return lambda m: _act(v, [m], line) if m in v.closed() else None

    rev = _series_rows({"Actual": by_month(act("revenue")), "Budget": by_month(bud("revenue")),
                        "Last year": by_month(ly("revenue"))})
    ebd = _series_rows({"Actual": by_month(act(None)), "Budget": by_month(bud(None))})
    if _no_budget(v, w["months"]):
        bridge_tile = _err(d, "ebitda_bridge", f"No approved budget for {_span(_no_budget(v, w['months']))}: the "
                                               f"bridge needs one for every month of {w['label']}.")
    else:
        b_tot, a_tot = _bud(v, w["months"]) or 0.0, _act(v, w["months"])
        bridge = [{"step": "Budget EBITDA", "value": round(b_tot, 2), "kind": "start"}]
        bridge += [{"step": variance.line_name(ln),
                    "value": round(_act(v, w["months"], ln) - (_bud(v, w["months"], ln) or 0.0), 2), "kind": "delta"}
                   for ln in variance.LINES]
        bridge.append({"step": "Actual EBITDA", "value": round(a_tot, 2), "kind": "end"})
        bridge_tile = _tile(d, "ebitda_bridge", bridge, ["actuals", "plan"],
                            subtitle=f"{w['label']}: actual − budget by line, effect on profit.",
                            caption=var.get("bridge_note"),
                            ask="Which lines explain the gap between budget and actual EBITDA?")
    # V2: a reader's labels ("COGS", "Oct 2026", "Open"), never the raw keys
    cases = [{"unit": c.get("bu_name") or c["bu_id"],
              "line": c.get("line_label") or str(c["line"]).replace("_", " ").capitalize(),
              "actual": round(float(c["actual"]), 2), "budget": round(float(c["budget"]), 2),
              "variance": round(float(c["variance"]), 2),
              "state": c.get("state_label") or c["state"].replace("_", " ").capitalize(),
              "month": c.get("period_label") or _month_label(c["period"])} for c in open_cases]
    return [_tile(d, "kpis", kp, ["actuals", "plan", "variance"]),
            _tile(d, "revenue_months", rev, ["actuals", "plan"], order=["Actual", "Budget", "Last year"], span=2,
                  dashed=["Budget", "Last year"], x_type="month", subtitle=shown,
                  ask="Why is revenue off budget this year, month by month?"),
            _tile(d, "ebitda_months", ebd, ["actuals", "plan"], order=["Actual", "Budget"], dashed=["Budget"],
                  x_type="month", subtitle=shown, ask="Which months moved EBITDA away from budget, and why?"),
            bridge_tile,
            _ebitda_by_unit(v, d),
            _tile(d, "open_cases", cases, "variance", format="text", span=3, period_independent=True,
                  subtitle=f"Open cases of {closing}, the last closed month · {INDEPENDENT}.",
                  columns=[{"key": "unit", "label": "Unit"}, {"key": "line", "label": "Line"},
                           {"key": "month", "label": "Month"},
                           {"key": "actual", "label": "Actual", "format": "money"},
                           {"key": "budget", "label": "Budget", "format": "money"},
                           {"key": "variance", "label": "Variance", "format": "money"},
                           {"key": "state", "label": "State"}],
                  ask="What explains the open material variances, and who owns them?")]


def _peers(v: _Views) -> list[dict[str, Any]]:
    d = "peer-benchmarking"
    real = [b for b in peers.overview(v.t)["baskets"] if not b["synthetic"]]
    if not real:
        return [_err(d, i, "No peer basket is set up yet.") for i, _, _ in TILES[d]]
    b = real[0]
    bm = peers.benchmark(v.t, b["id"])
    ok = [k for k in bm["kpis"] if (k.get("statistics") or {}).get("status") == "ok"]
    # PB2: the strip names its basis, and gives the reviewed count beside the preview count, as the panel below does
    rv = peers.benchmark(v.t, b["id"], reviewed_only=True)
    ok_rv = [k for k in rv["kpis"] if (k.get("statistics") or {}).get("status") == "ok"]
    kp = [_kpi("Peer companies", b["included"], "number", metric="peers", sub="in the basket"),
          _kpi("Reports reviewed", f"{b['reviewed_companies']} of {len(b['members'])}", "text",
               metric="reviewed", sub="confirmed by a person"),
          _kpi("KPIs with a peer median", len(ok), "number", metric="kpis_ok", sub=f"of {len(bm['kpis'])} in preview · {len(ok_rv)} of {len(rv['kpis'])} reviewed"),
          _kpi("Fiscal year", str(bm["fiscal_year"]), "text", metric="peer_year", sub="of the filings")]
    fmt_of = lambda k: "pct" if k.get("unit") in ("ratio", "pct") else "number"  # noqa: E731
    vs = [{"label": k["name"], "value": k["own_value"], "prev": k["statistics"]["median"]}
          for k in ok if k.get("own_value") is not None and fmt_of(k) == "pct"]
    table = [{"kpi": k["name"], "ours": _unit_text(k.get("own_value"), k.get("unit")),
              "median": _unit_text((k.get("statistics") or {}).get("median"), k.get("unit")),
              "peers": (k.get("statistics") or {}).get("n_valid"), "rank": _rank(k.get("rank_label")),
              "note": k.get("own_reason") or ""} for k in bm["kpis"]]
    basis = "not reviewed yet: a preview" if bm.get("basis") == "unreviewed preview" else bm.get("basis") or ""
    v._memo["peer_basis"] = bm.get("basis")
    return [_tile(d, "kpis", kp, "peers"),
            (_tile(d, "vs_median", vs, "peers", format="pct", better="up", prev_label="peer median",
                   subtitle=f"{b['name']}, FY{bm['fiscal_year']}; the tick is the peer median ({basis}).",
                   ask="Where are we above or below the peer median, and why?")
             if vs else _err(d, "vs_median", "None of our KPIs can be compared with the peers for this year yet.")),
            _tile(d, "kpi_table", table, "peers", format="text",
                  subtitle=f"Peer figures are {basis}.",
                  columns=[{"key": "kpi", "label": "KPI"}, {"key": "ours", "label": "Ours"},
                           {"key": "median", "label": "Peer median"},
                           {"key": "peers", "label": "Peers", "format": "number"},
                           {"key": "rank", "label": "Rank"}, {"key": "note", "label": "Note"}],
                  ask="How do we compare with the peers, KPI by KPI?")]


def _unit_text(v: Any, unit: str | None) -> str:
    """A peer KPI value as its unit reads (ratio → %, multiple → ×, days → days); "—" when there is none."""
    if v is None:
        return "—"
    x = float(v)
    if unit in ("ratio", "pct"):
        return f"{x * 100:.1f}%"
    if unit == "multiple":
        return f"{x:.2f}×"
    if unit == "days":
        return f"{x:.0f} days"
    return f"{x:,.2f}"


def _rank(label: str | None) -> str:
    """"Rank 2 of 4 based on 3 compatible peers (…)" → "2 of 4"; the full sentence stays on the KPI's evidence."""
    m = re.match(r"Rank (\d+) of (\d+)", label or "")
    return f"{m.group(1)} of {m.group(2)}" if m else "—"


BUILD: dict[str, Callable[[_Views], list[dict[str, Any]]]] = {
    "fpa-overview": _overview, "planning": _planning, "budget-control": _control, "actuals-variance": _variance,
    "peer-benchmarking": _peers,
}


GLOSSARY = [
    ("revenue_fy", "Revenue, next 12 months", "Sum of revenue over the working forecast's twelve months after the "
                                              "last closed month (a rolling twelve months, not a fiscal year), from "
                                              "the planning engine."),
    ("ebitda_fy", "EBITDA, next 12 months", "Revenue + cost of goods + personnel + other operating costs over the "
                                            "working forecast's twelve months after the last closed month, from the "
                                            "planning engine."),
    ("ebitda_margin", "EBITDA margin", "EBITDA ÷ revenue over the next 12 months of the working forecast."),
    ("min_cash", "Lowest month-end cash", "The lowest group closing cash of the forecast months."),
    ("target_gap", "Budget submitted", "The bottom-up proposal of the units that submitted, shown with the group's "
                                       "top-down target and how many units are in. Units that have not submitted "
                                       "are counted as not submitted, never as zero (the gap is shown, never "
                                       "plugged)."),
    ("ebitda_period", "EBITDA in the period", "Actual EBITDA (revenue + cost of goods + personnel + other operating "
                                              "costs) over the closed months of the chosen period — the last closed "
                                              "month, the quarter or the fiscal year to date, or the last 12 months — "
                                              "compared with the approved budget of the same months; where a month of "
                                              "the period has no approved budget, with the same months a year earlier, "
                                              "else not compared."),
    ("revenue_period", "Revenue in the period", "Booked revenue over the closed months of the chosen period, compared "
                                                "with the approved budget of the same months (or, where a month has "
                                                "none, the same months a year earlier)."),
    ("available", "Budget still available", "Approved budget incl. approved transfers − booked actuals − open "
                                            "commitments (purchase orders, and requisitions where policy reserves them)."),
    ("approved", "Approved budget", "The approved budget's spend lines plus approved transfers."),
    ("booked", "Booked actuals", "Spend booked on the budget codes over the closed months of the chosen period, "
                                 "compared with the approved budget phased on the same months (before transfers). "
                                 "Year to date it is the fiscal year's spend to the last closed month."),
    ("committed", "Open commitments", "Open purchase orders (and requisitions where the policy reserves budget)."),
    ("open_cases", "Open material variances", "Variance cases above the materiality threshold that are not explained "
                                              "or accepted yet."),
    ("reconciled", "Entities reconciled", "Entities whose actuals tie to the trial balance for the closed months."),
    ("peers", "Peer companies", "Companies included in the peer basket."),
    ("reviewed", "Reports reviewed by a person", "Companies whose extracted filing facts a person confirmed."),
    ("kpis_ok", "KPIs with a peer median", "KPIs with enough comparable peers for a median, counted on the "
                                          "unreviewed preview; the sub-line gives the count on reviewed values only."),
    ("peer_year", "Fiscal year", "The fiscal year of the peer filings compared (the latest with enough filings)."),
]


def tiles(tenant: Any, uid: str | None, dash: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    """Every tile of one FP&A dashboard for this reader, plus its definitions and the header line."""
    tid = tenant.tenant_id
    s = _narrow(_scope(tid, uid), values)
    cut = data.cutoff(tid)
    own = [p["value"] for p in PERIODS.get(dash["id"], _FLOW)]
    period = values.get("period") if values.get("period") in own else DEFAULT_PERIOD.get(dash["id"], "ytd")
    w = window(period, cut) if cut else {}
    v = _Views(tid, s, w)
    try:
        out = BUILD[dash["id"]](v)
    except data.NeedsSetup as exc:
        out = [_err(dash["id"], i, str(exc)) for i, _, _ in TILES[dash["id"]]]
    used = {r.get("metric_id") for t in out if t["type"] == "kpis" for r in t["rows"]}
    glossary = [{"metric_id": m, "metric_name": n, "version": 1, "status": "calculated", "owner": "FP&A", "notes": x,
                 "unit": "", "grain": "month"} for m, n, x in GLOSSARY if m in used]
    line = f"Actuals to {_month_label(cut)}" if cut else ""
    if not s.all:
        line += " · your scope"
    # the window the figures cover, for the pop-up's scope line: compared with a budget of the same months (or a
    # year earlier, said on each figure), never with a previous window, so no previous dates are given
    dates = {"asof": _month_end(cut)} if cut and dash["id"] == "peer-benchmarking" else (w.get("dates") or {})
    return {"tiles": out, "glossary": glossary, "window_label": line, "badges": _badges(dash["id"], v),
            "period": period, "windows": dates}


def _badges(dash_id: str, v: _Views) -> list[dict[str, str]]:
    """Short verdicts beside the title, each read from a row the dashboard already reads (never computed here)."""
    out: list[dict[str, str]] = []
    try:
        # no version status (e.g. "Draft forecast"): these dashboards span every project and plan version
        if dash_id in ("budget-control", "fpa-overview") and "control" in v._memo and not v.control().get("needs"):
            over = sum(1 for e in v.control()["exceptions"] if e["status"] == "overspent")
            if over:
                out.append({"label": "Budget codes over budget", "tone": "ink", "value": f"{over} over budget"})
        if dash_id == "peer-benchmarking" and v._memo.get("peer_basis") == "unreviewed preview":
            out.append({"label": "Peer figures", "tone": "lime", "value": "Not reviewed yet"})
        if dash_id in ("actuals-variance",) and not v.variance().get("needs"):
            n = sum(1 for c in v.variance()["cases"] if c["state"] == "open")
            out.append({"label": "Open material variances", "tone": "ink" if n else "lime",
                        "value": f"{n} open variance{'s' if n != 1 else ''}" if n else "All explained"})
    except Exception:  # noqa: BLE001 — a badge that cannot be read is left out, never guessed
        log.warning("FP&A badge not read for %s", dash_id, exc_info=True)
    return out


def _months(periods: list[str]) -> str:
    return f"{_month_label(periods[0])} – {_month_label(periods[-1])}" if periods else ""


def _month_label(period: str) -> str:
    return f"{calendar.month_abbr[int(period[5:7])]} {period[:4]}"
