"""The AI Cockpit's Prioritization column as a widget list (work/widgets.py): the default is the column's earlier
order filtered by the organisation's modules; only an administrator of that organisation changes it; unknown ids and
widgets of a module the organisation lacks are refused; the Home overview returns the stored order.

The list is stored in the real ``tenant_setup`` table (created by ``tenancy.ensure`` in the throw-away database).
"""

from __future__ import annotations

import dataclasses

import psycopg
import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.packs import admin
from auto_ontology.server.work import home, router, widgets

from .conftest import ORG_A, ORG_B

REASON = "Owner wants FP&A first"


@pytest.fixture
def setup(world, monkeypatch):
    monkeypatch.setattr(tenancy, "_ready", False)
    monkeypatch.setattr(tenancy, "_app_users", lambda: [])
    monkeypatch.setattr(admin, "_ready", set())
    tenancy.ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
        for t in (ORG_A, ORG_B):
            c.execute("INSERT INTO tenant (tenant_id, config) VALUES (%s, '{}') ON CONFLICT DO NOTHING", (t,))
        c.execute("DELETE FROM tenant_setup WHERE tenant_id = ANY(%s)", ([ORG_A, ORG_B],))
    return world


@pytest.fixture
def fpa_org(setup, monkeypatch):
    """Org A uses Budgeting & FP&A too."""
    real = tenancy._load

    def load(t):
        x = real(t)
        return dataclasses.replace(x, modules=(*x.modules, widgets.FPA)) if t == ORG_A and x else x

    monkeypatch.setattr(tenancy, "_load", load)


def test_the_default_is_the_earlier_order_filtered_by_modules(setup):
    # org A does not use FP&A: no FP&A widget is offered or shown
    assert widgets.resolved(ORG_A) == ["decisions_waiting"]  # open work by module: off by default (20 Nov 2026)
    v = widgets.view(ORG_A, "admin_a")
    assert v["is_default"] and all(w["requires"] is None for w in v["catalogue"])


def test_with_fpa_the_default_keeps_todays_column(fpa_org):
    assert widgets.resolved(ORG_A) == ["decisions_waiting", "fpa_material_variances", "fpa_submissions_outstanding",
                                       "fpa_open_variances"]
    # the head queue is offered, not shown until added
    assert "fpa_head_queue" in {w["id"] for w in widgets.view(ORG_A, "admin_a")["catalogue"]}


def test_only_an_administrator_of_that_organisation_manages_it(setup):
    for uid in ("ana", "admin_b"):  # a member who is not an administrator; another organisation's administrator
        with pytest.raises(HTTPException) as e:
            widgets.view(ORG_A, uid)
        assert e.value.status_code == 403
        with pytest.raises(HTTPException) as e:
            widgets.save(ORG_A, uid, ["open_work_by_module"], REASON)
        assert e.value.status_code == 403
    assert widgets.resolved(ORG_A) == ["decisions_waiting"]  # open work by module: off by default (20 Nov 2026)


def test_put_validates_ids_and_modules(setup):
    for ids in (["open_work_by_module", "made_up"], ["fpa_open_variances"], ["open_work_by_module", "open_work_by_module"]):
        with pytest.raises(HTTPException) as e:
            widgets.save(ORG_A, "admin_a", ids, REASON)
        assert e.value.status_code == 400
    with pytest.raises(HTTPException) as e:  # a reason is required, as for every Admin change
        widgets.save(ORG_A, "admin_a", ["open_work_by_module"], "")
    assert e.value.status_code == 422
    assert widgets.view(ORG_A, "admin_a")["is_default"]


def test_the_overview_returns_the_stored_order_and_it_is_audited(fpa_org):
    ids = ["fpa_open_variances", "open_work_by_module", "decisions_waiting", "fpa_head_queue"]
    v = widgets.save(ORG_A, "admin_a", ids, REASON)
    assert v["widgets"] == ids and not v["is_default"]
    assert home.overview(ORG_A, "ana")["prioritization_widgets"] == ids
    # the other organisation keeps its default
    assert widgets.resolved(ORG_B) == widgets.default_list(("operations",))
    with admin._conn() as c:
        row = c.execute("SELECT actor, action, detail, reason FROM org_admin_audit WHERE tenant_id=%s "
                        "ORDER BY id DESC LIMIT 1", (ORG_A,)).fetchone()
    assert (row["actor"], row["action"], row["reason"]) == ("admin_a", "home_widgets_changed", REASON)
    assert row["detail"]["after"] == ids
    # an empty column is a choice too, and stays empty
    assert widgets.save(ORG_A, "admin_a", [], REASON)["widgets"] == []
    assert home.overview(ORG_A, "ana")["prioritization_widgets"] == []


def test_a_dropped_module_hides_its_stored_widgets(fpa_org, monkeypatch):
    widgets.save(ORG_A, "admin_a", ["fpa_open_variances", "open_work_by_module"], REASON)
    monkeypatch.setattr(tenancy, "_load", lambda t: None)  # the organisation no longer has the FP&A module
    assert widgets.resolved(ORG_A) == ["open_work_by_module"]


def test_the_admin_routes_exist():
    paths = {(r.path, m) for r in router.router.routes for m in getattr(r, "methods", ())}
    assert ("/admin/home-widgets", "GET") in paths and ("/admin/home-widgets", "PUT") in paths


# ----------------------------------------------------------------------------------------------- a person's own list
def test_a_person_follows_the_organisation_until_they_save_their_own(setup):
    with widgets.store.tx() as cur:
        cur.execute("DELETE FROM work_user_home_widgets WHERE tenant_id=%s", (ORG_A,))
    v = widgets.my_view(ORG_A, "member_a")
    assert v["follows_organisation"] and v["widgets"] == widgets.resolved(ORG_A)
    v = widgets.my_save(ORG_A, "member_a", ["open_work_by_module", "decisions_waiting"])
    assert not v["follows_organisation"] and v["widgets"] == ["open_work_by_module", "decisions_waiting"]
    assert widgets.for_person(ORG_A, "member_a") == ["open_work_by_module", "decisions_waiting"]
    # someone else still follows the organisation
    assert widgets.for_person(ORG_A, "admin_a") == widgets.resolved(ORG_A)
    v = widgets.my_reset(ORG_A, "member_a")
    assert v["follows_organisation"] and v["widgets"] == widgets.resolved(ORG_A)


def test_a_personal_list_is_checked_like_the_organisations(setup):
    for bad in (["nope"], ["fpa_open_variances"], ["open_work_by_module", "open_work_by_module"]):
        with pytest.raises(HTTPException) as e:
            widgets.my_save(ORG_A, "member_a", bad)
        assert e.value.status_code == 400


# ----------------------------------------------------------------------------------------------- the widget library
def test_the_admin_switches_widgets_off_and_nobody_sees_or_picks_them(setup):
    with widgets.store.tx() as cur:
        cur.execute("DELETE FROM work_widget_library WHERE tenant_id=%s", (ORG_A,))
        cur.execute("DELETE FROM work_user_home_widgets WHERE tenant_id=%s", (ORG_A,))
    widgets.my_save(ORG_A, "member_a", ["open_work_by_module", "decisions_waiting"])
    v = widgets.library_save(ORG_A, "admin_a", ["open_work_by_module"], REASON)
    assert {w["id"]: w["on"] for w in v["catalogue"]}["open_work_by_module"] is False
    assert "open_work_by_module" not in widgets.resolved(ORG_A)
    assert widgets.for_person(ORG_A, "member_a") == ["decisions_waiting"]
    assert "open_work_by_module" not in {w["id"] for w in widgets.my_view(ORG_A, "member_a")["catalogue"]}
    with pytest.raises(HTTPException) as e:
        widgets.my_save(ORG_A, "member_a", ["open_work_by_module"])
    assert e.value.status_code == 400
    # switched on again, the person's own list shows it again
    widgets.library_save(ORG_A, "admin_a", [], REASON)
    assert widgets.for_person(ORG_A, "member_a") == ["open_work_by_module", "decisions_waiting"]


def test_only_the_organisations_admin_switches_widgets(setup):
    for who in ("member_a", "admin_b"):
        with pytest.raises(HTTPException) as e:
            widgets.library_save(ORG_A, who, ["open_work_by_module"], REASON)
        assert e.value.status_code == 403


# ----------------------------------------------------------------------------------------------- approved forecasts
@pytest.fixture
def approved_forecasts(setup, monkeypatch):
    """Org A has one approved forecast (prediction 5); org B none. Stand-ins for predict/approved.py."""
    from auto_ontology.server.predict import approved

    state = {ORG_A: [{"spec_id": 5, "prediction": "Brent revenue"}]}
    monkeypatch.setattr(approved, "safe_latest", lambda t: list(state.get(t, [])))

    def card(t, sid):
        if not any(r["spec_id"] == sid for r in state.get(t, [])):
            return None
        return {"spec_id": sid, "name": "Brent revenue", "unit": "USD m", "run_id": 9, "version": "v3",
                "as_of": "2026-10-31", "approved_by": "Approver One",
                "next": {"date": "2026-11-01", "value": 10.0, "lo80": 9.0, "hi80": 11.0},
                "last": {"date": "2027-01-01", "value": 12.0, "lo80": 10.0, "hi80": 14.0}, "months": 3,
                "source": "approved_forecasts:run 9"}

    monkeypatch.setattr(approved, "card", card)
    with widgets.store.tx() as cur:
        cur.execute("DELETE FROM work_widget_library WHERE tenant_id=%s", (ORG_A,))
        cur.execute("DELETE FROM work_user_home_widgets WHERE tenant_id=%s", (ORG_A,))
    return state


def test_an_approved_forecast_is_offered_saved_and_shown(approved_forecasts):
    cat = {w["id"]: w for w in widgets.my_view(ORG_A, "ana")["catalogue"]}
    assert cat["forecast:5"]["kind"] == "forecast" and cat["forecast:5"]["spec_id"] == 5
    assert "forecast:5" in {w["id"] for w in widgets.view(ORG_A, "admin_a")["catalogue"]}
    # not offered by default, and never to another organisation
    assert "forecast:5" not in widgets.resolved(ORG_A)
    assert not any(widgets.is_forecast(w["id"]) for w in widgets.view(ORG_B, "admin_b")["catalogue"])
    v = widgets.my_save(ORG_A, "ana", ["forecast:5", "open_work_by_module"])
    assert v["widgets"] == ["forecast:5", "open_work_by_module"]
    ov = home.overview(ORG_A, "ana")
    assert ov["prioritization_widgets"] == ["forecast:5", "open_work_by_module"]
    c = ov["prioritization_forecasts"]["forecast:5"]
    assert (c["next"]["value"], c["next"]["lo80"], c["next"]["hi80"], c["unit"]) == (10.0, 9.0, 11.0, "USD m")
    # the organisation's list takes it too
    assert widgets.save(ORG_A, "admin_a", ["forecast:5"], REASON)["widgets"] == ["forecast:5"]


def test_an_unapproved_forecast_is_refused_and_leaves_the_column(approved_forecasts):
    for bad in (["forecast:6"], ["forecast:abc"], ["forecast:5", "forecast:5"]):
        with pytest.raises(HTTPException) as e:
            widgets.my_save(ORG_A, "ana", bad)
        assert e.value.status_code == 400
    with pytest.raises(HTTPException) as e:  # another organisation's forecast
        widgets.my_save(ORG_B, "member_b", ["forecast:5"])
    assert e.value.status_code == 400
    widgets.my_save(ORG_A, "ana", ["forecast:5", "open_work_by_module"])
    approved_forecasts[ORG_A] = []  # the approval ends
    assert widgets.for_person(ORG_A, "ana") == ["open_work_by_module"]
    assert home.overview(ORG_A, "ana")["prioritization_forecasts"] == {}


def test_the_admin_switches_a_forecast_widget_off(approved_forecasts):
    widgets.my_save(ORG_A, "ana", ["forecast:5", "open_work_by_module"])
    v = widgets.library_save(ORG_A, "admin_a", ["forecast:5"], REASON)
    assert {w["id"]: w["on"] for w in v["catalogue"]}["forecast:5"] is False
    assert widgets.for_person(ORG_A, "ana") == ["open_work_by_module"]
    assert "forecast:5" not in {w["id"] for w in widgets.my_view(ORG_A, "ana")["catalogue"]}
    with pytest.raises(HTTPException) as e:
        widgets.my_save(ORG_A, "ana", ["forecast:5"])
    assert e.value.status_code == 400
    widgets.library_save(ORG_A, "admin_a", [], REASON)
    assert widgets.for_person(ORG_A, "ana") == ["forecast:5", "open_work_by_module"]
