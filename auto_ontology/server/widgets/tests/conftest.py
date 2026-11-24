"""A throw-away database and three fictional organisations for the widget tests.

The registry, Work, FP&A and prediction tables are created in a database of their own (``widgets_test_<random>``),
dropped at the end: no test row ever lands in the real ``platform_store`` (the audit chain there is append-only).
The FP&A legacy dashboards are stand-ins (``World.tiles``): the access checks, scope, store, triggers, registry,
cache and evaluation are the real ones on PostgreSQL.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass, field
from typing import Any

import psycopg
import pytest

from auto_ontology.server import tenancy

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)

ORG_A, ORG_B, ORG_C = "org_alpha", "org_beta", "org_gamma"
CUTOFF = "2026-10"
H = {
    "entities": {"E1": {"entity_id": "E1", "entity_name": "Alpha Holding"}},
    "bus": {
        "BU1": {"bu_id": "BU1", "entity_id": "E1", "bu_name": "Upstream"},
        "BU2": {"bu_id": "BU2", "entity_id": "E1", "bu_name": "Downstream"},
    },
    "cost_centers": {},
}


@dataclass(frozen=True)
class FakeTenant:
    tenant_id: str
    display_name: str
    modules: tuple[str, ...]
    catalog_database: str = "none"
    reporting_currency: str = "AED"
    source_databases: tuple[str, ...] = ()
    profile: dict[str, Any] = field(default_factory=dict)
    synthetic: bool = False
    data_banner: str | None = None

    def has_module(self, m: str) -> bool:
        return m in self.modules

    def databases(self) -> list[str]:
        return [self.catalog_database]

    def public(self) -> dict[str, Any]:
        return {"tenant_id": self.tenant_id}


def kpis_tile(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": "kpis",
        "type": "kpis",
        "title": "Headline figures",
        "rows": rows,
        "sources": ["pl_actual"],
        "source_labels": [{"table": "pl_actual", "label": "Closed actuals"}],
    }


def kpi(metric: str, value: float, prev: float | None = None) -> dict[str, Any]:
    return {
        "label": metric,
        "value": value,
        "prev": prev,
        "format": "money",
        "metric_id": metric,
        "vs": "budget, Jan – Oct 2026" if prev is not None else None,
        "sub": None,
    }


def line_tile(tid: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": tid,
        "type": "line",
        "title": tid,
        "rows": rows,
        "order": ["Actual", "Budget"],
        "dashed": ["Budget"],
        "x_type": "month",
        "format": "money",
        "sources": ["pl_actual"],
        "source_labels": [],
    }


@dataclass
class World:
    members: dict[str, set[str]] = field(default_factory=dict)
    admins: set[str] = field(default_factory=set)
    tenants: dict[str, FakeTenant] = field(default_factory=dict)
    calls: list[tuple[str, str]] = field(
        default_factory=list
    )  # (dash, user) every legacy dashboard computation
    tiles: dict[str, list[dict[str, Any]]] = field(
        default_factory=dict
    )  # dash -> tiles (scope "all")
    fail: bool = False

    def tenant(self, tid: str) -> FakeTenant:
        return self.tenants[tid]


@pytest.fixture(scope="session")
def widget_db():
    if os.environ.get("PLATFORM_STORE_URL"):
        pytest.skip("PLATFORM_STORE_URL would point the store at a real database")
    name = f"widgets_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    yield name
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def default_tiles() -> dict[str, list[dict[str, Any]]]:
    rev = [
        {"x": f"2026-{m:02d}-01", "series": "Actual", "value": 100.0 + m}
        for m in range(1, 11)
    ]
    rev += [
        {"x": f"2026-{m:02d}-01", "series": "Budget", "value": 110.0}
        for m in range(1, 11)
    ]
    return {
        "actuals-variance": [
            kpis_tile(
                [
                    kpi("revenue_period", 1000.0, 1100.0),
                    kpi("ebitda_period", 300.0, 320.0),
                ]
            ),
            line_tile("revenue_months", rev),
            line_tile("ebitda_months", [r for r in rev if r["series"] == "Actual"]),
            {
                "id": "ebitda_bridge",
                "type": "waterfall",
                "title": "bridge",
                "sources": [],
                "source_labels": [],
                "rows": [
                    {"step": "Budget EBITDA", "value": 320.0, "kind": "start"},
                    {"step": "Revenue", "value": -20.0, "kind": "delta"},
                    {"step": "Actual EBITDA", "value": 300.0, "kind": "end"},
                ],
            },
            {
                "id": "ebitda_by_unit",
                "type": "columns",
                "title": "by unit",
                "sources": [],
                "source_labels": [],
                "rows": [
                    {"label": "Upstream", "value": 200.0, "prev": 210.0},
                    {"label": "Downstream", "value": 100.0, "prev": 110.0},
                ],
            },
            {
                "id": "open_cases",
                "type": "table",
                "title": "cases",
                "sources": [],
                "source_labels": [],
                "rows": [],
            },
        ],
        "budget-control": [
            kpis_tile([kpi("approved", 5000.0), kpi("available", 1200.0)]),
            {
                "id": "available_by_unit",
                "type": "bars",
                "title": "avail",
                "sources": [],
                "source_labels": [],
                "rows": [{"label": "Upstream", "value": 700.0}],
            },
        ],
        "planning": [
            kpis_tile([]),
            {
                "id": "scenario_ebitda",
                "type": "bars",
                "title": "sc",
                "sources": [],
                "source_labels": [],
                "rows": [],
                "empty": "No saved scenario yet.",
            },
        ],
        "fpa-overview": [line_tile("revenue_path", rev)],
    }


@pytest.fixture
def world(widget_db, monkeypatch):
    from auto_ontology.server.fpa import data, model, overview, tiles
    from auto_ontology.server.fpa import store as fpa_store
    from auto_ontology.server.metrics import registry as mreg
    from auto_ontology.server.predict import store as pstore
    from auto_ontology.server.widgets import access, execute
    from auto_ontology.server.widgets import store as wstore
    from auto_ontology.server.widgets.providers import fpa_legacy
    from auto_ontology.server.work import store as work_store

    w = World()
    w.members = {
        ORG_A: {"ana", "ben", "cora", "hana", "admin_a", "admin2_a"},
        ORG_B: {"zed", "admin_b"},
        ORG_C: {"gus", "admin_c"},
    }
    w.admins = {"admin_a", "admin2_a", "admin_b", "admin_c"}
    w.tenants = {
        ORG_A: FakeTenant(ORG_A, "Alpha Energy", ("budgeting_fpa",)),
        ORG_B: FakeTenant(ORG_B, "Beta Energy", ("budgeting_fpa",)),
        ORG_C: FakeTenant(ORG_C, "Gamma Bank", ("credit_risk",)),
    }
    w.tiles = default_tiles()
    monkeypatch.setattr(tenancy, "DB", widget_db)
    monkeypatch.setattr(tenancy, "_ready", True)
    from auto_ontology.server.baseline import store as baseline_store
    from auto_ontology.server.optimization import store as optimization_store
    from auto_ontology.server.packs import custom as custom_mod
    from auto_ontology.server.simulation import store as simulation_store
    from auto_ontology.server.targets import store as targets_store

    # every store the providers read creates its tables again in this database: a store marked ready by an earlier
    # test module (the FP&A tests, on another database) would otherwise read tables this one does not have
    for mod in (work_store, fpa_store, wstore, pstore, custom_mod, targets_store, baseline_store,
                simulation_store, optimization_store):
        monkeypatch.setattr(mod, "_ready", False)
    monkeypatch.setattr(
        tenancy, "people_of", lambda t: frozenset(w.members.get(t, set()))
    )
    monkeypatch.setattr(
        tenancy,
        "is_org_admin",
        lambda u, t: u in w.admins and u in w.members.get(t, set()),
    )
    monkeypatch.setattr(tenancy, "_load", lambda t: w.tenants.get(t))
    monkeypatch.setattr(tenancy, "all_tenants", lambda: list(w.tenants.values()))
    monkeypatch.setattr(tenancy, "record_denial", lambda *a, **k: None)
    monkeypatch.setattr(data, "cutoff", lambda t: CUTOFF)
    monkeypatch.setattr(data, "hierarchy", lambda t: H)
    monkeypatch.setattr(tiles, "currency", lambda t: {"code": "AED", "symbol": "AED "})
    monkeypatch.setattr(model, "working_plan_id", lambda t: None)
    monkeypatch.setattr(
        overview,
        "allowed",
        lambda t, s: (
            []
            if s.empty
            else ["planning", "budget_control", "actuals_variance", "peer_benchmarking"]
        ),
    )
    monkeypatch.setattr(fpa_legacy, "_binding_digest", lambda t: "test-binding")

    class _V:
        def __init__(self, mid: str) -> None:
            self.version, self.status, self.owner, self.approver = (
                1,
                "approved",
                "FP&A",
                None,
            )

    class _Org:
        store_state = "ok"

        def current(self, mid: str):
            return (
                _V(mid)
                if mid
                in (
                    "revenue",
                    "ebitda",
                    "ebitda_margin",
                    "cash",
                    "cost_of_sales",
                    "personnel_cost",
                    "opex",
                    "net_profit",
                )
                else None
            )

        def in_force(self):
            return {m: _V(m) for m in ("revenue", "ebitda")}

    monkeypatch.setattr(mreg, "for_tenant", lambda t: _Org())

    def fake_dashboard(ctx, dash):
        from auto_ontology.server.fpa import scope as sc

        if w.fail:
            raise RuntimeError("boom")
        w.calls.append((dash, ctx.user_id))
        s = sc.of(ctx.tenant.tenant_id, ctx.user_id)
        out = []
        for t in w.tiles.get(dash, []):
            t = {**t, "rows": [dict(r) for r in t["rows"]]}
            if not s.all:  # a narrower scope sees smaller figures (to prove results never cross scopes)
                for r in t["rows"]:
                    if isinstance(r.get("value"), float):
                        r["value"] = round(r["value"] * 0.4, 2)
            out.append(t)
        return {
            "tiles": out,
            "glossary": [
                {
                    "metric_id": "revenue_period",
                    "metric_name": "Revenue in the period",
                    "notes": "Booked revenue",
                }
            ],
            "windows": {"asof": "2026-10-31"},
        }

    monkeypatch.setattr(fpa_legacy, "legacy_dashboard", fake_dashboard)
    monkeypatch.setattr(access, "FLAG", "WIDGET_REGISTRY_TEST_FLAG")
    monkeypatch.delenv("WIDGET_REGISTRY_TEST_FLAG", raising=False)
    execute.invalidate()
    work_store.ensure()
    fpa_store.ensure()
    wstore.ensure()
    pstore.ensure()
    with psycopg.connect(tenancy._dsn(widget_db), autocommit=True) as c:
        tables = [
            r[0]
            for r in c.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' AND tablename ~ '^(work_|fpa_|widget_|pi_|"
                "user_dashboard)'"
            )
        ]
        if tables:
            c.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE")
    # business roles and FP&A scopes (real tables): ana = Head of FP&A (group), ben = FP&A analyst (BU1 only),
    # hana = HR partner (group), cora = member without FP&A role, zed = Head of FP&A of the other organisation
    with psycopg.connect(tenancy._dsn(widget_db), autocommit=True) as c:
        for tid, uid, role in (
            (ORG_A, "ana", "head_fpa"),
            (ORG_A, "ben", "fpa_analyst"),
            (ORG_A, "hana", "hr_partner"),
            (ORG_B, "zed", "head_fpa"),
        ):
            c.execute(
                "INSERT INTO work_role (tenant_id, user_id, role, assigned_by) VALUES (%s,%s,%s,'test')",
                (tid, uid, role),
            )
        for tid, uid, kind, ref in (
            (ORG_A, "ana", "all", "*"),
            (ORG_A, "ben", "bu", "BU1"),
            (ORG_A, "hana", "all", "*"),
            (ORG_B, "zed", "all", "*"),
        ):
            c.execute(
                "INSERT INTO fpa_scope (tenant_id, user_id, kind, ref, granted_by) VALUES (%s,%s,%s,%s,'t')",
                (tid, uid, kind, ref),
            )
    return w


def dashboard(widget_db: str, tenant_id: str, owner: str, title: str = "Mine") -> int:
    from auto_ontology.server.packs import custom

    with custom._conn(None) as c:
        return c.execute(
            "INSERT INTO user_dashboard (tenant_id, owner_id, title) VALUES (%s,%s,%s) RETURNING id",
            (tenant_id, owner, title),
        ).fetchone()[0]
