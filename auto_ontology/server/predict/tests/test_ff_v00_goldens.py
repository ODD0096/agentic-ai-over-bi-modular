# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""FF-V-00 (ROADMAP.md M0): Predictive Forecasting dataset goldens (G07) and the cross-spec guard (PF-P0-01).

The aggregation cases run ``dataset.series`` for real: its SQL executes on PostgreSQL in a throw-away database seeded
from the Halvard fixture (``dev_tools/fixtures/ff_v00_baseline.seed``); only the connection is pointed at that database.
Without PostgreSQL they are skipped and reported BLOCKED. The cross-spec case stubs the predictive store (a
characterisation of ``run_forecast``'s order of checks, not integration evidence).
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from fastapi import HTTPException

from dev_tools.fixtures import ff_v00_baseline as ffv

REPRODUCED = (
    AssertionError,
    pytest.fail.Exception,
)  # a finding fails on its assertion; any other error is not an xfail

FX = ffv.fixture()
G7 = ffv.goldens()["cases"]["G07_monthly_aggregation"]
SPECS = {s["spec_id"]: s for s in FX["predictive"]["specs"]}
needs_pg = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"),
    reason="needs PostgreSQL (FF-V-00 database cases)",
)


@pytest.fixture(scope="module")
def db() -> Iterator[str]:
    name = ffv.create_db_or_skip()
    try:
        ffv.seed(name)
        yield name
    finally:
        ffv.drop_db(name)


@pytest.fixture
def series(db: str, monkeypatch: pytest.MonkeyPatch) -> Any:
    """dataset.series with its warehouse query executed in the throw-away database."""
    import psycopg
    from psycopg.rows import dict_row

    from auto_ontology.server.packs import tenantdb
    from auto_ontology.server.predict import dataset

    def query(database: str, sql: str) -> list[dict[str, Any]]:
        with psycopg.connect(ffv.dsn(db), row_factory=dict_row) as c:
            return [
                {k: float(v) if isinstance(v, Decimal) else v for k, v in r.items()}
                for r in c.execute(sql).fetchall()
            ]

    monkeypatch.setattr(tenantdb, "query", query)

    def run(spec_id: int) -> tuple[dict[str, float], dict[str, Any]]:
        s = SPECS[spec_id]
        target = {
            k: s[k]
            for k in (
                "table",
                "date_column",
                "measure_column",
                "aggregation",
                "semantics",
                "per_day",
            )
        }
        if s.get("availability_column"):
            target["availability_column"] = s["availability_column"]
        df, info = dataset.series("ffv00", target)
        info["frame"] = df
        return {
            p.strftime("%Y-%m"): float(v)
            for p, v in zip(df["period"], df["value"], strict=True)
        }, info

    return run


def _close(got: float | None, want: float, rel: float = 1e-9) -> bool:
    return got is not None and abs(got - want) <= rel * max(1.0, abs(want))


@needs_pg
def test_g07_flow_sum_is_the_monthly_total(series: Any):
    got, _ = series(2)
    want = G7["spec_2_production_sum_kbbl"]
    assert _close(got["2026-01"], want["2026-01"]) and _close(
        got["2026-02"], want["2026-02"]
    ), got


@needs_pg
def test_g07_per_day_is_the_daily_rate(series: Any):
    got, _ = series(3)
    want = G7["spec_3_production_per_day_kbbl_d"]
    assert _close(got["2026-01"], want["2026-01"]) and _close(
        got["2026-02"], want["2026-02"]
    ), got


@needs_pg
def test_g07_stock_is_the_month_end_value(series: Any):
    got, _ = series(4)
    want = G7["spec_4_inventory_stock_kbbl"]
    assert _close(got["2026-01"], want["2026-01"]) and _close(
        got["2026-02"], want["2026-02"]
    ), got


@needs_pg
def test_g07_partial_last_month_is_not_a_month(series: Any):
    got, info = series(1)
    assert "2026-03" not in got and info.get("dropped_partial_period", "").startswith(
        "2026-03"
    ), (got, info)


@needs_pg
# fixed in M3 FF-PF-02 (PF-P0-02; was a strict xfail)
def test_pf_p0_02_avg_target_is_the_monthly_average(series: Any):
    got, _ = series(1)
    want = G7["spec_1_brent_avg_USD_per_bbl"]
    assert _close(got["2026-01"], want["2026-01"]) and _close(
        got["2026-02"], want["2026-02"]
    ), got


@needs_pg
def test_g07_availability_metadata_from_the_publication_column(series: Any):
    """dataset.series stamps each month with the publication time of its last row. Applying a cutoff to training happens
    only inside the backtest origins (engines, PF-P1-05) and is NOT exercised here."""
    _, info = series(1)
    want = G7["pit_availability"]
    df = info["frame"]
    got = {
        p.strftime("%Y-%m"): a.isoformat()
        for p, a in zip(df["period"], df["available_at"], strict=True)
    }
    assert got == want["available_at"], got
    known_at = datetime.fromisoformat(want["known_at"])
    assert (
        sorted(m for m, a in got.items() if datetime.fromisoformat(a) <= known_at)
        == want["months_known"]
    )


def test_g07_driver_known_after_the_cutoff_is_not_used():
    """engines.pit_frame: a driver value published after the as-of time is replaced by the last value known then."""
    import pandas as pd

    from auto_ontology.server.predict import engines

    case, want = FX["predictive"]["driver_pit_case"], G7["driver_pit"]
    frame = pd.DataFrame(
        {
            "period": pd.to_datetime(case["periods"]),
            "value": case["y"],
            "drv:d1": case["values"],
            "drv_at:d1": pd.to_datetime(case["known"]),
        }
    )
    y, drivers, note = engines.pit_frame(frame, case["known_at"])
    assert list(y) == want["y"] and list(drivers["drv:d1"]) == want["drivers"], (
        list(y),
        drivers,
    )
    assert note.get("driver_values_not_yet_known") == want["masked"], note


@pytest.mark.xfail(
    raises=REPRODUCED,
    strict=True,
    reason="PF-P1-03 OPEN: a not-measured risk check counts as a passed acceptance criterion",
)
def test_model_risk_missing_measurement_does_not_pass_acceptance():
    from auto_ontology.server.predict import risk

    case = FX["predictive"]["model_risk_case"]
    checks = risk.checks("naive", case["evidence"], {}, case["horizon"])
    missing = [c for c in checks if c["status"] == "not_measured"]
    assert missing, checks  # the evidence is empty: the measured checks must say so
    crit = risk.criteria(checks)
    passed_without_data = [
        c["criterion"] for c in crit if c["risk_status"] == "not_measured" and c["pass"]
    ]
    assert not passed_without_data, passed_without_data


@needs_pg
# fixed in M3 FF-PF-02 (PF-P0-02; was a strict xfail)
def test_pf_p0_02_roadmap_case_ten_and_twenty_average_to_fifteen(series: Any):
    got, _ = series(5)
    assert _close(got["2026-04"], G7["spec_5_simple_avg"]["2026-04"]), got


# ----------------------------------------------------------------------------------------------- PF-P0-01 (stubbed store)


class _ArtifactLoaded(Exception):
    pass


# fixed in M3 FF-PF-01 (PF-P0-01; was a strict xfail)
def test_pf_p0_01_cross_spec_version_is_refused_before_loading(
    monkeypatch: pytest.MonkeyPatch,
):
    from auto_ontology.server.predict import engines, forecasts, governance, store

    case = G7["cross_spec"]
    versions = {m["model_version_id"]: m for m in FX["predictive"]["model_versions"]}
    deployed = next(m for m in versions.values() if m["spec_id"] == case["spec_id"])
    writes: list[str] = []

    def q(sql: str, params: tuple[Any, ...] = (), one: bool = False) -> Any:
        if not sql.lstrip().upper().startswith("SELECT"):  # every non-read is a write
            writes.append(sql[:60])
            return None
        if "FROM pi_spec" in sql:
            return {
                "id": params[0],
                "tenant_id": params[1],
                "config": {"horizon_months": 3, "approval_tier": 2},
            }
        if "FROM pi_model_version" in sql:
            mv = versions[params[0]]
            return {
                "id": mv["model_version_id"],
                "spec_id": mv["spec_id"],
                "tenant_id": params[1],
                "engine": "naive",
                "artifact_path": f"/nonexistent/{mv['model_version_id']}",
                "params": {},
                "evidence": {"dataset_id": 1},
            }
        if "FROM pi_dataset" in sql:
            return {"id": 1, "spec_id": versions[case["model_version_id"]]["spec_id"]}
        raise AssertionError(f"unexpected store query: {sql[:80]}")

    def load(path: str) -> Any:
        raise _ArtifactLoaded(path)

    monkeypatch.setattr(store, "q", q)
    monkeypatch.setattr(governance, "expire_deployments", lambda t, *a, **k: [])
    monkeypatch.setattr(governance, "need", lambda *a, **k: {"model_developer"})
    monkeypatch.setattr(
        forecasts,
        "active_deployment",
        lambda t, s: {
            "model_version_id": deployed["model_version_id"],
            "expires_at": None,
        },
    )
    monkeypatch.setattr(engines, "load", load)
    tenant = SimpleNamespace(tenant_id="halvard_energy_group")
    try:
        forecasts.run_forecast(
            tenant, "u-gil", case["spec_id"], case["model_version_id"]
        )
    except _ArtifactLoaded as exc:
        pytest.fail(
            f"the artifact of version {case['model_version_id']} (spec 2) was loaded for spec 1: {exc}"
        )
    except AssertionError:
        raise  # a stub saw a query it does not know: never a refusal
    except (
        HTTPException,
        ValueError,
    ) as exc:  # the golden: refused before any load or write
        # nothing written but the refusal's audit row (the review asks for the rejection to be audited; FF-PF-03)
        assert [w for w in writes if not w.startswith("INSERT INTO pi_audit")] == [], writes
        assert len(writes) == 1, writes
        status = getattr(exc, "status_code", None)
        assert status in (409, 422) or "specification" in str(exc).lower(), exc
        return
    pytest.fail(
        "run_forecast returned instead of refusing a model version of another specification"
    )
