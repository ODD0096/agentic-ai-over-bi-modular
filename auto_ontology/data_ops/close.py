"""Period-close readiness (owner, 20 Nov 2026, the first gap of the Data operations review: "per entity and period,
whether each source is loaded, reconciled and certified" — OneStream's import → validate → load → certify).

For an organisation and a month, per legal entity and per close feed (a source table the close depends on):

* **loaded** — the warehouse holds that entity's rows for that month (the feed's actual measure, not a plan);
* **reconciled** — the source system and the warehouse agree for that entity and month: the same row count and the same
  sum of every measure, read from both now;
* **certified** — a person certified the entity's month (with a reason), only once the month has ended and only when
  every feed is loaded and reconciled and no finance check failed.
  The certification keeps a fingerprint of the figures it saw; when the figures change afterwards it shows as changed
  since certified, and the entity is no longer certified until someone certifies it again. Certifying and revoking are
  appended to ``platform_store.close_certification`` (never updated, never deleted).

The feeds are declared per organisation below (``FEEDS``): which source database and table, how a row finds its entity
and month, and which measures are compared. A feed with no entity (market prices) applies to every entity.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from typing import Any

from auto_ontology.data_ops.db import connect

DDL = """
CREATE TABLE IF NOT EXISTS close_certification (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, entity_id text NOT NULL, period date NOT NULL,
    action text NOT NULL CHECK (action IN ('certify', 'revoke')), fingerprint text NOT NULL, reason text NOT NULL,
    by_user text NOT NULL, at timestamptz NOT NULL DEFAULT now());
"""

# label, source database, FROM (with the join that finds the entity), entity expression, month expression, measures,
# the actual measure that must be present for "loaded"
FEEDS: dict[str, list[dict[str, Any]]] = {
    "corvane_energy_group": [
        {"id": "gl", "label": "GL actuals", "db": "corvane_erp_finance",
         "from": "erp_fin.gl_line g JOIN erp_fin.cost_centre c ON c.cost_centre_id = g.cost_centre_id",
         "entity": "c.entity_id", "period": "g.fiscal_period", "measures": ["g.amount_usd_m", "g.pl_amount_usd_m"],
         "actual": "g.amount_usd_m"},
        {"id": "below", "label": "Below-EBITDA lines", "db": "corvane_erp_finance", "from": "erp_fin.below_ebitda b",
         "entity": "b.entity_id", "period": "b.fiscal_period", "measures": ["b.amount_usd_m"], "actual": "b.amount_usd_m"},
        {"id": "capex", "label": "Capex actuals", "db": "corvane_capex_projects", "from": "capex.capex_monthly x",
         "entity": "x.entity_id", "period": "x.fiscal_period", "measures": ["x.actual_usd_m"], "actual": "x.actual_usd_m"},
        {"id": "production", "label": "Production", "db": "corvane_ops_historian",
         "from": "ops.production_monthly p JOIN ops.asset a ON a.asset_id = p.asset_id", "entity": "a.entity_id",
         "period": "p.fiscal_period", "measures": ["p.actual_volume"], "actual": "p.actual_volume"},
        {"id": "market", "label": "Market prices (group)", "db": "corvane_market_hr", "from": "mkt.market_price_monthly m",
         "entity": None, "period": "m.price_month", "measures": ["m.brent_usd_bbl", "m.gas_price_usd_mmbtu"],
         "actual": "m.brent_usd_bbl"},
    ],
}


# Finance checks of an entity's month (owner, 20 Nov 2026: "finance checks — debits equal credits, trial balance and totals
# per account, period and entity against the ERP, with a tolerance"). Each is SQL over the warehouse (and, for the
# account totals, the ERP source too) that returns the exceptions: no rows is a pass. A check that the data cannot
# support says why instead of passing. Tolerance in USD m.
TOLERANCE_USD_M = 0.001  # USD 1,000
CHECKS: dict[str, list[dict[str, Any]]] = {
    "corvane_energy_group": [
        {"id": "sign", "label": "P&L sign convention",
         "how": "every GL line's P&L amount equals its amount times its account's sign (revenue +, costs −)",
         "sql": """SELECT g.document_id AS record, g.account_id AS account,
                          round(g.amount_usd_m * a.pl_sign, 4)::text AS expected, round(g.pl_amount_usd_m, 4)::text AS found
                     FROM erp_fin.gl_line g JOIN erp_fin.gl_account a USING (account_id)
                     JOIN erp_fin.cost_centre c USING (cost_centre_id)
                    WHERE c.entity_id = %(e)s AND g.fiscal_period = %(p)s
                      AND abs(g.pl_amount_usd_m - g.amount_usd_m * a.pl_sign) > %(tol)s"""},
        {"id": "mapping", "label": "Mapping complete",
         "how": "every GL line has an account in the chart of accounts, a cost centre with an entity, and a P&L line; "
                "a line whose cost centre has no entity holds every entity's month, because nobody can say whose it is",
         "sql": """SELECT g.document_id AS record, g.account_id AS account,
                          'mapped' AS expected,
                          concat_ws(', ', CASE WHEN a.account_id IS NULL THEN 'no account' END,
                                          CASE WHEN g.pl_line IS NULL THEN 'no P&L line' END) AS found
                     FROM erp_fin.gl_line g LEFT JOIN erp_fin.gl_account a USING (account_id)
                     JOIN erp_fin.cost_centre c USING (cost_centre_id)
                    WHERE c.entity_id = %(e)s AND g.fiscal_period = %(p)s
                      AND (a.account_id IS NULL OR g.pl_line IS NULL)
                   UNION ALL
                   SELECT g.document_id, g.account_id, 'a cost centre with an entity', 'unmapped cost centre'
                     FROM erp_fin.gl_line g LEFT JOIN erp_fin.cost_centre c USING (cost_centre_id)
                    WHERE g.fiscal_period = %(p)s AND (c.cost_centre_id IS NULL OR c.entity_id IS NULL)"""},
        {"id": "accounts", "label": "Account totals: ERP = warehouse",
         "how": "per GL account, the month's total in the ERP source equals the warehouse's, within the tolerance",
         "per_account": {"db": "corvane_erp_finance",
                         "sql": """SELECT g.account_id AS account, round(sum(g.amount_usd_m), 4) AS total
                                     FROM erp_fin.gl_line g JOIN erp_fin.cost_centre c USING (cost_centre_id)
                                    WHERE c.entity_id = %(e)s AND g.fiscal_period = %(p)s GROUP BY 1"""}},
        {"id": "ebitda", "label": "Reported EBITDA ties to the ledger",
         "how": "the month's EBITDA the dashboards and forecasts read equals the sum of the entity's GL P&L amounts",
         "sql": """SELECT 'EBITDA ' || %(e)s AS record, NULL AS account,
                          round(l.v, 4)::text AS expected, round(r.v, 4)::text AS found
                     FROM (SELECT coalesce(sum(g.pl_amount_usd_m), 0) AS v FROM erp_fin.gl_line g
                             JOIN erp_fin.cost_centre c USING (cost_centre_id)
                            WHERE c.entity_id = %(e)s AND g.fiscal_period = %(p)s) l,
                          (SELECT coalesce(sum(ebitda_usd_m), 0) AS v FROM fpa_series.{series}
                            WHERE period_month = %(p)s) r
                    WHERE abs(l.v - r.v) > %(tol)s""",
         "series": "ebitda_{e}_monthly"},
        {"id": "capex", "label": "Capex ties to the AFE subledger",
         "how": "the entity's monthly capex actual equals the sum of its AFEs' actuals for the month",
         "sql": """SELECT 'capex ' || x.entity_id AS record, NULL AS account,
                          round(coalesce(sum(m.actual_usd_m), 0), 4)::text AS expected,
                          round(max(x.actual_usd_m), 4)::text AS found
                     FROM capex.capex_monthly x LEFT JOIN capex.afe f ON f.entity_id = x.entity_id
                     LEFT JOIN capex.afe_cost_monthly m ON m.afe_id = f.afe_id AND m.fiscal_period = x.fiscal_period
                    WHERE x.entity_id = %(e)s AND x.fiscal_period = %(p)s AND x.actual_usd_m IS NOT NULL
                    GROUP BY x.entity_id HAVING abs(coalesce(sum(m.actual_usd_m), 0) - max(x.actual_usd_m)) > %(tol)s"""},
        {"id": "balanced", "label": "Debits equal credits",
         "how": "every journal's debits equal its credits",
         "not_applicable": "the ERP exports P&L lines only (one line per document, no balance-sheet side), so a "
                           "journal cannot balance here; this needs the full journal export"},
    ],
}


def finance_checks(tenant_id: str, warehouse: str, entity_id: str, period: date) -> list[dict[str, Any]]:
    """The entity's month against each finance check: passed, failed (with up to 20 exception records) or not
    applicable (with why)."""
    out = []
    args = {"e": entity_id, "p": period, "tol": TOLERANCE_USD_M}
    for ch in CHECKS.get(tenant_id, []):
        base = {"id": ch["id"], "label": ch["label"], "how": ch["how"], "tolerance_usd_m": TOLERANCE_USD_M}
        if "not_applicable" in ch:
            out.append({**base, "status": "not applicable", "why": ch["not_applicable"], "exceptions": []})
            continue
        if "per_account" in ch:
            pa = ch["per_account"]
            with connect(pa["db"], read_only=True) as c:
                src = {r["account"]: r["total"] for r in c.execute(pa["sql"], args).fetchall()}
            with connect(warehouse, read_only=True) as c:
                wh = {r["account"]: r["total"] for r in c.execute(pa["sql"], args).fetchall()}
            rows = [{"record": f"account {a}", "account": a, "expected": str(src.get(a, 0)), "found": str(wh.get(a, 0))}
                    for a in sorted(set(src) | set(wh))
                    if abs(float(src.get(a, 0)) - float(wh.get(a, 0))) > TOLERANCE_USD_M]
            base["compared"] = len(set(src) | set(wh))
        else:
            series = ch.get("series", "").format(e=entity_id)
            with connect(warehouse, read_only=True) as c:
                if series and (
                    not re.fullmatch(r"[a-z0-9_]+", series)
                    or c.execute("SELECT to_regclass(%s) AS r", (f"fpa_series.{series}",)).fetchone()["r"] is None
                ):
                    out.append({**base, "status": "not applicable", "exceptions": [],
                                "why": f"the warehouse has no series fpa_series.{series} for this entity"})
                    continue
                rows = c.execute(ch["sql"].replace("{series}", series), args).fetchall()
        out.append({**base, "status": "failed" if rows else "passed", "exceptions": [dict(r) for r in rows[:20]],
                    "exception_count": len(rows)})
    return out


def ensure() -> None:
    with connect("platform_store") as c:
        c.execute(DDL)


def entities(warehouse: str) -> list[dict[str, Any]]:
    with connect(warehouse, read_only=True) as c:
        return c.execute("SELECT entity_id, entity_name FROM erp_fin.legal_entity ORDER BY entity_id").fetchall()


def _measure(db: str, feed: dict[str, Any], period: date) -> dict[str | None, dict[str, Any]]:
    """Per entity (None for a group feed): row count, rows with the actual measure, and each measure's sum, as text."""
    ent = feed["entity"] or "NULL"
    sums = ", ".join(f"coalesce(sum({m}), 0)::text AS s{i}" for i, m in enumerate(feed["measures"]))
    sql = (f"SELECT {ent} AS entity_id, count(*) AS n, count({feed['actual']}) AS n_actual, {sums} "
           f"FROM {feed['from']} WHERE date_trunc('month', {feed['period']}) = %s GROUP BY 1")
    with connect(db, read_only=True) as c:
        rows = c.execute(sql, (period,)).fetchall()
    return {r["entity_id"]: r for r in rows}


def certified_months(tenant_id: str, since: date) -> list[date]:
    """The months since ``since`` in which some entity's latest certification action is a certification."""
    ensure()
    with connect("platform_store") as c:
        rows = c.execute(
            """SELECT DISTINCT period FROM (SELECT DISTINCT ON (entity_id, period) period, action FROM close_certification
                WHERE tenant_id = %s AND period >= %s ORDER BY entity_id, period, at DESC) x WHERE action = 'certify'
                ORDER BY period""", (tenant_id, since)).fetchall()
    return [r["period"] for r in rows]


def readiness(tenant_id: str, warehouse: str, period: date) -> dict[str, Any]:
    """Every entity's state for the month: per feed loaded and reconciled (with the figures compared), the entity's
    fingerprint, and its certification."""
    ensure()
    feeds = FEEDS.get(tenant_id, [])
    ents = entities(warehouse) if feeds else []
    per_feed = {}
    for f in feeds:
        src, wh = _measure(f["db"], f, period), _measure(warehouse, f, period)
        per_feed[f["id"]] = (src, wh)
    with connect("platform_store") as c:
        log = c.execute(
            "SELECT entity_id, action, fingerprint, reason, by_user, at FROM close_certification "
            "WHERE tenant_id = %s AND period = %s ORDER BY at", (tenant_id, period)).fetchall()
    out = []
    for e in ents:
        eid, cells, figures = e["entity_id"], [], []
        for f in feeds:
            src, wh = per_feed[f["id"]]
            key = None if f["entity"] is None else eid
            a, b = src.get(key), wh.get(key)
            loaded = bool(b and b["n_actual"])
            same = bool(a and b and a["n"] == b["n"] and all(a[f"s{i}"] == b[f"s{i}"] for i in range(len(f["measures"]))))
            cells.append({"feed": f["id"], "label": f["label"], "group_level": f["entity"] is None,
                          "loaded": loaded, "reconciled": loaded and same,
                          "source_rows": a["n"] if a else 0, "warehouse_rows": b["n"] if b else 0,
                          "source_sum": a["s0"] if a else "0", "warehouse_sum": b["s0"] if b else "0"})
            figures.append([f["id"], b and {k: str(v) for k, v in b.items()}])
        # the finance checks run once every feed is loaded (before that there is nothing to check)
        checks = finance_checks(tenant_id, warehouse, eid, period) if all(c["loaded"] for c in cells) else []
        figures.append(["checks", [[x["id"], x["status"]] for x in checks]])
        fingerprint = "sha256:" + hashlib.sha256(json.dumps(figures, sort_keys=True, default=str).encode()).hexdigest()[:16]
        last = next((x for x in reversed(log) if x["entity_id"] == eid), None)
        cert = last if last and last["action"] == "certify" else None
        ready = all(c["loaded"] and c["reconciled"] for c in cells) and not any(x["status"] == "failed" for x in checks)
        state = ("changed since certified" if cert and cert["fingerprint"] != fingerprint else
                 "certified" if cert else "ready to certify" if ready else "not ready")
        out.append({"entity_id": eid, "entity_name": e["entity_name"], "state": state, "ready": ready,
                    "feeds": cells, "checks": checks, "fingerprint": fingerprint, "certification": cert,
                    "history": [x for x in log if x["entity_id"] == eid]})
    return {"period": period.isoformat(), "feeds": [{"id": f["id"], "label": f["label"], "db": f["db"]} for f in feeds],
            "tolerance_usd_m": TOLERANCE_USD_M, "entities": out}


def record(tenant_id: str, warehouse: str, entity_id: str, period: date, action: str, reason: str,
           by_user: str) -> dict[str, Any]:
    """Certify (only a ready entity, with the fingerprint of what it saw) or revoke a certification; appended."""
    reason = (reason or "").strip()
    if len(reason) < 8:
        raise ValueError("Give a reason (at least 8 characters).")
    r = readiness(tenant_id, warehouse, period)
    e = next((x for x in r["entities"] if x["entity_id"] == entity_id), None)
    if e is None:
        raise LookupError(f"No entity {entity_id}")
    if action == "certify" and period >= date.today().replace(day=1):
        raise ValueError("A month is certified once it has ended.")
    if action == "certify" and not e["ready"]:
        raise ValueError("Every feed must be loaded and reconciled, and no finance check may fail, before the month "
                         "can be certified.")
    if action == "revoke" and e["certification"] is None:
        raise ValueError("This month is not certified.")
    with connect("platform_store") as c:
        c.execute("INSERT INTO close_certification (tenant_id, entity_id, period, action, fingerprint, reason, by_user) "
                  "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                  (tenant_id, entity_id, period, action, e["fingerprint"], reason, by_user))
    return readiness(tenant_id, warehouse, period)
