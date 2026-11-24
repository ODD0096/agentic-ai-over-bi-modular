"""Publish the NEG-DEMO canonical layer to its own Postgres database so the app can register Nerava as an organisation.

Copies every ``canon.*`` table of a profile's DuckDB warehouse (staging tables excluded) into the database
``nerava_energy_group`` (schema ``public``), replacing what was there. Only that database is touched: the target name
is fixed and checked, so no other tenant's warehouse can be overwritten.

    python -m data_demo.nerava.app.load_postgres --profile demo

Connection: POSTGRES_HOST / POSTGRES_PORT / POSTGRES_USER / POSTGRES_PASSWORD from the environment (.env).
"""

from __future__ import annotations

import argparse
import io
import os
from pathlib import Path

import duckdb
import psycopg

TARGET_DB = "nerava_energy_group"
SKIP = {"stg_gl"}
ROOT = Path(__file__).resolve().parents[1]


def _dsn(db: str) -> str:
    return (f"host={os.environ.get('POSTGRES_HOST', '127.0.0.1')} port={os.environ.get('POSTGRES_PORT', '5432')} "
            f"user={os.environ.get('POSTGRES_USER', 'postgres')} password={os.environ.get('POSTGRES_PASSWORD', '')} "
            f"dbname={db}")


def _pg_type(t: str) -> str:
    t = t.upper()
    if t.startswith("DECIMAL"):
        return t.replace("DECIMAL", "NUMERIC")
    return {"VARCHAR": "text", "BIGINT": "bigint", "INTEGER": "integer", "SMALLINT": "smallint", "DOUBLE": "double precision",
            "FLOAT": "real", "BOOLEAN": "boolean", "DATE": "date", "TIMESTAMP": "timestamp",
            "TIMESTAMP WITH TIME ZONE": "timestamptz", "HUGEINT": "numeric"}.get(t, "text")


def load(profile: str) -> dict[str, int]:
    wh = ROOT / "runtime" / "NEG-DEMO" / profile / "warehouse.duckdb"
    if not wh.exists():
        raise SystemExit(f"No warehouse at {wh}: run `python -m data_demo.nerava.cli --profile {profile} pipeline` first.")
    src = duckdb.connect(str(wh), read_only=True)
    with psycopg.connect(_dsn("postgres"), autocommit=True) as admin:
        if not admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (TARGET_DB,)).fetchone():
            admin.execute(f'CREATE DATABASE "{TARGET_DB}"')
    tables = [r[0] for r in src.sql("SELECT table_name FROM information_schema.tables WHERE table_schema='canon' "
                                    "ORDER BY 1").fetchall() if r[0] not in SKIP]
    counts: dict[str, int] = {}
    with psycopg.connect(_dsn(TARGET_DB)) as pg:
        assert pg.execute("SELECT current_database()").fetchone()[0] == TARGET_DB
        for t in tables:
            cols = src.sql(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_schema='canon' "
                           f"AND table_name='{t}' ORDER BY ordinal_position").fetchall()
            ddl = ", ".join(f'"{c}" {_pg_type(d)}' for c, d in cols)
            pg.execute(f'DROP TABLE IF EXISTS public."{t}"')
            pg.execute(f'CREATE TABLE public."{t}" ({ddl})')
            buf = io.BytesIO()
            rel = src.sql(f'SELECT * FROM canon."{t}"')
            csv = rel.df().to_csv(index=False, header=False, na_rep="\\N")
            buf.write(csv.encode())
            buf.seek(0)
            with pg.cursor().copy(f'COPY public."{t}" FROM STDIN WITH (FORMAT csv, NULL \'\\N\')') as cp:
                cp.write(buf.read())
            counts[t] = pg.execute(f'SELECT count(*) FROM public."{t}"').fetchone()[0]
        pg.execute("COMMENT ON DATABASE nerava_energy_group IS 'NEG-DEMO synthetic data — fictional company'")
        keys = declare_keys(pg, tables)
    print(f"keys: {len(keys['pk'])} primary keys, {len(keys['fk'])} foreign keys; "
          f"{len(keys['skipped'])} references not declared (values missing from the dimension): {keys['skipped']}")
    return counts


# A dimension's key: <name>_id when it has one, else id. A reference column points at a dimension by its canonical
# name; only exact key names are used, never text labels.
def _dim_key(cols: list[str], dim: str) -> str | None:
    own = f"{dim.removeprefix('dim_')}_id"
    return own if own in cols else ("id" if "id" in cols else None)


REF = {"period_id": "dim_fiscal_period", "partner_entity_id": "dim_entity", "ic_entity": "dim_entity",
       "neg_entity": "dim_entity", "entity": "dim_entity", "asset": "dim_asset", "field": "dim_asset",
       "deck_id": "dim_price_deck", "mgmt_line": "dim_mgmt_line", "segment": "dim_segment", "country": "dim_country",
       "ccy": "dim_currency", "txn_ccy": "dim_currency", "func_ccy": "dim_currency", "plan_ccy": "dim_currency",
       "group_ccy": "dim_currency", "currency": "dim_currency", "jv": "dim_jv", "bu": "dim_business_unit",
       "well_id": "dim_well", "owner_persona": "dim_persona", "approver_persona": "dim_persona",
       "accepted_by_persona": "dim_persona"}


def declare_keys(pg: psycopg.Connection, tables: list[str]) -> dict[str, list]:
    """Primary keys on dimensions and foreign keys from every table to them, each only where the data holds it."""
    cols = {t: [r[0] for r in pg.execute("SELECT column_name FROM information_schema.columns WHERE table_schema="
                                          "'public' AND table_name=%s ORDER BY ordinal_position", (t,)).fetchall()]
            for t in tables}
    pk: dict[str, str] = {}
    for d in (t for t in tables if t.startswith("dim_")):
        k = _dim_key(cols[d], d)
        if not k:
            continue
        n, distinct, nulls = pg.execute(f'SELECT count(*), count(DISTINCT "{k}"), count(*) - count("{k}") '
                                        f'FROM public."{d}"').fetchone()
        if n and n == distinct and not nulls:
            pg.execute(f'ALTER TABLE public."{d}" ADD PRIMARY KEY ("{k}")')
            pk[d] = k
    fk, skipped = [], []
    for t in tables:
        for c in cols[t]:
            dim = REF.get(c) or (f"dim_{c.removesuffix('_id')}" if c.endswith("_id") else None)
            if not dim or dim not in pk or (dim == t and c == pk[dim]):
                continue
            orphans = pg.execute(f'SELECT count(*) FROM public."{t}" x LEFT JOIN public."{dim}" d '
                                 f'ON d."{pk[dim]}"::text = x."{c}"::text WHERE x."{c}" IS NOT NULL '
                                 f'AND d."{pk[dim]}" IS NULL').fetchone()[0]
            same_type = pg.execute("SELECT (SELECT data_type FROM information_schema.columns WHERE table_name=%s AND "
                                   "column_name=%s) = (SELECT data_type FROM information_schema.columns WHERE "
                                   "table_name=%s AND column_name=%s)", (t, c, dim, pk[dim])).fetchone()[0]
            if orphans or not same_type:
                skipped.append(f"{t}.{c}")
                continue
            pg.execute(f'ALTER TABLE public."{t}" ADD FOREIGN KEY ("{c}") REFERENCES public."{dim}" ("{pk[dim]}")')
            fk.append(f"{t}.{c}")
    return {"pk": list(pk), "fk": fk, "skipped": skipped}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="demo")
    c = load(ap.parse_args().profile)
    print(f"{len(c)} tables, {sum(c.values())} rows into {TARGET_DB}")


if __name__ == "__main__":
    main()
