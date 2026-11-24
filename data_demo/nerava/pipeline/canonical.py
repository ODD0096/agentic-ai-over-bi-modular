"""Build the canonical layer in DuckDB (``warehouse.duckdb``) from raw batches + the MDM mapping store.

The warehouse is rebuilt from scratch on every run (idempotent: same raw batches -> same tables). Schemas:
``raw`` (deduplicated latest state per contracted table), ``mdm`` (mapping tables), ``canon`` (dim_/fact_/
bridge_/map_/ref_/reg_ tables), ``dq`` (quarantine), ``meta`` (batches, lineage).
Rows whose native codes do not map to a master ID are quarantined, never guessed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import duckdb

from .. import settings
from ..util import sha256_file, sha256_text, stable_json
from .extract import list_batches, raw_root

SHORT = {"SRC-ERP": "erp", "SRC-PROC": "proc", "SRC-HR": "hr", "SRC-PROD": "prod", "SRC-CAPEX": "capex", "SRC-JV": "jv",
         "SRC-MKT": "mkt", "SRC-COMM": "comm", "SRC-DOC": "doc"}


def warehouse_path(p: settings.Params) -> Path:
    return p.root / "warehouse.duckdb"


def connect(p: settings.Params, read_only: bool = True) -> duckdb.DuckDBPyConnection:
    return duckdb.connect(str(warehouse_path(p)), read_only=read_only)


def _order_expr(spec: dict[str, Any], cols: set[str]) -> str:
    parts = []
    for c in ("record_version",):
        if c in cols:
            parts.append(f"TRY_CAST({c} AS INTEGER) DESC NULLS LAST")
    for c in ("changed_at", "_delivered_at", "_published_at"):
        if c in cols:
            parts.append(f"{c} DESC NULLS LAST")
    parts += ["_seq DESC", "_row_no DESC"]
    return ", ".join(parts)


def load_raw(con: duckdb.DuckDBPyConnection, p: settings.Params) -> list[dict[str, Any]]:
    lineage = []
    con.execute("CREATE SCHEMA raw")
    batches = list_batches(p)
    for sid, short in SHORT.items():
        bs = [b for b in batches if b["source_id"] == sid and b["status"] == "committed"]
        fulls = [b["seq"] for b in bs if b["mode"] == "full"]
        start = max(fulls) if fulls else 1
        active = [b for b in bs if b["seq"] >= start]
        for t, spec in settings.contract(sid)["tables"].items():
            files = [str(raw_root(p) / sid / b["batch_id"] / f"{t}.parquet") for b in active if t in b["tables"]]
            name = f"raw.{short}_{t}"
            if not files:
                cols_ = [c for c in spec["columns"] if not c.startswith("(")] or ["_empty"]
                con.execute(f"CREATE TABLE {name} ({', '.join(c + ' VARCHAR' for c in cols_)}, _batch_id VARCHAR, _row_no BIGINT, _seq INT)")
                lineage.append({"raw_table": name, "source_id": sid, "batches": [], "rows": 0})
                continue
            flist = ", ".join(f"'{f}'" for f in files)
            src = f"SELECT *, CAST(right(_batch_id, 4) AS INT) AS _seq FROM read_parquet([{flist}], union_by_name=true)"
            sup = spec.get("superseded_by_newer_snapshot_of")
            if sup:  # a newer snapshot of the same period replaces the older one entirely (values it omits are gone)
                src = f"SELECT * FROM ({src}) QUALIFY _published_at = max(_published_at) OVER (PARTITION BY {sup})"
            cols = {r[0] for r in con.execute(f"DESCRIBE {src}").fetchall()}
            pk = ", ".join(spec["primary_key"])
            # A view: raw batches stay the single physical copy (immutable Parquet); the view applies dedup semantics.
            con.execute(f"CREATE VIEW {name} AS SELECT * EXCLUDE (_rn) FROM (SELECT *, row_number() OVER (PARTITION BY {pk} "
                        f"ORDER BY {_order_expr(spec, cols)}) AS _rn FROM ({src})) WHERE _rn = 1")
            n = con.execute(f"SELECT count(*) FROM {name}").fetchone()[0]
            lineage.append({"raw_table": name, "source_id": sid, "batches": sorted({b["batch_id"] for b in active if t in b["tables"]}), "rows": n})
    return lineage


def load_mdm(con: duckdb.DuckDBPyConnection, p: settings.Params) -> dict[str, Any]:
    con.execute("CREATE SCHEMA mdm")
    for f in sorted((p.root / "mdm").glob("map_*.csv")):
        con.execute(f"CREATE TABLE mdm.{f.stem} AS SELECT * FROM read_csv('{f}', header=true, all_varchar=true)")
    return json.loads((p.root / "mdm" / "master.json").read_text())


def _tbl(con: duckdb.DuckDBPyConnection, name: str, rows: list[dict[str, Any]]) -> None:
    import pyarrow as pa  # noqa: PLC0415
    if not rows:
        return
    keys: dict[str, None] = {}
    for r in rows:
        keys.update(dict.fromkeys(r))
    norm = [{k: (json.dumps(r.get(k)) if isinstance(r.get(k), (dict, list)) else r.get(k)) for k in keys} for r in rows]
    tab = pa.Table.from_pylist(norm)  # noqa: F841
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM tab")


def M(kind: str, src: str, col: str) -> str:
    return f"(SELECT master_id FROM mdm.map_{kind} WHERE source_id = '{src}' AND native_code = CAST({col} AS VARCHAR))"


def build_master_dims(con: duckdb.DuckDBPyConnection, master: dict[str, Any]) -> None:
    con.execute("CREATE SCHEMA canon")
    for k, name in [("entity", "dim_entity"), ("ownership", "dim_entity_ownership"), ("hierarchy", "dim_hierarchy"), ("segment", "dim_segment"),
                    ("country", "dim_country"), ("currency", "dim_currency"), ("business_unit", "dim_business_unit"),
                    ("cost_centre", "dim_cost_centre"), ("profit_centre", "dim_profit_centre"), ("account", "dim_account"),
                    ("mgmt_line", "dim_mgmt_line"), ("asset", "dim_asset"), ("asset_interest", "dim_asset_interest"), ("well", "dim_well"),
                    ("product", "dim_product"), ("unit", "dim_unit"), ("unit_conversion", "dim_unit_conversion"), ("supplier", "dim_supplier"),
                    ("customer", "dim_customer"), ("jv", "dim_jv"), ("jv_partner_interest", "dim_jv_partner_interest"),
                    ("persona", "dim_persona"), ("doa", "ref_doa"), ("materiality", "ref_materiality")]:
        _tbl(con, f"canon.{name}", master[k])
    con.execute("ALTER TABLE canon.dim_entity RENAME COLUMN id TO entity_id")
    import yaml  # noqa: PLC0415
    sc = yaml.safe_load((settings.CONFIG_DIR / "scenarios.yaml").read_text())
    _tbl(con, "canon.dim_scenario", [{k: v for k, v in x.items() if k != "sensitivities"} for x in sc["scenarios"]])
    _tbl(con, "canon.ref_scenario_sensitivity", [dict(s_, scenario_id=x["id"]) for x in sc["scenarios"] for s_ in x.get("sensitivities", [])])


SQL: list[str] = [
    # ---------------------------------------------------------------- calendar, FX, market, decks
    """CREATE TABLE canon.dim_fiscal_period AS
       SELECT printf('%04d-%02d', CAST(f.gjahr AS INT), CAST(f.monat AS INT)) AS period_id, CAST(f.gjahr AS INT) AS fiscal_year,
              CAST(f.monat AS INT) AS fiscal_month, CAST(f.period_start AS DATE) AS start_date, CAST(f.period_end AS DATE) AS end_date,
              coalesce(s.status, CASE WHEN CAST(f.period_start AS DATE) > current_date THEN 'future' ELSE 'not_in_horizon' END) AS status,
              s.closed_at, s.accepted_at, s.accepted_by_persona, s.close_version
       FROM raw.erp_fiscal_periods f LEFT JOIN raw.erp_period_status s ON s.gjahr = f.gjahr AND s.monat = f.monat""",
    """CREATE TABLE canon.fact_fx_rate AS
       SELECT base_ccy AS ccy, CAST(rate_date AS DATE) AS rate_date, rate_type, CAST(rate AS DOUBLE) AS usd_per_unit, 'SRC-MKT' AS source_id,
              _snapshot_id AS snapshot_id, _batch_id AS batch_id
       FROM raw.mkt_fx_rate
       UNION ALL
       SELECT 'USD', d::DATE, 'M', 1.0, 'SYSTEM', NULL, NULL FROM range(DATE '2023-12-01', DATE '2031-01-01', INTERVAL 1 DAY) t(d)""",
    """CREATE TABLE canon.fact_fx_rate_monthly AS
       SELECT ccy, strftime(rate_date, '%Y-%m') AS period_id, 'AVG' AS rate_type, avg(usd_per_unit) AS usd_per_unit, count(*) AS n_days
       FROM canon.fact_fx_rate WHERE rate_type = 'M' GROUP BY ALL""",
    """CREATE TABLE canon.fact_market_price AS
       SELECT coalesce(""" + M("series", "SRC-MKT", "series_code") + """, series_code) AS series_id, series_code AS series_native,
              CAST(price_date AS DATE) AS price_date, CAST(value AS DOUBLE) AS value, unit, _snapshot_id AS snapshot_id, _batch_id AS batch_id
       FROM raw.mkt_market_price""",
    """CREATE TABLE canon.fact_osp_adjustment AS SELECT grade, period AS period_id, CAST(osp_diff_usd_bbl AS DOUBLE) AS osp_diff_usd_bbl,
       'USD/BBL' AS unit, _snapshot_id AS snapshot_id FROM raw.mkt_osp_adjustment""",
    """CREATE TABLE canon.fact_cpi AS SELECT country, period AS period_id, CAST("index" AS DOUBLE) AS cpi_index, _snapshot_id AS snapshot_id
       FROM raw.mkt_cpi""",
    """CREATE TABLE canon.fact_rate_curve AS SELECT curve, tenor, CAST(as_of AS DATE) AS as_of, CAST(rate_pct AS DOUBLE) AS rate_pct
       FROM raw.mkt_rate_curve""",
    """CREATE TABLE canon.dim_price_deck AS
       SELECT deck_id, CAST(version AS INT) AS version, scenario, status, purpose, approved_at, approved_by_persona,
              CAST(effective_from AS DATE) AS effective_from, CAST(as_of AS DATE) AS as_of, published_at,
              CAST(version AS INT) = max(CAST(version AS INT)) OVER (PARTITION BY deck_id) AS is_current, _batch_id AS batch_id
       FROM raw.mkt_deck""",
    """CREATE TABLE canon.fact_price_deck_point AS
       SELECT deck_id, CAST(version AS INT) AS version, coalesce(""" + M("series", "SRC-MKT", "series") + """, series) AS series_id,
              period AS period_key, CAST(value AS DOUBLE) AS value, unit FROM raw.mkt_deck_point""",
    # ---------------------------------------------------------------- GL
    """CREATE TABLE canon.stg_gl AS
       SELECT l.bukrs, l.belnr, CAST(l.gjahr AS INT) AS gjahr, CAST(l.buzei AS INT) AS buzei, CAST(h.monat AS INT) AS monat,
              CAST(h.budat AS DATE) AS posting_date, h.blart, h.xblnr, h.cpudt, h.usnam, l.hkont, l.shkzg, l.wrbtr, l.waers, l.dmbtr,
              l.hwaer, l.dmbe2, l.kursf, l.kostl, l.prctr, l.vbund, l.lifnr, l.kunnr, l.projk, l.menge, l.meins, l.matnr, l.zuonr,
              l._batch_id AS batch_id,
              """ + M("entity", "SRC-ERP", "l.bukrs") + """ AS entity_id, """ + M("account", "SRC-ERP", "l.hkont") + """ AS account_id,
              """ + M("cost_centre", "SRC-ERP", "l.kostl") + """ AS cost_centre_id, """ + M("profit_centre", "SRC-ERP", "l.prctr") + """ AS profit_centre_id,
              """ + M("entity", "SRC-ERP", "l.vbund") + """ AS partner_entity_id, """ + M("supplier", "SRC-ERP", "l.lifnr") + """ AS supplier_id,
              """ + M("customer", "SRC-ERP", "l.kunnr") + """ AS customer_id, """ + M("wbs", "SRC-ERP", "l.projk") + """ AS wbs_id,
              """ + M("product", "SRC-ERP", "l.matnr") + """ AS product_id, """ + M("unit", "SRC-ERP", "l.meins") + """ AS unit_id
       FROM raw.erp_bseg l JOIN raw.erp_bkpf h ON h.bukrs = l.bukrs AND h.belnr = l.belnr AND h.gjahr = l.gjahr""",
    """CREATE TABLE dq.quarantine AS
       SELECT 'SRC-ERP' AS source_id, 'bseg' AS source_table, bukrs || '/' || belnr || '/' || gjahr || '/' || buzei AS source_key,
              CASE WHEN entity_id IS NULL THEN 'unmapped company code ' || bukrs
                   WHEN account_id IS NULL THEN 'unmapped account ' || hkont
                   WHEN kostl IS NOT NULL AND cost_centre_id IS NULL THEN 'unmapped cost centre ' || kostl
                   WHEN prctr IS NOT NULL AND profit_centre_id IS NULL THEN 'unmapped profit centre ' || prctr
                   WHEN vbund IS NOT NULL AND partner_entity_id IS NULL THEN 'unmapped partner ' || vbund
                   WHEN lifnr IS NOT NULL AND supplier_id IS NULL THEN 'unmapped vendor ' || lifnr
                   WHEN kunnr IS NOT NULL AND customer_id IS NULL THEN 'unmapped customer ' || kunnr
                   WHEN projk IS NOT NULL AND wbs_id IS NULL THEN 'unmapped WBS ' || projk
                   WHEN matnr IS NOT NULL AND product_id IS NULL THEN 'unmapped material ' || matnr
                   WHEN meins IS NOT NULL AND unit_id IS NULL THEN 'unmapped unit ' || meins END AS reason,
              'error' AS severity, batch_id, 'open' AS resolution_state
       FROM canon.stg_gl
       WHERE entity_id IS NULL OR account_id IS NULL OR (kostl IS NOT NULL AND cost_centre_id IS NULL)
          OR (prctr IS NOT NULL AND profit_centre_id IS NULL) OR (vbund IS NOT NULL AND partner_entity_id IS NULL)
          OR (lifnr IS NOT NULL AND supplier_id IS NULL) OR (kunnr IS NOT NULL AND customer_id IS NULL)
          OR (projk IS NOT NULL AND wbs_id IS NULL) OR (matnr IS NOT NULL AND product_id IS NULL) OR (meins IS NOT NULL AND unit_id IS NULL)""",
    """CREATE TABLE canon.fact_gl_line AS
       SELECT g.entity_id, g.belnr AS doc_no, g.gjahr AS fiscal_year, g.buzei AS line_no, printf('%04d-%02d', g.gjahr, g.monat) AS period_id,
              g.posting_date, g.blart AS doc_type, g.xblnr AS doc_ref, g.zuonr AS assignment, CAST(g.cpudt AS TIMESTAMP) AS entered_at,
              g.account_id, g.hkont AS account_native, a.mgmt_line, ml.ebitda AS in_ebitda, ml.bridge AS bridge_category,
              g.cost_centre_id, g.profit_centre_id, pc.asset AS asset_id, g.partner_entity_id, g.supplier_id, g.customer_id,
              g.wbs_id, g.product_id, CAST(g.menge AS DOUBLE) AS qty, g.unit_id,
              g.waers AS txn_ccy, CAST(round(CASE g.shkzg WHEN 'S' THEN 1 ELSE -1 END * g.wrbtr, 2) AS DECIMAL(18, 2)) AS amount_txn,
              g.hwaer AS func_ccy, CAST(round(CASE g.shkzg WHEN 'S' THEN 1 ELSE -1 END * g.dmbtr, 2) AS DECIMAL(18, 2)) AS amount_func,
              CAST(round(CASE g.shkzg WHEN 'S' THEN 1 ELSE -1 END * g.dmbe2, 2) AS DECIMAL(18, 2)) AS amount_usd, 'USD' AS group_ccy,
              CAST(g.kursf AS DOUBLE) AS fx_rate_usd, 'M' AS fx_rate_type, 'SRC-ERP' AS source_id, g.batch_id
       FROM canon.stg_gl g
       LEFT JOIN canon.dim_account a ON a.id = g.account_id
       LEFT JOIN canon.dim_mgmt_line ml ON ml.id = a.mgmt_line
       LEFT JOIN canon.dim_profit_centre pc ON pc.id = g.profit_centre_id
       WHERE NOT EXISTS (SELECT 1 FROM dq.quarantine q WHERE q.source_table = 'bseg'
                         AND q.source_key = g.bukrs || '/' || g.belnr || '/' || g.gjahr || '/' || g.buzei)""",
    """CREATE TABLE canon.fact_tb_balance AS
       SELECT """ + M("entity", "SRC-ERP", "t.bukrs") + """ AS entity_id, t.bukrs, printf('%04d-%02d', CAST(t.gjahr AS INT), CAST(t.monat AS INT)) AS period_id,
              t.hkont AS account_native, """ + M("account", "SRC-ERP", "t.hkont") + """ AS account_id, t.hwaer AS func_ccy,
              CAST(t.debit_lc AS DECIMAL(18, 2)) AS debit_func, CAST(t.credit_lc AS DECIMAL(18, 2)) AS credit_func,
              CAST(t.debit_usd AS DECIMAL(18, 2)) AS debit_usd, CAST(t.credit_usd AS DECIMAL(18, 2)) AS credit_usd, 'USD' AS group_ccy,
              CAST(t.line_count AS INT) AS line_count, t._batch_id AS batch_id
       FROM raw.erp_tb_balances t""",
    """CREATE TABLE canon.fact_period_balance AS
       WITH gl AS (SELECT bukrs, printf('%04d-%02d', gjahr, monat) AS period_id, hkont,
                          sum(CASE shkzg WHEN 'S' THEN dmbtr ELSE 0 END) AS dr_lc, sum(CASE shkzg WHEN 'H' THEN dmbtr ELSE 0 END) AS cr_lc,
                          sum(CASE shkzg WHEN 'S' THEN dmbe2 ELSE 0 END) AS dr_usd, sum(CASE shkzg WHEN 'H' THEN dmbe2 ELSE 0 END) AS cr_usd,
                          count(*) AS n FROM canon.stg_gl GROUP BY ALL)
       SELECT coalesce(t.entity_id, """ + M("entity", "SRC-ERP", "gl.bukrs") + """) AS entity_id, coalesce(t.period_id, gl.period_id) AS period_id,
              coalesce(t.account_native, gl.hkont) AS account_native, t.account_id,
              CAST(round(coalesce(gl.dr_usd, 0) - coalesce(gl.cr_usd, 0), 2) AS DECIMAL(18, 2)) AS gl_net_usd,
              CAST(round(coalesce(t.debit_usd, 0) - coalesce(t.credit_usd, 0), 2) AS DECIMAL(18, 2)) AS tb_net_usd,
              CAST(round(coalesce(gl.dr_lc, 0) - coalesce(gl.cr_lc, 0), 2) AS DECIMAL(18, 2)) AS gl_net_func,
              CAST(round(coalesce(t.debit_func, 0) - coalesce(t.credit_func, 0), 2) AS DECIMAL(18, 2)) AS tb_net_func,
              coalesce(gl.n, 0) AS gl_lines, t.line_count AS tb_lines
       FROM canon.fact_tb_balance t FULL OUTER JOIN gl ON gl.bukrs = t.bukrs AND gl.period_id = t.period_id AND gl.hkont = t.account_native""",
    # ---------------------------------------------------------------- plans and versions
    """CREATE TABLE canon.fact_plan AS
       SELECT l.version AS version_id, CAST(l.line_no AS INT) AS line_no, """ + M("entity", "SRC-ERP", "l.bukrs") + """ AS entity_id,
              printf('%04d-%02d', CAST(l.gjahr AS INT), CAST(l.monat AS INT)) AS period_id, CAST(l.gjahr AS INT) AS fiscal_year,
              CAST(l.monat AS INT) AS fiscal_month, """ + M("account", "SRC-ERP", "l.hkont") + """ AS account_id, l.hkont AS account_native,
              a.mgmt_line, ml.ebitda AS in_ebitda, ml.bridge AS bridge_category,
              """ + M("cost_centre", "SRC-ERP", "l.kostl") + """ AS cost_centre_id, """ + M("profit_centre", "SRC-ERP", "l.prctr") + """ AS profit_centre_id,
              """ + M("wbs", "SRC-ERP", "l.projk") + """ AS wbs_id, """ + M("product", "SRC-ERP", "l.matnr") + """ AS product_id,
              """ + M("unit", "SRC-ERP", "l.meins") + """ AS unit_id, CAST(l.menge AS DOUBLE) AS qty,
              l.plan_ccy, CAST(l.amount_txn AS DECIMAL(18, 2)) AS amount_txn, CAST(l.plan_rate AS DOUBLE) AS plan_rate_usd,
              CAST(l.amount_usd AS DECIMAL(18, 2)) AS amount_usd, l.hwaer AS func_ccy, CAST(l.amount_lc AS DECIMAL(18, 2)) AS amount_func,
              v.kind AS version_kind, v.status AS version_status, CAST(v.locked AS INT) = 1 AS version_locked, l.note, l._batch_id AS batch_id
       FROM raw.erp_plan_lines l LEFT JOIN raw.erp_plan_versions v ON v.version = l.version
       LEFT JOIN canon.dim_account a ON a.erp = l.hkont
       LEFT JOIN canon.dim_mgmt_line ml ON ml.id = a.mgmt_line""",
    """CREATE TABLE canon.fact_target AS
       SELECT version AS version_id, """ + M("entity", "SRC-ERP", "bukrs") + """ AS entity_id, metric, CAST(value AS DOUBLE) AS value, unit
       FROM raw.erp_plan_targets""",
    """CREATE TABLE canon.fact_period_status AS SELECT printf('%04d-%02d', CAST(gjahr AS INT), CAST(monat AS INT)) AS period_id, status, closed_at,
       accepted_at, accepted_by_persona, close_version FROM raw.erp_period_status""",
    """CREATE TABLE canon.fact_close_version AS SELECT close_version, printf('%04d-%02d', CAST(gjahr AS INT), CAST(monat AS INT)) AS period_id,
       accepted_at, checksum AS checksum_registered, CAST(line_count AS INT) AS line_count_registered, status FROM raw.erp_close_versions""",
    """CREATE TABLE canon.fact_close_reconciliation AS SELECT recon_id, printf('%04d-%02d', CAST(gjahr AS INT), CAST(monat AS INT)) AS period_id,
       """ + M("entity", "SRC-ERP", "bukrs") + """ AS entity_id, kind, """ + M("entity", "SRC-ERP", "partner_bukrs") + """ AS partner_entity_id,
       CAST(difference_usd AS DECIMAL(18, 2)) AS difference_usd, 'USD' AS ccy, status, explanation, evidence_doc FROM raw.erp_close_reconciliations""",
    """CREATE TABLE canon.fact_plan_submission AS SELECT submission_id, version AS version_id, """ + M("cost_centre", "SRC-ERP", "kostl") + """ AS cost_centre_id,
       CAST(seq AS INT) AS seq, submitted_at, status, reason, owner_persona, reviewer_persona FROM raw.erp_plan_submissions""",
    """CREATE TABLE canon.fact_budget_transfer AS SELECT transfer_id, version AS version_id, """ + M("cost_centre", "SRC-ERP", "from_kostl") + """ AS from_cost_centre_id,
       """ + M("cost_centre", "SRC-ERP", "to_kostl") + """ AS to_cost_centre_id, """ + M("account", "SRC-ERP", "hkont") + """ AS account_id,
       CAST(amount_usd AS DECIMAL(18, 2)) AS amount_usd, 'USD' AS ccy, status, requested_at, decided_at, approver_persona, doa_rule, reason
       FROM raw.erp_budget_transfers""",
    """CREATE TABLE canon.fact_variance_comment AS SELECT comment_id, printf('%04d-%02d', CAST(gjahr AS INT), CAST(monat AS INT)) AS period_id,
       """ + M("entity", "SRC-ERP", "bukrs") + """ AS entity_id, mgmt_line, kind, author_persona, comment_text, source_refs, generated_by
       FROM raw.erp_variance_comments""",
    # ---------------------------------------------------------------- production
    """CREATE TABLE canon.fact_production_daily AS
       WITH g AS (SELECT field_tag, CAST(prod_date AS DATE) AS prod_date, CAST(gross_oil_bbl AS BIGINT) AS gross_oil_bbl,
                         CAST(gross_gas_mscf AS BIGINT) AS gross_gas_mscf, CAST(water_bbl AS BIGINT) AS water_bbl,
                         CAST(availability AS DOUBLE) AS availability, 'historian' AS basis, _batch_id FROM raw.prod_field_daily
                  UNION ALL
                  SELECT field_tag, CAST(prod_date AS DATE), CAST(gross_oil_bbl AS BIGINT), CAST(gross_gas_mscf AS BIGINT), CAST(water_bbl AS BIGINT),
                         CAST(availability AS DOUBLE), 'operator daily report', _batch_id FROM raw.prod_nonop_daily)
       , ga AS (SELECT g.*, """ + M("asset", "SRC-PROD", "g.field_tag") + """ AS asset_id FROM g)
       SELECT g.asset_id, g.prod_date, strftime(g.prod_date, '%Y-%m') AS period_id,
              g.gross_oil_bbl, g.gross_gas_mscf, g.water_bbl, g.availability, wi.share AS wi, wi.holder AS entity_id,
              CAST(round(g.gross_oil_bbl * wi.share) AS BIGINT) AS net_oil_bbl, CAST(round(g.gross_gas_mscf * wi.share) AS BIGINT) AS net_gas_mscf,
              g.gross_oil_bbl + g.gross_gas_mscf / 6.0 AS gross_boe, round(g.gross_oil_bbl * wi.share) + round(g.gross_gas_mscf * wi.share) / 6.0 AS net_boe,
              'BBL' AS oil_unit, 'MSCF' AS gas_unit, 'BOE' AS boe_unit, g.basis, g._batch_id AS batch_id
       FROM ga g LEFT JOIN canon.dim_asset_interest wi ON wi.asset = g.asset_id
            AND g.prod_date >= CAST(wi."from" AS DATE) AND (wi."to" IS NULL OR g.prod_date <= CAST(wi."to" AS DATE))""",
    """CREATE TABLE canon.fact_well_production_daily AS
       SELECT """ + M("well", "SRC-PROD", "well_tag") + """ AS well_id, CAST(prod_date AS DATE) AS prod_date, CAST(hours_on AS DOUBLE) AS hours_on,
              CAST(oil_bbl AS BIGINT) AS oil_bbl, CAST(gas_mscf AS BIGINT) AS gas_mscf, CAST(water_bbl AS BIGINT) AS water_bbl, 'BBL' AS oil_unit,
              'MSCF' AS gas_unit, _batch_id AS batch_id FROM raw.prod_well_daily""",
    """CREATE TABLE canon.fact_meter_reading AS
       SELECT meter_tag AS meter_id, """ + M("well", "SRC-PROD", "well_tag") + """ AS well_id, CAST(reading_date AS DATE) AS reading_date,
              CAST(cum_oil_bbl AS BIGINT) AS cum_oil_bbl, CAST(cum_gas_mscf AS BIGINT) AS cum_gas_mscf, CAST(record_version AS INT) AS record_version,
              'BBL' AS oil_unit, 'MSCF' AS gas_unit, _batch_id AS batch_id FROM raw.prod_meter_readings""",
    """CREATE TABLE canon.fact_downtime_event AS
       SELECT event_no AS event_id, """ + M("asset", "SRC-PROD", "field_tag") + """ AS asset_id, CAST(start_date AS DATE) AS start_date,
              CAST(end_date AS DATE) AS end_date, kind, cause, CAST(availability AS DOUBLE) AS availability,
              CAST(deferred_gross_oil_bbl AS BIGINT) AS deferred_gross_oil_bbl, 'BBL' AS unit, incident_ref FROM raw.prod_downtime_events""",
    """CREATE TABLE canon.fact_well_downtime AS
       SELECT """ + M("well", "SRC-PROD", "well_tag") + """ AS well_id, CAST(down_date AS DATE) AS down_date, CAST(hours_down AS DOUBLE) AS hours_down,
              'HOUR' AS unit, reason, planned, incident_ref FROM raw.prod_well_downtime""",
    """CREATE TABLE canon.fact_facility_daily AS
       SELECT """ + M("asset", "SRC-PROD", "facility_tag") + """ AS asset_id, CAST(op_date AS DATE) AS op_date, CAST(throughput AS BIGINT) AS throughput,
              unit, CAST(availability AS DOUBLE) AS availability, CAST(ngl_bbl AS BIGINT) AS ngl_bbl, CAST(residue_mmbtu AS BIGINT) AS residue_mmbtu
       FROM raw.prod_facility_daily""",
    """CREATE TABLE canon.fact_nomination AS
       SELECT """ + M("asset", "SRC-PROD", "facility_tag") + """ AS asset_id, period AS period_id, """ + M("customer", "SRC-COMM", "shipper_code") + """ AS shipper_id,
              CAST(nominated_bbl AS BIGINT) AS nominated_bbl, CAST(actual_bbl AS BIGINT) AS actual_bbl, 'BBL' AS unit FROM raw.prod_nominations""",
    """CREATE TABLE canon.fact_production_plan_daily AS
       WITH pa AS (SELECT p.*, """ + M("asset", "SRC-PROD", "p.field_tag") + """ AS asset_id FROM raw.prod_production_plan p)
       SELECT p.plan_version, p.asset_id, CAST(p.plan_date AS DATE) AS plan_date,
              CAST(p.plan_oil_bbl AS BIGINT) AS plan_gross_oil_bbl, CAST(p.plan_gas_mscf AS BIGINT) AS plan_gross_gas_mscf,
              CAST(p.planned_availability AS DOUBLE) AS planned_availability, wi.share AS wi,
              CAST(round(CAST(p.plan_oil_bbl AS BIGINT) * wi.share) AS BIGINT) AS plan_net_oil_bbl, 'BBL' AS oil_unit, 'MSCF' AS gas_unit
       FROM pa p LEFT JOIN canon.dim_asset_interest wi ON wi.asset = p.asset_id
            AND CAST(p.plan_date AS DATE) >= CAST(wi."from" AS DATE) AND (wi."to" IS NULL OR CAST(p.plan_date AS DATE) <= CAST(wi."to" AS DATE))""",
    # ---------------------------------------------------------------- commercial / refinery
    """CREATE TABLE canon.fact_contract AS SELECT contract_no AS contract_id, kind, """ + M("customer", "SRC-COMM", "cp_code") + """ AS customer_id,
       cp_code, """ + M("entity", "SRC-COMM", "seller_code") + """ AS entity_id, """ + M("product", "SRC-COMM", "product_code") + """ AS product_id,
       pricing_basis, CAST(premium AS DOUBLE) AS premium_usd_unit, currency, CAST(start_date AS DATE) AS valid_from, CAST(end_date AS DATE) AS valid_to
       FROM raw.comm_contracts""",
    """CREATE TABLE canon.fact_lifting AS
       SELECT lifting_no AS lifting_id, """ + M("asset", "SRC-COMM", "terminal_code") + """ AS asset_id, terminal_code,
              """ + M("product", "SRC-COMM", "product_code") + """ AS product_id, CAST(bl_date AS DATE) AS bl_date, CAST(bl_qty AS BIGINT) AS bl_qty,
              CAST(outturn_qty AS BIGINT) AS outturn_qty, """ + M("unit", "SRC-COMM", "unit") + """ AS unit_id,
              """ + M("customer", "SRC-COMM", "cp_code") + """ AS customer_id, contract_no AS contract_id, _batch_id AS batch_id
       FROM raw.comm_liftings""",
    """CREATE TABLE canon.fact_sale AS
       SELECT invoice_no AS invoice_id, kind, lifting_no AS lifting_id, contract_no AS contract_id,
              """ + M("customer", "SRC-COMM", "cp_code") + """ AS customer_id, """ + M("entity", "SRC-COMM", "seller_code") + """ AS entity_id,
              """ + M("asset", "SRC-COMM", "terminal_code") + """ AS asset_id, """ + M("product", "SRC-COMM", "product_code") + """ AS product_id,
              CAST(invoice_date AS DATE) AS invoice_date, strftime(CAST(invoice_date AS DATE), '%Y-%m') AS period_id, CAST(qty AS BIGINT) AS qty,
              """ + M("unit", "SRC-COMM", "unit") + """ AS unit_id, CAST(benchmark_price AS DOUBLE) AS benchmark_price,
              CAST(osp_diff AS DOUBLE) AS differential, CAST(premium AS DOUBLE) AS premium, CAST(unit_price AS DOUBLE) AS realised_unit_price,
              currency AS invoice_ccy, CAST(amount AS DECIMAL(18, 2)) AS amount, _batch_id AS batch_id
       FROM raw.comm_sales_invoices""",
    """CREATE TABLE canon.fact_crude_receipt AS SELECT receipt_no AS receipt_id, CAST(receipt_date AS DATE) AS receipt_date, CAST(qty AS BIGINT) AS qty,
       unit AS unit_id, source, cp_code, CAST(bl_date AS DATE) AS bl_date, CAST(unit_price AS DOUBLE) AS unit_price, CAST(amount AS DECIMAL(18, 2)) AS amount,
       'USD' AS ccy, invoice_ref FROM raw.comm_crude_receipts""",
    """CREATE TABLE canon.fact_inventory_daily AS
       SELECT location, coalesce(""" + M("asset", "SRC-COMM", "location") + """, """ + M("asset", "SRC-COMM", "split_part(location, '-', 2)") + """) AS asset_id,
              """ + M("product", "SRC-COMM", "product_code") + """ AS product_id, CAST(stock_date AS DATE) AS stock_date,
              CAST(opening AS BIGINT) AS opening, CAST(production_in AS BIGINT) AS production_in, CAST(receipts AS BIGINT) AS receipts,
              CAST(liftings AS BIGINT) AS liftings, CAST(losses AS BIGINT) AS losses, CAST(closing AS BIGINT) AS closing,
              """ + M("unit", "SRC-COMM", "unit") + """ AS unit_id FROM raw.comm_stock_daily""",
    """CREATE TABLE canon.fact_refinery_daily AS SELECT """ + M("asset", "SRC-COMM", "unit_code") + """ AS asset_id, CAST(run_date AS DATE) AS run_date,
       CAST(crude_intake AS BIGINT) AS crude_intake_bbl, CAST(utilisation AS DOUBLE) AS utilisation, CAST(availability AS DOUBLE) AS availability,
       CAST(fuel_and_loss AS BIGINT) AS fuel_and_loss_bbl, 'BBL' AS unit FROM raw.comm_refinery_daily""",
    """CREATE TABLE canon.fact_refinery_yield AS SELECT """ + M("asset", "SRC-COMM", "unit_code") + """ AS asset_id, CAST(run_date AS DATE) AS run_date,
       """ + M("product", "SRC-COMM", "product_code") + """ AS product_id, CAST(output AS BIGINT) AS output_bbl, CAST(yield_pct AS DOUBLE) AS yield_pct,
       'BBL' AS unit FROM raw.comm_refinery_yields""",
    """CREATE TABLE canon.fact_turnaround AS SELECT ta_id, """ + M("asset", "SRC-COMM", "unit_code") + """ AS asset_id, CAST(start_date AS DATE) AS start_date,
       CAST(end_date AS DATE) AS end_date, CAST(availability AS DOUBLE) AS availability, scope, kind FROM raw.comm_turnarounds""",
    # ---------------------------------------------------------------- procurement
    """CREATE TABLE canon.fact_po_line AS
       SELECT l.po_no || '-' || lpad(CAST(l.line_no AS VARCHAR), 2, '0') AS po_line_id, l.po_no AS po_id, CAST(l.line_no AS INT) AS line_no,
              """ + M("entity", "SRC-PROC", "h.purch_org") + """ AS entity_id, """ + M("supplier", "SRC-PROC", "h.supplier_no") + """ AS supplier_id,
              CAST(h.created_on AS DATE) AS created_on, h.doc_type, """ + M("account", "SRC-PROC", "l.gl_account") + """ AS account_id,
              CASE WHEN l.cost_object_type = 'CC' THEN """ + M("cost_centre", "SRC-PROC", "l.cost_object") + """ END AS cost_centre_id,
              CASE WHEN l.cost_object_type = 'WBS' THEN """ + M("wbs", "SRC-PROC", "l.cost_object") + """ END AS wbs_id,
              CAST(l.net_value AS DECIMAL(18, 2)) AS net_value, l.currency AS ccy, CAST(l.final_delivery AS INT) = 1 AS final_delivery,
              CAST(l.closed_on AS DATE) AS closed_on, l._batch_id AS batch_id
       FROM raw.proc_po_lines l JOIN raw.proc_purchase_orders h ON h.po_no = l.po_no""",
    """CREATE TABLE canon.fact_goods_receipt AS
       SELECT gr_no AS gr_id, po_no || '-' || lpad(CAST(line_no AS VARCHAR), 2, '0') AS po_line_id, CAST(gr_date AS DATE) AS gr_date,
              strftime(CAST(gr_date AS DATE), '%Y-%m') AS period_id, CAST(amount AS DECIMAL(18, 2)) AS amount, currency AS ccy, posted_at,
              _batch_id AS batch_id FROM raw.proc_goods_receipts""",
    """CREATE TABLE canon.fact_vendor_invoice AS
       SELECT invoice_doc AS invoice_id, """ + M("supplier", "SRC-PROC", "supplier_no") + """ AS supplier_id, vendor_invoice_ref,
              """ + M("entity", "SRC-PROC", "purch_org") + """ AS entity_id, po_no AS po_id, gr_no AS gr_id, CAST(invoice_date AS DATE) AS invoice_date,
              CAST(due_date AS DATE) AS due_date, CAST(amount AS DECIMAL(18, 2)) AS amount, currency AS ccy,
              """ + M("account", "SRC-PROC", "gl_account") + """ AS account_id, """ + M("cost_centre", "SRC-PROC", "cost_object") + """ AS cost_centre_id,
              status, _batch_id AS batch_id FROM raw.proc_vendor_invoices""",
    """CREATE TABLE canon.fact_commitment AS
       WITH r AS (SELECT po_line_id, sum(amount) AS received FROM canon.fact_goods_receipt GROUP BY ALL)
       SELECT l.po_line_id, l.entity_id, l.supplier_id, l.account_id, l.cost_centre_id, l.wbs_id, l.ccy, l.net_value,
              CAST(coalesce(r.received, 0) AS DECIMAL(18, 2)) AS received,
              CAST(CASE WHEN l.final_delivery THEN 0 ELSE greatest(l.net_value - coalesce(r.received, 0), 0) END AS DECIMAL(18, 2)) AS open_commitment,
              l.final_delivery
       FROM canon.fact_po_line l LEFT JOIN r USING (po_line_id)""",
    """CREATE TABLE canon.fact_commitment_snapshot AS SELECT CAST(as_of AS DATE) AS as_of, po_no || '-' || lpad(CAST(line_no AS VARCHAR), 2, '0') AS po_line_id,
       CAST(open_value AS DECIMAL(18, 2)) AS open_value, currency AS ccy FROM raw.proc_commitment_snapshot""",
    # ---------------------------------------------------------------- capex
    """CREATE TABLE canon.dim_afe AS
       SELECT """ + M("afe", "SRC-CAPEX", "a.afe_no") + """ AS afe_id, a.afe_no AS afe_native, a.project_no, a.afe_type, CAST(a.expensed AS INT) = 1 AS expensed,
              a.currency AS ccy, CAST(a.baseline_amount AS DECIMAL(18, 2)) AS baseline_amount, CAST(a.approved_on AS DATE) AS approved_on,
              a.approver_persona, a.status, a.start_period, a.end_period, a.jv_ref, a.title,
              """ + M("entity", "SRC-CAPEX", "p.company_code") + """ AS entity_id, """ + M("asset", "SRC-CAPEX", "p.asset_code") + """ AS asset_id,
              w.wbs AS wbs_native, """ + M("wbs", "SRC-CAPEX", "w.wbs") + """ AS wbs_id
       FROM raw.capex_afes a LEFT JOIN raw.capex_projects p ON p.project_no = a.project_no LEFT JOIN raw.capex_wbs_elements w ON w.afe_no = a.afe_no""",
    """CREATE TABLE canon.fact_afe_change AS SELECT change_no AS change_id, """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id,
       CAST(amount AS DECIMAL(18, 2)) AS amount_usd, 'USD' AS ccy, status, CAST(requested_on AS DATE) AS requested_on, CAST(decided_on AS DATE) AS decided_on,
       approver_persona, reason, changed_at FROM raw.capex_afe_changes""",
    """CREATE TABLE canon.fact_afe_phasing AS SELECT """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id, period AS period_id,
       CAST(baseline_amount AS DECIMAL(18, 2)) AS baseline_usd, CAST(current_amount AS DECIMAL(18, 2)) AS current_usd, 'USD' AS ccy FROM raw.capex_phasing""",
    """CREATE TABLE canon.fact_afe_forecast AS SELECT """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id, period AS period_id,
       CAST(amount AS DECIMAL(18, 2)) AS amount_usd, 'USD' AS ccy FROM raw.capex_forecast_spend""",
    """CREATE TABLE canon.fact_afe_actual AS SELECT """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id, """ + M("wbs", "SRC-CAPEX", "wbs") + """ AS wbs_id,
       period AS period_id, CAST(amount_usd AS DECIMAL(18, 2)) AS amount_usd, 'USD' AS ccy, source_ref FROM raw.capex_cost_actuals""",
    """CREATE TABLE canon.fact_afe_commitment AS SELECT """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id, CAST(as_of AS DATE) AS as_of,
       CAST(open_commitment_usd AS DECIMAL(18, 2)) AS open_commitment_usd, 'USD' AS ccy FROM raw.capex_commitments""",
    """CREATE TABLE canon.fact_afe_eac AS SELECT """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id, CAST(version AS INT) AS version,
       CAST(version_date AS DATE) AS version_date, CAST(actual_to_date AS DECIMAL(18, 2)) AS actual_to_date_usd, CAST(eac AS DECIMAL(18, 2)) AS eac_usd,
       CAST(etc AS DECIMAL(18, 2)) AS etc_usd, 'USD' AS ccy, basis FROM raw.capex_eac_versions""",
    """CREATE TABLE canon.fact_afe_milestone AS SELECT """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id, CAST(seq AS INT) AS seq, milestone,
       CAST(planned_date AS DATE) AS planned_date, CAST(actual_date AS DATE) AS actual_date FROM raw.capex_milestones""",
    """CREATE TABLE canon.ref_carryover_rule AS SELECT rule_id, rule_text FROM raw.capex_carryover_rules""",
    """CREATE TABLE canon.fact_carryover_candidate AS SELECT candidate_id, """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id,
       CAST(phasing_2026 AS DECIMAL(18, 2)) AS phasing_2026_usd, CAST(actual_2026 AS DECIMAL(18, 2)) AS actual_2026_usd,
       CAST(forecast_nov_dec AS DECIMAL(18, 2)) AS forecast_nov_dec_usd, CAST(underspend AS DECIMAL(18, 2)) AS underspend_usd,
       CAST(open_commitment AS DECIMAL(18, 2)) AS open_commitment_usd, 'USD' AS ccy, CAST(progress AS DOUBLE) AS progress, rules_passed,
       CAST(eligible AS INT) = 1 AS eligible FROM raw.capex_carryover_candidates""",
    """CREATE TABLE canon.fact_carryover_allocation AS SELECT allocation_id, candidate_id, """ + M("afe", "SRC-CAPEX", "afe_no") + """ AS afe_id,
       CAST(approved_amount AS DECIMAL(18, 2)) AS approved_usd, 'USD' AS ccy, status, CAST(approved_on AS DATE) AS approved_on, approver_persona,
       budget_version FROM raw.capex_carryover_allocations""",
    # ---------------------------------------------------------------- JV
    """CREATE TABLE canon.fact_jv_jib AS
       SELECT """ + M("jv", "SRC-JV", "jv_code") + """ AS jv_id, period AS period_id, CAST(line AS INT) AS line_no, cost_code, description,
              CAST(gross_usd AS DECIMAL(18, 2)) AS gross_usd, """ + M("entity", "SRC-JV", "partner_code") + """ AS entity_id,
              CAST(wi_applied AS DOUBLE) AS wi_applied, CAST(partner_share_usd AS DECIMAL(18, 2)) AS billed_share_usd, 'USD' AS ccy,
              afe_ref, capital = 'Y' AS capital, _delivered_at AS delivered_at, _file AS source_file, _batch_id AS batch_id
       FROM raw.jv_jib""",
    """CREATE TABLE canon.fact_jv_cash_call AS SELECT cash_call_no AS cash_call_id, """ + M("jv", "SRC-JV", "jv_code") + """ AS jv_id, period AS period_id,
       """ + M("entity", "SRC-JV", "partner_code") + """ AS entity_id, CAST(called_usd AS DECIMAL(18, 2)) AS called_usd, 'USD' AS ccy,
       CAST(due_date AS DATE) AS due_date FROM raw.jv_cash_calls""",
    """CREATE TABLE canon.fact_jv_invoice AS SELECT invoice_no AS invoice_id, """ + M("jv", "SRC-JV", "jv_code") + """ AS jv_id, period AS period_id,
       """ + M("entity", "SRC-JV", "partner_code") + """ AS entity_id, CAST(billed_usd AS DECIMAL(18, 2)) AS billed_usd,
       CAST(cash_call_applied_usd AS DECIMAL(18, 2)) AS cash_call_applied_usd, CAST(net_due_usd AS DECIMAL(18, 2)) AS net_due_usd, 'USD' AS ccy,
       CAST(invoice_date AS DATE) AS invoice_date FROM raw.jv_partner_invoice""",
    """CREATE TABLE canon.fact_jv_allocation AS SELECT """ + M("jv", "SRC-JV", "jv_code") + """ AS jv_id, period AS period_id,
       """ + M("entity", "SRC-JV", "partner_code") + """ AS entity_id, CAST(gross_oil_bbl AS BIGINT) AS gross_oil_bbl, CAST(gross_gas_mscf AS BIGINT) AS gross_gas_mscf,
       CAST(wi AS DOUBLE) AS wi, CAST(entitlement_oil_bbl AS BIGINT) AS entitlement_oil_bbl, CAST(entitlement_gas_mscf AS BIGINT) AS entitlement_gas_mscf,
       'BBL' AS oil_unit, 'MSCF' AS gas_unit FROM raw.jv_production_allocation""",
    """CREATE TABLE canon.fact_jv_wi_published AS SELECT """ + M("jv", "SRC-JV", "jv_code") + """ AS jv_id, period AS period_id,
       coalesce(""" + M("entity", "SRC-JV", "partner_code") + """, """ + M("jv_partner", "SRC-JV", "partner_code") + """) AS partner_id,
       CAST(wi AS DOUBLE) AS wi FROM raw.jv_wi_schedule""",
    """CREATE TABLE canon.fact_jv_budget AS SELECT """ + M("jv", "SRC-JV", "jv_code") + """ AS jv_id, CAST(budget_year AS INT) AS budget_year,
       CAST(budget_version AS INT) AS budget_version, period AS period_id, cost_code, CAST(gross_usd AS DECIMAL(18, 2)) AS gross_usd, 'USD' AS ccy, status
       FROM raw.jv_operator_budget""",
    """CREATE TABLE canon.fact_jv_dispute AS SELECT query_no AS dispute_id, """ + M("jv", "SRC-JV", "jv_code") + """ AS jv_id, CAST(raised_on AS DATE) AS raised_on,
       periods, kind, CAST(amount_usd AS DECIMAL(18, 2)) AS amount_usd, 'USD' AS ccy, status, description FROM raw.jv_disputes""",
    # ---------------------------------------------------------------- HR
    """CREATE TABLE canon.dim_position AS
       SELECT position_no AS position_native, """ + M("cost_centre", "SRC-HR", "cost_centre") + """ AS cost_centre_id,
              """ + M("entity", "SRC-HR", "org_unit") + """ AS entity_id, grade, job_family, CAST(fte AS DOUBLE) AS fte, status, persona_role,
              CAST(snapshot_date AS DATE) AS snapshot_date
       FROM raw.hr_positions QUALIFY row_number() OVER (PARTITION BY position_no ORDER BY CAST(snapshot_date AS DATE) DESC) = 1""",
    """CREATE TABLE canon.fact_hr_position_snapshot AS
       SELECT CAST(snapshot_date AS DATE) AS snapshot_date, strftime(CAST(snapshot_date AS DATE), '%Y-%m') AS period_id, position_no AS position_native,
              """ + M("cost_centre", "SRC-HR", "cost_centre") + """ AS cost_centre_id, """ + M("entity", "SRC-HR", "org_unit") + """ AS entity_id,
              grade, CAST(fte AS DOUBLE) AS fte, 'FTE' AS fte_unit, status, _delivered_at AS delivered_at FROM raw.hr_positions""",
    """CREATE TABLE canon.fact_hr_headcount AS SELECT CAST(snapshot_date AS DATE) AS snapshot_date, strftime(CAST(snapshot_date AS DATE), '%Y-%m') AS period_id,
       """ + M("cost_centre", "SRC-HR", "cost_centre") + """ AS cost_centre_id, CAST(headcount AS INT) AS headcount, CAST(fte AS DOUBLE) AS fte,
       CAST(vacancies AS INT) AS vacancies, 'HC' AS headcount_unit, 'FTE' AS fte_unit FROM raw.hr_headcount""",
    """CREATE TABLE canon.fact_hr_movement AS SELECT period AS period_id, """ + M("cost_centre", "SRC-HR", "cost_centre") + """ AS cost_centre_id,
       CAST(hires AS INT) AS hires, CAST(leavers AS INT) AS leavers FROM raw.hr_movements""",
    """CREATE TABLE canon.fact_payroll AS
       SELECT 'actual' AS kind, NULL AS plan_version, a.period AS period_id, """ + M("cost_centre", "SRC-HR", "a.cost_centre") + """ AS cost_centre_id,
              """ + M("entity", "SRC-HR", "a.org_unit") + """ AS entity_id, a.currency AS ccy, CAST(a.base_pay AS DECIMAL(18, 2)) AS base_pay,
              CAST(a.allowances AS DECIMAL(18, 2)) AS allowances, CAST(a.total_cost AS DECIMAL(18, 2)) AS total_cost, CAST(a.fte AS DOUBLE) AS fte,
              CAST(a.headcount AS INT) AS headcount, a._delivered_at AS delivered_at, a._file AS source_file
       FROM raw.hr_payroll_actual a
       UNION ALL
       SELECT 'plan', p.plan_version, p.period, """ + M("cost_centre", "SRC-HR", "p.cost_centre") + """, NULL, p.currency,
              CAST(p.base_pay AS DECIMAL(18, 2)), CAST(p.allowances AS DECIMAL(18, 2)), CAST(p.total_cost AS DECIMAL(18, 2)), CAST(p.fte AS DOUBLE),
              NULL, p._delivered_at, p._file FROM raw.hr_payroll_plan p""",
    """UPDATE canon.fact_payroll f SET entity_id = c.entity FROM canon.dim_cost_centre c WHERE f.entity_id IS NULL AND c.id = f.cost_centre_id""",
    """CREATE TABLE canon.map_cc_owner AS SELECT cost_centre_id, position_native AS owner_position, persona_role
       FROM canon.dim_position WHERE persona_role = 'PER-BUD-OWN'""",
    # ---------------------------------------------------------------- derived planning facts
    """CREATE TABLE canon.fact_threshold_breach AS
       WITH cc AS (
           SELECT 'cost_centre' AS level, a.period_id, a.cost_centre_id AS object_id, sum(a.amount_usd) AS actual, 0 AS plan
           FROM canon.fact_gl_line a WHERE a.in_ebitda AND a.mgmt_line NOT LIKE 'REV_%' AND a.cost_centre_id IS NOT NULL GROUP BY ALL
           UNION ALL
           SELECT 'cost_centre', p.period_id, p.cost_centre_id, 0, sum(p.amount_usd) FROM canon.fact_plan p
           WHERE p.version_id = 'BUD-' || CAST(p.fiscal_year AS VARCHAR) AND p.in_ebitda AND p.mgmt_line NOT LIKE 'REV_%' AND p.cost_centre_id IS NOT NULL
           GROUP BY ALL),
       en AS (
           SELECT 'entity' AS level, period_id, entity_id AS object_id, -sum(amount_usd) AS actual, 0 AS plan FROM canon.fact_gl_line WHERE in_ebitda GROUP BY ALL
           UNION ALL
           SELECT 'entity', period_id, entity_id, 0, -sum(amount_usd) FROM canon.fact_plan WHERE version_id = 'BUD-' || CAST(fiscal_year AS VARCHAR) AND in_ebitda
           GROUP BY ALL),
       v AS (SELECT level, period_id, object_id, sum(actual) AS actual_usd, sum(plan) AS plan_usd FROM (SELECT * FROM cc UNION ALL SELECT * FROM en) GROUP BY ALL)
       SELECT v.level, v.period_id, v.object_id, round(v.actual_usd, 2) AS actual_usd, round(v.plan_usd, 2) AS plan_usd,
              round(v.actual_usd - v.plan_usd, 2) AS variance_usd, round((v.actual_usd - v.plan_usd) / nullif(abs(v.plan_usd), 0), 4) AS variance_pct,
              m.id AS materiality_rule, m.abs_usd, m.pct, 'USD' AS ccy,
              CASE WHEN v.level = 'cost_centre' THEN 'cost sign (+ = overspend)' ELSE 'income sign (+ = favourable)' END AS sign_convention
       FROM v JOIN canon.ref_materiality m ON m.level = v.level
       JOIN canon.dim_fiscal_period f ON f.period_id = v.period_id AND f.status = 'closed'
       WHERE abs(v.actual_usd - v.plan_usd) >= m.abs_usd AND abs(v.actual_usd - v.plan_usd) >= m.pct * abs(v.plan_usd)""",
    """CREATE TABLE canon.fact_available_funds AS
       WITH last AS (SELECT max(period_id) AS p FROM canon.dim_fiscal_period WHERE status = 'closed'),
            b AS (SELECT cost_centre_id, sum(amount_usd) AS budget_ytd FROM canon.fact_plan, last WHERE version_id = 'BUD-2026' AND fiscal_year = 2026
                  AND period_id <= last.p AND mgmt_line NOT LIKE 'REV_%' AND in_ebitda AND cost_centre_id IS NOT NULL GROUP BY ALL),
            ti AS (SELECT to_cost_centre_id AS cost_centre_id, sum(amount_usd) AS t_in FROM canon.fact_budget_transfer WHERE status = 'approved' GROUP BY ALL),
            tout AS (SELECT from_cost_centre_id AS cost_centre_id, sum(amount_usd) AS t_out FROM canon.fact_budget_transfer WHERE status = 'approved' GROUP BY ALL),
            a AS (SELECT cost_centre_id, sum(amount_usd) AS actual_ytd FROM canon.fact_gl_line, last WHERE period_id BETWEEN '2026-01' AND last.p
                  AND mgmt_line NOT LIKE 'REV_%' AND in_ebitda AND cost_centre_id IS NOT NULL GROUP BY ALL),
            c AS (SELECT cost_centre_id, sum(CASE WHEN ccy = 'USD' THEN open_commitment END) AS open_usd_ccy,
                         sum(open_commitment) FILTER (WHERE ccy <> 'USD') AS open_other_ccy FROM canon.fact_commitment
                  WHERE cost_centre_id IS NOT NULL GROUP BY ALL)
       SELECT b.cost_centre_id, (SELECT p FROM last) AS through_period, round(b.budget_ytd, 2) AS budget_ytd_usd, round(coalesce(ti.t_in, 0), 2) AS transfers_in_usd,
              round(coalesce(tout.t_out, 0), 2) AS transfers_out_usd, round(coalesce(a.actual_ytd, 0), 2) AS actual_ytd_usd,
              round(b.budget_ytd + coalesce(ti.t_in, 0) - coalesce(tout.t_out, 0) - coalesce(a.actual_ytd, 0), 2) AS available_before_commitments_usd,
              c.open_usd_ccy AS open_commitments_usd_ccy, c.open_other_ccy AS open_commitments_other_ccy, 'USD' AS ccy
       FROM b LEFT JOIN ti USING (cost_centre_id) LEFT JOIN tout USING (cost_centre_id) LEFT JOIN a USING (cost_centre_id) LEFT JOIN c USING (cost_centre_id)""",
    # ---------------------------------------------------------------- documents
    """CREATE TABLE canon.fact_document AS
       SELECT doc_id, CAST(version AS INT) AS version, doc_type, title, file_path, sha256 AS sha256_registered, _file_sha256 AS sha256_actual,
              sha256 = _file_sha256 AS checksum_ok, CAST(size_bytes AS BIGINT) AS size_bytes, created_at, effective_date, status, label,
              _batch_id AS batch_id FROM raw.doc_documents""",
    """CREATE TABLE canon.bridge_document_link AS SELECT doc_id, CAST(version AS INT) AS version, source_id, ref_type, ref FROM raw.doc_document_links""",
    """CREATE TABLE canon.bridge_gl_document AS
       SELECT DISTINCT g.entity_id, g.doc_no, g.fiscal_year, g.line_no, d.doc_id, d.version, d.ref_type, d.ref
       FROM canon.fact_gl_line g JOIN canon.bridge_document_link d ON d.source_id = 'SRC-ERP' AND (
            (d.ref_type = 'xblnr' AND d.ref = g.doc_ref) OR (d.ref_type = 'zuonr' AND d.ref = g.assignment))
       UNION
       SELECT DISTINCT g.entity_id, g.doc_no, g.fiscal_year, g.line_no, d.doc_id, d.version, d.ref_type, d.ref
       FROM canon.fact_gl_line g JOIN canon.dim_afe a ON a.wbs_id = g.wbs_id
       JOIN canon.bridge_document_link d ON d.source_id = 'SRC-CAPEX' AND d.ref_type = 'afe' AND d.ref = a.afe_native""",
]


def build(p: settings.Params) -> dict[str, Any]:
    wp = warehouse_path(p)
    tmp = wp.with_suffix(".building.duckdb")
    for f in (tmp, Path(str(tmp) + ".wal")):
        if f.exists():
            f.unlink()
    con = duckdb.connect(str(tmp))
    try:
        con.execute("CREATE SCHEMA dq")
        con.execute("CREATE SCHEMA meta")
        lineage = load_raw(con, p)
        master = load_mdm(con, p)
        build_master_dims(con, master)
        for i, sql in enumerate(SQL):
            try:
                con.execute(sql)
            except Exception as exc:  # pragma: no cover - surfaced with context
                raise RuntimeError(f"canonical step {i} failed: {sql[:120]}...") from exc
        batches = list_batches(p)
        rows = [{k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in b.items() if k != "files"} for b in batches]
        _tbl(con, "meta.batch", rows)
        _tbl(con, "canon.fact_batch_lineage", [{"raw_table": x["raw_table"], "source_id": x["source_id"], "batch_ids": ",".join(x["batches"]),
                                                "rows": x["rows"]} for x in lineage])
        _version_register(con)
        _close_register(con)
        _metric_catalog(con)
        con.execute("CREATE TABLE meta.build AS SELECT ? AS namespace, ? AS profile, ? AS seed, ? AS as_of",
                    [settings.NAMESPACE, p.profile, p.seed, p.as_of.isoformat()])
        tables = con.execute("SELECT table_schema || '.' || table_name FROM information_schema.tables WHERE table_schema IN "
                             "('canon','dq','meta') ORDER BY 1").fetchall()
        counts = {t[0]: con.execute(f"SELECT count(*) FROM {t[0]}").fetchone()[0] for t in tables}
        con.execute("CHECKPOINT")
    finally:
        con.close()
    wal = Path(str(tmp) + ".wal")
    if wal.exists():
        raise RuntimeError(f"warehouse WAL not checkpointed: {wal}")
    for f in (wp, Path(str(wp) + ".wal")):
        if f.exists():
            f.unlink()
    tmp.rename(wp)
    return {"warehouse": str(wp), "tables": counts}


def _version_register(con: duckdb.DuckDBPyConnection) -> None:
    """reg_dataset_version: the ERP version register plus the checksum recomputed from canonical plan rows."""
    import pyarrow as pa  # noqa: PLC0415
    regs = con.execute("SELECT version, kind, CAST(fiscal_year AS INT), status, CAST(locked AS INT), approved_at, approver_persona, cutover, "
                       "deck_id, checksum, CAST(row_count AS INT), description FROM raw.erp_plan_versions ORDER BY version").fetchall()
    out = []
    for v in regs:
        rows = con.execute("SELECT entity_id, fiscal_year, fiscal_month, account_native, cost_centre_id, profit_centre_id, wbs_id, plan_ccy, "
                           "CAST(round(amount_txn * 100) AS BIGINT), CAST(round(amount_usd * 100) AS BIGINT) FROM canon.fact_plan "
                           "WHERE version_id = ?", [v[0]]).fetchall()
        keys = sorted((r[0], r[1], r[2], r[3], r[4] or "", r[5] or "", r[6] or "", r[7], r[8], r[9]) for r in rows)
        chk = sha256_text(stable_json(keys)) if rows else None
        out.append({"version_id": v[0], "kind": v[1], "fiscal_year": v[2], "status": v[3], "locked": bool(v[4]), "approved_at": v[5],
                    "approver_persona": v[6], "cutover_period": v[7], "deck_id": v[8], "checksum_registered": v[9], "checksum_recomputed": chk,
                    "row_count_registered": v[10], "row_count": len(rows), "content_matches_register": chk == v[9] and len(rows) == v[10],
                    "label": "official (locked)" if v[4] else "working (not official)"})
    tab = pa.Table.from_pylist(out)  # noqa: F841
    con.execute("CREATE TABLE canon.reg_dataset_version AS SELECT * FROM tab")


def _close_register(con: duckdb.DuckDBPyConnection) -> None:
    import pyarrow as pa  # noqa: PLC0415
    out = []
    for cv, per, chk_reg, n_reg in con.execute("SELECT close_version, period_id, checksum_registered, line_count_registered "
                                               "FROM canon.fact_close_version ORDER BY 1").fetchall():
        rows = con.execute("""SELECT g.entity_id, g.hkont, coalesce(g.cost_centre_id, ''), coalesce(g.profit_centre_id, ''),
                                     CAST(sum(round(CASE g.shkzg WHEN 'S' THEN 1 ELSE -1 END * g.wrbtr * 100)) AS BIGINT),
                                     CAST(sum(round(CASE g.shkzg WHEN 'S' THEN 1 ELSE -1 END * g.dmbe2 * 100)) AS BIGINT), count(*)
                              FROM canon.stg_gl g WHERE printf('%04d-%02d', g.gjahr, g.monat) = ? GROUP BY 1, 2, 3, 4""", [per]).fetchall()
        chk = sha256_text(stable_json(sorted(tuple(r[:6]) for r in rows)))
        n = sum(r[6] for r in rows)
        out.append({"close_version": cv, "period_id": per, "checksum_registered": chk_reg, "checksum_recomputed": chk, "line_count_registered": n_reg,
                    "line_count": n, "immutable_ok": chk == chk_reg and n == n_reg})
    tab = pa.Table.from_pylist(out)  # noqa: F841
    if out:
        con.execute("CREATE TABLE canon.reg_close_version AS SELECT * FROM tab")


def _metric_catalog(con: duckdb.DuckDBPyConnection) -> None:
    import yaml  # noqa: PLC0415
    cat = yaml.safe_load((settings.CONFIG_DIR / "metrics.yaml").read_text())["metrics"]
    _tbl(con, "canon.dim_kpi", [dict(m, lineage=", ".join(m.get("lineage", []))) for m in cat])


def file_checksum_ok(p: settings.Params, rel: str, expected: str) -> bool:
    f = p.path(settings.sources()["SRC-DOC"]["path"]) / rel
    return f.exists() and sha256_file(f) == expected
