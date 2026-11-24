"""Long, plain-language catalog descriptions for Corvane Energy Group (fictional).

Writes a description of at least five sentences for every database, schema and table, and of at least two sentences
for every column, of the warehouse corvane_energy_group and its five source copies (corvane_*). The text goes to two
places so it survives a re-ingest:

  * the catalog (auto_ontology: catalog_database / catalog_schema / catalog_table / catalog_column .description);
    a re-ingest keeps a stored description;
  * COMMENT ON the Postgres objects themselves.

    python dev_tools/fill_catalog_descriptions.py        (POSTGRES_* from .env; run after the catalog ingest)

Every company, person, site and figure described here is invented.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dev_tools.gen_corvane_fpa import FKS, PKS, SCHEMA_TEXT, SPLIT, TARGET_DB  # noqa: E402

FICTION = "Corvane Energy Group is an invented company, and every person, site, vendor and figure in it is synthetic demo data."

DATABASE_TEXT = {
    TARGET_DB: [
        "This database is the finance warehouse of Corvane Energy Group, an integrated oil and gas group with three "
        "legal entities: Upstream, Refining & Marketing, and Midstream & Corporate.",
        "It holds one schema per source system: ERP finance, procurement, projects and capex, the production "
        "historian, a daily operational feed, market data, HR, the FP&A working store, the monthly series the "
        "forecast engine trains on, and the published forecasts.",
        "The seven FP&A cockpit dashboards read it through the organisation's data contract, never by table name.",
        "Amounts are in millions of US dollars unless a column says otherwise, and the financial year is the "
        "calendar year with actuals closed through October.",
        FICTION,
    ],
}
SPLIT_TEXT = {
    "corvane_erp_finance": "the ERP finance system: legal entities, regions, cost centres, the chart of accounts, "
                           "posted general ledger lines, plan versions, plan lines and budget codes",
    "corvane_procurement": "the procurement system: vendors and the requisitions, orders, release orders and "
                           "contracts that commit budget",
    "corvane_capex_projects": "the project and capex system: authorisations for expenditure, their monthly cost, "
                              "capex by entity and cost moves between projects",
    "corvane_ops_historian": "the production historian and its daily feed: assets, monthly production against plan, "
                             "operating events, well production, plant uptime and flaring",
    "corvane_market_hr": "market data and HR: Brent, crack spread and gas prices against the price deck, cost "
                         "indices, FX rates, and headcount and payroll by cost centre",
}
for _db, _what in SPLIT_TEXT.items():
    DATABASE_TEXT[_db] = [
        f"This database is a source system of Corvane Energy Group: {_what}.",
        "It is a copy of the matching schemas of the warehouse corvane_energy_group, kept separately so the catalog "
        "shows each source system as its own database.",
        "The warehouse remains the place the dashboards read from; this copy is for exploring the source as it is.",
        "Amounts are in millions of US dollars unless a column says otherwise.",
        FICTION,
    ]

SCHEMA_SOURCE = {
    "erp_fin": "the ERP finance system", "proc": "the procurement system", "capex": "the project and capex system",
    "ops": "the production historian", "daily_feed": "the daily operational feed",
    "mkt": "market data and treasury feeds", "hr": "the HR system", "fpa_store": "the FP&A team's working store",
    "fpa_series": "the general ledger and operational tables (derived monthly series)",
    "predictive": "the forecast engine's published results",
}

# table -> (what it holds, what one row is, what it is used for)
TABLE_TEXT = {
    "erp_fin.legal_entity": ("the three legal entities of the group and the reporting segment each belongs to",
                             "one legal entity", "to group every figure by Upstream, Refining & Marketing and Midstream & Corporate"),
    "erp_fin.region": ("the geographic operating regions: Gulf, North Africa and North Sea", "one region",
                       "to filter dashboards and budget codes by geography"),
    "erp_fin.cost_centre": ("the cost centres: field operations, refinery units, retail clusters, the gas plant, the "
                            "export terminal and corporate functions", "one cost centre",
                            "to roll postings up to entity and region and to link spend to its budget code and asset"),
    "erp_fin.gl_account": ("the profit-and-loss chart of accounts with the P&L line each account rolls up to and its sign",
                           "one general ledger account", "to turn posted amounts into signed EBITDA and to mark spend a budget owner controls"),
    "erp_fin.gl_line": ("the posted general ledger lines (actuals) for every closed month since January two years ago",
                        "one posted document line", "to compute actual revenue, costs and EBITDA by month, cost centre and account"),
    "erp_fin.plan_version": ("the plan versions: the locked budgets and the latest estimates (LE-09 published, LE-10 working)",
                             "one plan version", "to tell budget and latest-estimate figures apart and to show their status"),
    "erp_fin.plan_line": ("the planned amounts of every plan version by month, account and cost centre",
                          "one planned amount for a version, month, account and cost centre",
                          "to compare actuals with the budget and the latest estimates"),
    "erp_fin.budget_code": ("the budget codes: controllable opex budgets and capex authorisations, with the approved "
                            "full-year budget of each", "one budget code", "to track spend, commitments and available budget per code"),
    "proc.vendor": ("the suppliers Corvane buys from", "one vendor", "to name the supplier on commitments and postings"),
    "proc.commitment_document": ("the procurement documents that commit budget: requisitions, purchase orders, release "
                                 "orders and contracts", "one procurement document",
                                 "to compute open commitments per budget code; duplicates are kept for audit but excluded"),
    "capex.afe": ("the authorisations for expenditure (capital projects) with their phase, approved budget and physical progress",
                  "one capital project", "to compare spend against physical progress and the approved budget"),
    "capex.afe_cost_monthly": ("the monthly cost of each capital project this year", "one project in one month",
                               "to follow actual, committed and planned spend to date per project"),
    "capex.capex_monthly": ("capital expenditure by legal entity and month: budget, actual and latest estimate",
                            "one entity in one month", "to show capex against budget at entity level"),
    "capex.cost_move": ("costs moved from one capital project to another and how each move was matched",
                        "one cost move", "to review moves between projects and the confidence of their match"),
    "ops.asset": ("the producing and processing assets: fields, refinery units, retail clusters, the gas plant and the pipeline",
                  "one asset", "to know which entity and region an asset belongs to and the unit its volume is in"),
    "ops.production_monthly": ("monthly production or throughput of each asset against plan", "one asset in one month",
                               "to show volume against plan; units differ by asset type"),
    "ops.operating_event": ("operating events: shutdowns, slowdowns, maintenance stops and favourable events",
                            "one operating event", "to explain volume variances with what happened on site"),
    "daily_feed.well_production_daily": ("daily oil and gas production per well for the last six months",
                                         "one well on one day", "to follow wells day by day, including shut-ins"),
    "daily_feed.uptime_daily": ("daily uptime of the refinery units and the gas plant", "one asset on one day",
                                "to see slowdowns and availability day by day"),
    "daily_feed.flaring_daily": ("daily flared gas at the gas plant, routine and non-routine", "one facility on one day",
                                 "to monitor flaring and its reasons"),
    "mkt.market_price_monthly": ("monthly Brent, 3-2-1 crack spread and gas prices next to the locked price deck",
                                 "one month", "to compare market prices with the plan's price assumptions"),
    "mkt.cost_index_monthly": ("monthly cost indices: cost inflation against plan, rig and oilfield services, steel",
                               "one month", "to drive and explain cost forecasts"),
    "mkt.fx_rate_monthly": ("monthly average FX rates against the budget rate", "one currency pair in one month",
                            "to measure FX effects against the budget"),
    "hr.headcount_monthly": ("headcount and payroll by cost centre and month", "one cost centre in one month",
                             "to follow workforce and payroll cost"),
    "fpa_store.budget_change_request": ("in-year budget change requests: transfers, contingency releases and revisions",
                                        "one change request", "to route requests to the approver the delegation of authority names"),
    "fpa_store.contingency_pool": ("the contingency pool of each legal entity", "one entity's pool",
                                   "to show approved, used and pending contingency against the minimum reserve"),
    "fpa_store.doa_rule": ("the delegation of authority: which role approves which change type in which amount band",
                           "one approval rule", "to route budget changes to the right approver"),
    "fpa_store.flagged_posting": ("postings flagged as possible misclassifications, duplicates or anomalies",
                                  "one flag", "to review anomalies with their risk score and suggested fix"),
    "fpa_store.variance_commentary": ("material variances and their commentary", "one variance",
                                      "to show which variances are explained and which wait for their owner"),
    "fpa_store.process_task": ("the steps of the FP&A processes: close, commentary, latest estimate, management pack, "
                               "budget changes, scenarios, budget and targets", "one step of one process instance",
                               "to see what is late, blocked or waiting for approval"),
    "fpa_store.data_load": ("the loads from each source system", "one load", "to monitor whether every source loaded"),
    "fpa_store.mapping_rule": ("the rules that map source records onto the planning model", "one mapping rule",
                               "to measure mapping coverage and what is not mapped"),
    "fpa_store.forecast_series": ("the figures the FP&A tool asks the forecast engine to forecast", "one prediction",
                                  "to tell the engine which monthly series and unit each prediction uses"),
    "fpa_store.forecast_driver": ("the drivers each prediction's model may use", "one driver of one prediction",
                                  "to tell the engine which monthly series feeds which driver and how it is aggregated"),
    "fpa_store.dataset_version": ("the dataset versions the forecast engine trained on and their quality gate",
                                  "one dataset version", "to trace a forecast back to the data it saw"),
    "predictive.approved_forecast": ("the approved forecasts published for the dashboards, with their uncertainty bands",
                                     "one forecast for one target month in one run",
                                     "to fill the open months of the year with an approved figure"),
    "predictive.model_candidate": ("the candidate models evaluated for each prediction and their accuracy",
                                   "one candidate model", "to compare the promoted model with the best-scoring candidates"),
    "predictive.backtest_origin": ("the rolling back-test results of the candidate models", "one back-test origin",
                                   "to show forecast accuracy over time"),
    "predictive.driver_sensitivity": ("the effect of a one standard deviation move in each driver on EBITDA",
                                      "one driver", "to draw the driver sensitivity on the forecast dashboard"),
    "predictive.price_case": ("the latest estimate at low, base and high Brent prices", "one price case",
                              "to show where the year lands at three Brent prices"),
}
for _t in ("group_ebitda", "ebitda_up", "ebitda_dn", "ebitda_mc", "group_revenue", "group_opex", "upstream_production",
           "refinery_throughput", "midstream_throughput", "brent", "usd_eur"):
    TABLE_TEXT[f"fpa_series.{_t}_monthly"] = (
        f"the monthly {_t.replace('_', ' ').replace('ebitda up', 'Upstream EBITDA').replace('ebitda dn', 'Refining & Marketing EBITDA').replace('ebitda mc', 'Midstream & Corporate EBITDA').replace('group ebitda', 'group EBITDA')} series",
        "one month", "as the training series or driver of the forecast engine")

UNIT = {"usd_m": "It is in millions of US dollars.", "_pct": "It is a percentage from 0 to 100.",
        "usd_bbl": "It is in US dollars per barrel.", "usd_mmbtu": "It is in US dollars per million British thermal units.",
        "kboe_d": "It is in thousand barrels of oil equivalent per day.", "kbbl_d": "It is in thousand barrels per day.",
        "mmscf_d": "It is in million standard cubic feet per day.", "_mscf": "It is in thousand standard cubic feet.",
        "_bbl": "It is in barrels."}

MEANING = {
    "account_class": "The P&L line the account rolls up to: Revenue, Cost of sales, Operating cost or G&A",
    "account_id": "The general ledger account number", "account_name": "The name of the general ledger account",
    "actual_average_rate": "The average exchange rate in the month", "actual_to_date_usd_m": "The project's actual cost so far",
    "actual_usd_m": "The actual amount in the period", "actual_volume": "The volume actually produced, processed or sold in the month",
    "afe_id": "The authorisation for expenditure number, which is also the project's budget code",
    "afe_name": "The name of the capital project", "aggregation": "How the driver's values are combined per month (avg or sum)",
    "amount_usd_m": "The amount, always positive", "approval_route": "The approver the delegation of authority names for this request",
    "approved_budget_usd_m": "The approved budget, including approved changes", "approved_usd_m": "The contingency approved for the year",
    "approver_role": "The role that approves changes of this type and size", "asset_id": "The asset code",
    "asset_name": "The name of the asset", "asset_type": "The kind of asset: field, refinery, retail, gas_plant or pipeline",
    "authorized_by": "The person who approved the forecast for publication", "available_hours": "The hours the unit was available in the day",
    "band": "The amount band the rule applies to", "batch_id": "The load batch the row arrived in",
    "blocker": "What is holding the step up, if anything", "brent_usd_bbl": "The average Brent crude price",
    "budget_code": "The budget code", "budget_code_name": "The name of the budget code",
    "budget_rate": "The exchange rate the budget assumed", "budget_usd_m": "The budgeted amount",
    "business_date": "The day the values are for", "change_type": "The kind of budget change: Transfer, Contingency or Revision",
    "commentary_status": "Where the commentary stands: Accepted, Draft, Owner input or In review",
    "commentary_text": "The commentary that explains the variance", "committed_usd_m": "The open commitments at the end of the month",
    "completed_on": "The day the step was completed", "cost_centre_id": "The cost centre code",
    "cost_centre_name": "The name of the cost centre", "cost_inflation_index": "The cost inflation index, 100 at the start of the series",
    "crack_321_usd_bbl": "The 3-2-1 refining crack spread", "created_at": "When the record was created",
    "currency_pair": "The currency pair, such as USD/EUR", "dataset_version_id": "The dataset version identifier",
    "date_column": "The month column of the series", "document_date": "The date of the procurement document",
    "document_id": "The ERP document number of the posted line", "document_no": "The procurement document number",
    "document_prefix": "The document type code: PR, PO, RO or CO", "document_status": "Whether the document is still open or closed",
    "document_type": "The document type in words", "document_value_usd_m": "The full value of the document",
    "driver_label": "The driver's name as the model uses it", "driver_table": "The monthly series table the driver is read from",
    "due_on": "The day the step is due", "ebitda_usd_m": "EBITDA for the month: the signed sum of the P&L lines",
    "ended_at": "When the event ended", "entity_id": "The legal entity code (up, dn or mc)",
    "entity_name": "The full name of the legal entity", "entity_short_name": "The short name the dashboards show",
    "error_message": "The error a failed load reported", "event_description": "What happened, as operations recorded it",
    "event_id": "The event number", "event_tone": "Whether the event is reported as bad, good or neutral",
    "facility_id": "The facility (asset) code", "first_month": "The first month in the dataset",
    "fiscal_period": "The fiscal month, stored as its first day", "fiscal_year": "The fiscal year (the calendar year)",
    "flag_description": "What was flagged", "flag_id": "The flag identifier", "flag_status": "Whether the flag is Open or Resolved",
    "flare_date": "The day of the flaring", "flare_reason": "The recorded reason for flaring",
    "forecast_run_id": "The official forecast run that produced the value", "from_afe_id": "The project the cost moved from",
    "from_line": "The budget line the money comes from", "fte": "Full-time equivalents",
    "gas_mscf": "The gas the well produced in the day", "gas_price_usd_mmbtu": "The average regional gas price",
    "headcount_month": "The month the headcount is for", "index_month": "The month the indices are for",
    "is_controllable": "Whether a budget owner controls this spend through a budget code",
    "is_duplicate": "Whether the document is a flagged duplicate, kept for audit and left out of committed totals",
    "last_month": "The last month in the dataset", "latest_estimate_usd_m": "The latest estimate for the period",
    "line_text": "The free-text description of the posting", "load_id": "The load identifier",
    "load_status": "Whether the load Succeeded or Failed", "loaded_at": "When the row was loaded",
    "lost_volume": "The volume lost through the event; a negative value is volume gained",
    "lower_80": "The lower bound of the 80 % uncertainty band", "lower_95": "The lower bound of the 95 % uncertainty band",
    "mapped_records": "The records the rule mapped", "match_basis": "How the move was matched",
    "match_confidence": "The confidence of the match, from 0 to 1", "max_usd_m": "The upper end of the amount band",
    "measure": "What is forecast: ebitda, revenue or production", "min_usd_m": "The lower end of the amount band",
    "minimum_reserve_usd_m": "The contingency that must stay in reserve", "model_name": "The model family, such as gbm_drivers",
    "model_version": "The version of the approved model", "months": "The number of months in the dataset",
    "moved_on": "The day the cost was moved", "non_routine_flared_mscf": "The non-routine flared gas",
    "oil_bbl": "The oil the well produced in the day", "open_value_usd_m": "The value ordered but not yet received or invoiced",
    "operating_hours": "The hours the well produced in the day", "opex_usd_m": "Operating cost and G&A for the month",
    "owner_name": "The person who owns the explanation", "owner_role": "The role responsible for the step",
    "payroll_usd_m": "The payroll cost in the month", "pending_usd_m": "The contingency requested but not yet approved",
    "period_month": "The month, stored as its first day", "physical_progress_pct": "The share of the work physically done",
    "pl_amount_usd_m": "The amount with its P&L sign: revenue positive, costs negative",
    "pl_line": "The P&L line: Revenue, Cost of sales, Operating cost or G&A", "pl_sign": "The P&L sign: +1 for revenue, -1 for costs",
    "plan_cost_inflation_index": "The cost inflation index the plan assumed", "plan_crack_321_usd_bbl": "The crack spread the plan assumed",
    "plan_gas_price_usd_mmbtu": "The gas price the plan assumed", "plan_volume": "The planned volume for the month",
    "planned_to_date_usd_m": "The cost planned to date", "posting_date": "The day the line was posted in the ERP",
    "predicted_value": "The forecast value", "prediction": "The name of the prediction",
    "prediction_as_of": "The information cut-off of the forecast", "price_deck_brent_usd_bbl": "The Brent price in the locked price deck",
    "price_month": "The month the prices are for", "prod_date": "The production day",
    "production_kboe_d": "Upstream production, the average for the month", "project_id": "The process instance",
    "project_name": "The name of the process instance", "project_phase": "The project phase: Design or Execution",
    "published_at": "When the forecast was published", "quality_gate": "The result of the data quality gate",
    "rate_month": "The month the rates are for", "records_loaded": "The number of records the load brought in",
    "region_id": "The region code (gulf, naf or nsea)", "region_name": "The name of the region",
    "release_order_no": "The release order that carried the move, if there was one", "request_id": "The change request number",
    "request_status": "Where the request stands", "request_type": "The kind of request: Transfer, Contingency or Revision",
    "revenue_usd_m": "Group revenue for the month", "rig_services_index": "The rig and oilfield services index (100 = plan)",
    "risk_score": "A risk score from 0 to 1", "routine_flared_mscf": "The routine flared gas",
    "rule_id": "The rule identifier", "rule_name": "What the rule maps", "rule_status": "Whether the rule is active",
    "scenario": "The scenario the forecast is for", "segment": "The reporting segment",
    "series_table": "The monthly series the engine trains on", "source_database": "The source database the row came from",
    "source_system": "The source system", "spend_type": "Opex or Capex", "started_at": "When it started",
    "started_on": "The day the step started", "status": "The status: locked, published or working",
    "status_date": "The day the status was set", "steel_index": "The steel and materials index (100 = plan)",
    "step_id": "The workflow step", "submitted_on": "The day the request was submitted",
    "suggested_action": "The suggested fix", "target_date": "The month-end the forecast is for",
    "task_status": "The step's status: Completed, In progress, Blocked or Not started",
    "throughput_kbbl_d": "Crude intake of CDU-1, the average for the month",
    "throughput_mmscf_d": "Gas plant throughput, the average for the month", "to_afe_id": "The project the cost moved to",
    "to_line": "The budget line the money goes to", "total_flared_mscf": "All flared gas in the day",
    "unit": "The unit of the values", "unmapped_records": "The records the rule could not map",
    "upper_80": "The upper bound of the 80 % uncertainty band", "upper_95": "The upper bound of the 95 % uncertainty band",
    "uptime_pct": "The share of the day the unit ran", "usd_eur": "The average USD/EUR exchange rate",
    "used_usd_m": "The contingency already used", "value_column": "The value column of the series",
    "variance_line": "The variance being explained", "variance_no": "The variance number", "vendor_id": "The vendor code",
    "vendor_name": "The vendor's name", "version_id": "The plan version code", "version_name": "The plan version's name",
    "version_status": "The plan version's status: locked, published or working",
    "version_type": "Whether the version is a budget or a latest estimate", "volume_unit": "The unit the asset's volume is in",
    "well_id": "The well code", "well_status": "The well's status that day", "workflow_id": "The workflow (W1 to W9)",
}


def _sentence(s: str) -> str:
    s = s.strip()
    return s if s.endswith(".") else s + "."


def column_text(table: str, col: str, dtype: str) -> str:
    out = [_sentence(MEANING.get(col, col.replace("_", " ").capitalize()))]
    unit = next((u for k, u in UNIT.items() if col.endswith(k)), None)
    if unit:
        out.append(unit)
    fk = next((f"{rt}.{rc}" for t, c, rt, rc in FKS if t == table and c == col), None)
    if fk:
        out.append(f"It refers to {fk}.")
    if table in PKS and col in [c.strip() for c in PKS[table].split(",")]:
        out.append("It is part of the table's key.")
    if len(out) < 2:
        kind = ("a date" if "date" in dtype else "a timestamp" if "timestamp" in dtype else "a number"
                if dtype in ("numeric", "bigint", "integer", "double precision") else "a yes/no flag"
                if dtype == "boolean" else "text")
        out.append(f"It is stored as {kind}; an empty value means it is not known, not zero.")
    return " ".join(out)


def table_text(table: str, rows: int) -> str:
    schema = table.split(".")[0]
    what, row, use = TABLE_TEXT.get(table, (f"the {table.split('.')[1].replace('_', ' ')} records", "one record",
                                            "for the FP&A cockpit"))
    key = PKS.get(table)
    refs = sorted({rt for t, _c, rt, _rc in FKS if t == table})
    return " ".join([
        f"This table holds {what}.",
        f"Each row is {row}{f', identified by {key}' if key else ''}.",
        f"It comes from {SCHEMA_SOURCE.get(schema, 'the warehouse')} and holds {rows:,} rows in this demo.",
        f"It is used {use}.",
        f"It connects to {', '.join(refs)}." if refs else "It is a reference table other tables point to.",
        FICTION,
    ])


def schema_text(schema: str) -> str:
    return " ".join([
        _sentence(SCHEMA_TEXT.get(schema, schema)),
        f"The data comes from {SCHEMA_SOURCE.get(schema, 'the warehouse')}.",
        "Its tables are joined to the rest of the warehouse through entity, cost centre, budget code and asset codes.",
        "The FP&A cockpit reads it through the organisation's data contract and ontology, not by table name.",
        FICTION,
    ])


def _dsn(db: str) -> str:
    return (f"host={os.environ.get('POSTGRES_HOST', '127.0.0.1')} port={os.environ.get('POSTGRES_PORT', '5432')} "
            f"user={os.environ.get('POSTGRES_USER', 'postgres')} password={os.environ.get('POSTGRES_PASSWORD', '')} "
            f"dbname={db}")


def fill(db: str) -> dict[str, int]:
    n = {"databases": 0, "schemas": 0, "tables": 0, "columns": 0}
    with psycopg.connect(_dsn(db)) as wh, psycopg.connect(_dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as cat:
        assert wh.execute("SELECT current_database()").fetchone()[0] == db and db.startswith("corvane")
        dbtext = " ".join(DATABASE_TEXT[db])
        wh.execute(f'COMMENT ON DATABASE "{db}" IS ' + _lit(dbtext))
        n["databases"] += cat.execute("UPDATE catalog_database SET description=%s WHERE name=%s", (dbtext, db)).rowcount
        db_id = cat.execute("SELECT id FROM catalog_database WHERE name=%s", (db,)).fetchone()
        tables = wh.execute("SELECT table_schema, table_name FROM information_schema.tables WHERE table_schema NOT IN "
                            "('pg_catalog','information_schema','public') AND table_type='BASE TABLE'").fetchall()
        for schema in sorted({s for s, _t in tables}):
            text = schema_text(schema)
            wh.execute(f'COMMENT ON SCHEMA "{schema}" IS ' + _lit(text))
            if db_id:
                n["schemas"] += cat.execute("UPDATE catalog_schema SET description=%s WHERE database_id=%s AND name=%s",
                                            (text, db_id[0], schema)).rowcount
        for schema, t in tables:
            name = f"{schema}.{t}"
            rows = wh.execute(f'SELECT count(*) FROM "{schema}"."{t}"').fetchone()[0]
            text = table_text(name, rows)
            wh.execute(f'COMMENT ON TABLE "{schema}"."{t}" IS ' + _lit(text))
            tid = cat.execute("SELECT t.id FROM catalog_table t JOIN catalog_schema s ON s.id=t.schema_id WHERE "
                              "s.database_id=%s AND s.name=%s AND t.name=%s", (db_id[0] if db_id else None, schema, t)).fetchone()
            if tid:
                n["tables"] += cat.execute("UPDATE catalog_table SET description=%s WHERE id=%s", (text, tid[0])).rowcount
            for col, dtype in wh.execute("SELECT column_name, data_type FROM information_schema.columns WHERE "
                                         "table_schema=%s AND table_name=%s", (schema, t)).fetchall():
                ctext = column_text(name, col, dtype)
                wh.execute(f'COMMENT ON COLUMN "{schema}"."{t}"."{col}" IS ' + _lit(ctext))
                if tid:
                    n["columns"] += cat.execute("UPDATE catalog_column SET description=%s WHERE table_id=%s AND name=%s",
                                                (ctext, tid[0], col)).rowcount
    return n


def _lit(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def main() -> None:
    for db in (TARGET_DB, *SPLIT):
        print(db, fill(db))


if __name__ == "__main__":
    main()
