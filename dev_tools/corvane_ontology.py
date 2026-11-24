"""Certify Corvane's (fictional) ontology against the FP&A cockpit contract.

The semantic compilation gives every table of corvane_energy_group a Term and every column an attribute, with a
machine-chosen name. This script curates them from modules/budgeting_fpa/data/contract.cockpit.yaml and the Corvane binding:
for each contract entity, the Term of the table the binding reads becomes the contract's Term (its name, its
description, both certified); each contract column's attribute gets its certified attribute name and meaning. The
relations (foreign keys) the compilation found stay as they are.

Runs INSIDE the backend container, after the catalog ingest and the semantic compilation of corvane_energy_group:

    docker compose exec -T -e CVN_CONTRACT="$(cat modules/budgeting_fpa/data/contract.cockpit.yaml)" \
        -e CVN_BINDING="$(cat modules/budgeting_fpa/data/bindings/corvane_energy_group.yaml)" \
        auto-ontology python - < dev_tools/corvane_ontology.py
"""

import os
import re

import psycopg
import yaml

from auto_ontology.dal import terms as terms_dal
from auto_ontology.server import tenancy
from auto_ontology.server.terms import service as term_service

DB = "corvane_energy_group"
# the source systems by the names people use (owner, 19 Nov 2026: "no strange codes, everything understandable")
SYSTEMS = {"corvane_energy_group": "Warehouse", "corvane_erp_finance": "ERP finance", "corvane_procurement": "Procurement",
           "corvane_capex_projects": "Capex projects", "corvane_ops_historian": "Operations historian",
           "corvane_market_hr": "Market data and HR"}
PATH = re.compile(r"^(?P<name>.+?) \((?P<db>corvane_\w+)\.\w+\.(?P<table>\w+)\)$")
# where two tables of one system share a name (a monthly series per entity), the entity tells them apart
UNITS = {"_up_": "Upstream", "_dn_": "Refining & Marketing", "_mc_": "Midstream & Corporate", "group_": "Group"}
WORDS = {"id": "ID", "usd": "USD", "pl": "P&L", "pct": "%", "afe": "AFE", "fte": "FTE", "mmbtu": "MMBtu", "fx": "FX",
         "kboe": "kboe", "kbbl": "kbbl", "mmscf": "MMscf", "bbl": "bbl", "m": "m", "d": "d", "doa": "DoA",
         "le": "LE", "no": "No", "80": "80", "95": "95", "321": "3-2-1"}


# the monthly series the forecasts are trained on (fpa_series): not entities of the data contract, so named and certified
# here (owner, 20 Nov 2026: the one link in the lineage without a certified Term). Each says what it is and where from.
LEDGER = "the sum of the month's posted general ledger lines from January 2024, the legacy reporting archive before"
SERIES = {
    "group_ebitda_monthly": ("Group EBITDA Monthly", f"Group EBITDA per month, USD m: {LEDGER}."),
    "ebitda_up_monthly": ("Upstream EBITDA Monthly", f"Upstream EBITDA per month, USD m: {LEDGER}."),
    "ebitda_dn_monthly": ("Refining & Marketing EBITDA Monthly", f"Refining & Marketing EBITDA per month, USD m: {LEDGER}."),
    "ebitda_mc_monthly": ("Midstream & Corporate EBITDA Monthly", f"Midstream & Corporate EBITDA per month, USD m: {LEDGER}."),
    "group_revenue_monthly": ("Group Revenue Monthly", f"Group revenue per month, USD m: {LEDGER}."),
    "group_opex_monthly": ("Group Operating Costs Monthly", f"Operating cost and G&A per month, USD m: {LEDGER}."),
    "operating_cash_flow_monthly": ("Operating Cash Flow Monthly", "Operating cash flow per month, USD m: EBITDA less "
                                    "the working capital the revenue's change ties up."),
    "net_income_monthly": ("Group Net Income Monthly", "Net income per month, USD m: EBITDA less depreciation, finance "
                           "costs and income tax (erp_fin.below_ebitda)."),
    "capex_group_monthly": ("Capital Expenditure Monthly", "Capital spending per month across the projects, USD m "
                            "(capex.capex_monthly)."),
    "free_cash_flow_monthly": ("Free Cash Flow Monthly", "Free cash flow per month, USD m: operating cash flow less "
                               "capital expenditure."),
    "upstream_production_monthly": ("Upstream Production Monthly", "Upstream production, kboe/d, monthly average of the "
                                    "fields (ops.production_monthly)."),
    "refinery_throughput_monthly": ("Refinery Throughput Monthly", "Refinery throughput, kbbl/d, monthly average "
                                    "(ops.production_monthly, CDU-1)."),
    "midstream_throughput_monthly": ("Gas Plant Throughput Monthly", "Gas plant throughput, MMscfd, monthly average "
                                     "(ops.production_monthly, Wadi Sel)."),
    "market_driver_monthly": ("Market Drivers Monthly", "The forecast drivers per month: Brent, the 3-2-1 crack, gas "
                              "price and the cost, rig services and steel indices (mkt.market_price_monthly, "
                              "mkt.cost_index_monthly)."),
    "usd_eur_monthly": ("USD EUR Rate Monthly", "Euros per US dollar, monthly (mkt.fx_rate_monthly)."),
    "brent_monthly": ("Brent Price Monthly", "Brent, USD/bbl, monthly (mkt.market_price_monthly)."),
}


def attribute_name(column: str) -> str:
    return " ".join(WORDS.get(w, w.capitalize()) for w in column.split("_"))


def physical_tables(binding: str) -> dict[str, tuple[str, str]]:
    """entity -> (schema, table), read from the binding's CTEs."""
    out = {}
    for m in re.finditer(r"(\w+) AS NOT MATERIALIZED \((.*?)FROM\s+(\w+)\.(\w+)\)", binding, re.S):
        out[m.group(1)] = (m.group(3), m.group(4))
    return out


def main() -> None:
    contract = yaml.safe_load(os.environ["CVN_CONTRACT"])["entities"]
    tables = physical_tables(yaml.safe_load(os.environ["CVN_BINDING"])["with"])
    done = {"terms": 0, "attributes": 0, "skipped": []}
    with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as c:
        for entity, spec in contract.items():
            if entity not in tables:
                done["skipped"].append(f"{entity}: not in the binding")
                continue
            schema, table = tables[entity]
            row = c.execute(
                "SELECT t.id, tt.term_id, t.description FROM catalog_table t JOIN catalog_schema s ON s.id=t.schema_id "
                "JOIN catalog_database d ON d.id=s.database_id LEFT JOIN table__term tt ON tt.table_id=t.id "
                "WHERE d.name=%s AND s.name=%s AND t.name=%s", (DB, schema, table)).fetchone()
            if not row or not row[1]:
                done["skipped"].append(f"{entity}: {schema}.{table} has no Term yet (ingest and compile it first)")
                continue
            table_id, term_id, table_desc = row
            description = spec.get("description", "").strip()
            if table_desc:
                description = f"{description} {table_desc}".strip()
            name = spec["term"]
            taken = c.execute("SELECT 1 FROM term WHERE name=%s AND source='semantic' AND id<>%s", (name, term_id)).fetchone()
            if taken:  # Term names are unique across organisations: another one already uses the plain name
                name = f"{name} (Corvane)"
            terms_dal.update_term(term_id, name=name, description=description, name_certified=True,
                                  description_certified=True, touch=True)
            try:
                term_service.refresh_term_embeddings(term_id, refresh_dependent_attrs=True)
            except Exception as exc:  # the embeddings are best effort, as in the API
                print(f"  embeddings for {spec['term']}: {exc}")
            done["terms"] += 1
            for col, cspec in (spec.get("columns") or {}).items():
                a = c.execute(
                    "SELECT a.id, cc.description FROM column_attribute a JOIN column__has_attribute h ON "
                    "h.attribute_id=a.id JOIN catalog_column cc ON cc.id=h.column_id WHERE cc.table_id=%s AND cc.name=%s",
                    (table_id, col)).fetchone()
                if not a:
                    done["skipped"].append(f"{entity}.{col}: no attribute")
                    continue
                meaning = (cspec or {}).get("meaning", "")
                text = f"{meaning}. {a[1] or ''}".strip() if meaning else (a[1] or None)
                term_service.update_column_attribute(term_id, a[0], name=attribute_name(col), description=text,
                                                     certified=True, touch=True)
                done["attributes"] += 1
        for table, (name, description) in SERIES.items():
            row = c.execute(
                "SELECT tt.term_id FROM catalog_table t JOIN catalog_schema s ON s.id=t.schema_id "
                "JOIN catalog_database d ON d.id=s.database_id JOIN table__term tt ON tt.table_id=t.id "
                "WHERE d.name=%s AND s.name='fpa_series' AND t.name=%s", (DB, table)).fetchone()
            if not row:
                done["skipped"].append(f"fpa_series.{table}: no Term yet (ingest and compile it first)")
                continue
            if c.execute("SELECT 1 FROM term WHERE name=%s AND source='semantic' AND id<>%s", (name, row[0])).fetchone():
                name = f"{name} (Corvane)"
            terms_dal.update_term(row[0], name=name, description=description, name_certified=True,
                                  description_certified=True, touch=True)
            done["series"] = done.get("series", 0) + 1
        # a Term the compilation could only name by its table path, "Name (database.schema.table)", is named by its
        # source system instead: "Name · ERP finance"
        for term_id, name in c.execute("SELECT id, name FROM term WHERE name LIKE %s", ("%(corvane\\_%",)).fetchall():
            m = PATH.match(name)
            if not m:
                continue
            better = f"{m.group('name')} · {SYSTEMS.get(m.group('db'), m.group('db'))}"
            if c.execute("SELECT 1 FROM term WHERE name=%s AND id<>%s", (better, term_id)).fetchone():
                unit = next((u for k, u in UNITS.items() if k in m.group("table")), None)
                if not unit:
                    continue
                better = f"{m.group('name')} · {unit}"
            terms_dal.update_term(term_id, name=better, touch=True)
            done["renamed"] = done.get("renamed", 0) + 1
        rel = c.execute(
            "SELECT count(*) FROM column__semantic_fk f JOIN catalog_column cc ON cc.id=f.column_id JOIN catalog_table t "
            "ON t.id=cc.table_id JOIN catalog_schema s ON s.id=t.schema_id JOIN catalog_database d ON d.id=s.database_id "
            "WHERE d.name=%s", (DB,)).fetchone()[0]
    print(f"terms certified: {done['terms']}, attributes certified: {done['attributes']}, relations (semantic FKs): {rel}, "
          f"series certified: {done.get('series', 0)}, renamed by source system: {done.get('renamed', 0)}")
    for s in done["skipped"]:
        print(f"  skipped {s}")


main()
