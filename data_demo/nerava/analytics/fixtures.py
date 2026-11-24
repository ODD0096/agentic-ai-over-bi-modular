"""Fixture registry evaluation: each assertion is a query over the canonical layer."""

from __future__ import annotations

from typing import Any, Callable

import duckdb
import yaml

from .. import settings
from ..pipeline.reconcile import METRIC_DIR, run_sql
from . import scenario
from .bridge import TARGETS, TOLERANCE_USD


def registry() -> dict[str, Any]:
    return yaml.safe_load((settings.CONFIG_DIR / "fixtures.yaml").read_text())


def bridge(con: duckdb.DuckDBPyConnection, period: str = "2026-10", version: str = "BUD-2026", deck: str = "BUD26",
           year: str = "2026", segment: str = "SEG-UP") -> dict[str, float]:
    cols, rows = run_sql(con, (METRIC_DIR / "ebitda_bridge.sql").read_text(),
                         {"period": period, "version": version, "deck": deck, "year": year, "segment": segment})
    r = {c: float(v or 0) for c, v in zip(cols, rows[0])}
    r["variance"] = r["actual_ebitda"] - r["budget_ebitda"]
    r["residual"] = r["variance"] - (r["price"] + r["volume"] + r["lift_interv"] + r["fx"] + r["other"])
    return r


def _q(con: duckdb.DuckDBPyConnection, sql: str, params: list[Any] | None = None) -> Any:
    return con.execute(sql, params or []).fetchall()


def a_bridge(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    b = bridge(con)
    off = {k: round(b[k] - t, 2) for k, t in TARGETS.items() if abs(b[k] - t) > TOLERANCE_USD}
    return not off and abs(b["residual"]) < 1.0, {"computed_usd_m": {k: round(v / 1e6, 6) for k, v in b.items()}, "off_target": off}


def a_bridge_python(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    """The same decomposition in Python over canonical rows must equal the SQL result."""
    from .bridge import decompose  # noqa: PLC0415
    rates = dict(_q(con, """SELECT substr(series_id, 4, 3), value FROM canon.fact_price_deck_point WHERE deck_id = 'BUD26'
                             AND series_id LIKE 'FX\\_%USD' ESCAPE '\\' AND period_key = '2026'"""))
    rates["USD"] = 1.0
    ents = [r[0] for r in _q(con, "SELECT entity_id FROM canon.dim_entity WHERE segment = 'SEG-UP'")]
    ph = ",".join("?" * len(ents))
    act = [{"acct": r[0], "amt": int(round(float(r[1]) * 100)), "usd": int(round(float(r[2]) * 100)), "ccy": r[3], "pc": r[4], "product": r[5],
            "qty": r[6]} for r in _q(con, f"""SELECT account_native, amount_txn, amount_usd, txn_ccy, profit_centre_id, product_id, qty
                                             FROM canon.fact_gl_line WHERE period_id = '2026-10' AND entity_id IN ({ph})""", ents)]
    bud = [{"acct": r[0], "usd": int(round(float(r[1]) * 100)), "pc": r[2], "product": r[3], "qty": r[4]}
           for r in _q(con, f"""SELECT account_native, amount_usd, profit_centre_id, product_id, qty FROM canon.fact_plan
                                WHERE version_id = 'BUD-2026' AND period_id = '2026-10' AND entity_id IN ({ph})""", ents)]
    line_of = dict(_q(con, "SELECT erp, mgmt_line FROM canon.dim_account"))
    bridge_of = {r[0]: (r[1] if r[2] else None) for r in _q(con, "SELECT id, bridge, ebitda FROM canon.dim_mgmt_line")}
    py = decompose(act, bud, rates, line_of, bridge_of)
    sq = bridge(con)
    diff = {k: round(py[k] - sq[k], 2) for k in TARGETS}
    return all(abs(v) < 5.0 for v in diff.values()), {"python_minus_sql_usd": diff}


def a_shutdown(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    rows = _q(con, """SELECT count(*) FILTER (WHERE availability = 0), count(*) FILTER (WHERE availability > 0 AND availability < 1 AND prod_date = DATE '2026-10-16'),
                             sum(net_oil_bbl) FILTER (WHERE prod_date BETWEEN DATE '2026-10-07' AND DATE '2026-10-15')
                      FROM canon.fact_production_daily WHERE asset_id = 'FLD-UAE-B' AND period_id = '2026-10'""")[0]
    ev = _q(con, "SELECT count(*) FROM canon.fact_downtime_event WHERE incident_ref = 'INC-2026-UAEB-01'")[0][0]
    return rows[0] == 9 and rows[1] == 1 and rows[2] == 0 and ev == 2, {"zero_days": rows[0], "ramp_day": rows[1], "events": ev}


def a_intervention(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, """SELECT a.afe_native, sum(g.amount_usd), count(DISTINCT b.doc_id)
                   FROM canon.dim_afe a JOIN canon.fact_gl_line g ON g.wbs_id = a.wbs_id AND g.period_id = '2026-10' AND g.mgmt_line = 'OPEX_INTERVENTION'
                   LEFT JOIN canon.bridge_gl_document b ON b.doc_no = g.doc_no AND b.entity_id = g.entity_id AND b.line_no = g.line_no
                   WHERE a.expensed AND a.title LIKE '%INC-2026-UAEB-01%' GROUP BY ALL""")
    return bool(r) and r[0][2] >= 1, {"afe": r[0][0] if r else None, "gl_usd": float(r[0][1]) if r else None, "linked_docs": r[0][2] if r else 0}


def a_oct_closed(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, "SELECT status, close_version FROM canon.dim_fiscal_period WHERE period_id = '2026-10'")
    v = _q(con, "SELECT immutable_ok FROM canon.reg_close_version WHERE period_id = '2026-10'")
    b = _q(con, "SELECT locked, content_matches_register FROM canon.reg_dataset_version WHERE version_id = 'BUD-2026'")
    ok = bool(r and r[0][0] == "closed" and v and v[0][0] and b and b[0][0] and b[0][1])
    return ok, {"period": r, "close_version_ok": v, "budget_locked_unchanged": b}


def a_decks(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, """SELECT d.deck_id, d.version, d.status, d.effective_from, p.value FROM canon.dim_price_deck d
                   JOIN canon.fact_price_deck_point p ON p.deck_id = d.deck_id AND p.version = d.version AND p.series_id = 'BRENT'
                   WHERE d.deck_id LIKE 'PD27-%' ORDER BY 1, 2""")
    cur = {x[0]: x[4] for x in r if x[2] == "approved"}
    return cur == {"PD27-BASE": 80.0, "PD27-HIGH": 90.0, "PD27-LOW": 65.0} and len(r) == 6, {"decks": [list(map(str, x)) for x in r]}


def a_scenario(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    s = scenario.run(con)
    res = {x["scenario_id"].split("-")[-1]: x for x in s["results"]}
    keys = ("oil_revenue_usd", "ebitda_usd", "ocf_usd", "fcf_usd")
    ordered = all(res["LOW"][k] < res["BASE"][k] < res["HIGH"][k] for k in keys)
    return ordered and res["LOW"]["capex_deferral_usd"] > 0 and s["base_reproduces_plan_oil_revenue"], \
        {k: {kk: res[k][kk] for kk in ("brent_usd_bbl", "ebitda_usd", "fcf_usd", "net_debt_to_ebitda", "headroom_usd")} for k in res}


def a_budget_locked(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, "SELECT version_id, locked, content_matches_register FROM canon.reg_dataset_version WHERE kind IN ('budget', 'target') ORDER BY 1")
    ok = all((not x[1]) or x[2] for x in r) and any(x[0] == "BUD-2026" and x[1] for x in r)
    return ok, {"versions": [list(map(str, x)) for x in r]}


def a_returned(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    n = _q(con, "SELECT count(*) FROM canon.fact_plan_submission WHERE status = 'returned'")[0][0]
    rs = _q(con, "SELECT count(*) FROM canon.fact_plan_submission WHERE seq = 2")[0][0]
    return n > 0 and rs == n, {"returned": n, "resubmitted": rs}


def a_hr_plan(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, """WITH hr AS (SELECT sum(total_cost) v FROM canon.fact_payroll WHERE kind = 'plan' AND plan_version = 'HR-PLAN-2026' AND entity_id = 'NEG-002'),
                        pl AS (SELECT sum(amount_func) v FROM canon.fact_plan WHERE version_id = 'BUD-2026' AND mgmt_line = 'STAFF' AND entity_id = 'NEG-002')
                   SELECT hr.v, pl.v FROM hr, pl""")[0]
    return r[0] is not None and abs(float(r[0]) - float(r[1])) < 1.0, {"hr_plan_func": float(r[0] or 0), "budget_staff_func": float(r[1] or 0)}


def a_owner(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, "SELECT count(*), count(o.owner_position) FROM canon.dim_cost_centre c LEFT JOIN canon.map_cc_owner o ON o.cost_centre_id = c.id")[0]
    return r[0] == r[1], {"cost_centres": r[0], "with_owner": r[1]}


def a_close_items(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = dict(_q(con, "SELECT kind, count(*) FROM canon.fact_close_reconciliation WHERE period_id = '2026-10' GROUP BY 1"))
    d = _q(con, "SELECT count(*) FROM canon.fact_document WHERE doc_id IN ('DOC-CLOSE-2026-10', 'DOC-MADJ-2026-10')")[0][0]
    return r.get("IC_MATCH", 0) >= 1 and r.get("UNALLOCATED", 0) == 1 and d == 2, {"recon_kinds": r, "documents": d}


def a_comments(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, "SELECT kind, count(*), count(source_refs) FROM canon.fact_variance_comment WHERE period_id = '2026-10' GROUP BY 1 ORDER BY 1")
    return len(r) == 2 and all(x[1] == x[2] for x in r), {"by_kind": [list(x) for x in r]}


def a_le(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, "SELECT version_id, status, locked, cutover_period FROM canon.reg_dataset_version WHERE kind = 'latest_estimate' ORDER BY 1")
    return len(r) >= 1 and all(x[3] for x in r) and any(x[1] == "working" and not x[2] for x in r), {"versions": [list(map(str, x)) for x in r]}


def a_breaches(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = dict(_q(con, "SELECT level, count(*) FROM canon.fact_threshold_breach WHERE period_id = '2026-10' GROUP BY 1"))
    up = _q(con, "SELECT variance_usd FROM canon.fact_threshold_breach WHERE level = 'entity' AND object_id = 'NEG-003' AND period_id = '2026-10'")
    return bool(up) and float(up[0][0]) < 0 and sum(r.values()) > 0, {"by_level": r, "NEG-003_variance": float(up[0][0]) if up else None}


def a_available_funds(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, "SELECT count(*), count(*) FILTER (WHERE transfers_in_usd > 0 OR transfers_out_usd > 0) FROM canon.fact_available_funds")[0]
    return r[0] > 0 and r[1] > 0, {"cost_centres": r[0], "with_transfers": r[1]}


def a_mape(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    cols, rows = run_sql(con, (METRIC_DIR / "forecast_accuracy.sql").read_text(), {})
    return len(rows) >= 1 and all(r[2] is not None for r in rows), {"mape": [list(map(str, r)) for r in rows]}


def a_transfers(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    bad = _q(con, """SELECT t.transfer_id FROM canon.fact_budget_transfer t JOIN canon.ref_doa d ON d.id = t.doa_rule
                     WHERE t.status = 'approved' AND (t.approver_persona <> d.approver_persona
                       OR (d.max_usd IS NOT NULL AND t.amount_usd > d.max_usd))""")
    n = dict(_q(con, "SELECT status, count(*) FROM canon.fact_budget_transfer GROUP BY 1"))
    return not bad and n.get("approved", 0) > 0 and n.get("candidate", 0) > 0, {"by_status": n, "doa_violations": [x[0] for x in bad]}


def a_carryover(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, """SELECT count(*), count(*) FILTER (WHERE c.eligible), count(a.allocation_id), count(a.allocation_id) FILTER (WHERE NOT c.eligible),
                          count(a.allocation_id) FILTER (WHERE a.approved_usd > c.underspend_usd)
                   FROM canon.fact_carryover_candidate c LEFT JOIN canon.fact_carryover_allocation a USING (candidate_id)""")[0]
    return r[0] > 0 and r[2] > 0 and r[3] == 0 and r[4] == 0, {"candidates": r[0], "eligible": r[1], "allocations": r[2]}


def a_jv_wi(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    cols, rows = run_sql(con, (METRIC_DIR / "jv_exposure.sql").read_text(), {"period": "2026-10"})
    d = {r[0]: dict(zip(cols, r)) for r in rows}
    dsp = _q(con, "SELECT amount_usd FROM canon.fact_jv_dispute WHERE dispute_id = 'DSP-QJV-2026-01'")
    q = d.get("JV-QAT", {})
    ok = bool(dsp) and abs(float(q.get("wi_difference_usd", 0)) - float(dsp[0][0])) < 0.25 and float(dsp[0][0]) > 0
    return ok, {"qat_wi_difference": float(q.get("wi_difference_usd", 0)), "dispute": float(dsp[0][0]) if dsp else None}


def a_jv_dispute(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    r = _q(con, "SELECT dispute_id, kind, status, amount_usd FROM canon.fact_jv_dispute ORDER BY 1")
    return any(x[0] == "DSP-UJV-2026-02" and x[2] == "open" for x in r), {"disputes": [list(map(str, x)) for x in r]}


def a_afe_risk(con: duckdb.DuckDBPyConnection) -> tuple[bool, Any]:
    cols, rows = run_sql(con, (METRIC_DIR / "project_eac.sql").read_text(), {})
    recs = [dict(zip(cols, r)) for r in rows]
    over = [r["afe_native"] for r in recs if r["overrun_risk"]]
    f90 = [r["afe_native"] for r in recs if r["flag_90pct"]]
    cmp_ = [r for r in recs if r["afe_type"] == "EXPANSION" and r["entity_id"] == "NEG-010"]
    return bool(cmp_) and cmp_[0]["overrun_risk"] and bool(f90), {"overrun_risk": len(over), "flag_90pct": len(f90),
                                                                   "jv_compression": cmp_[0]["afe_native"] if cmp_ else None}


ASSERTIONS: dict[str, Callable[[duckdb.DuckDBPyConnection], tuple[bool, Any]]] = {
    "bridge_matches_targets": a_bridge, "bridge_sql_equals_python": a_bridge_python, "uaeb_shutdown_nine_days": a_shutdown,
    "intervention_afe_linked": a_intervention, "oct_closed_and_locked": a_oct_closed, "decks_versioned": a_decks,
    "scenario_results_differ_and_ordered": a_scenario, "budget_locked_and_unchanged": a_budget_locked,
    "returned_submissions_present": a_returned, "hr_plan_matches_budget_staff_cost": a_hr_plan, "cc_owner_mapping_complete": a_owner,
    "oct_close_items_present": a_close_items, "comments_with_refs": a_comments, "le_versions_with_cutover": a_le,
    "forecast_accuracy_computable": a_mape, "threshold_breaches_present": a_breaches, "available_funds_computed": a_available_funds, "transfers_follow_doa": a_transfers, "carryover_separate_and_eligible": a_carryover,
    "jv_wi_difference_equals_dispute": a_jv_wi, "jv_operator_dispute_present": a_jv_dispute, "afe_overrun_and_90pct": a_afe_risk,
}


def evaluate(con: duckdb.DuckDBPyConnection) -> list[dict[str, Any]]:
    out = []
    for fx in registry()["fixtures"]:
        res = []
        for name in fx["assertions"]:
            try:
                ok, detail = ASSERTIONS[name](con)
                res.append({"assertion": name, "status": "pass" if ok else "fail", "detail": detail})
            except Exception as exc:  # report, never hide
                res.append({"assertion": name, "status": "error", "detail": f"{type(exc).__name__}: {exc}"})
        out.append({"fixture_id": fx["fixture_id"], "status": "pass" if all(r["status"] == "pass" for r in res) else "fail", "assertions": res})
    return out
