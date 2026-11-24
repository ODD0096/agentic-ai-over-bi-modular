"""One-off: move Azirra Basin Energy's dashboards (packs/content/demo_mena_energy_001.yaml) into module folders.

For each of the five modules it writes modules/<id>/: module.yaml, data/contract.yaml (the entities the module reads,
with the columns its tiles use, from the warehouse's own column list), data/bindings/demo_mena_energy_001.yaml (each
entity as a CTE over Azirra's table), data/erd.mmd (from the warehouse's primary and foreign keys) and
dashboards/<id>.yaml (the same tiles, reading the entities instead of the tables). Prompts, skills, agents, evals and
tests are written by hand. Run inside the compose network:

    docker compose run --rm -v "$PWD":/work -w /work --entrypoint /opt/venv/bin/python auto-ontology \
        dev_tools/build_azirra_modules.py
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import psycopg
import yaml

class _Dumper(yaml.SafeDumper):
    """Multi-line text (the SQL) as readable | blocks."""


def _str(dumper: yaml.SafeDumper, v: str):  # noqa: ANN202
    if "\n" in v:
        return dumper.represent_scalar("tag:yaml.org,2002:str", "\n".join(line.rstrip() for line in v.splitlines()) + "\n", style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", v)


_Dumper.add_representer(str, _str)


def dump(obj: object) -> str:
    return yaml.dump(obj, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=200)


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "auto_ontology/server/packs/content/demo_mena_energy_001.yaml"
TENANT = "demo_mena_energy_001"
DB = "demo_mena_energy_001"

# the asof date and the order of a module's dashboards, per module (the as-of is the latest day with data)
MODULES = {
    "executive": {"asof": "SELECT max(prod_date) AS asof FROM production_daily", "order": ["executive"]},
    "operations": {"asof": "SELECT max(prod_date) AS asof FROM production_daily", "order": ["field-well", "gas-processing"]},
    "commercial": {"asof": "SELECT max(revenue_month) AS asof FROM commercial_invoice", "order": ["commercial"]},
    "supply_chain": {"asof": "SELECT max(inventory_date) AS asof FROM storage_inventory_daily", "order": ["supply-chain"]},
    "hse": {"asof": "SELECT max(prod_date) AS asof FROM production_daily", "order": ["hse"]},
}
TABLE = re.compile(r"\b(well_ops|erp_finance|eam_maint|env_reporting|hse_portal|petro_scada|logistics_tms|crm_contracts|market_context)\.([a-z_][a-z0-9_]*)\b")

UNITS = [  # suffix → words, longest first
    ("_mm_s", "mm/s"), ("_mmscf_d", "MMscf per day"), ("_mmscf", "MMscf"), ("_mscf", "Mscf"), ("_bbl", "barrels"),
    ("_usd_per_bbl", "USD per barrel"), ("_usd", "USD"), ("_hours", "hours"), ("_utc", "UTC"), ("_pct", "share"),
]
WORDS = {"id": "identifier", "qty": "quantity", "fx": "FX", "usd": "USD", "tco2e": "tonnes CO2e", "boe": "boe",
         "eam": "EAM", "opex": "opex", "nameplate": "nameplate"}


def meaning(col: str) -> str:
    """Words for a column from its own name and unit; nothing is invented beyond what the name says."""
    unit = ""
    base = col
    for suf, words in UNITS:
        if base.endswith(suf):
            unit, base = words, base[: -len(suf)]
            break
    if base.endswith("_id"):
        return f"{base[:-3].replace('_', ' ').capitalize()} (identifier)"
    if base.endswith("_date") or base in ("date",):
        return f"{base[:-5].replace('_', ' ').capitalize() or 'The'} date".strip()
    if base.endswith("_month"):
        return f"{base[:-6].replace('_', ' ').capitalize()} month (first day)"
    text = " ".join(WORDS.get(w, w) for w in base.split("_")).strip().capitalize()
    return f"{text}, {unit}" if unit else text


def ctype(data_type: str, col: str) -> str:
    if "timestamp" in data_type:
        return "timestamp"
    if data_type == "date":
        return "date"
    if data_type in ("integer", "bigint", "smallint"):
        return "integer"
    if data_type in ("numeric", "double precision", "real"):
        return "money" if col.endswith("_usd") or "price" in col or col.startswith("amount") else "number"
    if data_type == "boolean":
        return "boolean"
    return "text"


def main() -> None:
    pack = yaml.safe_load(PACK.read_text())
    conn = psycopg.connect(host=os.environ.get("POSTGRES_HOST", "postgres"), port=os.environ.get("POSTGRES_PORT", "5432"),
                           user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"], dbname=DB)
    cols: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for s, t, c, dt in conn.execute("""SELECT table_schema, table_name, column_name, data_type FROM information_schema.columns
                                        WHERE table_schema IN ('well_ops','erp_finance','eam_maint','env_reporting','hse_portal',
                                        'petro_scada','logistics_tms','crm_contracts','market_context') ORDER BY ordinal_position"""):
        cols.setdefault((s, t), []).append((c, dt))
    pks = {(s, t): c for s, t, c in conn.execute("""SELECT tc.table_schema, tc.table_name, kc.column_name
        FROM information_schema.table_constraints tc JOIN information_schema.key_column_usage kc USING (constraint_schema, constraint_name)
        WHERE tc.constraint_type = 'PRIMARY KEY'""")}
    fks = list(conn.execute("""SELECT tc.table_schema, tc.table_name, kc.column_name, ccu.table_schema, ccu.table_name
        FROM information_schema.table_constraints tc JOIN information_schema.key_column_usage kc USING (constraint_schema, constraint_name)
        JOIN information_schema.constraint_column_usage ccu USING (constraint_schema, constraint_name)
        WHERE tc.constraint_type = 'FOREIGN KEY'"""))
    by_module: dict[str, list[dict]] = {}
    for d in pack["dashboards"]:
        by_module.setdefault(d["module"], []).append(d)

    for mid, spec in MODULES.items():
        dashes = by_module[mid]
        text = yaml.safe_dump(dashes, sort_keys=False)
        tables = sorted({(m.group(1), m.group(2)) for m in TABLE.finditer(text)})
        # the filter's entity is always part of the contract
        if ("well_ops", "division") not in tables:
            tables.append(("well_ops", "division"))
        idents = set(re.findall(r"\b[a-z_][a-z0-9_]*\b", text)) | {"division_id", "division_name"}
        mdir = ROOT / "modules" / mid
        for sub in ("dashboards", "data/bindings"):
            (mdir / sub).mkdir(parents=True, exist_ok=True)

        entities, binds = {}, []
        for s, t in tables:
            use = [(c, dt) for c, dt in cols[(s, t)] if c in idents or c == pks.get((s, t))]
            entities[t] = {
                "description": f"{t.replace('_', ' ').capitalize()}.",
                **({"key": pks[(s, t)]} if (s, t) in pks else {}),
                "columns": {c: {"type": ctype(dt, c), "meaning": meaning(c)} for c, dt in use},
            }
            # NOT MATERIALIZED: the planner keeps using the table's indexes when a tile reads the entity twice
            binds.append(f"{t} AS NOT MATERIALIZED (\n    SELECT {', '.join(c for c, _ in use)}\n      FROM {s}.{t})")

        title = {"executive": "Executive overview", "operations": "Operations", "commercial": "Commercial",
                 "supply_chain": "Supply chain", "hse": "Health, safety and environment"}[mid]
        (mdir / "data/contract.yaml").write_text(
            f"# The data the {title} module reads. An organisation's binding provides each entity as a SQL CTE with at least\n"
            "# these columns; the module's dashboards read nothing else. Column meanings are read from the column names\n"
            "# (Azirra's warehouse carries no column comments); refine them when the module is reworked.\n"
            + yaml.safe_dump({"entities": entities}, sort_keys=False, allow_unicode=True, width=120))
        (mdir / f"data/bindings/{TENANT}.yaml").write_text(
            "# Azirra Basin Energy (synthetic): its warehouse tables (database demo_mena_energy_001) mapped onto the module's\n"
            "# contract, one CTE per entity.\n"
            + yaml.safe_dump({"tenant_id": TENANT}, sort_keys=False)
            + "with: |\n" + "\n".join("  " + line for line in ",\n".join(binds).splitlines()) + "\n")

        # the ERD: the entities, their columns, and the foreign keys between entities of this module
        names = {t for _, t in tables}
        lines = ["erDiagram"]
        for (s, t, c, rs, rt) in fks:
            if t in names and rt in names and t != rt:
                lines.append(f"  {rt} ||--o{{ {t} : \"{c}\"")
        for t, e in entities.items():
            lines.append(f"  {t} {{")
            for c, v in e["columns"].items():
                pk = " PK" if e.get("key") == c else ""
                lines.append(f"    {v['type']} {c}{pk}")
            lines.append("  }")
        (mdir / "data/erd.mmd").write_text("\n".join(lines) + "\n")

        for d in dashes:
            body = TABLE.sub(lambda m: m.group(2), dump({k: v for k, v in d.items() if k != "module"}))
            (mdir / "dashboards" / f"{d['id'].replace('-', '_')}.yaml").write_text(
                f"# {d['title']}: tiles on the {title} module's contract (moved from Azirra's pack, 8 Nov 2026).\n" + body)
        print(mid, "tables", len(tables), "dashboards", [d["id"] for d in dashes])


if __name__ == "__main__":
    main()
