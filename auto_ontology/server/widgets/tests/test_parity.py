"""Parity of the widget adapters with the legacy FP&A tiles on the real Qarnet and Cedarline warehouses (WL-T09/T10,
S2-C gate).

Reads only. The warehouse is read through the FP&A binding exactly as ``fpa/data.py`` does, with the statement guard
and a READ ONLY transaction that is rolled back (the tenant connector registry is not reachable from outside the
stack, so the read-only query runs directly). The plan side (``fpa_*`` rows of the two organisations) is COPIED with
SELECTs from the live ``platform_store`` into a throw-away database, because the legacy variance view writes its
variance cases on read: nothing is ever written to the live stores. Skipped cleanly when the databases are not
reachable. ``WIDGET_PARITY_OUT=<dir>`` writes the per-tenant report as JSON evidence.
"""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg.rows import dict_row

from auto_ontology.server import tenancy

TENANTS = ("qarnet_energy_group", "cedarline_group")
pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)


def _reachable(db: str) -> bool:
    try:
        with psycopg.connect(tenancy._dsn(db), connect_timeout=3) as c:
            c.execute("SELECT 1")
        return True
    except Exception:  # noqa: BLE001
        return False


@pytest.fixture(scope="module")
def parity_world():
    if os.environ.get("PLATFORM_STORE_URL"):
        pytest.skip("PLATFORM_STORE_URL would point the store at a real database")
    live = "platform_store"
    if not all(_reachable(d) for d in (live, *TENANTS)):
        pytest.skip("the stack's warehouse and platform store are not reachable")
    name = f"widgets_parity_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    mp = pytest.MonkeyPatch()
    try:
        from auto_ontology.server.fpa import store as fpa_store
        from auto_ontology.server.packs import tenantdb
        from auto_ontology.server.predict import store as pstore
        from auto_ontology.server.widgets import execute
        from auto_ontology.server.widgets import store as wstore
        from auto_ontology.server.work import store as work_store

        seed = {t.tenant_id: t for t in tenancy.SEED}
        users = {t: {f"head_{t}", f"bu_{t}"} for t in TENANTS}
        mp.setattr(tenancy, "DB", name)
        mp.setattr(tenancy, "_ready", True)
        for mod in (work_store, fpa_store, wstore, pstore):
            mp.setattr(mod, "_ready", False)
        mp.setattr(tenancy, "_load", lambda t: seed.get(t))
        mp.setattr(tenancy, "all_tenants", lambda: list(seed.values()))
        mp.setattr(tenancy, "people_of", lambda t: frozenset(users.get(t, set())))
        mp.setattr(tenancy, "is_org_admin", lambda u, t: False)
        mp.setattr(tenancy, "record_denial", lambda *a, **k: None)

        def ro_query(
            database: str,
            sql: str,
            *,
            timeout_s: float | None = None,
            max_rows: int | None = None,
        ):
            q = tenantdb.guard(sql)
            with psycopg.connect(tenancy._dsn(database), row_factory=dict_row) as c:
                c.execute("SET TRANSACTION READ ONLY")
                rows = c.execute(q).fetchall()
                c.rollback()
            return [{k: tenantdb._plain(v) for k, v in r.items()} for r in rows]

        mp.setattr(tenantdb, "query", ro_query)
        work_store.ensure()
        fpa_store.ensure()
        wstore.ensure()
        pstore.ensure()
        # copy the two organisations' plan-side rows (SELECT on live, INSERT into the throw-away database)
        with (
            psycopg.connect(tenancy._dsn(live)) as src,
            psycopg.connect(tenancy._dsn(name), autocommit=True) as dst,
        ):
            src.execute("SET TRANSACTION READ ONLY")
            # a copy of rows that already satisfy their keys on live: foreign keys and triggers are not re-run
            dst.execute("SET session_replication_role = replica")
            tables = [
                r[0]
                for r in dst.execute(
                    "SELECT tablename FROM pg_tables WHERE schemaname='public' AND "
                    "tablename LIKE 'fpa\\_%' ORDER BY 1"
                )
            ]
            for t in tables:
                types = dict(
                    dst.execute(
                        "SELECT column_name, data_type FROM information_schema.columns WHERE "
                        "table_name=%s ORDER BY ordinal_position",
                        (t,),
                    ).fetchall()
                )
                cols = list(types)
                live_cols = {
                    r[0]
                    for r in src.execute(
                        "SELECT column_name FROM information_schema.columns WHERE "
                        "table_name=%s",
                        (t,),
                    )
                }
                cols = [c for c in cols if c in live_cols]
                if "tenant_id" not in cols:
                    continue
                cl = ", ".join(f'"{c}"' for c in cols)
                rows = src.execute(
                    f'SELECT {cl} FROM "{t}" WHERE tenant_id = ANY(%s)',
                    (list(TENANTS),),
                ).fetchall()
                if rows:
                    with dst.cursor() as cur:
                        cur.executemany(
                            f'INSERT INTO "{t}" ({cl}) VALUES ({", ".join(["%s"] * len(cols))})',
                            [
                                tuple(
                                    psycopg.types.json.Jsonb(v)
                                    if types[c] in ("json", "jsonb")
                                    else v
                                    for c, v in zip(cols, r, strict=True)
                                )
                                for r in rows
                            ],
                        )
            src.rollback()
            dst.execute("SET session_replication_role = origin")
            from auto_ontology.server.fpa import data

            for t in TENANTS:
                bu = sorted(data.hierarchy(t)["bus"])[0]
                dst.execute("DELETE FROM fpa_scope WHERE tenant_id=%s", (t,))
                for uid, kind, ref in (
                    (f"head_{t}", "all", "*"),
                    (f"bu_{t}", "bu", bu),
                ):
                    dst.execute(
                        "INSERT INTO work_role (tenant_id, user_id, role, assigned_by) VALUES "
                        "(%s,%s,'head_fpa','parity')",
                        (t, uid),
                    )
                    dst.execute(
                        "INSERT INTO fpa_scope (tenant_id, user_id, kind, ref, granted_by) VALUES "
                        "(%s,%s,%s,%s,'parity')",
                        (t, uid, kind, ref),
                    )
        execute.invalidate()
        yield {"seed": seed}
    finally:
        mp.undo()
        with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


@pytest.mark.parametrize("tenant_id", TENANTS)
@pytest.mark.parametrize("reader", ["head", "bu"])
def test_adapters_equal_legacy_tiles(parity_world, tenant_id, reader):
    from auto_ontology.server.widgets import parity

    t = parity_world["seed"][tenant_id]
    rep = parity.report(t, f"{reader}_{tenant_id}")
    out = os.environ.get("WIDGET_PARITY_OUT")
    if out:
        Path(out).mkdir(parents=True, exist_ok=True)
        (Path(out) / f"parity_{tenant_id}_{reader}.json").write_text(
            json.dumps(rep, indent=1, default=str) + "\n"
        )
    bad = [r for r in rep["rows"] if not r["equal"]]
    assert not bad, json.dumps(bad[:3], indent=1, default=str)
    from auto_ontology.server.widgets import migration

    assert rep["compared"] == sum(
        1
        for a in migration.alias_map()
        if a["legacy_source"] == "fpa_provider"
        and a["state"] in ("MAPPED", "MAPPED_SPLIT")
    )
    if reader == "head":
        assert rep["with_figures"] > 0, "group readers compare real figures"


def test_kpi_reconciles_with_the_metric_registry(parity_world):
    """FIN-01 revenue/EBITDA in the period recomputed by the metric registry to the cent (S02-R-07)."""
    from auto_ontology.server.widgets import execute, registry

    for tid in TENANTS:
        t = parity_world["seed"][tid]
        rev = registry.published(registry.state(tid, "FIN-01"))
        for k in ("revenue_period", "ebitda_period"):
            res = execute.evaluate(
                t,
                f"head_{tid}",
                "FIN-01",
                rev,
                {"kpi": k, "period": "ytd"},
                use_cache=False,
            )
            assert res.rows, (tid, k, res.reason)
            ref = next(e for e in res.evidence_refs if e["kind"] == "metric")
            assert res.control_status.state == "PASS", (tid, k, res.control_status, ref)
            assert abs(ref["difference"]) <= 0.01


def test_qarnet_has_no_official_forecast(parity_world):
    from auto_ontology.server.widgets import execute, registry

    t = parity_world["seed"]["qarnet_energy_group"]
    rev = registry.published(registry.state(t.tenant_id, "FIN-02"))
    res = execute.evaluate(
        t,
        "head_qarnet_energy_group",
        "FIN-02",
        rev,
        {"view": "official_forecast"},
        use_cache=False,
    )
    assert res.data_status == "NOT_READY" and not res.rows
