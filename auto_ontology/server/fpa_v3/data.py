"""The rows D1 Executive Overview reads, as SQL over the organisation's canonical finance layer.

The layer is the NEG-DEMO canonical model (data_demo/nerava, docs/DATA_DICTIONARY.md and FINANCIAL_LOGIC.md): the GL
(``fact_gl_line``), plan versions (``fact_plan`` with the version register ``reg_dataset_version``), the close
(``fact_period_status``, ``reg_close_version``), AFEs, JVs, production and refinery facts. Every query runs on the
organisation's own database through the platform's read-only connector (``packs/tenantdb.query``). Values put into a
statement are ids read from the database itself or a closed-month id checked against the period register, quoted.

Conventions (FINANCIAL_LOGIC.md §4): GL and plan amounts are signed (debit +); the management contribution of a line
is −USD amount, so revenue and EBITDA are ``-sum(amount_usd)``. Figures are the sum of the entities in scope, before
intercompany eliminations, for actuals and plans alike.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from typing import Any

from auto_ontology.server.packs import tenantdb

REV = "mgmt_line LIKE 'REV\\_%%' ESCAPE '\\'"
# the operating working-capital accounts of the catalogued OCF metric (sql/metrics/ocf.sql)
WC_ACCOUNTS = ("110100", "110200", "130100", "200100", "200200", "200300", "200400")


def lit(v: str) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def inlist(ids: list[str] | tuple[str, ...]) -> str:
    return "(" + ", ".join(lit(x) for x in ids) + ")" if ids else "(NULL)"


def q(db: str, sql: str) -> list[dict[str, Any]]:
    return tenantdb.query(db, sql.replace("%%", "%"))


def month_label(p: str) -> str:
    return f"{calendar.month_abbr[int(p[5:7])]} {p[:4]}"


def span_label(months: list[str]) -> str:
    if not months:
        return ""
    if len(months) == 1:
        return month_label(months[0])
    a, b = months[0], months[-1]
    return (
        f"{calendar.month_abbr[int(a[5:7])]} – {month_label(b)}"
        if a[:4] == b[:4]
        else f"{month_label(a)} – {month_label(b)}"
    )


def shift(p: str, n: int) -> str:
    k = int(p[:4]) * 12 + int(p[5:7]) - 1 + n
    return f"{k // 12}-{k % 12 + 1:02d}"


# ----------------------------------------------------------------------------------------------- registers


def closed_months(db: str) -> list[str]:
    """Closed (accepted) months, oldest first: the only months the dashboard reports actuals for."""
    return [
        r["period_id"]
        for r in q(
            db,
            "SELECT period_id FROM fact_period_status WHERE status = 'closed' "
            "ORDER BY period_id",
        )
    ]


def entities(db: str) -> list[dict[str, Any]]:
    return q(
        db,
        "SELECT e.entity_id, e.name, e.segment, s.name AS segment_name FROM dim_entity e "
        "LEFT JOIN dim_segment s ON s.id = e.segment ORDER BY e.entity_id",
    )


def segments(db: str) -> list[dict[str, Any]]:
    return q(db, "SELECT id, name FROM dim_segment ORDER BY id")


def version_label(v: dict[str, Any] | None) -> str:
    if not v:
        return ""
    return f"{v['version_id']} · {v.get('label') or v.get('status')}"


def versions(db: str, fy: int, month: str, working: bool) -> dict[str, Any]:
    """The plan versions the dashboard compares with, from the version register. Official: locked versions only (the
    approved budget; the latest locked latest estimate whose cutover is on or before the month). Working: the working
    version of the same kind when one exists (labelled "working (not official)"), else the official one."""
    reg = q(
        db,
        "SELECT version_id, kind, fiscal_year, status, locked, approved_at, approver_persona, cutover_period, "
        "deck_id, label FROM reg_dataset_version WHERE fiscal_year = " + str(int(fy)),
    )

    def pick(kind: str, cutover: bool) -> dict[str, Any] | None:
        rows = [
            r
            for r in reg
            if r["kind"] == kind
            and (not cutover or (r["cutover_period"] or "9999") <= month)
        ]
        official = [
            r for r in rows if r["locked"] and r["status"] in ("approved", "superseded")
        ]
        work = [r for r in rows if not r["locked"] and r["status"] == "working"]
        key = (
            (lambda r: r["cutover_period"] or "")
            if cutover
            else (lambda r: str(r["approved_at"] or ""))
        )
        if working and work:
            return max(work, key=key)
        return max(official, key=key) if official else None

    return {"budget": pick("budget", False), "le": pick("latest_estimate", True)}


def close_version(db: str, month: str) -> dict[str, Any] | None:
    rows = q(
        db,
        "SELECT s.period_id, s.status, s.closed_at, s.accepted_at, s.accepted_by_persona, s.close_version, "
        "r.immutable_ok, p.name AS accepted_by FROM fact_period_status s "
        "LEFT JOIN reg_close_version r ON r.close_version = s.close_version "
        "LEFT JOIN dim_persona p ON p.id = s.accepted_by_persona WHERE s.period_id = "
        + lit(month),
    )
    return rows[0] if rows else None


def deck(db: str, deck_id: str | None) -> dict[str, Any] | None:
    if not deck_id:
        return None
    rows = q(
        db,
        "SELECT deck_id, version, scenario, status, purpose FROM dim_price_deck WHERE deck_id = "
        + lit(deck_id)
        + " ORDER BY is_current DESC, version DESC LIMIT 1",
    )
    return rows[0] if rows else None


# ----------------------------------------------------------------------------------------------- P&L


def actual_monthly(
    db: str, ents: list[str], months: list[str]
) -> dict[str, dict[str, float]]:
    rows = q(
        db,
        f"""SELECT period_id, -sum(CASE WHEN {REV} THEN amount_usd ELSE 0 END) AS revenue,
                            -sum(CASE WHEN in_ebitda THEN amount_usd ELSE 0 END) AS ebitda
                     FROM fact_gl_line WHERE entity_id IN {inlist(ents)} AND period_id IN {inlist(months)}
                     GROUP BY period_id""",
    )
    return {
        r["period_id"]: {
            "revenue": float(r["revenue"] or 0),
            "ebitda": float(r["ebitda"] or 0),
        }
        for r in rows
    }


def plan_monthly(
    db: str, version: str, ents: list[str], months: list[str]
) -> dict[str, dict[str, float]]:
    rows = q(
        db,
        f"""SELECT period_id, -sum(CASE WHEN {REV} THEN amount_usd ELSE 0 END) AS revenue,
                            -sum(CASE WHEN in_ebitda THEN amount_usd ELSE 0 END) AS ebitda
                     FROM fact_plan WHERE version_id = {lit(version)} AND entity_id IN {inlist(ents)}
                       AND period_id IN {inlist(months)} GROUP BY period_id""",
    )
    return {
        r["period_id"]: {
            "revenue": float(r["revenue"] or 0),
            "ebitda": float(r["ebitda"] or 0),
        }
        for r in rows
    }


def by_line(
    db: str, version: str, ents: list[str], months: list[str]
) -> list[dict[str, Any]]:
    """EBITDA contribution by management line: actual and plan (income sign), over the months."""
    return q(
        db,
        f"""WITH a AS (SELECT mgmt_line, -sum(amount_usd) AS actual FROM fact_gl_line
                                WHERE in_ebitda AND entity_id IN {inlist(ents)} AND period_id IN {inlist(months)}
                                GROUP BY mgmt_line),
                          b AS (SELECT mgmt_line, -sum(amount_usd) AS plan FROM fact_plan
                                WHERE in_ebitda AND version_id = {lit(version)} AND entity_id IN {inlist(ents)}
                                  AND period_id IN {inlist(months)} GROUP BY mgmt_line)
                     SELECT coalesce(a.mgmt_line, b.mgmt_line) AS mgmt_line, m.name,
                            coalesce(a.actual, 0) AS actual, coalesce(b.plan, 0) AS plan
                     FROM a FULL OUTER JOIN b ON a.mgmt_line = b.mgmt_line
                     LEFT JOIN dim_mgmt_line m ON m.id = coalesce(a.mgmt_line, b.mgmt_line)
                     ORDER BY 1""",
    )


def by_segment(
    db: str, version: str, ents: list[str], months: list[str]
) -> list[dict[str, Any]]:
    """EBITDA actual and plan, and OCF (catalogued indirect metric), per segment of the entities in scope."""
    wc = inlist(WC_ACCOUNTS)
    return q(
        db,
        f"""WITH e AS (SELECT entity_id, segment FROM dim_entity WHERE entity_id IN {inlist(ents)}),
                          a AS (SELECT e.segment, -sum(CASE WHEN g.in_ebitda THEN g.amount_usd ELSE 0 END) AS actual,
                                       -sum(CASE WHEN g.in_ebitda OR (g.account_native IN {wc} AND g.doc_type <> 'OB')
                                                 THEN g.amount_usd ELSE 0 END) AS ocf
                                FROM fact_gl_line g JOIN e USING (entity_id) WHERE g.period_id IN {inlist(months)}
                                GROUP BY e.segment),
                          b AS (SELECT e.segment, -sum(p.amount_usd) AS plan FROM fact_plan p JOIN e USING (entity_id)
                                WHERE p.in_ebitda AND p.version_id = {lit(version)} AND p.period_id IN {inlist(months)}
                                GROUP BY e.segment)
                     SELECT s.id AS segment, s.name, coalesce(a.actual, 0) AS actual, coalesce(b.plan, 0) AS plan,
                            a.ocf FROM dim_segment s LEFT JOIN a ON a.segment = s.id LEFT JOIN b ON b.segment = s.id
                     WHERE s.id IN (SELECT segment FROM e) ORDER BY s.id""",
    )


def ocf(db: str, ents: list[str], months: list[str]) -> dict[str, float]:
    """The catalogued OCF metric (indirect, sql/metrics/ocf.sql): EBITDA − Δ operating working capital."""
    wc = inlist(WC_ACCOUNTS)
    r = q(
        db,
        f"""SELECT -sum(CASE WHEN in_ebitda THEN amount_usd ELSE 0 END) AS ebitda,
                         -sum(CASE WHEN account_native IN {wc} AND doc_type <> 'OB' THEN amount_usd ELSE 0 END) AS wc,
                         -sum(CASE WHEN account_native = '200100' AND doc_type <> 'OB' THEN amount_usd ELSE 0 END)
                             AS payables
                  FROM fact_gl_line WHERE entity_id IN {inlist(ents)} AND period_id IN {inlist(months)}""",
    )[0]
    e, w = float(r["ebitda"] or 0), float(r["wc"] or 0)
    return {"ebitda": e, "wc": w, "ocf": e + w, "payables": float(r["payables"] or 0)}


# ----------------------------------------------------------------------------------------------- the EBITDA bridge


def bridge(
    db: str, version: str, deck_id: str, fy: int, ents: list[str], months: list[str]
) -> dict[str, float]:
    """The driver decomposition of FINANCIAL_LOGIC.md §11 (sql/metrics/ebitda_bridge.sql) in PostgreSQL, month by
    month and summed: price and volume per (month, field profit centre, product) on the revenue lines at budget FX,
    lifting/intervention and other at budget FX, FX = actual at dated rates − actual at budget rates."""
    return q(
        db,
        f"""
WITH rates AS (
    SELECT ccy, br FROM (SELECT substr(series_id, 4, 3) AS ccy, value::numeric AS br,
                                row_number() OVER (PARTITION BY series_id ORDER BY version DESC) AS rn
                         FROM fact_price_deck_point WHERE deck_id = {lit(deck_id)} AND series_id LIKE 'FX\\_%%USD'
                           AND period_key = {lit(str(int(fy)))}) x WHERE rn = 1
    UNION ALL SELECT 'USD', 1.0),
a AS (SELECT g.period_id, g.bridge_category, g.profit_centre_id, g.product_id, g.qty,
             -g.amount_usd AS c_usd, -round(g.amount_txn * r.br, 2) AS c_br
      FROM fact_gl_line g JOIN rates r ON r.ccy = g.txn_ccy
      WHERE g.entity_id IN {inlist(ents)} AND g.period_id IN {inlist(months)} AND g.in_ebitda),
b AS (SELECT p.period_id, p.bridge_category, p.profit_centre_id, p.product_id, p.qty, -p.amount_usd AS c
      FROM fact_plan p WHERE p.version_id = {lit(version)} AND p.entity_id IN {inlist(ents)}
        AND p.period_id IN {inlist(months)} AND p.in_ebitda),
ra AS (SELECT period_id, profit_centre_id, product_id, sum(qty) AS qa, sum(c_br) AS r_a FROM a
       WHERE bridge_category = 'REVENUE' GROUP BY 1, 2, 3),
rb AS (SELECT period_id, profit_centre_id, product_id, sum(qty) AS qb, sum(c) AS r_b FROM b
       WHERE bridge_category = 'REVENUE' GROUP BY 1, 2, 3),
rv AS (SELECT coalesce(ra.qa, 0)::numeric AS qa, coalesce(ra.r_a, 0) AS r_a, coalesce(rb.qb, 0)::numeric AS qb,
              coalesce(rb.r_b, 0) AS r_b
       FROM ra FULL OUTER JOIN rb ON ra.period_id = rb.period_id AND ra.profit_centre_id = rb.profit_centre_id
                                  AND ra.product_id = rb.product_id)
SELECT
    (SELECT coalesce(sum(c), 0) FROM b) AS budget,
    (SELECT coalesce(sum(c_usd), 0) FROM a) AS actual,
    (SELECT coalesce(sum(CASE WHEN qb <> 0 THEN r_a - r_b / qb * qa ELSE 0 END), 0) FROM rv) AS price,
    (SELECT coalesce(sum(CASE WHEN qb <> 0 THEN (qa - qb) * r_b / qb ELSE r_a - r_b END), 0) FROM rv) AS volume,
    (SELECT coalesce(sum(c_br), 0) FROM a WHERE bridge_category = 'LIFT_INTERV')
      - (SELECT coalesce(sum(c), 0) FROM b WHERE bridge_category = 'LIFT_INTERV') AS lift_interv,
    (SELECT coalesce(sum(c_usd - c_br), 0) FROM a) AS fx,
    (SELECT coalesce(sum(c_br), 0) FROM a WHERE bridge_category = 'OTHER')
      - (SELECT coalesce(sum(c), 0) FROM b WHERE bridge_category = 'OTHER') AS other""",
    )[0]


# ----------------------------------------------------------------------------------------------- capex and AFEs


def afe_positions(db: str, ents: list[str], asof: str) -> list[dict[str, Any]]:
    """Every AFE of the entities as it stood at *asof* (a month end): approved = baseline + change orders approved by
    then, actual to date, latest open commitment and latest EAC version dated by then (sql/metrics/project_eac.sql)."""
    return q(
        db,
        f"""
WITH ch AS (SELECT afe_id, sum(amount_usd) AS s FROM fact_afe_change WHERE status = 'approved'
            AND decided_on <= DATE {lit(asof)} GROUP BY afe_id),
     act AS (SELECT afe_id, sum(amount_usd) AS s FROM fact_afe_actual
             WHERE period_id = 'OPENING' OR period_id <= {lit(asof[:7])} GROUP BY afe_id),
     cm AS (SELECT DISTINCT ON (afe_id) afe_id, open_commitment_usd AS s, as_of FROM fact_afe_commitment
            WHERE as_of <= DATE {lit(asof)} ORDER BY afe_id, as_of DESC),
     e AS (SELECT DISTINCT ON (afe_id) afe_id, eac_usd, version, version_date FROM fact_afe_eac
           WHERE version_date <= DATE {lit(asof)} ORDER BY afe_id, version DESC)
SELECT a.afe_id, a.afe_native, a.title, a.afe_type, a.status, a.expensed, a.entity_id, n.name AS entity_name,
       a.baseline_amount + coalesce(ch.s, 0) AS approved, coalesce(act.s, 0) AS actual,
       coalesce(cm.s, 0) AS commitment, e.eac_usd AS eac, e.version AS eac_version, e.version_date AS eac_date
FROM dim_afe a JOIN dim_entity n ON n.entity_id = a.entity_id LEFT JOIN ch USING (afe_id) LEFT JOIN act USING (afe_id)
     LEFT JOIN cm USING (afe_id) LEFT JOIN e USING (afe_id)
WHERE a.entity_id IN {inlist(ents)} ORDER BY a.afe_id""",
    )


def capex_window(db: str, ents: list[str], months: list[str]) -> dict[str, float]:
    """Capital AFE spend over the months against the AFEs' current approved phasing of the same months."""
    r = q(
        db,
        f"""SELECT (SELECT coalesce(sum(x.amount_usd), 0) FROM fact_afe_actual x JOIN dim_afe a USING (afe_id)
                          WHERE NOT a.expensed AND a.entity_id IN {inlist(ents)} AND x.period_id IN {inlist(months)})
                             AS actual,
                         (SELECT coalesce(sum(p.current_usd), 0) FROM fact_afe_phasing p JOIN dim_afe a USING (afe_id)
                          WHERE NOT a.expensed AND a.entity_id IN {inlist(ents)} AND p.period_id IN {inlist(months)})
                             AS phasing""",
    )[0]
    return {"actual": float(r["actual"] or 0), "phasing": float(r["phasing"] or 0)}


def capex_by_segment(
    db: str, ents: list[str], months: list[str]
) -> dict[str, dict[str, float]]:
    rows = q(
        db,
        f"""SELECT n.segment,
                            sum(CASE WHEN k = 'a' THEN v ELSE 0 END) AS actual,
                            sum(CASE WHEN k = 'p' THEN v ELSE 0 END) AS phasing
                     FROM (SELECT a.entity_id, 'a' AS k, x.amount_usd AS v FROM fact_afe_actual x
                           JOIN dim_afe a USING (afe_id) WHERE NOT a.expensed AND x.period_id IN {inlist(months)}
                           UNION ALL
                           SELECT a.entity_id, 'p', p.current_usd FROM fact_afe_phasing p JOIN dim_afe a USING (afe_id)
                           WHERE NOT a.expensed AND p.period_id IN {inlist(months)}) t
                     JOIN dim_entity n ON n.entity_id = t.entity_id
                     WHERE t.entity_id IN {inlist(ents)} GROUP BY n.segment""",
    )
    return {
        r["segment"]: {
            "actual": float(r["actual"] or 0),
            "phasing": float(r["phasing"] or 0),
        }
        for r in rows
    }


# ----------------------------------------------------------------------------------------------- risks


def materiality(db: str) -> dict[str, dict[str, Any]]:
    return {
        r["level"]: r
        for r in q(db, "SELECT id, level, abs_usd, pct FROM ref_materiality")
    }


def breaches(db: str, ents: list[str], month: str) -> list[dict[str, Any]]:
    """Closed-month variances that breach materiality (fact_threshold_breach), at entity and cost-centre level,
    for the entities in scope; ``unfavourable`` read from each row's own sign convention."""
    rows = q(
        db,
        f"""SELECT b.level, b.object_id, coalesce(e.name, c.name) AS name, b.actual_usd, b.plan_usd,
                            b.variance_usd, b.variance_pct, b.materiality_rule, b.sign_convention
                     FROM fact_threshold_breach b
                     LEFT JOIN dim_entity e ON b.level = 'entity' AND e.entity_id = b.object_id
                     LEFT JOIN dim_cost_centre c ON b.level = 'cost_centre' AND c.id = b.object_id
                     WHERE b.period_id = {lit(month)}
                       AND ((b.level = 'entity' AND b.object_id IN {inlist(ents)})
                            OR (b.level = 'cost_centre' AND c.entity IN {inlist(ents)}))
                     ORDER BY abs(b.variance_usd) DESC""",
    )
    for r in rows:
        cost = "cost sign" in str(r["sign_convention"])
        r["unfavourable"] = (
            (float(r["variance_usd"]) > 0) if cost else (float(r["variance_usd"]) < 0)
        )
    return rows


def downtime(
    db: str, ents: list[str], start: str, end: str, budget: str
) -> list[dict[str, Any]]:
    """Unplanned field outages overlapping the window on fields of the entities, with the oil they deferred valued
    at the field's budget oil price of the event's month: deferred gross bbl × WI × budget USD/bbl."""
    return q(
        db,
        f"""
WITH ev AS (SELECT d.*, a.name AS asset_name, a.entity FROM fact_downtime_event d JOIN dim_asset a ON a.id = d.asset_id
            WHERE d.kind = 'U' AND d.start_date <= DATE {lit(end)} AND d.end_date >= DATE {lit(start)}
              AND a.entity IN {inlist(ents)}),
     wi AS (SELECT ev.event_id, i.share FROM ev JOIN dim_asset_interest i ON i.asset = ev.asset_id AND i.holder = ev.entity
            AND i."from"::date <= ev.start_date AND (i."to" IS NULL OR i."to"::date >= ev.start_date)),
     px AS (SELECT ev.event_id, -sum(p.amount_usd) / nullif(sum(p.qty), 0)::numeric AS price
            FROM ev JOIN dim_profit_centre pc ON pc.asset = ev.asset_id
            JOIN fact_plan p ON p.profit_centre_id = pc.id AND p.version_id = {lit(budget)}
                            AND p.mgmt_line = 'REV_OIL' AND p.period_id = to_char(ev.start_date, 'YYYY-MM')
            GROUP BY ev.event_id)
SELECT ev.event_id, ev.asset_id, ev.asset_name, ev.start_date, ev.end_date, ev.cause, ev.incident_ref,
       ev.deferred_gross_oil_bbl, wi.share AS wi, px.price AS budget_price,
       round(ev.deferred_gross_oil_bbl * wi.share::numeric * px.price, 2) AS value_usd
FROM ev LEFT JOIN wi USING (event_id) LEFT JOIN px USING (event_id) ORDER BY ev.start_date""",
    )


def disputes(db: str, ents: list[str], asof: str) -> list[dict[str, Any]]:
    """Open JV disputes of the entities' JVs that had been raised by *asof*."""
    return q(
        db,
        f"""SELECT d.dispute_id, d.jv_id, j.name AS jv_name, d.raised_on, d.periods, d.kind, d.amount_usd,
                            d.status, d.description
                     FROM fact_jv_dispute d JOIN dim_jv j ON j.id = d.jv_id
                     WHERE d.status = 'open' AND d.raised_on <= DATE {lit(asof)} AND j.neg_entity IN {inlist(ents)}
                     ORDER BY d.amount_usd DESC""",
    )


def deck_cases(db: str, ents: list[str]) -> dict[str, Any] | None:
    """The current 2027 price decks (Brent per case) and the working 2027 plan's oil volume of the entities, for the
    catalogued sensitivity (ref_scenario_sensitivity: oil revenue moves by net sold oil bbl × the Brent change)."""
    decks = q(
        db,
        """SELECT s.id AS scenario_id, s.name, s.deck_id, s.plan_version, d.version, d.scenario,
                            p.value AS brent
                     FROM dim_scenario s JOIN dim_price_deck d ON d.deck_id = s.deck_id AND d.is_current
                     JOIN fact_price_deck_point p ON p.deck_id = d.deck_id AND p.version = d.version
                          AND p.series_id = 'BRENT' AND p.period_key = '2027'
                     ORDER BY s.id""",
    )
    sens = q(
        db,
        "SELECT driver, shock, measure, method FROM ref_scenario_sensitivity LIMIT 1",
    )
    if not decks or not sens:
        return None
    plan = decks[0]["plan_version"]
    vol = q(
        db,
        f"""SELECT coalesce(sum(qty), 0) AS bbl FROM fact_plan WHERE version_id = {lit(plan)}
                    AND mgmt_line = 'REV_OIL' AND entity_id IN {inlist(ents)}""",
    )[0]["bbl"]
    reg = q(
        db,
        f"SELECT version_id, label FROM reg_dataset_version WHERE version_id = {lit(plan)}",
    )
    return {
        "decks": {d["scenario"]: d for d in decks},
        "bbl": float(vol or 0),
        "plan": plan,
        "plan_label": version_label(reg[0]) if reg else plan,
        "method": sens[0],
    }


# ----------------------------------------------------------------------------------------------- operations


def production(
    db: str, ents: list[str], start: str, end: str, plan_version: str
) -> dict[str, float]:
    """Net production per day (boe) of the fields of the entities against the production plan: actual net boe
    (fact_production_daily) and plan net boe = plan net oil + plan gross gas × WI × the gas boe factor."""
    r = q(
        db,
        f"""
WITH f AS (SELECT id FROM dim_asset WHERE kind = 'field' AND entity IN {inlist(ents)}),
     g AS (SELECT boe_factor FROM dim_product WHERE id = 'PRD-GAS'),
     a AS (SELECT sum(net_boe) AS boe, count(DISTINCT prod_date) AS days FROM fact_production_daily
           WHERE asset_id IN (SELECT id FROM f) AND prod_date BETWEEN DATE {lit(start)} AND DATE {lit(end)}),
     p AS (SELECT sum(plan_net_oil_bbl + plan_gross_gas_mscf * wi * (SELECT boe_factor FROM g)) AS boe,
                  count(DISTINCT plan_date) AS days FROM fact_production_plan_daily
           WHERE plan_version = {lit(plan_version)} AND asset_id IN (SELECT id FROM f)
             AND plan_date BETWEEN DATE {lit(start)} AND DATE {lit(end)})
SELECT a.boe AS actual_boe, a.days AS actual_days, p.boe AS plan_boe, p.days AS plan_days FROM a, p""",
    )[0]
    return {k: float(v) if v is not None else None for k, v in r.items()}  # type: ignore[misc]


def refining(
    db: str, ents: list[str], months: list[str], start: str, end: str
) -> dict[str, Any] | None:
    """Gross refining margin of the refinery entities: refined product revenue + purchased crude and products (COGS)
    over the refinery's crude intake (fact_refinery_daily)."""
    r = q(
        db,
        f"""
WITH ref AS (SELECT id, entity FROM dim_asset WHERE kind = 'refinery' AND entity IN {inlist(ents)})
SELECT (SELECT -sum(amount_usd) FROM fact_gl_line WHERE entity_id IN (SELECT entity FROM ref)
          AND period_id IN {inlist(months)} AND mgmt_line IN ('REV_PRODUCTS', 'COGS')) AS margin,
       (SELECT sum(crude_intake_bbl) FROM fact_refinery_daily WHERE asset_id IN (SELECT id FROM ref)
          AND run_date BETWEEN DATE {lit(start)} AND DATE {lit(end)}) AS intake,
       (SELECT count(*) FROM ref) AS n""",
    )[0]
    if not r["n"] or not r["intake"]:
        return None
    return {"margin": float(r["margin"] or 0), "intake": float(r["intake"])}


# ----------------------------------------------------------------------------------------------- the finance cycle


def comments(db: str, ents: list[str], month: str) -> dict[str, int]:
    r = q(
        db,
        f"""SELECT count(*) FILTER (WHERE kind = 'draft') AS drafts,
                         count(*) FILTER (WHERE kind = 'owner') AS owner
                  FROM fact_variance_comment WHERE period_id = {lit(month)} AND entity_id IN {inlist(ents)}""",
    )[0]
    return {"drafts": int(r["drafts"] or 0), "owner": int(r["owner"] or 0)}


def submissions(db: str, fy_next: int) -> dict[str, Any]:
    rows = q(
        db,
        f"""SELECT s.version_id, s.status, count(*) AS n FROM fact_plan_submission s
                     JOIN reg_dataset_version v ON v.version_id = s.version_id
                     WHERE v.kind = 'budget' AND v.fiscal_year = {int(fy_next)} GROUP BY 1, 2""",
    )
    return {
        "version": rows[0]["version_id"] if rows else None,
        "by_status": {r["status"]: int(r["n"]) for r in rows},
    }


@dataclass
class Ctx:
    """One request: the database, the chosen closed month, the window and the entities in scope."""

    db: str
    month: str
    period: str
    working: bool
    ents: list[str]
    names: dict[str, str] = field(default_factory=dict)
    scope_label: str = "Group"

    @property
    def fy(self) -> int:
        return int(self.month[:4])

    @property
    def ytd(self) -> list[str]:
        return [f"{self.fy}-{m:02d}" for m in range(1, int(self.month[5:7]) + 1)]

    @property
    def window(self) -> list[str]:
        return [self.month] if self.period == "month" else self.ytd

    @property
    def year(self) -> list[str]:
        return [f"{self.fy}-{m:02d}" for m in range(1, 13)]

    @property
    def start(self) -> str:
        return f"{self.window[0]}-01"

    @property
    def end(self) -> str:
        y, m = int(self.month[:4]), int(self.month[5:7])
        return f"{self.month}-{calendar.monthrange(y, m)[1]:02d}"
