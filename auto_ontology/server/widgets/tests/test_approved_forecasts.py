"""Every approved forecast is a widget (owner, 13 Nov 2026): one generated, read-only definition ``FCST-<prediction>``
per prediction with an approved forecast (an official run of a model in production), in its own organisation only;
an unapproved forecast never appears; a saved widget whose forecast lost its approval says so, never a figure."""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi import HTTPException

from auto_ontology.server.predict import store as pstore
from auto_ontology.server.widgets import (
    execute,
    instances,
    placements,
    registry,
    validators,
)
from auto_ontology.server.widgets.providers import approved_forecast as af
from auto_ontology.server.widgets.schemas import (
    InstanceIn,
    PlacementIn,
    WidgetDefinition,
)

from .conftest import ORG_A, ORG_B, dashboard

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)


def key() -> str:
    return f"k-{uuid.uuid4().hex[:16]}"


def forecast(
    tenant: str, name: str, *, official: bool = True, deployed: bool = True
) -> int:
    """A prediction with one forecast run of three months (approved = official and deployed); returns its id."""
    q = pstore.q
    sid = q(
        "INSERT INTO pi_spec (tenant_id, name, config, status, created_by) VALUES (%s,%s,%s,'approved','t') "
        "RETURNING id",
        (tenant, name, pstore.j({"target": {"unit": "USD m"}})),
        one=True,
    )["id"]
    ex = q(
        "INSERT INTO pi_experiment (tenant_id, spec_id, status, started_by) VALUES (%s,%s,'done','t') RETURNING id",
        (tenant, sid),
        one=True,
    )["id"]
    mv = q(
        "INSERT INTO pi_model_version (tenant_id, spec_id, experiment_id, version_label, engine, is_baseline, "
        "params, metrics, evidence, status, created_by) VALUES (%s,%s,%s,'v3','auto_ets',false,'{}','{}','{}',"
        "'approved','t') RETURNING id",
        (tenant, sid, ex),
        one=True,
    )["id"]
    dep = None
    if deployed:
        dep = q(
            "INSERT INTO pi_deployment (tenant_id, spec_id, model_version_id, status, authorized_by, reason) "
            "VALUES (%s,%s,%s,'active','approver_1','approved for production') RETURNING id",
            (tenant, sid, mv),
            one=True,
        )["id"]
    run = q(
        "INSERT INTO pi_forecast_run (tenant_id, spec_id, model_version_id, deployment_id, prediction_as_of, "
        "data_version, official, created_by) VALUES (%s,%s,%s,%s,'2026-10-31','d1',%s,'t') RETURNING id",
        (tenant, sid, mv, dep, official),
        one=True,
    )["id"]
    months = (
        ("2026-11-01", 10.0, 9.0, 11.0),
        ("2026-12-01", 11.0, 9.5, 12.5),
        ("2027-01-01", 12.0, 10.0, 14.0),
    )
    for day, v, lo, hi in months:
        q(
            "INSERT INTO pi_forecast_value (forecast_run_id, tenant_id, target_date, entity_type, entity_id, "
            "predicted_value, lower_80, upper_80, unit) VALUES (%s,%s,%s,'total','all',%s,%s,%s,'USD m')",
            (run, tenant, day, v, lo, hi),
        )
    return sid


def test_ids_round_trip_and_fit_the_registry_pattern():
    for sid in (1, 7, 99, 999, 1000, 12345, 9_999_999):
        lid = af.lid_of(sid)
        assert af.spec_of(lid) == sid
        WidgetDefinition.model_validate(
            af.content(sid, "Revenue")
        )  # the registry's own contract
    assert af.lid_of(7) == "FCST-007" and af.lid_of(12345) == "FCST12-345"
    assert af.spec_of("FIN-02") is None and af.spec_of("FCST0-007") is None


def test_an_approved_forecast_is_a_published_read_only_widget(world):
    sid = forecast(ORG_A, "Brent revenue")
    lid = af.GENERIC
    # one forecast widget, the prediction its variable (owner, 19 Nov 2026), offered to every member (an approved
    # forecast is the organisation's), FP&A role or not; the per-prediction id is no longer offered
    lib = registry.library(ORG_A, "cora", q="approved forecast")
    assert [d["logical_id"] for d in lib["definitions"]] == [lid]
    assert af.lid_of(sid) not in {d["logical_id"] for d in registry.library(ORG_A, "cora", page_size=50)["definitions"]}
    d = lib["definitions"][0]
    assert d["lifecycle"] == "published" and d["origin"] == "derived"
    assert d["provider"] == {"kind": "forecast_run", "ref": "predict.approved"}
    st, rev = registry.readable(ORG_A, "cora", lid)
    assert validators.check_definition(rev["content"], world.tenant(ORG_A))["ok"]
    assert rev["content"]["filter_schema"]["forecast_spec_id"]["type"] == "prediction"
    # the choices are the organisation's approved forecasts, by name
    assert {"value": str(sid), "label": "Brent revenue"} in af.choices(ORG_A)
    # the line: every figure a row of the approved run, with who approved it, the model and the as-of on its face
    res = execute.evaluate(world.tenant(ORG_A), "cora", lid, rev, {"forecast_spec_id": str(sid)})
    assert res.data_status == "READY" and res.value_class == "OFFICIAL_FORECAST"
    f = res.render["forecast"]
    assert res.render["tile_type"] == "forecast" and res.render["kind"] == "line"
    assert [v["value"] for v in f["values"]] == [10.0, 11.0, 12.0]
    assert [(v["lo80"], v["hi80"]) for v in f["values"]][0] == (9.0, 11.0)
    assert f["unit"] == "USD m" and f["version"] == "v3"
    assert res.subtitle.startswith("Approved by approver_1, model v3, as of 2026-10-31")
    assert res.forecast_run_ref and res.forecast_run_ref.startswith("pi_forecast_run:")
    # the KPI view: the next month with its band
    kpi = execute.evaluate(
        world.tenant(ORG_A), "cora", lid, rev, {"forecast_spec_id": str(sid), "view": "next_value"}
    )
    assert kpi.render["kind"] == "kpi" and [
        v["value"] for v in kpi.render["forecast"]["values"]
    ] == [10.0]
    # read-only: no draft, no revision
    with pytest.raises(HTTPException) as e:
        registry.create_revision(
            ORG_A, "ana", lid, WidgetDefinition.model_validate(rev["content"]), key()
        )
    assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:
        registry.create_definition(
            ORG_A, "ana", WidgetDefinition.model_validate(rev["content"]), key()
        )
    assert e.value.status_code == 409


def test_without_a_choice_it_shows_the_first_approved_forecast_and_says_so(world):
    first = forecast(ORG_A, "Alpha first")
    forecast(ORG_A, "Beta second")
    st, rev = registry.readable(ORG_A, "cora", af.GENERIC)
    res = execute.evaluate(world.tenant(ORG_A), "cora", af.GENERIC, rev, {})
    assert res.data_status == "READY" and res.render["forecast"]["spec_id"] == min(
        int(c["value"]) for c in af.choices(ORG_A)
    )
    assert res.subtitle.startswith("No prediction chosen: the first approved forecast")
    assert first in {int(c["value"]) for c in af.choices(ORG_A)}
    # a choice that is not a prediction is refused before anything runs
    with pytest.raises(validators.ConfigError):
        validators.check_config(rev["content"], {"forecast_spec_id": "drop table"})


def test_an_unapproved_forecast_never_appears(world):
    draft = forecast(ORG_A, "Draft opex", official=False)
    undeployed = forecast(ORG_A, "Undeployed capex", deployed=False)
    ids = {
        d["logical_id"]
        for d in registry.library(ORG_A, "ana", page_size=50)["definitions"]
    }
    for sid in (draft, undeployed):
        assert af.lid_of(sid) not in ids
        with pytest.raises(HTTPException) as e:
            registry.readable(ORG_A, "ana", af.lid_of(sid))
        assert e.value.status_code == 404


def test_another_organisation_never_sees_it(world):
    lid = af.lid_of(forecast(ORG_A, "Alpha volumes"))
    ids = {
        d["logical_id"]
        for d in registry.library(ORG_B, "zed", page_size=50)["definitions"]
    }
    assert lid not in ids
    with pytest.raises(HTTPException) as e:
        registry.readable(ORG_B, "zed", lid)
    assert e.value.status_code == 404
    with pytest.raises(HTTPException) as e:
        instances.create(
            ORG_B, "zed", InstanceIn(logical_id=lid, idempotency_key=key())
        )
    assert e.value.status_code == 404


def test_placed_on_a_dashboard_and_says_so_when_the_approval_ends(world, widget_db):
    sid = forecast(ORG_A, "Cash collections")
    lid = af.lid_of(sid)
    inst = instances.create(
        ORG_A, "cora", InstanceIn(logical_id=lid, idempotency_key=key())
    )
    mine = dashboard(widget_db, ORG_A, "cora")
    pl = placements.create(
        world.tenant(ORG_A),
        "cora",
        PlacementIn(
            instance_id=inst["instance_id"], host_ref=str(mine), idempotency_key=key()
        ),
    )
    assert pl["instance_id"] == inst["instance_id"]
    assert (
        instances.result(world.tenant(ORG_A), "cora", inst["instance_id"]).data_status
        == "READY"
    )
    # the model leaves production: no longer offered, the saved widget says why, with no figure
    pstore.q("UPDATE pi_forecast_run SET official=false WHERE spec_id=%s", (sid,))
    execute.invalidate()
    assert lid not in {
        d["logical_id"] for d in registry.library(ORG_A, "cora")["definitions"]
    }
    res = instances.result(world.tenant(ORG_A), "cora", inst["instance_id"])
    assert res.data_status == "NOT_READY" and "no approved forecast any more" in (
        res.reason or ""
    )
    assert res.render == {} and res.rows == []
