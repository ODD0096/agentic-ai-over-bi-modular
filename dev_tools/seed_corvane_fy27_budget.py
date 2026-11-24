"""Corvane Energy Group (fictional): the draft FY27 budget, so the forecast block's plan line runs past December.

In November the next year's budget is being prepared: "Budget FY27 v1" (version BUD-27, status draft) is written into
the warehouse's own plan tables (erp_fin.plan_version, erp_fin.plan_line) and reaches the dashboards through the
binding and the metric registry like every other plan. The rule, stated here and in the version's lines: each 2027
month = the same 2026 month of the working latest estimate (LE-10) per account and cost centre, revenue +2% and every
cost line +3% (cost inflation). The capital budget and the production plan go with it (owner, 19 Nov 2026: Scenario
Planning's Capex and Production volume rows): each 2027 month's capex budget per entity = the same 2026 month's budget
+3%, with no actual or estimate yet; each asset's production plan for Nov–Dec 2026 and every 2027 month = its 2026
plan level (the plan is set per asset per year), with no actual yet. Nothing else in the warehouse changes; FY26 still
reads Budget FY26 v4 (the cockpit picks the budget of the year it shows).

Idempotent: a second run leaves the database as it is.

    python dev_tools/seed_corvane_fy27_budget.py

Connection: POSTGRES_HOST / POSTGRES_PORT / POSTGRES_USER / POSTGRES_PASSWORD from the environment (.env).
"""

from __future__ import annotations

import os

TARGET_DB = "corvane_energy_group"

SQL = """
INSERT INTO erp_fin.plan_version (version_id, version_name, version_type, fiscal_year, status, status_date)
VALUES ('BUD-27', 'Budget FY27 v1', 'budget', 2027, 'draft', DATE '2026-11-15')
ON CONFLICT (version_id) DO NOTHING;

INSERT INTO erp_fin.plan_line (version_id, fiscal_period, account_id, cost_centre_id, amount_usd_m, version_type,
                               version_status, pl_line, pl_amount_usd_m)
SELECT 'BUD-27', (l.fiscal_period + INTERVAL '1 year')::date, l.account_id, l.cost_centre_id,
       round(l.amount_usd_m * f.k, 4), 'budget', 'draft', l.pl_line, round(l.pl_amount_usd_m * f.k, 4)
  FROM erp_fin.plan_line l
  CROSS JOIN LATERAL (SELECT CASE WHEN l.pl_line = 'Revenue' THEN 1.02 ELSE 1.03 END AS k) f
 WHERE l.version_id = 'LE-10'
ON CONFLICT (version_id, fiscal_period, account_id, cost_centre_id) DO NOTHING;

INSERT INTO capex.capex_monthly (entity_id, fiscal_period, budget_usd_m, actual_usd_m, latest_estimate_usd_m)
SELECT entity_id, (fiscal_period + INTERVAL '1 year')::date, round(budget_usd_m * 1.03, 4), NULL, NULL
  FROM capex.capex_monthly WHERE extract(year FROM fiscal_period) = 2026
ON CONFLICT (entity_id, fiscal_period) DO NOTHING;

INSERT INTO ops.production_monthly (asset_id, fiscal_period, plan_volume, actual_volume)
SELECT l.asset_id, m.m::date, l.plan_volume, NULL
  FROM (SELECT DISTINCT ON (asset_id) asset_id, plan_volume FROM ops.production_monthly
         WHERE extract(year FROM fiscal_period) = 2026 ORDER BY asset_id, fiscal_period DESC) l
 CROSS JOIN generate_series(DATE '2026-11-01', DATE '2027-12-01', INTERVAL '1 month') AS m(m)
ON CONFLICT (asset_id, fiscal_period) DO NOTHING;
"""


def _dsn(db: str) -> str:
    return (
        f"host={os.environ.get('POSTGRES_HOST', '127.0.0.1')} port={os.environ.get('POSTGRES_PORT', '5432')} "
        f"user={os.environ.get('POSTGRES_USER', 'postgres')} password={os.environ.get('POSTGRES_PASSWORD', '')} "
        f"dbname={db}"
    )


def seed(db: str = TARGET_DB) -> int:
    """Write the draft FY27 budget into ``db``: each statement whose table the database has (the warehouse has all;
    a source system copy, e.g. corvane_erp_finance, the ones of its own schemas, so source and warehouse reconcile).
    The number of BUD-27 plan lines afterwards (0 where the database has no plan lines)."""
    import psycopg  # noqa: PLC0415

    with psycopg.connect(_dsn(db), autocommit=True) as c:
        has = {r[0] for r in c.execute(
            "SELECT table_schema || '.' || table_name FROM information_schema.tables").fetchall()}
        for stmt in (x.strip() for x in SQL.split(";")):
            table = stmt.split("INSERT INTO ", 1)[1].split()[0] if stmt.startswith("INSERT INTO ") else None
            if table and table in has:
                c.execute(stmt)
        if "erp_fin.plan_line" not in has:
            return 0
        return int(
            c.execute(
                "SELECT count(*) FROM erp_fin.plan_line WHERE version_id = 'BUD-27'"
            ).fetchone()[0]
        )


def main() -> None:
    print(f"Budget FY27 v1 (draft): {seed():,} plan lines; the FY27 capex budget and production plan")


if __name__ == "__main__":
    main()
