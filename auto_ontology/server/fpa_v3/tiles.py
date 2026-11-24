"""Budgeting & FP&A V3 dashboards in the platform's dashboard engine (``provider: fpa_v3``, packs/dashboards.py).

D1 Executive Overview: the KPI strip and eight cards of the owner's mock-up, laid out by the shared dashboard page
(PackDashboard: toggle bar, title, filters, one KPI row, cards three across with ✦ Analyse and the glass pop-up).
Every figure is read from the organisation's canonical finance layer (data.py) or is an arithmetic derivation of
those rows that the tile names (a variance, a share, a per-barrel figure). Where the data has no basis the tile or
the figure is a labelled empty slot that says what is missing, never a value. Definitions: modules/fpa_v3/README.md.

An organisation that uses the module but has not bound its data (no modules/fpa_v3/data/bindings/<tenant>.yaml)
sees the dashboard with every tile in a calm empty state saying so.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any

from . import data as Q

log = logging.getLogger(__name__)

MODULE = "fpa_v3"
PROVIDER = "fpa_v3"
SYSTEM = "system:dashboards"
D1 = "executive-overview"
UNBOUND = (
    "Budgeting & FP&A V3 is not connected to this organisation's data yet: there is no data binding for it, "
    "so there is nothing to show."
)

DASHBOARDS: list[dict[str, Any]] = [
    {
        "id": D1,
        "title": "Executive Overview",
        "subtitle": "Financial & operational performance",
        "question": "Where do we stand against budget and the latest estimate, and what needs attention?",
    },
]
BY_ID = {d["id"]: d for d in DASHBOARDS}

TILES: dict[str, list[tuple[str, str, str]]] = {
    D1: [
        ("kpis", "kpis", "Headline figures"),
        ("trend", "line", "Revenue and EBITDA: actual, budget and latest estimate"),
        ("bridge", "waterfall", "EBITDA: from budget to actual"),
        ("segments", "table", "Segment performance"),
        ("drivers", "bars", "Top EBITDA variance drivers"),
        ("risks", "table", "Risks and opportunities with value at stake"),
        ("operations", "table", "Oil & gas performance"),
        ("cycle", "table", "Finance cycle status"),
        ("brief", "table", "What changed since last month"),
    ],
}
SPAN = {"trend": 2, "segments": 2, "risks": 2}

SOURCES: dict[str, list[dict[str, str]]] = {
    "gl": [{"table": "fact_gl_line", "label": "General ledger lines (closed months)"}],
    "plan": [
        {"table": "fact_plan", "label": "Plan lines (budget and latest estimates)"},
        {"table": "reg_dataset_version", "label": "Plan version register"},
    ],
    "deck": [
        {
            "table": "fact_price_deck_point",
            "label": "Price deck assumptions (planning FX)",
        }
    ],
    "close": [
        {"table": "fact_period_status", "label": "Period close status"},
        {"table": "reg_close_version", "label": "Close version register"},
    ],
    "afe": [
        {"table": "dim_afe", "label": "AFEs"},
        {"table": "fact_afe_actual", "label": "AFE actuals"},
        {"table": "fact_afe_phasing", "label": "AFE phasing"},
        {"table": "fact_afe_eac", "label": "AFE EAC versions"},
        {"table": "fact_afe_change", "label": "AFE change orders"},
        {"table": "fact_afe_commitment", "label": "AFE open commitments"},
    ],
    "risk": [
        {"table": "fact_threshold_breach", "label": "Materiality breaches"},
        {"table": "fact_downtime_event", "label": "Field downtime events"},
        {"table": "fact_jv_dispute", "label": "JV disputes"},
        {"table": "dim_price_deck", "label": "Price decks"},
        {"table": "ref_scenario_sensitivity", "label": "Scenario sensitivities"},
    ],
    "ops": [
        {"table": "fact_production_daily", "label": "Daily field production"},
        {"table": "fact_production_plan_daily", "label": "Production plan"},
        {"table": "fact_refinery_daily", "label": "Refinery runs"},
    ],
    "cycle": [
        {"table": "fact_variance_comment", "label": "Variance comments"},
        {"table": "fact_plan_submission", "label": "Budget submissions"},
    ],
}

DISPUTE_KIND = {
    "WI_MISMATCH": "working-interest mismatch",
    "NON_CHARGEABLE": "non-chargeable cost",
}

PERIODS = [
    {"value": "month", "label": "Month"},
    {"value": "ytd", "label": "Year to date"},
]

# metric definitions shown in the Analyse evidence (and as the KPI tooltips)
GLOSSARY: list[tuple[str, str, str]] = [
    (
        "fy_budget_revenue",
        "FY approved budget (revenue)",
        "Revenue of the fiscal year in the approved budget version: −Σ plan USD on the revenue management lines "
        "(REV_*), all twelve months, entities in scope, before intercompany eliminations.",
    ),
    (
        "ytd_ebitda",
        "EBITDA, year to date",
        "−Σ GL USD on EBITDA lines (dim_mgmt_line.ebitda) over the closed months of the year to the chosen month, "
        "compared with the budget of the same months; gap = actual ÷ budget − 1.",
    ),
    (
        "ytd_variance",
        "EBITDA variance, year to date",
        "Actual EBITDA − budget EBITDA over the same closed months.",
    ),
    (
        "le_ebitda",
        "EBITDA latest estimate, full year",
        "Closed-month actual EBITDA to the chosen month + the latest estimate version's EBITDA for the months after "
        "it (official: the latest locked LE with cutover on or before the month); compared with the FY budget.",
    ),
    (
        "ocf_ytd",
        "Operating cash flow, year to date",
        "The catalogued OCF metric (indirect, sql/metrics/ocf.sql): EBITDA − increase in operating assets + increase "
        "in operating liabilities (accounts 110100, 110200, 130100, 200100, 200200, 200300, 200400, opening balances "
        "excluded). Cash tax is out of scope.",
    ),
    (
        "capex_ytd",
        "Capex vs AFE budget, year to date",
        "AFE actual spend of capital (not expensed) AFEs over the year's closed months to the chosen month, against "
        "the AFEs' current approved phasing of the same months.",
    ),
    (
        "critical_risks",
        "Critical risks",
        "Count of: unfavourable entity-level materiality breaches in the month (fact_threshold_breach), open JV "
        "disputes, unplanned field outages overlapping the month, and in-progress AFEs whose latest EAC exceeds the "
        "approved AFE by at least the entity materiality amount (ref_materiality MAT-ENT).",
    ),
    (
        "decisions",
        "Decisions awaiting me",
        "Needs a decision workflow; V3 has none yet, so nothing is counted.",
    ),
    (
        "ebitda_bridge",
        "EBITDA bridge (driver decomposition)",
        "FINANCIAL_LOGIC.md §11, month by month: price = Σ(actual revenue at budget FX − budget price × actual volume), "
        "volume/downtime = Σ(actual − budget volume) × budget price per field and product; lifting/intervention and "
        "other = actual at budget FX − budget per bridge category; FX = actual at dated rates − actual at budget "
        "rates. Price + volume + lifting/intervention + FX + other = actual − budget.",
    ),
    (
        "segment_rag",
        "Segment RAG",
        "Off track: EBITDA below budget by more than the segment materiality (ref_materiality MAT-SEG: both the "
        "absolute amount and the % of budget exceeded). Watch: below budget within materiality. On track: at or above "
        "budget.",
    ),
]


# ----------------------------------------------------------------------------------------------- binding and pack


def bound(tenant_id: str) -> bool:
    try:
        from modules._platform import registry  # noqa: PLC0415

        m = registry.get(MODULE)
        return bool(m and m.binding(tenant_id))
    except Exception:  # noqa: BLE001 — no registry, no binding
        return False


def _month_end(p: str) -> str:
    import calendar  # noqa: PLC0415

    return f"{p}-{calendar.monthrange(int(p[:4]), int(p[5:7]))[1]:02d}"


def pack(tenant: Any) -> dict[str, Any] | None:
    """The module's part of the organisation's dashboards: D1, its periods, filters, as-of (the last closed month's
    end) and currency. Without a data binding: the same dashboard with no filters, whose tiles say why they are
    empty."""
    code = (getattr(tenant, "reporting_currency", None) or "USD").upper()
    cur = {"code": code, "symbol": "$" if code == "USD" else f"{code} "}
    dashes = [
        {
            "id": d["id"],
            "title": d["title"],
            "subtitle": d["subtitle"],
            "question": d["question"],
            "module": MODULE,
            "provider": PROVIDER,
            "periods": PERIODS,
            "default_period": "month",
            "currency": cur,
            "header_meta": True,
            "tiles": [
                {"id": i, "type": ty, "title": ti} for i, ty, ti in TILES[d["id"]]
            ],
        }
        for d in DASHBOARDS
    ]
    base = {
        "periods": PERIODS,
        "default_period": "month",
        "currency": cur,
        "dashboards": dashes,
    }
    if not bound(tenant.tenant_id):
        return {
            **base,
            "asof": date.today().isoformat(),
            "filters": [],
            "dashboards": [{**d, "notice": UNBOUND} for d in dashes],
        }
    db = tenant.catalog_database
    months = Q.closed_months(db)
    if not months:
        return {
            **base,
            "asof": date.today().isoformat(),
            "filters": [],
            "dashboards": [
                {**d, "notice": "No closed month in the period register yet."}
                for d in dashes
            ],
        }
    last = months[-1]
    ents = Q.entities(db)
    year = [m for m in months if m[:4] == last[:4]]
    filters = [
        {
            "id": "month",
            "label": "Month",
            "all_label": f"Last closed month ({Q.month_label(last)})",
            "options": [
                {"value": m, "label": Q.month_label(m)} for m in reversed(year[:-1])
            ],
        },
        {
            "id": "entity",
            "label": "Entity",
            "all_label": "Group (all entities)",
            "options": [{"value": e["entity_id"], "label": e["name"]} for e in ents],
        },
        {
            "id": "segment",
            "label": "Segment",
            "all_label": "All segments",
            "options": [{"value": s["id"], "label": s["name"]} for s in Q.segments(db)],
        },
        {
            "id": "version",
            "label": "Version",
            "all_label": "Official versions",
            "options": [{"value": "working", "label": "Working versions"}],
        },
    ]
    if getattr(tenant, "synthetic", False):
        dashes = [{**d, "notice": "Synthetic data"} for d in dashes]
    return {**base, "asof": _month_end(last), "filters": filters, "dashboards": dashes}


def visible(tenant: Any, uid: str | None, dash_id: str) -> bool:
    """Every member of an organisation that uses the module sees D1 (V3 has no per-person data scope yet)."""
    return dash_id in BY_ID


def scope_key(tenant: Any, uid: str | None) -> str:
    """One scope for every reader: the tiles do not depend on who reads them (no per-person data scope in V3 yet)."""
    return "all"


# ----------------------------------------------------------------------------------------------- tile helpers


def _kpi(
    label: str,
    value: Any,
    fmt: str = "money",
    *,
    prev: Any = None,
    vs: str | None = None,
    sub: str | None = None,
    better: str = "up",
    metric: str,
    how: str = "",
) -> dict[str, Any]:
    return {
        "label": label,
        "value": value,
        "prev": prev,
        "format": fmt,
        "better": better,
        "metric_id": metric,
        "vs": vs if prev is not None else None,
        "sub": sub,
        "how": how,
    }


def _tile(
    tile_id: str, rows: list[dict[str, Any]], sources: list[str], **kw: Any
) -> dict[str, Any]:
    ty, title = next((ty, ti) for i, ty, ti in TILES[D1] if i == tile_id)
    labels = [x for k in sources for x in SOURCES.get(k, [])]
    out = {
        "id": tile_id,
        "type": ty,
        "title": title,
        "format": "money",
        "rows": rows,
        "sources": [x["table"] for x in labels],
        "source_labels": labels,
    }
    if tile_id in SPAN:
        out["span"] = SPAN[tile_id]
    out.update(kw)
    return out


def _empty(tile_id: str, why: str) -> dict[str, Any]:
    t = _tile(tile_id, [], [])
    t["empty"] = why
    return t


def r2(x: float | None) -> float | None:
    return None if x is None else round(float(x), 2)


def _ctx(tenant: Any, values: dict[str, Any]) -> Q.Ctx | str:
    """The request's context, or why there is none (a reason shown on every tile)."""
    if not bound(tenant.tenant_id):
        return UNBOUND
    db = tenant.catalog_database
    months = Q.closed_months(db)
    if not months:
        return "No closed month in the period register yet."
    month = (
        values.get("month") if values.get("month") not in (None, "all") else months[-1]
    )
    if month not in months:
        return f"{month} is not a closed month."
    ents = Q.entities(db)
    pick = [
        e
        for e in ents
        if (values.get("entity") in (None, "all") or e["entity_id"] == values["entity"])
        and (
            values.get("segment") in (None, "all") or e["segment"] == values["segment"]
        )
    ]
    names = {e["entity_id"]: e["name"] for e in ents}
    parts = []
    if values.get("entity") not in (None, "all"):
        parts.append(names.get(values["entity"], values["entity"]))
    if values.get("segment") not in (None, "all"):
        parts.append(
            next(
                (e["segment_name"] for e in ents if e["segment"] == values["segment"]),
                values["segment"],
            )
        )
    return Q.Ctx(
        db=db,
        month=month,
        period=values.get("period") or "month",
        working=values.get("version") == "working",
        ents=[e["entity_id"] for e in pick],
        names=names,
        scope_label=" · ".join(parts) or "Group",
    )


# ----------------------------------------------------------------------------------------------- the D1 tiles


class _D1:
    def __init__(self, c: Q.Ctx):
        self.c = c
        self.v = Q.versions(c.db, c.fy, c.month, c.working)
        self.budget = self.v["budget"]
        self.le = self.v["le"]
        self._memo: dict[str, Any] = {}

    # ---- shared reads
    def actual(self) -> dict[str, dict[str, float]]:
        if "actual" not in self._memo:
            self._memo["actual"] = Q.actual_monthly(self.c.db, self.c.ents, self.c.ytd)
        return self._memo["actual"]

    def plan(self, version: str) -> dict[str, dict[str, float]]:
        k = f"plan:{version}"
        if k not in self._memo:
            self._memo[k] = Q.plan_monthly(self.c.db, version, self.c.ents, self.c.year)
        return self._memo[k]

    def _sum(
        self, by: dict[str, dict[str, float]], months: list[str], what: str
    ) -> float:
        return sum(by.get(m, {}).get(what, 0.0) for m in months)

    @property
    def open_months(self) -> list[str]:
        return [m for m in self.c.year if m > self.c.month]

    def le_fy(self) -> float | None:
        if not self.le:
            return None
        return self._sum(self.actual(), self.c.ytd, "ebitda") + self._sum(
            self.plan(self.le["version_id"]), self.open_months, "ebitda"
        )

    def afes(self) -> list[dict[str, Any]]:
        if "afes" not in self._memo:
            self._memo["afes"] = Q.afe_positions(self.c.db, self.c.ents, self.c.end)
        return self._memo["afes"]

    def mat(self) -> dict[str, dict[str, Any]]:
        if "mat" not in self._memo:
            self._memo["mat"] = Q.materiality(self.c.db)
        return self._memo["mat"]

    def critical_afes(self) -> list[dict[str, Any]]:
        lim = float((self.mat().get("entity") or {}).get("abs_usd") or 0)
        return [
            a
            for a in self.afes()
            if a["status"] == "in_progress"
            and a["eac"] is not None
            and float(a["eac"]) - float(a["approved"]) >= lim
            and lim > 0
        ]

    def breaches(self) -> list[dict[str, Any]]:
        if "breaches" not in self._memo:
            self._memo["breaches"] = Q.breaches(self.c.db, self.c.ents, self.c.month)
        return self._memo["breaches"]

    def downtime_month(self) -> list[dict[str, Any]]:
        if "dt" not in self._memo:
            self._memo["dt"] = Q.downtime(
                self.c.db,
                self.c.ents,
                f"{self.c.month}-01",
                self.c.end,
                self.budget["version_id"] if self.budget else "",
            )
        return self._memo["dt"]

    def disputes(self) -> list[dict[str, Any]]:
        if "disp" not in self._memo:
            self._memo["disp"] = Q.disputes(self.c.db, self.c.ents, self.c.end)
        return self._memo["disp"]

    def critical(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "breaches": [
                b
                for b in self.breaches()
                if b["level"] == "entity" and b["unfavourable"]
            ],
            "disputes": self.disputes(),
            "downtime": self.downtime_month(),
            "afes": self.critical_afes(),
        }

    # ---- labels
    @property
    def blabel(self) -> str:
        return Q.version_label(self.budget)

    @property
    def lelabel(self) -> str:
        return Q.version_label(self.le)

    def actuals_label(self) -> str:
        cv = Q.close_version(self.c.db, self.c.month)
        if not cv or not cv.get("close_version"):
            return f"Actuals to {Q.month_label(self.c.month)}"
        return f"{cv['close_version']} · {'locked' if cv.get('immutable_ok') else 'checksum differs'}"

    # ---- KPI row
    def kpis(self) -> dict[str, Any]:
        c = self.c
        ytd = Q.span_label(c.ytd)
        rows: list[dict[str, Any]] = []
        if self.budget:
            bud = self.plan(self.budget["version_id"])
            rows.append(
                _kpi(
                    f"FY {c.fy} approved budget (revenue)",
                    r2(self._sum(bud, c.year, "revenue")),
                    sub=f"{self.budget['version_id']} · locked"
                    if self.budget.get("locked")
                    else self.blabel,
                    metric="fy_budget_revenue",
                    how=self.blabel,
                )
            )
            a = self._sum(self.actual(), c.ytd, "ebitda")
            b = self._sum(bud, c.ytd, "ebitda")
            rows.append(
                _kpi(
                    "EBITDA, year to date",
                    r2(a),
                    prev=r2(b),
                    vs="budget",
                    metric="ytd_ebitda",
                    how=f"{ytd} · actual {self.actuals_label()} vs {self.blabel}",
                )
            )
            rows.append(
                _kpi(
                    "EBITDA variance, year to date",
                    r2(a - b),
                    sub="actual − budget",
                    metric="ytd_variance",
                    how=f"{ytd}",
                )
            )
            le = self.le_fy()
            if le is None:
                rows.append(
                    _kpi(
                        f"EBITDA latest estimate, FY {c.fy}",
                        None,
                        metric="le_ebitda",
                        sub=f"No {'working or official' if c.working else 'official'} latest estimate with a "
                        f"cutover on or before {Q.month_label(c.month)}",
                    )
                )
            else:
                how = (
                    f"actuals {ytd} + {self.le['version_id']} "
                    f"{Q.span_label(self.open_months) or '(no open months)'}"
                )
                rows.append(
                    _kpi(
                        f"EBITDA latest estimate, FY {c.fy}",
                        r2(le),
                        prev=r2(self._sum(bud, c.year, "ebitda")),
                        vs="budget",
                        metric="le_ebitda",
                        how=f"{how} · {self.lelabel}",
                    )
                )
        else:
            rows.append(
                _kpi(
                    f"FY {c.fy} approved budget",
                    None,
                    metric="fy_budget_revenue",
                    sub=f"No approved budget version for FY {c.fy} in the version register",
                )
            )
        o = Q.ocf(c.db, c.ents, c.ytd)
        rows.append(
            _kpi(
                "Operating cash flow, year to date",
                r2(o["ocf"]),
                metric="ocf_ytd",
                sub="indirect, from EBITDA",
                how=f"EBITDA {o['ebitda']:,.0f} + working-capital movement {o['wc']:,.0f} USD",
            )
        )
        cx = Q.capex_window(c.db, c.ents, c.ytd)
        if cx["phasing"]:
            rows.append(
                _kpi(
                    "Capex vs AFE budget, year to date",
                    r2(cx["actual"]),
                    prev=r2(cx["phasing"]),
                    vs="phasing",
                    better="down",
                    metric="capex_ytd",
                    how=ytd,
                )
            )
        else:
            rows.append(
                _kpi(
                    "Capex vs AFE budget, year to date",
                    r2(cx["actual"]) if cx["actual"] else None,
                    metric="capex_ytd",
                    sub=f"No AFE phasing for {ytd} in scope",
                )
            )
        crit = self.critical()
        n = sum(len(v) for v in crit.values())
        rows.append(
            _kpi(
                "Critical risks",
                n,
                "number",
                better="down",
                metric="critical_risks",
                sub="across 4 risk kinds",
                how=f"{len(crit['breaches'])} breaches · {len(crit['disputes'])} JV disputes · "
                f"{len(crit['downtime'])} outages · {len(crit['afes'])} AFE overruns",
            )
        )
        rows.append(
            _kpi(
                "Decisions awaiting me",
                None,
                "number",
                metric="decisions",
                sub="No workflow yet",
                how="No decision workflow yet: nothing is counted",
            )
        )
        return _tile("kpis", rows, ["gl", "plan", "afe", "risk"])

    # ---- 1 trend
    def trend(self) -> dict[str, Any]:
        c = self.c
        series: list[dict[str, Any]] = []

        def add(
            name: str, by: dict[str, dict[str, float]], months: list[str], what: str
        ) -> None:
            series.extend(
                {"x": f"{m}-01", "series": name, "value": r2(by[m][what])}
                for m in months
                if m in by
            )

        act = self.actual()
        add("Revenue actual", act, c.ytd, "revenue")
        add("EBITDA actual", act, c.ytd, "ebitda")
        if self.budget:
            bud = self.plan(self.budget["version_id"])
            add("Revenue budget", bud, c.year, "revenue")
            add("EBITDA budget", bud, c.year, "ebitda")
        if self.le and self.open_months:
            le = self.plan(self.le["version_id"])
            add("Revenue LE", le, self.open_months, "revenue")
            add("EBITDA LE", le, self.open_months, "ebitda")
        if not series:
            return _empty(
                "trend", f"No closed actuals or plan lines for FY {c.fy} in scope."
            )
        basis = (
            [f"actual {self.actuals_label()}"]
            + ([self.blabel] if self.budget else [])
            + (
                [f"LE {self.lelabel} after {Q.month_label(c.month)}"]
                if self.le and self.open_months
                else []
            )
        )
        return _tile(
            "trend",
            series,
            ["gl", "plan"],
            x_type="month",
            order=[
                "Revenue actual",
                "Revenue budget",
                "Revenue LE",
                "EBITDA actual",
                "EBITDA budget",
                "EBITDA LE",
            ],
            dashed=["Revenue budget", "EBITDA budget", "Revenue LE", "EBITDA LE"],
            subtitle=f"FY {c.fy} by month, USD · {' · '.join(basis)}",
            metrics=["ytd_ebitda", "le_ebitda"],
            ask="How do revenue and EBITDA track against budget and the latest estimate?",
        )

    # ---- 2 segments
    def segments(self) -> dict[str, Any]:
        c = self.c
        if not self.budget:
            return _empty("segments", f"No approved budget for FY {c.fy}.")
        rows = Q.by_segment(c.db, self.budget["version_id"], c.ents, c.window)
        cap = Q.capex_by_segment(c.db, c.ents, c.window)
        m = self.mat().get("segment") or {}
        lim_abs, lim_pct = float(m.get("abs_usd") or 0), float(m.get("pct") or 0)
        out = []
        for r in rows:
            a, b = float(r["actual"]), float(r["plan"])
            var = a - b
            pct = var / abs(b) if b else None
            if var >= 0:
                rag = "On track"
            elif abs(var) > lim_abs and (pct is None or abs(pct) > lim_pct):
                rag = "Off track"
            else:
                rag = "Watch"
            cx = cap.get(r["segment"]) or {}
            out.append(
                {
                    "segment": r["name"],
                    "ebitda": r2(a),
                    "budget": r2(b),
                    "variance": r2(var),
                    "variance_pct": r2(pct) if pct is None else round(pct, 4),
                    "ocf": r2(r["ocf"]),
                    "capex": r2(cx.get("actual")),
                    "capex_pct": round(cx["actual"] / cx["phasing"], 4)
                    if cx.get("phasing")
                    else None,
                    "status": rag,
                }
            )
        if not out:
            return _empty("segments", "No segment in scope.")
        return _tile(
            "segments",
            out,
            ["gl", "plan", "afe"],
            columns=[
                {"key": "segment", "label": "Segment"},
                {"key": "ebitda", "label": "EBITDA", "format": "money"},
                {"key": "budget", "label": "Budget", "format": "money"},
                {"key": "variance", "label": "Variance", "format": "money"},
                {"key": "variance_pct", "label": "Var. %", "format": "pct"},
                {"key": "ocf", "label": "OCF", "format": "money"},
                {"key": "capex", "label": "Capex", "format": "money"},
                {"key": "capex_pct", "label": "Capex of AFE phasing", "format": "pct"},
                {"key": "status", "label": "Status"},
            ],
            subtitle=f"{Q.span_label(c.window)} · {self.blabel} · status by segment materiality",
            metrics=["segment_rag", "ocf_ytd", "capex_ytd"],
            ask="Which segments are off track against budget, and why?",
        )

    # ---- 3 bridge
    def bridge(self) -> dict[str, Any]:
        c = self.c
        if not self.budget:
            return _empty("bridge", f"No approved budget for FY {c.fy}.")
        deck_id = self.budget.get("deck_id")
        b = Q.bridge(c.db, self.budget["version_id"], deck_id, c.fy, c.ents, c.window)
        bud, act = float(b["budget"]), float(b["actual"])
        steps = [
            ("Price", b["price"]),
            ("Volume / downtime", b["volume"]),
            ("Lifting / intervention", b["lift_interv"]),
            ("FX", b["fx"]),
            ("Other", b["other"]),
        ]
        res = act - bud - sum(float(v) for _, v in steps)
        rows = [{"step": "Budget EBITDA", "value": r2(bud), "kind": "start"}]
        rows += [{"step": s, "value": r2(v), "kind": "delta"} for s, v in steps]
        if (
            abs(res) >= 1
        ):  # the identity holds to rounding; anything larger is shown, never hidden
            rows.append({"step": "Unexplained", "value": r2(res), "kind": "delta"})
        rows.append({"step": "Actual EBITDA", "value": r2(act), "kind": "end"})
        return _tile(
            "bridge",
            rows,
            ["gl", "plan", "deck"],
            better="up",
            subtitle=f"{Q.span_label(c.window)} · {self.blabel} · budget FX of deck {deck_id}",
            caption="Price + volume + lifting/intervention + FX + other = actual − budget EBITDA.",
            metrics=["ebitda_bridge"],
            residual=round(res, 2),
            ask="What drove EBITDA away from budget: price, volume, cost or FX?",
        )

    # ---- 4 drivers
    def drivers(self) -> dict[str, Any]:
        c = self.c
        if not self.budget:
            return _empty("drivers", f"No approved budget for FY {c.fy}.")
        lines = Q.by_line(c.db, self.budget["version_id"], c.ents, c.window)
        rows = [
            {
                "label": r["name"] or r["mgmt_line"],
                "value": r2(float(r["actual"]) - float(r["plan"])),
                "actual": r2(r["actual"]),
                "budget": r2(r["plan"]),
            }
            for r in lines
        ]
        rows = [r for r in rows if r["value"]]
        rows.sort(key=lambda r: -abs(r["value"] or 0))
        if not rows:
            return _empty(
                "drivers", f"No EBITDA lines in scope for {Q.span_label(c.window)}."
            )
        return _tile(
            "drivers",
            rows[:8],
            ["gl", "plan"],
            better="up",
            sort="none",
            subtitle=f"Actual − budget by management line, {Q.span_label(c.window)} · {self.blabel}",
            metrics=["ytd_variance"],
            ask="Which lines explain most of the EBITDA variance?",
        )

    # ---- 5 risks
    def risks(self) -> dict[str, Any]:
        c = self.c
        out: list[dict[str, Any]] = []
        for e in self.downtime_month():
            out.append(
                {
                    "item": f"Unplanned outage {e['asset_name']} ({e['start_date']} – {e['end_date']})",
                    "kind": "Risk",
                    "value": r2(e["value_usd"]),
                    "basis": f"{int(e['deferred_gross_oil_bbl']):,} bbl deferred gross × WI {float(e['wi'] or 0):.3f} "
                    f"× budget {float(e['budget_price'] or 0):.2f} USD/bbl"
                    + (f" · {e['incident_ref']}" if e.get("incident_ref") else ""),
                    "record": e["event_id"],
                }
            )
        for b in [x for x in self.breaches() if x["unfavourable"]]:
            out.append(
                {
                    "item": f"Materiality breach: {b['name']} ({b['level'].replace('_', ' ')})",
                    "kind": "Risk",
                    "value": r2(abs(float(b["variance_usd"]))),
                    "basis": f"variance vs budget {Q.month_label(c.month)} beyond the "
                    f"{b['level'].replace('_', '-')} materiality threshold",
                    "record": b["object_id"],
                }
            )
        for a in self.critical_afes():
            out.append(
                {
                    "item": f"AFE overrun risk: {a['title'] or a['afe_native']}",
                    "kind": "Risk",
                    "value": r2(float(a["eac"]) - float(a["approved"])),
                    "basis": f"EAC version {int(a['eac_version'])} of {a['eac_date']} − approved AFE",
                    "record": a["afe_id"],
                }
            )
        for d in self.disputes():
            out.append(
                {
                    "item": f"JV dispute {d['jv_name']}: {DISPUTE_KIND.get(d['kind'], d['kind'].replace('_', ' ').lower())}",
                    "kind": "Risk",
                    "value": r2(d["amount_usd"]),
                    "basis": f"open since {d['raised_on']}, periods {d['periods']}",
                    "record": d["dispute_id"],
                }
            )
        dk = Q.deck_cases(c.db, c.ents)
        if dk and dk["bbl"] and "BASE" in dk["decks"]:
            base = float(dk["decks"]["BASE"]["brent"])
            for case, kind in (("LOW", "Risk"), ("HIGH", "Opportunity")):
                d = dk["decks"].get(case)
                if not d:
                    continue
                delta = (float(d["brent"]) - base) * dk["bbl"]
                out.append(
                    {
                        "item": f"Brent {case.lower()} case 2027 ({float(d['brent']):.0f} vs {base:.0f} USD/bbl)",
                        "kind": kind,
                        "value": r2(abs(delta)),
                        "basis": f"oil revenue: {dk['bbl']:,.0f} bbl planned ({dk['plan_label']}) × Brent change; "
                        f"deck {d['deck_id']} v{d['version']}",
                        "record": d["deck_id"],
                    }
                )
        if not out:
            return _empty(
                "risks", f"No risk records in scope for {Q.month_label(c.month)}."
            )
        out.sort(key=lambda r: -(r["value"] or 0))
        return _tile(
            "risks",
            out,
            ["risk", "afe"],
            columns=[
                {"key": "item", "label": "Risk or opportunity"},
                {"key": "kind", "label": "Kind"},
                {"key": "value", "label": "Value at stake", "format": "money"},
                {"key": "basis", "label": "How it is valued"},
                {"key": "record", "label": "Record"},
            ],
            subtitle=f"From the records, {Q.month_label(c.month)} · each valued as stated",
            metrics=["critical_risks"],
            ask="Which risks carry the most value, and what is behind them?",
        )

    # ---- 6 finance cycle
    def cycle(self) -> dict[str, Any]:
        c = self.c
        cv = Q.close_version(c.db, c.month)
        rows = []
        if cv and cv["status"] == "closed":
            rows.append(
                {
                    "step": "Actuals locked (W3)",
                    "status": "Locked"
                    if cv.get("immutable_ok")
                    else "Checksum differs",
                    "record": f"{cv['close_version']} · closed {str(cv['closed_at'])[:10]} · accepted by "
                    f"{cv.get('accepted_by') or 'not recorded'}",
                }
            )
        else:
            rows.append(
                {"step": "Actuals locked (W3)", "status": "Not recorded", "record": "—"}
            )
        cm = Q.comments(c.db, c.ents, c.month)
        rows.append(
            {
                "step": "Variances explained (W4)",
                "status": f"{cm['owner']} owner comments on {cm['drafts']} drafts"
                if cm["drafts"] or cm["owner"]
                else "Not recorded",
                "record": "acceptance of the variances is not recorded",
            }
        )
        if self.le:
            rows.append(
                {
                    "step": "Forecast (W5)",
                    "status": self.le.get("label") or self.le["status"],
                    "record": f"{self.le['version_id']} · cutover {self.le['cutover_period']}"
                    + (
                        f" · approved {str(self.le['approved_at'])[:10]}"
                        if self.le.get("approved_at")
                        else ""
                    ),
                }
            )
        else:
            rows.append(
                {
                    "step": "Forecast (W5)",
                    "status": "Not recorded",
                    "record": "no latest estimate in scope",
                }
            )
        sub = Q.submissions(c.db, c.fy + 1)
        if sub["version"]:
            s = sub["by_status"]
            rows.append(
                {
                    "step": f"Budget {c.fy + 1} submissions",
                    "status": ", ".join(
                        f"{n} {k.replace('_', ' ')}" for k, n in sorted(s.items())
                    ),
                    "record": sub["version"],
                }
            )
        rows.append(
            {
                "step": "Management pack (W7)",
                "status": "Not recorded",
                "record": "no management pack record in the data",
            }
        )
        return _tile(
            "cycle",
            rows,
            ["close", "plan", "cycle"],
            columns=[
                {"key": "step", "label": "Step"},
                {"key": "status", "label": "Status"},
                {"key": "record", "label": "Record"},
            ],
            subtitle=f"{Q.month_label(c.month)} · from the close, comment and version registers",
            ask="Where is the finance cycle for this month, and what is not recorded?",
        )

    # ---- 7 oil & gas
    def operations(self) -> dict[str, Any]:
        c = self.c
        rows = []
        plan_v = f"PLAN-{self.budget['version_id']}" if self.budget else ""
        p = Q.production(c.db, c.ents, c.start, c.end, plan_v)
        if p.get("actual_days"):
            rows.append(
                {
                    "measure": "Net production",
                    "unit": "boe/d",
                    "actual": round(p["actual_boe"] / p["actual_days"], 1),
                    "plan": round(p["plan_boe"] / p["plan_days"], 1)
                    if p.get("plan_days")
                    else None,
                    "basis": f"average per day, {Q.span_label(c.window)} · plan {plan_v}",
                }
            )
        rf = Q.refining(c.db, c.ents, c.window, c.start, c.end)
        if rf:
            rows.append(
                {
                    "measure": "Refining gross margin",
                    "unit": "USD/bbl",
                    "actual": round(rf["margin"] / rf["intake"], 2),
                    "plan": None,
                    "basis": "(product revenue − crude and product cost) ÷ crude intake; the budget has no intake",
                }
            )
        cx = Q.capex_window(c.db, c.ents, c.window)
        if cx["actual"] or cx["phasing"]:
            rows.append(
                {
                    "measure": "Capex vs AFE budget",
                    "unit": "USD m",
                    "actual": round(cx["actual"] / 1e6, 1),
                    "plan": round(cx["phasing"] / 1e6, 1),
                    "basis": "capital AFE actuals vs current phasing",
                }
            )
        rows.append(
            {
                "measure": "Brent break-even",
                "unit": "USD/bbl",
                "actual": None,
                "plan": None,
                "basis": "not stored: computed only by the scenario script, not in the data",
            }
        )
        return _tile(
            "operations",
            rows,
            ["ops", "afe", "gl"],
            columns=[
                {"key": "measure", "label": "Measure"},
                {"key": "unit", "label": "Unit"},
                {"key": "actual", "label": "Actual", "format": "number1"},
                {"key": "plan", "label": "Plan", "format": "number1"},
                {"key": "basis", "label": "Basis"},
            ],
            subtitle=f"{Q.span_label(c.window)} · fields and refinery of the entities in scope",
            ask="How do production, refining and capex compare with plan?",
        )

    # ---- 8 executive brief (computed, not AI)
    def brief(self) -> dict[str, Any]:
        c = self.c
        prev = Q.shift(c.month, -1)
        months = Q.closed_months(c.db)
        if prev not in months:
            return _empty(
                "brief",
                f"No closed month before {Q.month_label(c.month)} to compare with.",
            )
        act = Q.actual_monthly(c.db, c.ents, [prev, c.month])
        rows = []
        for what, label in (("revenue", "Revenue"), ("ebitda", "EBITDA")):
            a, b = act.get(c.month, {}).get(what), act.get(prev, {}).get(what)
            if a is not None and b is not None:
                rows.append(
                    {
                        "measure": label,
                        "now": r2(a),
                        "before": r2(b),
                        "change": r2(a - b),
                    }
                )
        if self.budget:
            bud = Q.plan_monthly(
                c.db, self.budget["version_id"], c.ents, [prev, c.month]
            )
            va = act.get(c.month, {}).get("ebitda", 0.0) - bud.get(c.month, {}).get(
                "ebitda", 0.0
            )
            vb = act.get(prev, {}).get("ebitda", 0.0) - bud.get(prev, {}).get(
                "ebitda", 0.0
            )
            rows.append(
                {
                    "measure": "EBITDA variance vs budget",
                    "now": r2(va),
                    "before": r2(vb),
                    "change": r2(va - vb),
                }
            )
        for label, f in (
            ("Operating cash flow", lambda m: Q.ocf(c.db, c.ents, [m])["ocf"]),
            (
                "Capex (capital AFE actuals)",
                lambda m: Q.capex_window(c.db, c.ents, [m])["actual"],
            ),
        ):
            a, b = f(c.month), f(prev)
            rows.append(
                {"measure": label, "now": r2(a), "before": r2(b), "change": r2(a - b)}
            )
        if not rows:
            return _empty("brief", "Nothing to compare in scope.")
        return _tile(
            "brief",
            rows,
            ["gl", "plan", "risk"],
            columns=[
                {"key": "measure", "label": "Measure"},
                {"key": "now", "label": Q.month_label(c.month), "format": "money"},
                {"key": "before", "label": Q.month_label(prev), "format": "money"},
                {"key": "change", "label": "Change", "format": "money"},
            ],
            subtitle="Draft · computed, not an AI text · not accepted",
            ask="What changed since last month?",
        )


def tiles(
    tenant: Any, uid: str | None, dash: dict[str, Any], values: dict[str, Any]
) -> dict[str, Any]:
    """Every tile of D1 for these filters, its definitions, the header line and the version badges."""
    ids = [i for i, _, _ in TILES[D1]]
    c = _ctx(tenant, values)
    glossary_all = [
        {
            "metric_id": m,
            "metric_name": n,
            "version": 1,
            "status": "calculated",
            "owner": "FP&A",
            "notes": x,
            "unit": "",
            "grain": "month",
        }
        for m, n, x in GLOSSARY
    ]
    if isinstance(c, str):
        return {
            "tiles": [_empty(i, c) for i in ids],
            "glossary": [],
            "window_label": None,
            "badges": [],
            "windows": {},
        }
    d = _D1(c)
    out = []
    for i in ids:
        try:
            out.append(getattr(d, i)())
        except Exception as exc:  # noqa: BLE001 — one tile that cannot be read never blanks the dashboard
            log.warning("D1 tile %s could not be read", i, exc_info=True)
            t = _tile(i, [], [])
            t["error"] = (
                f"This tile could not be read: {str(exc).splitlines()[0][:200]}"
            )
            out.append(t)
    badges = [
        {"label": "Currency", "value": "USD", "tone": "soft"},
        {"label": "Actuals", "value": d.actuals_label(), "tone": "soft"},
    ]
    if d.budget:
        badges.append({"label": "Budget", "value": d.blabel, "tone": "soft"})
    if d.le:
        badges.append(
            {
                "label": "Latest estimate",
                "value": d.lelabel,
                "tone": "ink" if c.working else "soft",
            }
        )
        dk = Q.deck(c.db, d.le.get("deck_id"))
        if dk:
            badges.append(
                {
                    "label": "Price deck",
                    "value": f"{dk['deck_id']} v{dk['version']} · "
                    f"{str(dk['scenario']).title()}",
                    "tone": "soft",
                }
            )
    w = c.window
    return {
        "tiles": out,
        "glossary": glossary_all,
        "window_label": f"{c.scope_label} · {Q.span_label(w)} · {'working' if c.working else 'official'} versions",
        "badges": badges,
        "period": c.period,
        "windows": {"cur_start": f"{w[0]}-01", "cur_end": c.end, "asof": c.end},
    }
