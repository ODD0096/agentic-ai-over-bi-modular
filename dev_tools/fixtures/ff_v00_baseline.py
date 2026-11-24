# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""FF-V-00 (ROADMAP.md M0): the Halvard fixture, its independent goldens and its throw-away PostgreSQL seed.

``ff_v00/fixture.json`` is a hand-written, fictional two-entity Oil & Gas group; ``ff_v00/goldens.json`` holds the
expected values with their arithmetic; ``ff_v00/cockpit_schema.sql`` is the structure of every warehouse table the
Budgeting & FP&A cockpit binding reads. ``check_goldens`` re-derives each golden from the fixture with plain Python
(this module imports none of the code under test), so a golden can never be produced by the engine it checks.

    uv run python -m dev_tools.fixtures.ff_v00_baseline check        # hashes + goldens re-derived from the fixture
    uv run python -m dev_tools.fixtures.ff_v00_baseline seed --keep  # a throw-away database ffv00_<hex>, kept
    uv run python -m dev_tools.fixtures.ff_v00_baseline drop <name>

The seed needs PostgreSQL through the usual POSTGRES_HOST / POSTGRES_PORT / POSTGRES_USER / POSTGRES_PASSWORD.
"""

from __future__ import annotations

import argparse
import calendar
import hashlib
import json
import re
import secrets
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent / "ff_v00"
FILES = ("fixture.json", "goldens.json", "cockpit_schema.sql")
FIXTURE_VERSION = "1.7.0"
# ledger column -> the closed month it holds (actual = the last closed month)
PERIODS = {
    "actual": date(2026, 11, 1),
    "prior_year": date(2025, 11, 1),
    "oct_actual": date(2026, 10, 1),
    "jun_actual": date(2026, 6, 1),
}
PUBLICATION_LAG = timedelta(
    days=2, hours=6
)  # brent rows are published two days after their date, 06:00
PLAN_VERSIONS = ("B26", "LE-10", "LE-09")


def fixture() -> dict[str, Any]:
    return json.loads((HERE / "fixture.json").read_text())


def goldens() -> dict[str, Any]:
    return json.loads((HERE / "goldens.json").read_text())


def sha256(name: str) -> str:
    return hashlib.sha256((HERE / name).read_bytes()).hexdigest()


def manifest_hashes() -> dict[str, str]:
    """The hashes recorded in ff_v00/MANIFEST.json (the fixture version they belong to)."""
    return json.loads((HERE / "MANIFEST.json").read_text())["sha256"]


# ----------------------------------------------------------------------------------------------- daily series


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def brent_rows() -> list[tuple[date, float]]:
    """fixture.predictive.brent_daily_rule as rows (2026-01-01 has two rows, 8 and 12)."""
    rows = [(date(2026, 1, 1), 8.0), (date(2026, 1, 1), 12.0)]
    rows += [(d, 10.0) for d in _days(date(2026, 1, 2), date(2026, 1, 15))]
    rows += [(d, 20.0) for d in _days(date(2026, 1, 16), date(2026, 1, 31))]
    rows += [(d, 30.0) for d in _days(date(2026, 2, 1), date(2026, 2, 28))]
    rows += [(d, 40.0) for d in _days(date(2026, 3, 1), date(2026, 3, 10))]
    return rows


def ardent_rows() -> list[tuple[date, float]]:
    return [(d, 100.0) for d in _days(date(2026, 1, 1), date(2026, 1, 31))] + [
        (d, 90.0) for d in _days(date(2026, 2, 1), date(2026, 2, 28))
    ]


def tank_rows() -> list[tuple[date, float]]:
    return [(d, 500.0 + d.day) for d in _days(date(2026, 1, 1), date(2026, 1, 31))] + [
        (d, 600.0 + d.day) for d in _days(date(2026, 2, 1), date(2026, 2, 28))
    ]


# ----------------------------------------------------------------------------------------------- independent check


def _ebitda(fx: dict[str, Any], col: str, ccs: set[str]) -> float | None:
    vals = [r[col] for r in fx["ledger"] if r["cost_centre_id"] in ccs]
    return None if any(v is None for v in vals) else sum(vals)


def check_goldens() -> list[str]:
    """Re-derive the goldens from fixture.json with plain arithmetic; return the mismatches (empty: all agree)."""
    fx, g = fixture(), goldens()["cases"]
    bad: list[str] = []

    def eq(name: str, got: Any, want: Any, rel: float = 1e-9) -> None:
        if got is None or want is None:
            if got is not want:
                bad.append(f"{name}: derived {got!r}, golden {want!r}")
        elif abs(float(got) - float(want)) > rel * max(1.0, abs(float(want))):
            bad.append(f"{name}: derived {got!r}, golden {want!r}")

    cc = {c["cost_centre_id"]: c for c in fx["cost_centres"]}
    g1 = g["G01_actual_vs_comparators"]
    for cid, want in g1["by_cost_centre"].items():
        for col in ("actual", "prior_year", *PLAN_VERSIONS):
            eq(f"G01 {cid} {col}", _ebitda(fx, col, {cid}), want[col])
    for ent, want in g1["by_entity"].items():
        ccs = {k for k, c in cc.items() if c["entity_id"] == ent}
        a, b, f, p = (
            _ebitda(fx, c, ccs)
            for c in (
                "actual",
                "B26",
                "LE-09",
                "prior_year",
            )  # LE-09: the last approved forecast (owner)
        )
        eq(f"G01 {ent} vs_budget", a - b, want["vs_budget"])
        eq(f"G01 {ent} vs_prior", a - p, want["vs_prior"])
        eq(f"G01 {ent} vs_forecast", None if f is None else a - f, want["vs_forecast"])
    for reg, want in g1["by_region"].items():
        ccs = {k for k, c in cc.items() if c["region_id"] == reg}
        eq(
            f"G01 {reg} vs_budget",
            _ebitda(fx, "actual", ccs) - _ebitda(fx, "B26", ccs),
            want["vs_budget"],
        )
    eq(
        "G01 group",
        _ebitda(fx, "actual", set(cc)) - _ebitda(fx, "B26", set(cc)),
        g1["group"]["vs_budget"],
    )

    # G02 / G03: the textbook decomposition, written out
    d = fx["bridge_detail"]["same_unit"]
    act = sum(r["actual_volume"] * r["actual_price"] for r in d)
    bud = sum(r["budget_volume"] * r["budget_price"] for r in d)
    tav, tbv = sum(r["actual_volume"] for r in d), sum(r["budget_volume"] for r in d)
    mix = sum(
        (r["actual_volume"] - tav * r["budget_volume"] / tbv) * r["budget_price"]
        for r in d
    )
    vol = sum(
        (tav * r["budget_volume"] / tbv - r["budget_volume"]) * r["budget_price"]
        for r in d
    )
    price = sum((r["actual_price"] - r["budget_price"]) * r["actual_volume"] for r in d)
    g2 = g["G02_variance_bridge"]
    eq("G02 actual", act, g2["actual"])
    eq("G02 budget", bud, g2["budget"])
    for k, v in (
        ("volume", vol),
        ("mix", mix),
        ("price", price),
        ("residual", act - bud - vol - mix - price),
    ):
        eq(f"G02 {k}", v, g2["components"][k])
    eq(
        "G03 mixed volume",
        sum((r["actual_volume"] - r["budget_volume"]) * r["budget_price"] for r in d),
        g["G03_units"]["mixed_unit_bridge"]["volume"],
    )

    # G03 / G06: Upstream fields only, rates x days
    days = fx["periods"]["days_in_actual_month"]
    fields = [a["asset_id"] for a in fx["assets"] if a["asset_type"] == "field"]
    prod = {p["asset_id"]: p for p in fx["production"]}
    ua = sum(prod[a]["actual_volume"] * days for a in fields)
    up = sum(prod[a]["plan_volume"] * days for a in fields)
    g3 = g["G03_units"]
    eq("G03 upstream kboe actual", ua, g3["upstream_production_kboe"]["actual"])
    eq("G03 upstream kboe plan", up, g3["upstream_production_kboe"]["plan"])
    eq(
        "G03 illegal sum",
        sum(p["actual_volume"] * days for p in fx["production"]),
        g3["illegal_sum_if_all_assets_added"]["actual"],
    )
    field_cc = {c["asset_id"]: k for k, c in cc.items() if c["asset_id"] in fields}
    opex = {
        col: -sum(
            r[col]
            for r in fx["ledger"]
            if r["cost_centre_id"] in field_cc.values() and r["account_id"] == "5000"
        )
        for col in ("actual", "B26")
    }
    eq(
        "G03 lifting actual",
        opex["actual"] * 1000 / ua,
        g3["lifting_cost_usd_per_boe"]["actual"],
    )
    eq(
        "G03 lifting plan",
        opex["B26"] * 1000 / up,
        g3["lifting_cost_usd_per_boe"]["plan"],
    )
    g6 = g["G06_price_volume_fx"]["upstream_bridge"]["by_field"]
    for a in fields:
        rows = [r for r in fx["ledger"] if r["cost_centre_id"] == field_cc[a]]
        rev = {
            c: sum(r[c] for r in rows if r["account_id"] == "4000")
            for c in ("actual", "B26")
        }
        ox = {
            c: sum(r[c] for r in rows if r["account_id"] == "5000")
            for c in ("actual", "B26")
        }
        va, vp = prod[a]["actual_volume"] * days, prod[a]["plan_volume"] * days
        volume = (va - vp) * rev["B26"] / vp
        pr = (rev["actual"] - rev["B26"]) - volume
        lift = ox["actual"] - ox["B26"]
        total = _ebitda(fx, "actual", {field_cc[a]}) - _ebitda(fx, "B26", {field_cc[a]})
        for k, v in (
            ("volume", volume),
            ("price", pr),
            ("lifting", lift),
            ("other", total - pr - volume - lift),
            ("total", total),
        ):
            eq(f"G06 {a} {k}", v, g6[a][k])
    fxr, fc = fx["fx"][0], fx["fx_case"]
    eq(
        "G06 fx effect",
        fc["amount_local"] * (fxr["actual_average_rate"] - fxr["budget_rate"]),
        g["G06_price_volume_fx"]["fx_translation"]["fx_effect"],
        rel=1e-9,
    )

    # G07: day-weighted monthly averages of daily averages
    def monthly(rows: list[tuple[date, float]], how: str) -> dict[str, float]:
        by_day: dict[date, list[float]] = {}
        for dd, v in rows:
            by_day.setdefault(dd, []).append(v)
        out: dict[str, list[float]] = {}
        last: dict[str, float] = {}
        for dd in sorted(by_day):
            day_val = (
                sum(by_day[dd]) / len(by_day[dd])
                if how in ("avg", "avg_days")
                else sum(by_day[dd])
            )
            out.setdefault(dd.strftime("%Y-%m"), []).append(day_val)
            last[dd.strftime("%Y-%m")] = day_val
        if how == "stock":
            return last
        if how == "avg_days":
            return out
        return {
            m: (sum(v) / len(v) if how in ("avg", "per_day") else sum(v))
            for m, v in out.items()
        }

    g7 = g["G07_monthly_aggregation"]
    b = monthly(brent_rows(), "avg")
    eq("G07 brent jan", b["2026-01"], g7["spec_1_brent_avg_USD_per_bbl"]["2026-01"])
    eq("G07 brent feb", b["2026-02"], g7["spec_1_brent_avg_USD_per_bbl"]["2026-02"])
    for m in ("2026-01", "2026-02"):
        eq(
            f"G07 sum {m}",
            monthly(ardent_rows(), "sum")[m],
            g7["spec_2_production_sum_kbbl"][m],
        )
        eq(
            f"G07 per_day {m}",
            monthly(ardent_rows(), "per_day")[m],
            g7["spec_3_production_per_day_kbbl_d"][m],
        )
        eq(
            f"G07 stock {m}",
            monthly(tank_rows(), "stock")[m],
            g7["spec_4_inventory_stock_kbbl"][m],
        )

    # G01 year to date: every closed month (June, October, November), and quarter to date for contrast
    ytd = g1["ytd_2026"]
    closed = (("jun_actual", "jun_B26"), ("oct_actual", "oct_B26"), ("actual", "B26"))

    def var(ccs: set[str], months: tuple[tuple[str, str], ...]) -> float:
        return sum(_ebitda(fx, a, ccs) - _ebitda(fx, b, ccs) for a, b in months)

    eq("G01 ytd vs_budget", var(set(cc), closed), ytd["vs_budget"])
    eq("G01 ytd actual", sum(_ebitda(fx, a, set(cc)) for a, _ in closed), ytd["actual"])
    eq("G01 ytd budget", sum(_ebitda(fx, b, set(cc)) for _, b in closed), ytd["B26"])
    eq("G01 quarter to date", var(set(cc), closed[1:]), ytd["illegal_quarter_to_date"])
    for reg in ("RN", "RS"):
        ccs = {k for k, c in cc.items() if c["region_id"] == reg}
        eq(f"G01 ytd {reg}", var(ccs, closed), ytd[f"region_{reg}_vs_budget"])
    eq(
        "G01 ytd illegal with December",
        ytd["vs_budget"] - _ebitda(fx, "dec_B26", set(cc)),
        ytd["illegal_if_open_month_included"],
    )

    # G07 point in time: a month is known when its last row is published
    pit = g7["pit_availability"]
    last: dict[str, datetime] = {}
    for dd, _v in brent_rows():
        at = datetime.combine(dd, datetime.min.time()) + PUBLICATION_LAG
        last[dd.strftime("%Y-%m")] = max(last.get(dd.strftime("%Y-%m"), at), at)
    for m in ("2026-01", "2026-02"):
        if last[m].isoformat() != pit["available_at"][m]:
            bad.append(
                f"G07 pit {m}: derived {last[m].isoformat()}, golden {pit['available_at'][m]}"
            )
    known = sorted(
        m
        for m in ("2026-01", "2026-02")
        if last[m] <= datetime.fromisoformat(pit["known_at"])
    )
    if known != pit["months_known"]:
        bad.append(f"G07 pit known: derived {known}, golden {pit['months_known']}")
    dp, gd = fx["predictive"]["driver_pit_case"], g7["driver_pit"]
    seen: list[float] = []
    for v, k in zip(dp["values"], dp["known"], strict=True):
        seen.append(v if k <= dp["known_at"] else seen[-1])
    if seen != gd["drivers"]:
        bad.append(f"G07 driver pit: derived {seen}, golden {gd['drivers']}")

    # comparator rule (owner decision 22 Nov 2026: the last approved forecast), and what the newest draft would give
    rule = g1["comparator_rule"]
    for ent in ("HUP", "HDN"):
        ccs = {k for k, c in cc.items() if c["entity_id"] == ent}
        f09 = _ebitda(fx, "LE-09", ccs)
        eq(
            f"G01 vs LE-09 {ent}",
            None if f09 is None else _ebitda(fx, "actual", ccs) - f09,
            rule["vs_published_LE09"][ent],
        )
        f10 = _ebitda(fx, "LE-10", ccs)
        eq(
            f"G01 vs LE-10 {ent}",
            None if f10 is None else _ebitda(fx, "actual", ccs) - f10,
            rule["vs_working_LE10"][ent],
        )
    eq(
        "G01 revenue actual",
        sum(r["actual"] for r in fx["ledger"] if r["account_id"] == "4000"),
        g1["revenue"]["actual"],
    )
    eq(
        "G01 revenue B26",
        sum(r["B26"] for r in fx["ledger"] if r["account_id"] == "4000"),
        g1["revenue"]["B26"],
    )

    # G02 the rest: an unexplained difference and the two-test materiality rule
    wu = g2["with_unexplained"]
    eq(
        "G02 unexplained residual",
        wu["actual"] - bud - vol - mix - price,
        wu["residual"],
    )
    for m in g2["materiality"]:
        both = (
            abs(m["variance"]) >= m["abs"]
            and abs(m["variance"]) >= abs(m["budget"]) * m["pct"] / 100
        )
        if both is not m["material"]:
            bad.append(
                f"G02 materiality {m['variance']}/{m['budget']}: derived {both}, golden {m['material']}"
            )
    eq(
        "G03 illegal plan",
        sum(p["plan_volume"] * days for p in fx["production"]),
        g3["illegal_sum_if_all_assets_added"]["plan"],
    )
    rs = g["G04_scope_and_gl_reconciliation"]["upstream_investigation_region_RS"]
    rs_fields = [
        a["asset_id"]
        for a in fx["assets"]
        if a["asset_type"] == "field" and a["region_id"] == "RS"
    ]
    eq(
        "G04 RS actual",
        sum(prod[a]["actual_volume"] * days for a in rs_fields),
        rs["production_kboe_actual"],
    )
    eq(
        "G04 RS plan",
        sum(prod[a]["plan_volume"] * days for a in rs_fields),
        rs["production_kboe_plan"],
    )
    met = g["G06_price_volume_fx"]["upstream_bridge"]["metrics"]
    fcc = set(field_cc.values())
    eq(
        "G06 metric ebitda actual",
        _ebitda(fx, "actual", fcc),
        met["upstream_ebitda"]["actual"],
    )
    eq(
        "G06 metric ebitda budget",
        _ebitda(fx, "B26", fcc),
        met["upstream_ebitda"]["budget"],
    )
    eq(
        "G06 metric ebitda prior",
        _ebitda(fx, "prior_year", fcc),
        met["upstream_ebitda"]["prior_year"],
    )
    eq(
        "G06 metric ebitda LE-09",
        _ebitda(fx, "LE-09", fcc),
        met["upstream_ebitda"]["forecast_le_prev"],
    )
    for col, key in (("actual", "actual"), ("B26", "budget")):
        eq(
            f"G06 metric revenue {key}",
            sum(
                r[col]
                for r in fx["ledger"]
                if r["cost_centre_id"] in fcc and r["account_id"] == "4000"
            ),
            met["upstream_revenue"][key],
        )
    ft = g["G06_price_volume_fx"]["fx_translation"]
    eq("G06 fx budget", fc["amount_local"] * fxr["budget_rate"], ft["at_budget_rate"])
    eq(
        "G06 fx actual",
        fc["amount_local"] * fxr["actual_average_rate"],
        ft["at_actual_rate"],
    )
    eq(
        "G06 group revenue translated",
        fc["hup_revenue_usd"] + fc["amount_local"] * fxr["actual_average_rate"],
        ft["fx_case_group_revenue_2026_09"],
    )
    eq(
        "G07 illegal jan",
        sum(monthly(brent_rows(), "avg_days")["2026-01"]),
        g7["illegal_if_summed"]["2026-01"],
    )
    eq(
        "G07 illegal feb",
        sum(monthly(brent_rows(), "avg_days")["2026-02"]),
        g7["illegal_if_summed"]["2026-02"],
    )
    sv = [r["value"] for r in fx["predictive"]["simple_avg_case"]["rows"]]
    eq("G07 simple avg", sum(sv) / len(sv), g7["spec_5_simple_avg"]["2026-04"])
    eq("G07 simple sum", sum(sv), g7["spec_5_simple_avg"]["illegal_sum"])

    # G11 (M1 FF-V-01): the share of the KPI the investigation explains, and the volume driver under a region filter
    g11 = g["G11_scope_of_the_investigation"]
    for key, ccs in (
        ("all", set(cc)),
        ("region_RS", {k for k, c in cc.items() if c["region_id"] == "RS"}),
    ):
        fc11 = {k for k in ccs if cc[k]["asset_id"] in fields}
        want = g11[key]
        eq(
            f"G11 {key} all actual",
            _ebitda(fx, "actual", ccs),
            want["all_segments"]["actual"],
        )
        eq(
            f"G11 {key} all budget",
            _ebitda(fx, "B26", ccs),
            want["all_segments"]["budget"],
        )
        eq(
            f"G11 {key} fields actual",
            _ebitda(fx, "actual", fc11),
            want["upstream_fields"]["actual"],
        )
        eq(
            f"G11 {key} fields budget",
            _ebitda(fx, "B26", fc11),
            want["upstream_fields"]["budget"],
        )
        eq(
            f"G11 {key} other",
            (_ebitda(fx, "actual", ccs) - _ebitda(fx, "B26", ccs))
            - (_ebitda(fx, "actual", fc11) - _ebitda(fx, "B26", fc11)),
            want["other_segments_gap"],
        )
    rs_fields = [
        a
        for a in fields
        if next(x for x in fx["assets"] if x["asset_id"] == a)["region_id"] == "RS"
    ]
    ratio = sum(prod[a]["actual_volume"] for a in rs_fields) / sum(
        prod[a]["plan_volume"] for a in rs_fields
    )
    rs_up_rev = sum(
        r["B26"]
        for r in fx["ledger"]
        if r["account_id"] == "4000"
        and cc[r["cost_centre_id"]]["region_id"] == "RS"
        and cc[r["cost_centre_id"]]["entity_id"] == "HUP"
    )
    eq(
        "G11 driver volume RS",
        rs_up_rev * (ratio - 1),
        g11["driver_volume"]["region_RS"],
    )

    # G12 (M1 FF-V-02): the four largest accounts per comparison, the rest as Other accounts
    g12 = g["G12_ranking_and_other_accounts"]
    rf1 = [r for r in fx["ledger"] if r["cost_centre_id"] == g12["cost_centre"]]
    ranked = sorted(rf1, key=lambda r: -abs(r["actual"] - r["B26"]))
    shown = sorted(
        r["account_id"] for r in ranked[:4] if abs(r["actual"] - r["B26"]) >= 0.5
    )
    if shown != sorted(g12["vs_budget"]["shown"]):
        bad.append(
            f"G12 shown vs budget: derived {shown}, golden {g12['vs_budget']['shown']}"
        )
    eq(
        "G12 other vs budget",
        sum(r["actual"] - r["B26"] for r in rf1 if r["account_id"] not in shown),
        g12["vs_budget"]["other_accounts"],
    )
    for v in ("LE-09", "LE-10"):
        top = max(rf1, key=lambda r: abs(r["actual"] - r[v]))
        if top["account_id"] != g12["vs_forecast_either_version"]["shown_includes"]:
            bad.append(f"G12 largest vs {v}: derived {top['account_id']}")
        eq(
            f"G12 5400 vs {v}",
            next(r for r in rf1 if r["account_id"] == "5400")["actual"]
            - next(r for r in rf1 if r["account_id"] == "5400")[v],
            g12["vs_forecast_either_version"]["account_5400"],
        )

    # G08 / G09: the one-month statements, by hand
    st = fx["statements"]
    g8 = g["G08_statements"]
    gross: dict[str, float] = {}
    for e in st["entities"]:
        o, dr = e["opening"], {k: v[st["periods"][0]] for k, v in e["drivers"].items()}
        wf = st["workforce"][e["entity_id"]][st["periods"][0]]
        dim = calendar.monthrange(*map(int, st["periods"][0].split("-")))[1]
        rev = dr["revenue"]
        cogs = rev * dr["cogs_pct"] / 100
        pers = wf["opening_fte"] * wf["cost_per_fte_month"]
        ebitda = rev - cogs - pers - dr["other_opex"]
        ar = rev * dr["dso_days"] / dim
        inv = cogs * dr["dio_days"] / dim
        purch = inv - o["inventory"] + cogs
        ap = purch * dr["dpo_days"] / dim
        coll = o["ar"] + rev - ar
        supp = o["ap"] + purch - ap
        cfo = coll - supp - pers - dr["other_opex"]
        cash = o["cash"] + cfo
        equity = o["equity"] + ebitda
        want = g8["entities"][e["entity_id"]]
        for k, v in (
            ("revenue", rev),
            ("cogs", -cogs),
            ("personnel", -pers),
            ("ebitda", ebitda),
            ("ar", ar),
            ("ap", ap),
            ("collections", coll),
            ("supplier_payments", supp),
            ("cfo", cfo),
            ("closing_cash", cash),
            ("equity", equity),
            ("total_assets", cash + ar + inv),
            ("liabilities_and_equity", ap + equity),
        ):
            eq(f"G08 {e['entity_id']} {k}", v, want[k])
            gross[k] = gross.get(k, 0.0) + v
    for k in (
        "revenue",
        "cogs",
        "ebitda",
        "closing_cash",
        "cfo",
        "ar",
        "ap",
        "collections",
        "supplier_payments",
    ):
        eq(f"G08 group {k}", gross[k], g8["group_gross"][k])
    net = dict(gross)
    for rule in st["intercompany"]:
        for line in rule["lines"]:
            net[line] = net[line] + (
                rule["amount"] if line == "cogs" else -rule["amount"]
            )
    for k in ("revenue", "cogs", "ebitda", "ar", "ap", "closing_cash"):
        eq(
            f"G09 group net {k}",
            net[k],
            g["G09_opening_bs_and_intercompany"]["group_net_of_ic"][k],
        )
    return bad


# ----------------------------------------------------------------------------------------------- throw-away database


def _admin_conn() -> Any:
    import psycopg  # noqa: PLC0415

    from auto_ontology.server import tenancy  # noqa: PLC0415 — the platform's own DSN rules

    return psycopg.connect(tenancy._dsn("postgres"), autocommit=True, connect_timeout=5)


def dsn(dbname: str) -> str:
    from auto_ontology.server import tenancy  # noqa: PLC0415

    return tenancy._dsn(dbname)


def create_db() -> str:
    name = f"ffv00_{secrets.token_hex(5)}"
    with _admin_conn() as c:
        c.execute(f'CREATE DATABASE "{name}"')
    return name


def drop_db(name: str) -> None:
    """Drop a throw-away database this module created (``ffv00_`` + 10 hex digits); refuse any other name."""
    from psycopg import sql  # noqa: PLC0415

    if not re.fullmatch(r"ffv00_[0-9a-f]{10}", name):
        raise ValueError("only an ffv00_<10 hex> throw-away database is dropped")
    with _admin_conn() as c:
        c.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                sql.Identifier(name)
            )
        )


def seed(name: str) -> dict[str, int]:
    """Create the cockpit warehouse structure and the predictive source tables in database ``name`` and load the
    fixture. Returns the row count per table."""
    import psycopg  # noqa: PLC0415

    fx = fixture()
    acc = {a["account_id"]: a for a in fx["gl_accounts"]}
    counts: dict[str, int] = {}
    with psycopg.connect(dsn(name), autocommit=False) as c:
        c.execute((HERE / "cockpit_schema.sql").read_text())

        def put(table: str, cols: list[str], rows: list[tuple[Any, ...]]) -> None:
            if rows:
                ph = ", ".join(["%s"] * len(cols))
                with c.cursor() as cur:
                    cur.executemany(
                        f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph})", rows
                    )
            counts[table] = len(rows)

        put(
            "erp_fin.legal_entity",
            ["entity_id", "entity_name", "entity_short_name", "segment"],
            [
                (e["entity_id"], e["entity_name"], e["entity_short_name"], e["segment"])
                for e in fx["legal_entities"]
            ],
        )
        put(
            "erp_fin.region",
            ["region_id", "region_name"],
            [(r["region_id"], r["region_name"]) for r in fx["regions"]],
        )
        # assets before cost centres (cost_centre.asset_id references ops.asset)
        put(
            "ops.asset",
            [
                "asset_id",
                "asset_name",
                "entity_id",
                "region_id",
                "volume_unit",
                "asset_type",
            ],
            [
                (
                    a["asset_id"],
                    a["asset_name"],
                    a["entity_id"],
                    a["region_id"],
                    a["volume_unit"],
                    a["asset_type"],
                )
                for a in fx["assets"]
            ],
        )
        put(
            "erp_fin.cost_centre",
            [
                "cost_centre_id",
                "cost_centre_name",
                "entity_id",
                "region_id",
                "asset_id",
            ],
            [
                (
                    x["cost_centre_id"],
                    x["cost_centre_name"],
                    x["entity_id"],
                    x["region_id"],
                    x["asset_id"],
                )
                for x in fx["cost_centres"]
            ],
        )
        put(
            "erp_fin.gl_account",
            [
                "account_id",
                "account_name",
                "account_class",
                "pl_sign",
                "is_controllable",
            ],
            [
                (
                    a["account_id"],
                    a["account_name"],
                    a["account_class"],
                    a["pl_sign"],
                    True,
                )
                for a in fx["gl_accounts"]
            ],
        )
        put(
            "erp_fin.plan_version",
            [
                "version_id",
                "version_name",
                "version_type",
                "fiscal_year",
                "status",
                "status_date",
            ],
            [
                (
                    v["version_id"],
                    v["version_name"],
                    v["version_type"],
                    v["fiscal_year"],
                    v["status"],
                    v["status_date"],
                )
                for v in fx["plan_versions"]
            ],
        )
        gl, pl = [], []
        status = {v["version_id"]: v for v in fx["plan_versions"]}
        for i, r in enumerate(fx["ledger"]):
            a = acc[r["account_id"]]
            for col in ("actual", "prior_year", "oct_actual", "jun_actual"):
                p = PERIODS[col]
                amt = r[col]
                gl.append(
                    (
                        f"FFV00-{col.upper()}-{i:03d}",
                        p,
                        p,
                        r["account_id"],
                        r["cost_centre_id"],
                        amt * a["pl_sign"],
                        a["pl_line"],
                        amt,
                    )
                )
            for v, col, month in [(v, v, PERIODS["actual"]) for v in PLAN_VERSIONS] + [
                ("B26", "oct_B26", PERIODS["oct_actual"]),
                ("B26", "jun_B26", PERIODS["jun_actual"]),
                ("B26", "dec_B26", date(2026, 12, 1)),  # budgeted, not yet closed
            ]:
                if r[col] is None:
                    continue  # no row: a missing comparator, never a zero
                pl.append(
                    (
                        v,
                        month,
                        r["account_id"],
                        r["cost_centre_id"],
                        r[col] * a["pl_sign"],
                        status[v]["version_type"],
                        status[v]["status"],
                        a["pl_line"],
                        r[col],
                    )
                )
        put(
            "erp_fin.gl_line",
            [
                "document_id",
                "posting_date",
                "fiscal_period",
                "account_id",
                "cost_centre_id",
                "amount_usd_m",
                "pl_line",
                "pl_amount_usd_m",
            ],
            gl,
        )
        put(
            "erp_fin.plan_line",
            [
                "version_id",
                "fiscal_period",
                "account_id",
                "cost_centre_id",
                "amount_usd_m",
                "version_type",
                "version_status",
                "pl_line",
                "pl_amount_usd_m",
            ],
            pl,
        )
        put(
            "ops.production_monthly",
            ["asset_id", "fiscal_period", "plan_volume", "actual_volume"],
            [
                (
                    p["asset_id"],
                    p["fiscal_period"],
                    p["plan_volume"],
                    p["actual_volume"],
                )
                for p in fx["production"]
            ],
        )
        put(
            "mkt.fx_rate_monthly",
            ["rate_month", "currency_pair", "budget_rate", "actual_average_rate"],
            [
                (
                    r["rate_month"],
                    r["currency_pair"],
                    r["budget_rate"],
                    r["actual_average_rate"],
                )
                for r in fx["fx"]
            ],
        )
        # the predictive source tables (spec targets read these through dataset.series)
        c.execute(
            "CREATE SCHEMA ffv00; CREATE TABLE ffv00.brent_daily (obs_date date, price_usd_bbl numeric, published_at timestamp); "
            "CREATE TABLE ffv00.ardent_daily (obs_date date, volume_kbbl numeric); "
            "CREATE TABLE ffv00.tank_daily (obs_date date, stock_kbbl numeric); "
            "CREATE TABLE ffv00.simple_avg (obs_date date, value numeric)"
        )
        put(
            "ffv00.brent_daily",
            ["obs_date", "price_usd_bbl", "published_at"],
            [
                (d, v, datetime.combine(d, datetime.min.time()) + PUBLICATION_LAG)
                for d, v in brent_rows()
            ],
        )
        put("ffv00.ardent_daily", ["obs_date", "volume_kbbl"], ardent_rows())
        put("ffv00.tank_daily", ["obs_date", "stock_kbbl"], tank_rows())
        put(
            "ffv00.simple_avg",
            ["obs_date", "value"],
            [
                (r["obs_date"], r["value"])
                for r in fx["predictive"]["simple_avg_case"]["rows"]
            ],
        )
        c.commit()
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    s = sub.add_parser("seed")
    s.add_argument(
        "--keep",
        action="store_true",
        help="keep the database (default: drop it after the row counts)",
    )
    d = sub.add_parser("drop")
    d.add_argument("name")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        hashes = {n: sha256(n) for n in FILES}
        recorded = manifest_hashes()
        print(
            json.dumps({"fixture_version": FIXTURE_VERSION, "sha256": hashes}, indent=2)
        )
        bad = [
            f"{n}: sha256 {h} differs from MANIFEST {recorded.get(n)}"
            for n, h in hashes.items()
            if recorded.get(n) != h
        ]
        bad += check_goldens()
        for line in bad:
            print("MISMATCH", line)
        print(
            "OK: goldens re-derived from the fixture, hashes match the manifest"
            if not bad
            else f"{len(bad)} mismatch(es)"
        )
        return 1 if bad else 0
    if a.cmd == "seed":
        name = create_db()
        try:
            counts = seed(name)
            print(json.dumps({"database": name, "rows": counts}, indent=2))
        finally:
            if not a.keep:
                drop_db(name)
                print(f"dropped {name}")
        return 0
    drop_db(a.name)
    return 0


if __name__ == "__main__":
    sys.exit(main())


def create_db_or_skip() -> str:
    """create_db for the tests: an unreachable PostgreSQL is a skip (BLOCKED), so a database case is never reported as
    passed, failed or xfail without having run."""
    import psycopg  # noqa: PLC0415
    import pytest  # noqa: PLC0415

    try:
        return create_db()
    except psycopg.OperationalError as exc:
        pytest.skip(
            f"BLOCKED: PostgreSQL unreachable ({str(exc).splitlines()[0][:120]})"
        )
