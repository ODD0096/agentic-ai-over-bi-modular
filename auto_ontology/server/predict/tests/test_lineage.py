"""Driver lineage (lineage.py): resolved against the catalog, missing sources stay missing, redacted without a role."""

from __future__ import annotations

from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.predict import lineage

SPEC = {
    "name": "Fleet diesel forecast",
    "config": {
        "availability_lag_days": 5,
        "target": {
            "table": "fleet_ops.fuel_issue_daily",
            "date_column": "issue_date",
            "measure_column": "diesel_litres",
            "aggregation": "sum",
            "per_day": True,
            "unit": "litres/day",
        },
        "drivers": [
            {
                "label": "Downtime",
                "table": "eam_maint.downtime_event",
                "date_column": "start_date",
                "measure_column": "lost_oil_bbl_estimate",
                "aggregation": "sum",
            },
            {
                "label": "Gone",
                "table": "eam_maint.removed_table",
                "date_column": "d",
                "measure_column": "x",
            },
        ],
    },
}
MV = {
    "id": 7,
    "spec_id": 3,
    "version_label": "v1.2",
    "engine": "gbm_drivers",
    "mlflow_run_id": "abc12345",
    "data_version": "d1",
    "dataset_id": 9,
    "features": [
        {"feature": "change vs 1 month earlier", "importance": 3.0},
        {"feature": "Downtime (change to the target month)", "importance": 1.0},
    ],
}
CATALOG = {
    "fleet_ops.fuel_issue_daily": {
        "issue_date": "date",
        "diesel_litres": "double precision",
    },
    "eam_maint.downtime_event": {
        "start_date": "date",
        "lost_oil_bbl_estimate": "double precision",
    },
}


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"roles": {"admin"}}

    def catalog(database: str, table: str, columns: list[str]) -> dict[str, Any]:
        db = {
            "id": "db-1",
            "dialect": None,
            "type": "postgresql",
            "pulled": datetime(2026, 11, 19, tzinfo=timezone.utc),
        }
        if table not in CATALOG:
            return {"database": db, "table": None, "columns": {}}
        cols = {
            c: {
                "name": c,
                "data_type": CATALOG[table][c],
                "description": f"{c} described",
                "attribute": None,
            }
            for c in columns
            if c in CATALOG[table]
        }
        return {
            "database": db,
            "table": {"id": "t", "description": None, "owner_id": None},
            "columns": cols,
        }

    def q(sql: str, params: tuple, one: bool = False) -> Any:
        return MV if "pi_model_version" in sql else SPEC

    monkeypatch.setattr(lineage, "_catalog", catalog)
    monkeypatch.setattr(lineage.store, "q", q)
    monkeypatch.setattr(lineage.governance, "roles_of", lambda t, u: state["roles"])
    return state


TENANT = SimpleNamespace(tenant_id="t1", catalog_database="demo_db")


def test_every_input_resolves_from_connector_to_column(fake: dict) -> None:
    out = lineage.for_version(TENANT, "u1", 7)
    assert out["model"]["mlflow_run_id"] == "abc12345" and not out["redacted"]
    target, *drivers = out["inputs"]
    assert target["role"] == "target" and target["connector"]["type"] == "PostgreSQL"
    assert (
        target["database"],
        target["schema"],
        target["table"],
        target["column"],
    ) == ("demo_db", "fleet_ops", "fuel_issue_daily", "diesel_litres")
    assert all(target["found"].values())
    assert "divided by the days observed" in target["transformation"]
    assert target["availability"].startswith("5 day(s) after the end of its month")
    # drivers ranked by their share of the attribution; the share is this version's
    assert drivers[0]["label"] == "Downtime" and drivers[0]["share"] == pytest.approx(
        0.25
    )
    assert "change from the origin to the target month" in drivers[0]["transformation"]


def test_a_source_the_catalog_no_longer_knows_is_not_found(fake: dict) -> None:
    gone = next(
        r
        for r in lineage.for_version(TENANT, "u1", 7)["inputs"]
        if r["label"] == "Gone"
    )
    assert gone["found"] == {
        "database": True,
        "table": False,
        "column": False,
        "date_column": False,
    }
    assert gone["share"] is None and gone["column_description"] is None


def test_without_a_predictions_role_the_source_is_redacted(fake: dict) -> None:
    fake["roles"] = set()
    out = lineage.for_version(TENANT, "u2", 7)
    assert out["redacted"]
    for r in out["inputs"]:
        assert (
            r["redacted"]
            and "table" not in r
            and "database" not in r
            and "connector" not in r
        )
        assert r["label"] and r["transformation"]
