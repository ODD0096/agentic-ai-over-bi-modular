"""Read-side queries for the ECL risk dashboard (database mena_ecl).

Every figure the dashboard or the insight pipeline shows comes from here.
"""

from __future__ import annotations

import os
import re
from datetime import date
from typing import Any

import psycopg
from psycopg.rows import dict_row

PERIOD_BASE = {"mom": "previous month-end", "3m": "month-end three months earlier", "qtd": "last quarter-end",
               "ytd": "first month-end of the year"}

# Thresholds that turn figures into the two badges. Stated, not hidden.
RISK_LEVELS = [(0.08, "Critical"), (0.05, "High"), (0.02, "Medium"), (0.0, "Low")]  # stage 3 share of outstanding
COVERAGE_BANDS = [(0.25, "Weak"), (0.10, "Needs Improvement"), (-1.0, "Adequate")]  # ECL growth vs base


def _dsn() -> str:
    explicit = os.environ.get("ECL_DATABASE_URL")
    if explicit:
        return explicit
    for cs in re.split(r"[,\r\n]+", os.environ.get("CONNECTION_STRINGS", "")):
        if cs.strip().endswith("/mena_ecl"):
            return cs.strip().replace("postgresql+psycopg://", "postgresql://")
    raise RuntimeError("No mena_ecl connection configured (CONNECTION_STRINGS or ECL_DATABASE_URL)")


def q(sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    # the warehouse is read through the read-only path (roadmap spec 0.5): the per-database read-only login when one is
    # configured (AO_WAREHOUSE_RO_DSN_MENA_ECL), and a read-only session in any case; never as a writer
    from auto_ontology.connectors.postgres import readonly_conninfo  # noqa: PLC0415

    with psycopg.connect(readonly_conninfo(_dsn()), row_factory=dict_row) as conn:
        rows = conn.execute(sql, params or {}).fetchall()
    return [{k: (float(v) if hasattr(v, "is_finite") else v) for k, v in r.items()} for r in rows]


BASE = """
  FROM ecl_snapshot s
  JOIN account a USING (account_id)
  JOIN customer c USING (customer_id)
  JOIN product p USING (product_id)
  JOIN region r USING (region_id)
 WHERE (%(region)s = 'all' OR r.region_name = %(region)s)
   AND (%(product)s = 'all' OR p.product_name = %(product)s)
"""


BASE_MIG = """
  FROM ecl_snapshot s
  JOIN ecl_snapshot b ON b.account_id = s.account_id AND b.snapshot_date = %(base)s
  JOIN account a ON a.account_id = s.account_id
  JOIN customer c USING (customer_id)
  JOIN product p USING (product_id)
  JOIN region r USING (region_id)
 WHERE s.snapshot_date = %(asof)s
   AND (%(region)s = 'all' OR r.region_name = %(region)s)
   AND (%(product)s = 'all' OR p.product_name = %(product)s)
"""


def snapshots() -> list[date]:
    return [r["snapshot_date"] for r in q("SELECT DISTINCT snapshot_date FROM ecl_snapshot ORDER BY 1")]


def base_date(asof: date, period: str) -> date:
    """MoM: previous month-end. QTD: last quarter-end before as-of. YTD: last year-end before as-of."""
    dates = [d for d in snapshots() if d < asof]
    if not dates:
        return asof
    if period == "mom":
        return dates[-1]
    if period == "3m":  # the reader's "90 days": the month-end three months before (data is month-end only)
        return dates[-3] if len(dates) >= 3 else dates[0]
    if period == "qtd":
        qe = [d for d in dates if d.month in (3, 6, 9, 12)]
        return qe[-1] if qe else dates[0]
    ye = [d for d in dates if d.month == 12 and d.year < asof.year]
    return ye[-1] if ye else dates[0]


def filters() -> dict[str, Any]:
    return {
        "regions": [r["region_name"] for r in q("SELECT DISTINCT region_name FROM region ORDER BY 1")],
        "products": [r["product_name"] for r in q("SELECT product_name FROM product ORDER BY product_id")],
        "snapshots": [d.isoformat() for d in snapshots()],
    }


def _band(value: float, table: list[tuple[float, str]]) -> str:
    for limit, name in table:
        if value >= limit:
            return name
    return table[-1][1]


def thresholds_of(p: dict[str, Any]) -> dict[str, Any]:
    """The risk thresholds that apply: the reader's own or the organisation's (set in p by the router)."""
    return p.get("thresholds") or {}


def kpis(p: dict[str, Any]) -> dict[str, Any]:
    t = thresholds_of(p)
    risk_levels = [(t["stage3_critical"], "Critical"), (t["stage3_high"], "High"), (t["stage3_medium"], "Medium"), (0.0, "Low")] \
        if t.get("stage3_critical") is not None else RISK_LEVELS
    coverage_bands = [(t["growth_weak"], "Weak"), (t["growth_watch"], "Needs Improvement"), (-1.0, "Adequate")] \
        if t.get("growth_weak") is not None else COVERAGE_BANDS
    rows = q(
        f"""SELECT s.snapshot_date d,
               sum(outstanding_balance) os, sum(ecl_amount) ecl,
               sum(outstanding_balance) FILTER (WHERE ifrs9_stage=2) os2,
               sum(outstanding_balance) FILTER (WHERE ifrs9_stage=3) os3,
               count(*) FILTER (WHERE ifrs9_stage=3) n3, count(*) n,
               avg(pd_12m) FILTER (WHERE ifrs9_stage<3) avg_pd
        {BASE} AND s.snapshot_date IN (%(asof)s, %(base)s) GROUP BY 1""",
        p,
    )
    by = {r["d"]: r for r in rows}
    now, then = by.get(p["asof"], {}), by.get(p["base"], {})
    mig = q(
        f"""SELECT count(*) FILTER (WHERE b.ifrs9_stage=1 AND s.ifrs9_stage>=2) to_s2,
                   count(*) FILTER (WHERE b.ifrs9_stage<3 AND s.ifrs9_stage=3) to_s3,
                   count(*) FILTER (WHERE b.ifrs9_stage=2) base_s2,
                   count(*) FILTER (WHERE b.ifrs9_stage=2 AND s.ifrs9_stage=1) cured
            {BASE_MIG}""",
        p,
    )[0]
    os_ = now.get("os") or 0
    ecl = now.get("ecl") or 0
    ecl_base = then.get("ecl") or 0
    growth = (ecl - ecl_base) / ecl_base if ecl_base else 0
    s3_share = (now.get("os3") or 0) / os_ if os_ else 0
    return {
        "outstanding": os_,
        "ecl": ecl,
        "ecl_base": ecl_base,
        "coverage": ecl / os_ if os_ else 0,
        "stage2_share": (now.get("os2") or 0) / os_ if os_ else 0,
        "stage3_share": s3_share,
        "stage3_accounts": now.get("n3") or 0,
        "accounts": now.get("n") or 0,
        "avg_pd_12m": now.get("avg_pd") or 0,
        "ecl_movement": ecl - ecl_base,
        "ecl_growth": growth,
        "migrations_to_s2": mig["to_s2"],
        "migrations_to_s3": mig["to_s3"],
        "cure_rate": mig["cured"] / mig["base_s2"] if mig["base_s2"] else 0,
        "risk_level": _band(s3_share, risk_levels),
        "coverage_band": _band(growth, coverage_bands),
        "rules": {
            "risk_level": "Stage 3 share of outstanding: " + ", ".join(
                f"≥{round(lim * 100, 2):g}% {name}" for lim, name in risk_levels[:-1]) + f", else {risk_levels[-1][1]}",
            "coverage_band": "ECL growth vs base date: " + ", ".join(
                f"≥{round(lim * 100, 2):g}% {name}" for lim, name in coverage_bands[:-1]) + f", else {coverage_bands[-1][1]}",
            "policy": t.get("source", "organisation policy"),
        },
    }


NOW = "s.snapshot_date=%(asof)s"
THEN = "s.snapshot_date=%(base)s"
BOTH = "AND s.snapshot_date IN (%(asof)s, %(base)s)"


def by_stage(p):
    return q(f"""SELECT ifrs9_stage stage,
                   count(*) FILTER (WHERE {NOW}) accounts, count(*) FILTER (WHERE {THEN}) accounts_base,
                   coalesce(sum(outstanding_balance) FILTER (WHERE {NOW}), 0) outstanding,
                   coalesce(sum(outstanding_balance) FILTER (WHERE {THEN}), 0) outstanding_base,
                   coalesce(sum(ecl_amount) FILTER (WHERE {NOW}), 0) ecl,
                   coalesce(sum(ecl_amount) FILTER (WHERE {THEN}), 0) ecl_base
                 {BASE} {BOTH} GROUP BY 1 ORDER BY 1""", p)


def high_risk_products(p):
    return q(f"""SELECT p.product_name product,
                   count(*) FILTER (WHERE {NOW} AND ifrs9_stage=2) stage2, count(*) FILTER (WHERE {NOW} AND ifrs9_stage=3) stage3,
                   count(*) FILTER (WHERE {THEN} AND ifrs9_stage=2) stage2_base, count(*) FILTER (WHERE {THEN} AND ifrs9_stage=3) stage3_base,
                   coalesce(sum(ecl_amount) FILTER (WHERE {NOW}), 0) ecl, coalesce(sum(ecl_amount) FILTER (WHERE {THEN}), 0) ecl_base
                 {BASE} {BOTH} GROUP BY 1
                 ORDER BY count(*) FILTER (WHERE {NOW} AND ifrs9_stage>=2) DESC, 1""", p)


def ecl_by_country(p):
    return q(f"""SELECT r.country_name country, r.country_code code,
                   coalesce(sum(ecl_amount) FILTER (WHERE {NOW}), 0) ecl, coalesce(sum(ecl_amount) FILTER (WHERE {THEN}), 0) ecl_base,
                   coalesce(sum(outstanding_balance) FILTER (WHERE {NOW}), 0) outstanding
                 {BASE} {BOTH} GROUP BY 1, 2 ORDER BY 3 DESC""", p)


def sector_distribution(p):
    rows = q(f"""SELECT c.sector, coalesce(sum(ecl_amount) FILTER (WHERE {NOW}), 0) ecl,
                   coalesce(sum(ecl_amount) FILTER (WHERE {THEN}), 0) ecl_base
                 {BASE} {BOTH} GROUP BY 1 ORDER BY 2 DESC""", p)
    total = sum(r["ecl"] for r in rows) or 1
    top, rest = rows[:5], rows[5:]
    out = [{"sector": r["sector"], "ecl": r["ecl"], "ecl_base": r["ecl_base"], "share": r["ecl"] / total} for r in top]
    if rest:
        e, b = sum(r["ecl"] for r in rest), sum(r["ecl_base"] for r in rest)
        out.append({"sector": "Other", "ecl": e, "ecl_base": b, "share": e / total})
    return out


def migrations_by_product(p):
    return q(f"""SELECT p.product_name product,
                   count(*) FILTER (WHERE b.ifrs9_stage=1 AND s.ifrs9_stage>=2) to_stage2,
                   count(*) FILTER (WHERE b.ifrs9_stage<3 AND s.ifrs9_stage=3) to_stage3,
                   count(*) FILTER (WHERE b.ifrs9_stage>s.ifrs9_stage) cured
                 {BASE_MIG} GROUP BY 1 ORDER BY 2 DESC, 3 DESC, 1""", p)


MOVEMENT_DIMENSIONS = {"country": "r.country_name", "sector": "c.sector"}


def ecl_movement(p, dimension: str, member: str) -> dict[str, Any]:
    """Why one country's or sector's ECL changed, account by account, as IFRS 7 groups it: accounts that moved
    stage, accounts that stayed in their stage (remeasured), new accounts, and accounts that left (repaid or
    written off). The four add up to the member's net change."""
    col = MOVEMENT_DIMENSIONS[dimension]
    rows = q(f"""
        WITH n AS (SELECT account_id, ifrs9_stage, ecl_amount FROM ecl_snapshot WHERE snapshot_date = %(asof)s),
             o AS (SELECT account_id, ifrs9_stage, ecl_amount FROM ecl_snapshot WHERE snapshot_date = %(base)s)
        SELECT
          coalesce(sum(n.ecl_amount - o.ecl_amount) FILTER (WHERE n.ifrs9_stage > o.ifrs9_stage), 0) to_worse_stage,
          count(*) FILTER (WHERE n.ifrs9_stage > o.ifrs9_stage) to_worse_stage_n,
          coalesce(sum(n.ecl_amount - o.ecl_amount) FILTER (WHERE n.ifrs9_stage < o.ifrs9_stage), 0) to_better_stage,
          count(*) FILTER (WHERE n.ifrs9_stage < o.ifrs9_stage) to_better_stage_n,
          coalesce(sum(n.ecl_amount - o.ecl_amount) FILTER (WHERE n.ifrs9_stage = o.ifrs9_stage), 0) same_stage,
          coalesce(sum(n.ecl_amount) FILTER (WHERE o.account_id IS NULL), 0) new_accounts,
          count(*) FILTER (WHERE o.account_id IS NULL) new_accounts_n,
          coalesce(-sum(o.ecl_amount) FILTER (WHERE n.account_id IS NULL), 0) left_accounts,
          count(*) FILTER (WHERE n.account_id IS NULL) left_accounts_n
        FROM n FULL JOIN o USING (account_id)
        JOIN account a ON a.account_id = coalesce(n.account_id, o.account_id)
        JOIN customer c USING (customer_id) JOIN product p USING (product_id) JOIN region r USING (region_id)
        WHERE {col} = %(member)s
          AND (%(region)s = 'all' OR r.region_name = %(region)s)
          AND (%(product)s = 'all' OR p.product_name = %(product)s)""", {**p, "member": member})
    return rows[0] if rows else {}


def largest_move(p, dimension: str, member: str) -> dict[str, Any] | None:
    """The single account whose ECL changed most within one country or sector."""
    col = MOVEMENT_DIMENSIONS[dimension]
    rows = q(f"""
        SELECT a.account_id, c.customer_name customer, o.ifrs9_stage stage_base, n.ifrs9_stage stage_now,
               coalesce(n.ecl_amount, 0) - coalesce(o.ecl_amount, 0) change
        FROM (SELECT * FROM ecl_snapshot WHERE snapshot_date = %(asof)s) n
        FULL JOIN (SELECT * FROM ecl_snapshot WHERE snapshot_date = %(base)s) o USING (account_id)
        JOIN account a ON a.account_id = coalesce(n.account_id, o.account_id)
        JOIN customer c USING (customer_id) JOIN product p USING (product_id) JOIN region r USING (region_id)
        WHERE {col} = %(member)s
          AND (%(region)s = 'all' OR r.region_name = %(region)s)
          AND (%(product)s = 'all' OR p.product_name = %(product)s)
        ORDER BY abs(coalesce(n.ecl_amount, 0) - coalesce(o.ecl_amount, 0)) DESC LIMIT 1""", {**p, "member": member})
    return rows[0] if rows else None


def stage_flows(p) -> dict[str, Any]:
    """Why the stage 2 and stage 3 balances moved: outstanding that came in from another stage, went out to one,
    arrived with new accounts, left with repaid or written-off accounts, or changed on accounts that stayed; and the
    whole book now and at the start (a shrinking book raises every share)."""
    parts = []
    for k in (2, 3):
        parts += [
            f"coalesce(sum(n.outstanding_balance) FILTER (WHERE n.ifrs9_stage={k} AND o.ifrs9_stage<>{k}), 0) in_{k}",
            f"count(*) FILTER (WHERE n.ifrs9_stage={k} AND o.ifrs9_stage<>{k}) in_{k}_n",
            f"coalesce(-sum(o.outstanding_balance) FILTER (WHERE o.ifrs9_stage={k} AND n.ifrs9_stage<>{k}), 0) out_{k}",
            f"count(*) FILTER (WHERE o.ifrs9_stage={k} AND n.ifrs9_stage<>{k}) out_{k}_n",
            f"coalesce(sum(n.outstanding_balance) FILTER (WHERE n.ifrs9_stage={k} AND o.account_id IS NULL), 0) new_{k}",
            f"coalesce(-sum(o.outstanding_balance) FILTER (WHERE o.ifrs9_stage={k} AND n.account_id IS NULL), 0) left_{k}",
            f"coalesce(sum(n.outstanding_balance - o.outstanding_balance) FILTER (WHERE n.ifrs9_stage={k} AND o.ifrs9_stage={k}), 0) stay_{k}",
        ]
    rows = q(f"""
        SELECT {', '.join(parts)},
               coalesce(sum(n.outstanding_balance), 0) book, coalesce(sum(o.outstanding_balance), 0) book_base
        FROM (SELECT * FROM ecl_snapshot WHERE snapshot_date = %(asof)s) n
        FULL JOIN (SELECT * FROM ecl_snapshot WHERE snapshot_date = %(base)s) o USING (account_id)
        JOIN account a ON a.account_id = coalesce(n.account_id, o.account_id)
        JOIN customer c USING (customer_id) JOIN product p USING (product_id) JOIN region r USING (region_id)
        WHERE (%(region)s = 'all' OR r.region_name = %(region)s)
          AND (%(product)s = 'all' OR p.product_name = %(product)s)""", p)
    return rows[0] if rows else {}


def top_exposures(p, limit=10):
    return q(f"""SELECT s.account_id, c.customer_name customer, p.product_name product, r.country_name country,
                   s.ifrs9_stage stage, b.ifrs9_stage stage_base, s.exposure_at_default ead, s.ecl_amount ecl,
                   coalesce(b.ecl_amount, 0) ecl_base
                 FROM ecl_snapshot s
                 LEFT JOIN ecl_snapshot b ON b.account_id = s.account_id AND b.snapshot_date = %(base)s
                 JOIN account a ON a.account_id = s.account_id
                 JOIN customer c USING (customer_id) JOIN product p USING (product_id) JOIN region r USING (region_id)
                 WHERE s.snapshot_date = %(asof)s AND s.ifrs9_stage >= 2
                   AND (%(region)s = 'all' OR r.region_name = %(region)s)
                   AND (%(product)s = 'all' OR p.product_name = %(product)s)
                 ORDER BY s.exposure_at_default DESC LIMIT {int(limit)}""", p)


def data_version() -> str:
    """Changes whenever the figures or the names the analysis quotes change."""
    r = q("""SELECT (SELECT max(snapshot_date)::text || '|' || count(*) || '|' || sum(ecl_amount)::text || '|' || sum(outstanding_balance)::text
                       FROM ecl_snapshot) figures,
                    (SELECT md5(string_agg(customer_id || customer_name || sector, ',' ORDER BY customer_id)) FROM customer) names,
                    (SELECT md5(string_agg(account_id || product_id || customer_id, ',' ORDER BY account_id)) FROM account) accounts""")[0]
    return f"{r['figures']}|{r['names']}|{r['accounts']}"


def stage_trend(p):
    """Per month: outstanding share and ECL per stage."""
    return q(f"""SELECT s.snapshot_date d,
                   sum(outstanding_balance) os,
                   sum(outstanding_balance) FILTER (WHERE ifrs9_stage=2) os2,
                   sum(outstanding_balance) FILTER (WHERE ifrs9_stage=3) os3,
                   count(*) FILTER (WHERE ifrs9_stage=2) n2, count(*) FILTER (WHERE ifrs9_stage=3) n3,
                   sum(ecl_amount) ecl
                 {BASE} GROUP BY 1 ORDER BY 1""", p)


def trend(p):
    """Actual ECL per month, and a baseline: outstanding at the first month's coverage."""
    rows = q(f"""SELECT s.snapshot_date d, sum(ecl_amount) ecl, sum(outstanding_balance) os
                 {BASE} GROUP BY 1 ORDER BY 1""", p)
    if not rows:
        return []
    cov0 = rows[0]["ecl"] / rows[0]["os"] if rows[0]["os"] else 0
    return [{"month": r["d"].isoformat(), "actual": r["ecl"], "baseline": r["os"] * cov0, "outstanding": r["os"]} for r in rows]


def params(region: str, product: str, period: str, asof: str | None) -> dict[str, Any]:
    snaps = snapshots()
    a = date.fromisoformat(asof) if asof else snaps[-1]
    return {"region": region or "all", "product": product or "all", "period": period, "asof": a, "base": base_date(a, period)}


def overview(p):
    return {
        "params": {k: (v.isoformat() if isinstance(v, date) else v) for k, v in p.items()},
        "kpis": kpis(p),
        "by_stage": by_stage(p),
        "high_risk_products": high_risk_products(p),
        "ecl_by_country": ecl_by_country(p),
        "sector_distribution": sector_distribution(p),
        "migrations_by_product": migrations_by_product(p),
        "top_exposures": top_exposures(p),
    }


def facts(p) -> dict[str, Any]:
    """The evidence pack the insight pipeline reasons over."""
    k = kpis(p)
    t = trend(p)
    monthly = [t[i]["actual"] - t[i - 1]["actual"] for i in range(1, len(t))]
    z = None
    if len(monthly) >= 3:
        hist = monthly[:-1]
        mu = sum(hist) / len(hist)
        sd = (sum((x - mu) ** 2 for x in hist) / len(hist)) ** 0.5
        z = (monthly[-1] - mu) / sd if sd else None
    countries = q(f"""SELECT r.country_name country,
                        sum(ecl_amount) FILTER (WHERE s.snapshot_date=%(asof)s) ecl_now,
                        sum(ecl_amount) FILTER (WHERE s.snapshot_date=%(base)s) ecl_base
                      {BASE} AND s.snapshot_date IN (%(asof)s, %(base)s) GROUP BY 1""", p)
    for c in countries:
        c["change"] = (c["ecl_now"] or 0) - (c["ecl_base"] or 0)
    countries.sort(key=lambda c: -c["change"])
    sectors = q(f"""SELECT c.sector,
                      sum(ecl_amount) FILTER (WHERE s.snapshot_date=%(asof)s) ecl_now,
                      sum(ecl_amount) FILTER (WHERE s.snapshot_date=%(base)s) ecl_base
                    {BASE} AND s.snapshot_date IN (%(asof)s, %(base)s) GROUP BY 1""", p)
    for c in sectors:
        c["change"] = (c["ecl_now"] or 0) - (c["ecl_base"] or 0)
    sectors.sort(key=lambda c: -c["change"])
    movers = q(f"""SELECT s.account_id, c.customer_name customer, b.ifrs9_stage stage_base, s.ifrs9_stage stage_now,
                     s.exposure_at_default ead, s.ecl_amount - b.ecl_amount ecl_change, s.days_past_due dpd
                   {BASE_MIG} ORDER BY ecl_change DESC LIMIT 5""", p)
    return {
        "scope": {"region": p["region"], "product": p["product"], "as_of": p["asof"].isoformat(),
                  "base_date": p["base"].isoformat(), "period": p["period"]},
        "kpis": {kk: v for kk, v in k.items() if kk != "rules"},
        "badge_rules": k["rules"],
        "stages": by_stage(p),
        "trend": t,
        "latest_month_ecl_change": monthly[-1] if monthly else None,
        "latest_month_change_zscore_vs_prior_months": z,
        "country_ecl_change": countries[:5],
        "sector_ecl_change": sectors[:5],
        "top_ecl_increases_by_account": movers,
        "migrations_by_product": migrations_by_product(p),
    }


def dashboard_datasets(p) -> dict[str, list[dict[str, Any]]]:
    """Every dataset a custom (OpenUI) dashboard may reference, for the current filters.

    Changes against the base date are added as columns, so a page can show them
    without arithmetic of its own.
    """
    k = kpis(p)
    stages = [{**r, "stage": f"Stage {r['stage']}", "outstanding_change": r["outstanding"] - r["outstanding_base"],
               "ecl_change": r["ecl"] - r["ecl_base"]} for r in by_stage(p)]
    products = [{**r, "stage23": r["stage2"] + r["stage3"], "ecl_change": r["ecl"] - r["ecl_base"]} for r in high_risk_products(p)]
    countries = [{**r, "ecl_change": r["ecl"] - r["ecl_base"]} for r in ecl_by_country(p)]
    sectors = [{**r, "ecl_change": r["ecl"] - r["ecl_base"]} for r in sector_distribution(p)]
    exposures = [{**r, "ecl_change": r["ecl"] - r["ecl_base"]} for r in top_exposures(p)]
    st = [{"month": r["d"], "stage2_share": (r["os2"] or 0) / r["os"], "stage3_share": (r["os3"] or 0) / r["os"],
           "stage2_accounts": r["n2"], "stage3_accounts": r["n3"], "ecl": r["ecl"], "outstanding": r["os"]} for r in stage_trend(p)]
    return {
        "kpis": [{key: v for key, v in k.items() if key != "rules"}],
        "stages": stages,
        "products": products,
        "countries": countries,
        "sectors": sectors,
        "migrations": migrations_by_product(p),
        "top_exposures": exposures,
        "ecl_trend": trend(p),
        "stage_trend": st,
    }
