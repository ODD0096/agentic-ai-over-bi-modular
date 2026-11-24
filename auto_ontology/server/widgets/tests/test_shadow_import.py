"""S2-G: the legacy layout import in shadow mode (WL-T20): deterministic, idempotent, no dashboard changed, AI and
chat tiles never promoted."""

from __future__ import annotations

import json
import os

import pytest

from auto_ontology.server.packs import custom
from auto_ontology.server.widgets import migration, store

from .conftest import ORG_A, ORG_B

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)


def _dash(owner: str, tiles: list[dict], tenant: str = ORG_A) -> int:
    with custom._conn(None) as c:
        return c.execute(
            "INSERT INTO user_dashboard (tenant_id, owner_id, title, tiles) VALUES (%s,%s,%s,%s) "
            "RETURNING id",
            (tenant, owner, "Old FP&A", json.dumps(tiles)),
        ).fetchone()[0]


def _snapshot() -> list[tuple]:
    with custom._conn(None) as c:
        return c.execute(
            "SELECT id, tenant_id, owner_id, title, shared, tiles::text, updated_at FROM user_dashboard "
            "ORDER BY id"
        ).fetchall()


def test_T20_shadow_import_maps_without_changing_any_dashboard(world):
    tiles = [
        {
            "key": "a",
            "source": "pack",
            "dashboard_id": "actuals-variance",
            "tile_id": "kpis",
        },
        {
            "key": "b",
            "source": "pack",
            "dashboard_id": "fpa-overview",
            "tile_id": "revenue_path",
        },
        {
            "key": "c",
            "source": "pack",
            "dashboard_id": "budget-control",
            "tile_id": "budget_use",
        },
        {
            "key": "d",
            "source": "ai",
            "question": "What drives cost?",
            "sql": "select 1",
        },
        {"key": "e", "source": "chat", "question": "q"},
        {"key": "f", "source": "pack", "dashboard_id": "ops", "tile_id": "x"},
    ]
    _dash("ana", tiles)
    _dash("zed", tiles[:1], tenant=ORG_B)
    before = _snapshot()
    dry = migration.shadow_import(ORG_A, "admin_a")
    assert (
        dry["mode"] == "dry_run"
        and dry["user_dashboards_changed"] == 0
        and dry["aliases_written"] == 0
    )
    by = {p["tile_key"]: p for p in dry["placements"]}
    assert by["a"]["state"] == "MAPPED_SPLIT"
    assert [t["config"]["kpi"] for t in by["a"]["targets"]] == [
        "revenue_period",
        "ebitda_period",
        "open_cases",
        "reconciled",
    ]
    assert by["b"]["targets"] == [
        {
            "logical_id": "FIN-02",
            "config": {"view": "revenue_path", "period": "ytd"},
            "state": "MAPPED",
        }
    ]
    assert (
        by["c"]["state"] == "RESERVED"
        and by["c"]["targets"][0]["logical_id"] == "CTRL-01"
    )
    assert (
        by["d"]["state"] == by["e"]["state"] == "MIGRATION_REQUIRED"
        and not by["d"]["targets"]
    )
    assert by["f"]["state"] == "PACK_TILE_UNCHANGED"
    assert dry["dashboards_scanned"] == 1, "only the organisation's own dashboards"
    # applied twice with the same key: the alias rows once, one audit event, still no dashboard changed
    a1 = migration.shadow_import(
        ORG_A, "admin_a", apply=True, idempotency_key="import-key-0001"
    )
    a2 = migration.shadow_import(
        ORG_A, "admin_a", apply=True, idempotency_key="import-key-0001"
    )
    n_fpa = sum(
        1 for a in migration.alias_map() if a["legacy_source"] == "fpa_provider"
    )
    assert a1["aliases_written"] == n_fpa and a2["aliases_written"] == 0
    assert (
        store.q(
            "SELECT count(*) AS n FROM widget_legacy_alias WHERE tenant_id=%s",
            (ORG_A,),
            one=True,
        )["n"]
        == n_fpa
    )
    assert (
        store.q(
            "SELECT count(*) AS n FROM widget_audit_event WHERE tenant_id=%s AND action='legacy_alias_import'",
            (ORG_A,),
            one=True,
        )["n"]
        == 1
    )
    assert _snapshot() == before
    assert migration.shadow_import(ORG_A, "admin_a") == dry, "deterministic"
