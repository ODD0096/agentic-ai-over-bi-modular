# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""FF-V-00 (ROADMAP.md M0): PF-P0-01 on the real Predictive store.

A throw-away database ``ffv00_<hex>`` is the platform store for this module (``PLATFORM_STORE_URL``): the predictive
schema is created by ``store.ensure``, the two Halvard specifications (spec 1 USD/bbl, spec 2 kbbl) and a real fitted
model version of spec 2 are inserted, and ``forecasts.run_forecast`` runs unchanged. Nothing is stubbed except where
the fitted artifacts are written (a temporary directory). Needs PostgreSQL; without it the module is skipped and
reported BLOCKED.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest
from fastapi import HTTPException

from dev_tools.fixtures import ff_v00_baseline as ffv

REPRODUCED = (
    AssertionError,
    pytest.fail.Exception,
)  # a finding fails on its assertion; any other error is not an xfail

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"),
    reason="needs PostgreSQL (FF-V-00 database cases)",
)

FX = ffv.fixture()
G7 = FX_G7 = ffv.goldens()["cases"]["G07_monthly_aggregation"]
TENANT = "halvard_energy_group"
DEV = "u-gil"


@pytest.fixture
def pi(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> Iterator[dict[str, int]]:
    """The predictive store in a throw-away database, with spec 1, spec 2 and a fitted version of spec 2."""
    from auto_ontology.server import tenancy
    from auto_ontology.server.predict import dataset, engines, explain, forecasts, store

    name = ffv.create_db_or_skip()
    try:
        monkeypatch.setenv("PLATFORM_STORE_URL", ffv.dsn(name))
        monkeypatch.setattr(store, "_ready", False)
        monkeypatch.setattr(
            tenancy, "_ready", False
        )  # store.ensure() ensures tenancy in this database too
        monkeypatch.setattr(explain, "_ready", False, raising=False)
        monkeypatch.setattr(forecasts, "_cols_ready", False)
        monkeypatch.setattr(dataset, "DATA_ROOT", tmp_path)
        store.ensure()
        specs = {s["spec_id"]: s for s in FX["predictive"]["specs"]}
        ids: dict[str, int] = {}
        with store.tx() as cur:
            for sid in (1, 2):
                s = specs[sid]
                cfg = {
                    "horizon_months": 3,
                    "approval_tier": 2,
                    "target": {"table": s["table"], "unit": s["unit"]},
                }
                cur.execute(
                    "INSERT INTO pi_spec (tenant_id, name, config, status, created_by) VALUES (%s,%s,%s,'approved',%s) "
                    "RETURNING id",
                    (TENANT, s["name"], store.j(cfg), DEV),
                )
                ids[f"spec{sid}"] = cur.fetchone()["id"]
            cur.execute(
                "INSERT INTO pi_dataset (tenant_id, spec_id, data_version, rows, first_period, last_period, path, quality, "
                "quality_status) VALUES (%s,%s,'ffv00-ardent',2,'2026-01-01','2026-02-01','',%s,'pass') RETURNING id",
                (TENANT, ids["spec2"], store.j({})),
            )
            ids["dataset2"] = cur.fetchone()["id"]
            cur.execute(
                "INSERT INTO pi_experiment (tenant_id, spec_id, dataset_id, status, started_by) "
                "VALUES (%s,%s,%s,'done',%s) RETURNING id",
                (TENANT, ids["spec2"], ids["dataset2"], DEV),
            )
            exp = cur.fetchone()["id"]
            # a real model of spec 2 (kbbl), fitted on the fixture's spec-2 monthly totals (G07: Jan 3100, Feb 2520)
            # repeated over twelve months, and saved as an artifact
            monthly = FX_G7["spec_2_production_sum_kbbl"]
            y = pd.Series(
                [monthly["2026-01"], monthly["2026-02"]] * 6,
                index=pd.date_range("2025-03-01", periods=12, freq="MS"),
            )
            model, _ = engines.fit_predict("naive", y, 3)
            path = str(tmp_path / "spec2-v1.pkl")
            engines.save(model, path)
            cur.execute(
                "INSERT INTO pi_model_version (tenant_id, spec_id, experiment_id, version_label, engine, is_baseline, "
                "params, metrics, evidence, artifact_path, status, created_by) VALUES "
                "(%s,%s,%s,'v1','naive',true,%s,%s,%s,%s,'approved',%s) RETURNING id",
                (
                    TENANT,
                    ids["spec2"],
                    exp,
                    store.j({}),
                    store.j({}),
                    store.j({"dataset_id": ids["dataset2"]}),
                    path,
                    DEV,
                ),
            )
            ids["mv_spec2"] = cur.fetchone()["id"]
            cur.execute(
                "INSERT INTO pi_role (tenant_id, user_id, role, assigned_by) VALUES (%s,%s,'model_developer','admin')",
                (TENANT, DEV),
            )
        yield ids
    finally:
        explain._wake.clear()
        ffv.drop_db(name)


# fixed in M3 FF-PF-01 (PF-P0-01; was a strict xfail)
def test_pf_p0_01_cross_spec_version_is_refused_on_the_real_store(
    pi: dict[str, int], monkeypatch: pytest.MonkeyPatch
):
    """Through ``forecasts.run_forecast`` (the service the route calls); the route itself is not exercised here."""
    from auto_ontology.server.predict import engines, forecasts, store

    loaded: list[str] = []
    real_load = engines.load
    monkeypatch.setattr(
        engines, "load", lambda path: loaded.append(path) or real_load(path)
    )
    tenant = SimpleNamespace(tenant_id=TENANT, catalog_database="ffv00")
    try:
        run = forecasts.run_forecast(tenant, DEV, pi["spec1"], pi["mv_spec2"])
    except (
        HTTPException,
        ValueError,
    ) as exc:  # the golden: refused before any load or write, for the right reason
        msg = str(getattr(exc, "detail", exc)).lower()
        assert (
            "no such specification" not in msg and "no such model version" not in msg
        ), msg  # a setup mistake
        assert (
            store.q(
                "SELECT count(*) AS n FROM pi_spec WHERE tenant_id=%s",
                (TENANT,),
                one=True,
            )["n"]
            == 2
        )
        assert not loaded, f"artifact loaded before the refusal: {loaded}"
        assert (
            store.q(
                "SELECT count(*) AS n FROM pi_forecast_run WHERE tenant_id=%s",
                (TENANT,),
                one=True,
            )["n"]
            == 0
        )
        assert (
            getattr(exc, "status_code", None) in (409, 422) or "specification" in msg
        ), msg
        return
    stored = store.q(
        "SELECT spec_id, model_version_id FROM pi_forecast_run WHERE id=%s",
        (run["id"],),
        one=True,
    )
    units = store.q(
        "SELECT DISTINCT unit FROM pi_forecast_value WHERE forecast_run_id=%s",
        (run["id"],),
    )
    pytest.fail(
        f"run {run['id']} stored for spec {stored['spec_id']} ({G7['cross_spec']['spec_id']}) with model version "
        f"{stored['model_version_id']} of spec 2 (artifact loaded: {bool(loaded)}), values labelled "
        f"{[u['unit'] for u in units]}"
    )


def test_pf_p0_01_a_versions_own_specification_still_runs(pi: dict[str, int], monkeypatch: pytest.MonkeyPatch):
    """The guard keeps legitimate exploration: a version of spec 2 runs under spec 2 (an exploratory run)."""
    from auto_ontology.server.predict import forecasts

    tenant = SimpleNamespace(tenant_id=TENANT, catalog_database="ffv00")
    try:
        run = forecasts.run_forecast(tenant, DEV, pi["spec2"], pi["mv_spec2"])
    except HTTPException as exc:
        assert "another specification" not in str(exc.detail), exc.detail
        return  # refused for another reason (e.g. data); never by the cross-spec guard
    assert run["id"]


def test_ff_pf_03_the_route_refuses_and_the_refusal_is_audited(pi: dict[str, int], monkeypatch: pytest.MonkeyPatch):
    """Through the HTTP handler (``router.forecast``) with the real store: 409, nothing loaded or written, an audit row."""
    import asyncio

    from auto_ontology.server.predict import engines, router, store

    loaded: list[str] = []
    monkeypatch.setattr(engines, "load", lambda path: loaded.append(path))
    tenant = SimpleNamespace(tenant_id=TENANT, catalog_database="ffv00")
    monkeypatch.setattr(router, "_who", lambda request: (tenant, DEV))
    with pytest.raises(HTTPException) as e:
        asyncio.run(router.forecast(pi["spec1"], router.RunBody(model_version_id=pi["mv_spec2"]), request=None))
    assert e.value.status_code == 409 and "another specification" in str(e.value.detail)
    assert not loaded
    assert store.q("SELECT count(*) AS n FROM pi_forecast_run WHERE tenant_id=%s", (TENANT,), one=True)["n"] == 0
    a = store.q("SELECT actor, object_id, detail FROM pi_audit WHERE tenant_id=%s AND action='forecast_refused'",
                (TENANT,), one=True)
    assert a and a["actor"] == DEV and a["object_id"] == str(pi["spec1"]) and a["detail"]["model_version_id"] == pi["mv_spec2"]


def test_ff_pf_03_a_version_trained_for_an_earlier_target_is_refused(pi: dict[str, int], monkeypatch: pytest.MonkeyPatch):
    from auto_ontology.server.predict import forecasts, store

    store.q("UPDATE pi_model_version SET evidence = evidence || '{\"target_hash\": \"0000000000000000\"}' WHERE id=%s "
            "RETURNING id", (pi["mv_spec2"],), one=True)
    tenant = SimpleNamespace(tenant_id=TENANT, catalog_database="ffv00")
    with pytest.raises(HTTPException) as e:
        forecasts.run_forecast(tenant, DEV, pi["spec2"], pi["mv_spec2"])
    assert e.value.status_code == 409 and "earlier target or horizon" in str(e.value.detail)
