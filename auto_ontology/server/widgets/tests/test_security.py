"""Security and truthfulness of widget results on PostgreSQL (WL-T05, T06, T07, T08, T11, T12, T13, T22, T25, T26,
T27, T28): tenant walls, BU scope and the cache, sharing, HR, forecasts, cutoff, layout without recompute, the flag."""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from auto_ontology.server.widgets import execute, instances, placements, registry, store
from auto_ontology.server.widgets.schemas import (
    InstanceIn,
    InstancePatch,
    Layout,
    PlacementIn,
    PlacementPatch,
)

from .conftest import ORG_A, ORG_B, ORG_C, dashboard, line_tile

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)


def key() -> str:
    return f"k-{uuid.uuid4().hex[:16]}"


def save(uid: str, lid: str, cfg: dict, tenant: str = ORG_A, **kw) -> dict:
    return instances.create(
        tenant, uid, InstanceIn(logical_id=lid, config=cfg, idempotency_key=key(), **kw)
    )


def preview(world, uid: str, lid: str, cfg: dict, tenant: str = ORG_A):
    _, rev = registry.readable(tenant, uid, lid)
    return execute.evaluate(world.tenant(tenant), uid, lid, rev, cfg)


def test_result_carries_status_value_class_cutoff_versions_and_evidence(world):
    res = preview(world, "ana", "FIN-01", {"kpi": "revenue_period"})
    assert res.data_status in ("READY", "QUALIFIED") and res.rows[0]["value"] == 1000.0
    assert (
        res.value_class == "ACTUAL"
        and res.actuals_cutoff == "2026-10"
        and res.currency == "AED"
    )
    assert {s.name: s.value_class for s in res.series} == {
        "value": "ACTUAL",
        "prev": "APPROVED_BUDGET",
    }
    assert (
        res.metric_versions.get("revenue") == 1
        and res.result_hash
        and res.provenance_tier == "warehouse-seeded"
    )
    assert any(e["kind"] == "legacy_tile" for e in res.evidence_refs)
    trend = preview(world, "ana", "FIN-02", {"view": "revenue_months"})
    assert {s.name: s.value_class for s in trend.series} == {
        "Actual": "ACTUAL",
        "Budget": "APPROVED_BUDGET",
    }


def test_T06_another_organisation_never_reaches_an_instance_or_result(world):
    inst = save("ana", "FIN-01", {"kpi": "revenue_period"})
    for call in (
        lambda: instances.get(ORG_B, "zed", inst["instance_id"]),
        lambda: instances.result(world.tenant(ORG_B), "zed", inst["instance_id"]),
        lambda: instances.patch(
            ORG_B, "zed", inst["instance_id"], InstancePatch(expected_version=1)
        ),
        lambda: instances.share(ORG_B, "zed", inst["instance_id"], "ana"),
    ):
        with pytest.raises(HTTPException) as e:
            call()
        assert e.value.status_code == 404
    assert instances.list_for(ORG_B, "zed")["instances"] == []
    # a definition drafted in one organisation is not visible in the other
    from .test_registry import custom_def

    registry.create_definition(ORG_A, "ana", custom_def("FIN-91"), key())
    assert registry.state(ORG_B, "FIN-91") is None
    with pytest.raises(HTTPException) as e:
        registry.readable(ORG_B, "zed", "FIN-91", 1)
    assert e.value.status_code == 404


def test_T07_bu_reader_cannot_reach_another_unit_and_never_gets_a_wider_cached_result(
    world,
):
    wide = preview(
        world, "ana", "FIN-01", {"kpi": "revenue_period"}
    )  # group scope: cached
    narrow = preview(world, "ben", "FIN-01", {"kpi": "revenue_period"})
    assert (
        narrow.served_from_cache is False
        and narrow.rows[0]["value"] != wide.rows[0]["value"]
    )
    assert narrow.rows[0]["value"] == 400.0  # ben's own (BU1) figures
    again = preview(world, "ana", "FIN-01", {"kpi": "revenue_period"})
    assert again.served_from_cache and again.rows[0]["value"] == 1000.0
    denied = preview(world, "ben", "FIN-01", {"kpi": "revenue_period", "unit": "BU2"})
    assert denied.data_status == "ACCESS_DENIED" and denied.rows == []
    ok = preview(world, "ben", "FIN-01", {"kpi": "revenue_period", "unit": "BU1"})
    assert ok.data_status in ("READY", "QUALIFIED")
    with pytest.raises(HTTPException) as e:
        save("ben", "FIN-01", {"kpi": "revenue_period", "unit": "BU2"})
    assert e.value.status_code == 403
    k1 = execute.cache_key(
        world.tenant(ORG_A),
        "ana",
        "FIN-01",
        registry.published(registry.state(ORG_A, "FIN-01")),
        {"kpi": "revenue_period"},
        {},
    )[1]
    k2 = execute.cache_key(
        world.tenant(ORG_A),
        "ben",
        "FIN-01",
        registry.published(registry.state(ORG_A, "FIN-01")),
        {"kpi": "revenue_period"},
        {},
    )[1]
    assert k1["entitlement"] != k2["entitlement"] and k1["tenant"] == ORG_A


def test_T05_sharing_with_an_unauthorised_person_is_refused_and_not_discoverable(world):
    inst = save("ana", "FIN-01", {"kpi": "revenue_period"})
    with pytest.raises(HTTPException) as e:  # cora has no FP&A role
        instances.share(ORG_A, "ana", inst["instance_id"], "cora")
    assert e.value.status_code == 403
    assert instances.list_for(ORG_A, "cora")["instances"] == []
    with pytest.raises(HTTPException) as e:
        instances.get(ORG_A, "cora", inst["instance_id"])
    assert e.value.status_code == 404
    unit2 = save("ana", "FIN-01", {"kpi": "revenue_period", "unit": "BU2"})
    with pytest.raises(
        HTTPException
    ) as e:  # ben's scope is BU1: a BU2 configuration is not shared with him
        instances.share(ORG_A, "ana", unit2["instance_id"], "ben")
    assert e.value.status_code == 403
    with pytest.raises(HTTPException):  # not a member of the organisation
        instances.share(ORG_A, "ana", inst["instance_id"], "zed")
    # a share never lends the owner's scope: ben reads the shared group widget in his own scope
    instances.share(ORG_A, "ana", inst["instance_id"], "ben")
    assert (
        instances.result(world.tenant(ORG_A), "ben", inst["instance_id"]).rows[0][
            "value"
        ]
        == 400.0
    )
    assert [
        i["instance_id"] for i in instances.list_for(ORG_A, "ben")["instances"]
    ] == [inst["instance_id"]]


def test_T08_hr_detail_is_never_served_by_a_finance_widget(world):
    from auto_ontology.server.fpa import data

    for cfg in ({"view": "positions"}, {"position": "P-1"}, {"salary": "all"}):
        with pytest.raises(
            HTTPException
        ) as e:  # even an HR partner: no finance widget has a position view
            save("hana", "FIN-04", cfg)
        assert e.value.status_code == 422
    with pytest.raises(
        PermissionError
    ):  # the HR entity cannot be read through the general reader
        data.read(ORG_A, "position")
    from .test_registry import custom_def

    d = custom_def("FIN-92").model_dump(mode="json")
    d["required_data_product_refs"] = [{"product_id": "hr.position"}]
    from auto_ontology.server.widgets.schemas import WidgetDefinition

    registry.create_definition(ORG_A, "ana", WidgetDefinition.model_validate(d), key())
    rep = registry.validate(world.tenant(ORG_A), "admin_a", "FIN-92", 1)
    assert (
        not rep["ok"]
        and not next(c for c in rep["checks"] if c["id"] == "hr_restricted")["ok"]
    )
    assert registry.revision(registry.state(ORG_A, "FIN-92"), 1)["status"] == "draft"


def test_T11_no_official_forecast_is_not_ready_never_a_curve(world):
    res = preview(world, "ana", "FIN-02", {"view": "official_forecast"})
    assert res.data_status == "NOT_READY" and res.rows == [] and res.value_class is None
    assert "No approved forecast" in (res.reason or "")
    assert "forecast" not in (res.render or {})


def test_T12_official_model_run_without_released_outlook_is_not_an_official_forecast(
    world, monkeypatch, widget_db
):
    from auto_ontology.server.widgets.providers import forecast

    run = {
        "id": 7,
        "spec_id": 3,
        "spec_name": "Revenue",
        "version_label": "v2",
        "created_at": "2026-11-01",
    }
    monkeypatch.setattr(forecast, "_runs", lambda t: [run])
    res = preview(world, "ana", "FIN-02", {"view": "official_forecast"})
    assert res.data_status == "NOT_READY" and "not an official forecast" in res.reason
    assert res.forecast_run_ref == "pi_forecast_run:7" and res.value_class is None
    # released outlook (W02 G4) present: now an official forecast, history after the close excluded (T13)
    store.q(
        "INSERT INTO fpa_plan (tenant_id, id, kind, fiscal_year, name, status, created_by) VALUES "
        "(%s,'o1','outlook',2026,'FY2026 outlook','published','t')",
        (ORG_A,),
    )
    payload = {
        "name": "Revenue",
        "as_of": "2026-10-31",
        "engine": "lgbm",
        "version": "v2",
        "values": [],
        "history": [
            {"period": "2026-09", "value": 1.0},
            {"period": "2026-11", "value": 2.0},
        ],
    }
    import auto_ontology.server.predict.insights as pi

    monkeypatch.setattr(pi, "forecast_payload", lambda t, s, h: payload)
    execute.invalidate()
    res = preview(world, "ana", "FIN-02", {"view": "official_forecast"})
    assert (
        res.value_class == "OFFICIAL_FORECAST" and res.render["tile_type"] == "forecast"
    )
    assert [h["period"] for h in res.render["forecast"]["history"]] == ["2026-09"]
    assert res.data_status == "QUALIFIED"


def test_T13_months_after_the_cutoff_are_never_actuals(world):
    rows = [
        {"x": f"2026-{m:02d}-01", "series": "Actual", "value": 10.0}
        for m in range(9, 13)
    ]
    world.tiles["actuals-variance"][1] = line_tile("revenue_months", rows)
    res = preview(world, "ana", "FIN-02", {"view": "revenue_months"})
    assert {r["x"][:7] for r in res.rows if r["value_class"] == "ACTUAL"} == {
        "2026-09",
        "2026-10",
    }
    f = next(
        x for x in res.control_status.findings if x["code"] == "ACTUAL_AFTER_CUTOFF"
    )
    assert f["periods"] == ["2026-11", "2026-12"] and res.data_status == "QUALIFIED"


def test_T28_missing_figure_is_not_ready_never_zero(world):
    res = preview(
        world, "ana", "FIN-01", {"kpi": "revenue_fy"}
    )  # planning kpis has no rows (no forecast)
    assert res.data_status == "NOT_READY" and res.rows == [] and res.reason
    sc = preview(world, "ana", "PLAN-03", {})
    assert sc.data_status == "NOT_READY" and sc.reason.startswith(
        "No simulation baseline yet"
    )
    for lid in (
        "FIN-05",
        "PLAN-01",
        "AI-01",
    ):  # definition-only: preview by an editor is typed NOT_READY
        _, rev = registry.readable(ORG_A, "ana", lid, 1)
        assert (
            execute.evaluate(world.tenant(ORG_A), "ana", lid, rev, {}).data_status
            == "NOT_READY"
        )


def test_provider_failure_is_a_typed_error(world):
    world.fail = True
    res = preview(world, "ana", "FIN-04", {})
    assert (
        res.data_status == "ERROR" and res.rows == [] and "RuntimeError" in res.reason
    )


def test_T26_module_off_no_listing_no_preview(world):
    assert registry.library(ORG_C, "gus")["definitions"] == []
    assert registry.library(ORG_C, "gus")["total"] == 0
    with pytest.raises(HTTPException) as e:
        registry.readable(ORG_C, "gus", "FIN-01")
    assert e.value.status_code == 404
    # a member without FP&A permission sees no finance widget, not even its title or count
    lib = registry.library(ORG_A, "cora")
    assert lib["total"] == 0 and lib["categories"] == {}


def test_instance_idempotency_and_version_guard(world):
    k = key()
    a = instances.create(
        ORG_A,
        "ana",
        InstanceIn(logical_id="FIN-01", config={"kpi": "approved"}, idempotency_key=k),
    )
    b = instances.create(
        ORG_A,
        "ana",
        InstanceIn(logical_id="FIN-01", config={"kpi": "approved"}, idempotency_key=k),
    )
    assert a["instance_id"] == b["instance_id"]
    with pytest.raises(HTTPException) as e:
        instances.create(
            ORG_A,
            "ana",
            InstanceIn(
                logical_id="FIN-01", config={"kpi": "available"}, idempotency_key=k
            ),
        )
    assert e.value.status_code == 409
    p = instances.patch(
        ORG_A,
        "ana",
        a["instance_id"],
        InstancePatch(expected_version=1, config={"kpi": "available"}),
    )
    assert p["version"] == 2 and p["saved_config"]["kpi"] == "available"
    with pytest.raises(HTTPException) as e:
        instances.patch(
            ORG_A,
            "ana",
            a["instance_id"],
            InstancePatch(expected_version=1, title="Stale"),
        )
    assert e.value.status_code == 409


def test_T22_T27_layout_changes_never_recompute_and_one_widget_has_one_result(
    world, widget_db
):
    from auto_ontology.server.packs import custom

    t = world.tenant(ORG_A)
    inst = save("ana", "FIN-04", {"view": "ebitda_by_unit"})
    d1, d2 = (
        dashboard(widget_db, ORG_A, "ana", "One"),
        dashboard(widget_db, ORG_A, "ana", "Two"),
    )
    p1 = placements.create(
        t,
        "ana",
        PlacementIn(
            instance_id=inst["instance_id"], host_ref=str(d1), idempotency_key=key()
        ),
    )
    placements.create(
        t,
        "ana",
        PlacementIn(
            instance_id=inst["instance_id"], host_ref=str(d2), idempotency_key=key()
        ),
    )
    before = instances.result(t, "ana", inst["instance_id"])
    calls = len(world.calls)
    moved = placements.patch(
        t,
        "ana",
        p1["placement_id"],
        PlacementPatch(
            expected_version=p1["version"], layout=Layout(x=4, y=0, w=8, h=6)
        ),
    )
    assert (
        moved["layout"] == {"x": 4, "y": 0, "w": 8, "h": 6}
        and moved["version"] == p1["version"] + 1
    )
    assert len(world.calls) == calls, "moving a widget computed nothing"
    with pytest.raises(HTTPException) as e:
        placements.patch(
            t,
            "ana",
            p1["placement_id"],
            PlacementPatch(
                expected_version=p1["version"], layout=Layout(x=0, y=0, w=4, h=6)
            ),
        )
    assert e.value.status_code == 409
    after = instances.result(t, "ana", inst["instance_id"])
    assert after.result_hash == before.result_hash
    # both dashboards render the same instance with the same result and provenance (WL-T27)
    world.calls.clear()
    execute.invalidate()
    tiles = [
        custom._run_widget(t, "ana", tt)
        for tt in (
            {"key": "a", "source": "widget", "instance_id": inst["instance_id"]},
            {"key": "b", "source": "widget", "instance_id": inst["instance_id"]},
        )
    ]
    assert (
        tiles[0]["rows"] == tiles[1]["rows"]
        and tiles[0]["widget"]["result_hash"] == tiles[1]["widget"]["result_hash"]
    )
    # removing the tile through the dashboard route removes its placement
    custom._sync_widgets(t, "ana", d1, {"tiles": []})
    assert (
        placements.list_for(ORG_A, "ana", "user_dashboard", str(d1))["placements"] == []
    )


def test_placement_only_on_your_own_dashboard(world, widget_db):
    t = world.tenant(ORG_A)
    inst = save("ana", "FIN-04", {})
    theirs = dashboard(widget_db, ORG_A, "ben", "Ben's")
    with pytest.raises(HTTPException) as e:
        placements.create(
            t,
            "ana",
            PlacementIn(
                instance_id=inst["instance_id"],
                host_ref=str(theirs),
                idempotency_key=key(),
            ),
        )
    assert e.value.status_code in (403, 404)
    assert store.q("SELECT count(*) AS n FROM widget_placement", one=True)["n"] == 0


def _app(uid: str, tenant_id: str) -> FastAPI:
    from auto_ontology.server.widgets.router import router

    app = FastAPI()

    @app.middleware("http")
    async def scope(
        request: Request, call_next
    ):  # the tenant_scope dependency's result, as the real app sets it
        class S:
            pass

        s = S()
        s.tenant_id, s.user_id = tenant_id, uid
        request.state.tenant_scope = s
        return await call_next(request)

    app.include_router(router, prefix="/api")
    return app


def test_T25_flag_off_answers_404_and_flag_on_serves(world, monkeypatch):
    from auto_ontology.server.widgets import access

    monkeypatch.setenv(access.FLAG, "0")
    c = TestClient(_app("ana", ORG_A))
    assert c.get("/api/widgets/definitions").status_code == 404
    assert (
        c.post("/api/widgets/preview", json={"logical_id": "FIN-01"}).status_code == 404
    )
    from auto_ontology.server.packs import custom

    tile = custom._run_widget(
        world.tenant(ORG_A), "ana", {"key": "a", "source": "widget", "instance_id": "x"}
    )
    assert (
        tile["empty"] == "The widget registry is switched off." and tile["rows"] == []
    )
    monkeypatch.setenv(access.FLAG, "1")
    r = c.get("/api/widgets/definitions")
    assert r.status_code == 200 and {
        d["logical_id"] for d in r.json()["definitions"]
    } == {
        "FIN-01",
        "FIN-02",
        "FIN-03",
        "FIN-04",
        "PLAN-02",
        "PLAN-03",
        "RISK-01",
        "GOV-01",
        # Decision Optimization (spec 02 §9.1)
        "OPT-01",
        "OPT-02",
        "OPT-03",
        "OPT-04",
        "OPT-05",
        "AIOPT-01",
        # Financial Baseline (Step 05 §10)
        "BASE-01",
        "BASE-02",
        "BASE-03",
        # Target Processing (Step 06 §11.2)
        "PLAN-01",
        "PLAN-04",
        # Budget submissions (Step 07 §10.1)
        "PLAN-05",
        "PLAN-08",
        "PLAN-09",
        "CTRL-04",
    }
    # the tenant comes from the authenticated scope: a tenant_id in the body is refused by the contract
    assert (
        c.post(
            "/api/widgets/instances",
            json={"logical_id": "FIN-01", "tenant_id": ORG_B, "idempotency_key": key()},
        ).status_code
        == 422
    )
    assert (
        c.post(
            "/api/widgets/preview",
            json={"logical_id": "FIN-01", "config": {"kpi": "nope"}},
        ).status_code
        == 422
    )
    other = TestClient(_app("zed", ORG_B))
    mine = c.post(
        "/api/widgets/instances",
        json={
            "logical_id": "FIN-01",
            "config": {"kpi": "approved"},
            "idempotency_key": key(),
        },
    ).json()
    assert (
        other.get(f"/api/widgets/instances/{mine['instance_id']}/result").status_code
        == 404
    )


def test_legacy_flag_is_untouched_by_the_registry(world, monkeypatch):
    """FF_LEGACY_FPA_UI keeps deciding the old FP&A dashboards; the registry neither reads nor changes it."""
    from auto_ontology.server.fpa import legacy

    monkeypatch.delenv(legacy.FLAG, raising=False)
    assert legacy.ui_enabled() is False
    src = open(execute.__file__.replace("execute.py", "access.py")).read()
    assert "FF_LEGACY_FPA_UI" not in src


def test_T25_no_curated_dashboards_registry_off_is_the_old_404_on_is_an_empty_catalog(
    world, monkeypatch, widget_db
):
    from auto_ontology.server.packs import custom, dashboards
    from auto_ontology.server.widgets import access

    t = world.tenant(
        ORG_A
    )  # an FP&A organisation while the old FP&A dashboards are off: no curated dashboard
    monkeypatch.setenv(access.FLAG, "0")
    with pytest.raises(HTTPException) as e:
        dashboards.catalog(t, "ana")
    assert e.value.status_code == 404
    with pytest.raises(HTTPException):
        custom.list_mine(t, "ana")
    monkeypatch.setenv(access.FLAG, "1")
    cat = dashboards.catalog(t, "ana")
    assert cat["dashboards"] == [] and cat["widgets_only"] is True
    # a personal dashboard of such an organisation renders its widget tiles
    inst = save("ana", "FIN-01", {"kpi": "revenue_period"})
    d = dashboard(widget_db, ORG_A, "ana")
    placements.create(
        t,
        "ana",
        PlacementIn(
            instance_id=inst["instance_id"], host_ref=str(d), idempotency_key=key()
        ),
    )
    assert [x["id"] for x in custom.list_mine(t, "ana")["dashboards"]] == [d]
    out = custom.render_dashboard(t, "ana", d, "", {})
    w = next(x for x in out["tiles"] if x["source"] == "widget")
    assert (
        w["type"] == "kpis"
        and w["rows"][0]["value"] == 1000.0
        and w["widget"]["data_status"] in ("READY", "QUALIFIED")
    )
    # a colleague opening the same (shared) dashboard reads the widget in their own scope
    with psycopg_conn(widget_db) as c:
        c.execute("UPDATE user_dashboard SET shared=true WHERE id=%s", (d,))
    monkeypatch.setattr("auto_ontology.server.packs.admin.sees", lambda *a, **k: True)
    w2 = next(
        x
        for x in custom.render_dashboard(t, "ben", d, "", {})["tiles"]
        if x["source"] == "widget"
    )
    # deny by default: sharing a dashboard does not share the private instance on it (no borrowed scope either)
    assert w2["empty"] == "This widget is not available to you." and w2["rows"] == []
    instances.share(ORG_A, "ana", inst["instance_id"], "ben")
    execute.invalidate()
    w3 = next(
        x
        for x in custom.render_dashboard(t, "ben", d, "", {})["tiles"]
        if x["source"] == "widget"
    )
    assert (
        w3["rows"][0]["value"] == 400.0
    )  # ben's own BU1 scope, never ana's group figure


def test_scope_options_are_the_readers_own(world):
    ben = TestClient(_app("ben", ORG_A)).get("/api/widgets/scope-options").json()
    # the organisation's approved forecasts come with them (the forecast widget's prediction choice; none here)
    assert ben == {"entities": [], "units": [{"value": "BU1", "label": "Upstream"}], "predictions": []}
    ana = TestClient(_app("ana", ORG_A)).get("/api/widgets/scope-options").json()
    assert [u["value"] for u in ana["units"]] == ["BU1", "BU2"] and ana["entities"][0][
        "value"
    ] == "E1"
    cora = TestClient(_app("cora", ORG_A)).get("/api/widgets/scope-options").json()
    assert cora == {"entities": [], "units": [], "predictions": []}


def psycopg_conn(db: str):
    import psycopg

    from auto_ontology.server import tenancy

    return psycopg.connect(tenancy._dsn(db), autocommit=True)
