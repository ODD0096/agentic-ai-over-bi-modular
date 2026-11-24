"""Retiring the six-stage ``pp_w01_annual_budget`` on an organisation that published it (owner decision 13 Nov 2026),
on a throw-away database only: template retired through Work, its running processes and their open items cancelled,
its workspaces and ProjectSpaces retired, an append-only snapshot — and ``restore`` puts every row back. The
target-setting process ``pp_targets_fy`` and its projects are untouched."""

from __future__ import annotations

import copy

import psycopg
import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import workspaces
from auto_ontology.server.projects import retire_pp_w01 as R
from auto_ontology.server.projects import service
from auto_ontology.server.work import store, templates

from .conftest import key


def _publish_six_stage(t: str) -> str:
    """The removed module file is gone: an organisation's published copy is simulated from the live template's
    shape under the old code (what pr-00018's organisation has)."""
    entry = next(
        e
        for e in templates.module_catalog(["budgeting_fpa"])
        if e["file"] == "PP_targets_fy.yaml"
    )
    d = copy.deepcopy(entry["definition"])
    d.update(
        {
            "id": R.CODE,
            "title": "Annual budget (Planning & Performance)",
            "artifact_kind": "budget_plan",
        }
    )
    row = templates.create_draft(
        t, "admin_q", d, origin="module:budgeting_fpa/PP01_annual_budget.yaml"
    )
    templates.publish(
        t,
        "admin_q",
        row["id"],
        "The six-stage copy as published on 13 Nov.",
        row["draft_rev"],
    )
    return row["id"]


def _project(q: dict, name: str) -> dict:
    b = {
        "template_key": "W01",
        "name": name,
        "fiscal_year": 2027,
        "entity_scope": q["entities"],
        "actuals_cutoff": "2026-10",
        "owners": {"baseline": q["analyst"]},
    }
    p = service.plan(q["tenant"], q["analyst"], b)
    assert p["ready_to_create"], p["blocking_errors"]
    return service.create(
        q["tenant"],
        q["analyst"],
        {
            **b,
            "template_version_id": p["template"]["version_id"],
            "plan_hash": p["plan_hash"],
            "accept_plan": True,
            "idempotency_key": key(),
        },
    )


def test_retire_pp_w01_cancels_retires_snapshots_and_restores_exactly(qarnet):
    t = qarnet["tenant"]
    _publish_six_stage(t)
    # an organisation that started a project on the six-stage copy before the decision
    store.q(
        "UPDATE process_template SET status='retired' WHERE tenant_id=%s AND code='pp_targets_fy'",
        (t,),
    )
    assert workspaces.published(t)["W01"]["code"] == R.CODE
    old = _project(qarnet, "Annual Budget FY2027 (six-stage)")
    store.q(
        "UPDATE process_template SET status='active' WHERE tenant_id=%s AND code='pp_targets_fy'",
        (t,),
    )
    assert (
        workspaces.published(t)["W01"]["code"] == "pp_targets_fy"
    )  # the preferred template wins
    store.q(
        "INSERT INTO work_item (tenant_id, type, title, project_id, human_owner_id, created_by, source_id, "
        "module_id) VALUES (%s,'task','Certify the financial baseline',%s,%s,%s,'test:loose','budgeting_fpa')",
        (t, old["project_id"], qarnet["controller"], qarnet["analyst"]),
    )
    new = _project(qarnet, "Annual budget FY2027 — Set financial targets")

    p = R.plan(t)
    assert [x["code"] for x in p["templates"]] == [R.CODE]
    assert [x["id"] for x in p["running_processes"]] == [old["process_id"]]
    assert {x["id"] for x in p["projects"]} == {old["project_id"]}
    assert {x["process_id"] for x in p["workspaces"]} == {old["process_id"]}
    assert len(p["open_work_items"]) == 2 and all(
        i["project_id"] == old["project_id"] for i in p["open_work_items"]
    )

    with pytest.raises(HTTPException) as e:
        R.retire(t, qarnet["analyst"], "Not an administrator trying.")
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        R.retire(t, "admin_q", "short")
    assert e.value.status_code == 422
    before_items = {i["id"]: i["state"] for i in p["open_work_items"]}

    out = R.retire(
        t,
        "admin_q",
        "Owner decision 13 Nov 2026: three-step target setting replaces it.",
    )
    assert (
        out["retired"]["running_processes"] == 1
        and out["retired"]["open_work_items"] == 2
    )
    assert (
        store.q(
            "SELECT status FROM process_template WHERE tenant_id=%s AND code=%s",
            (t, R.CODE),
            one=True,
        )["status"]
        == "retired"
    )
    assert (
        store.q(
            "SELECT status FROM process_instance WHERE tenant_id=%s AND id=%s",
            (t, old["process_id"]),
            one=True,
        )["status"]
        == "cancelled"
    )
    assert {
        r["state"]
        for r in store.q(
            "SELECT state FROM work_item WHERE tenant_id=%s AND id = ANY(%s)",
            (t, list(before_items)),
        )
    } == {"CANCELED"}
    assert (
        store.q(
            "SELECT status FROM work_project WHERE tenant_id=%s AND id=%s",
            (t, old["project_id"]),
            one=True,
        )["status"]
        == "retired"
    )
    assert (
        store.q(
            "SELECT status FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s",
            (t, old["process_id"]),
            one=True,
        )["status"]
        == "retired"
    )
    # the new target-setting project is untouched; the wizard still offers it; the old copy is offered nowhere
    assert (
        store.q(
            "SELECT status FROM process_instance WHERE tenant_id=%s AND id=%s",
            (t, new["process_id"]),
            one=True,
        )["status"]
        == "running"
    )
    assert (
        store.q(
            "SELECT status FROM work_project WHERE tenant_id=%s AND id=%s",
            (t, new["project_id"]),
            one=True,
        )["status"]
        == "active"
    )
    assert R.CODE not in {x["code"] for x in templates.startable(t, qarnet["analyst"])}
    assert {c["key"]: c for c in service.templates_for(t, qarnet["analyst"])}["W01"][
        "can_start"
    ]
    ev = store.q(
        "SELECT payload FROM work_event WHERE tenant_id=%s AND event_type='pp_w01_retired' ORDER BY id DESC",
        (t,),
        one=True,
    )
    assert (
        ev["payload"]["projects"] == [old["project_id"]]
        and ev["payload"]["replacement"] == "pp_targets_fy"
    )
    assert store.verify_chain(t)["ok"]
    with pytest.raises(psycopg.errors.RaiseException):  # the snapshot is append-only
        store.q("UPDATE fpa_pp_w01_retirement SET reason='x' WHERE tenant_id=%s", (t,))
    assert R.plan(t)["running_processes"] == [] and R.plan(t)["projects"] == []

    back = R.restore(
        t, "admin_q", "Rollback drill on the throw-away database.", out["run_id"]
    )
    assert back["restored"] == out["run_id"]
    assert (
        store.q(
            "SELECT status FROM process_template WHERE tenant_id=%s AND code=%s",
            (t, R.CODE),
            one=True,
        )["status"]
        == "active"
    )
    assert (
        store.q(
            "SELECT status FROM process_instance WHERE tenant_id=%s AND id=%s",
            (t, old["process_id"]),
            one=True,
        )["status"]
        == "running"
    )
    assert {
        r["id"]: r["state"]
        for r in store.q(
            "SELECT id, state FROM work_item WHERE tenant_id=%s AND id = ANY(%s)",
            (t, list(before_items)),
        )
    } == before_items
    assert (
        store.q(
            "SELECT status FROM work_project WHERE tenant_id=%s AND id=%s",
            (t, old["project_id"]),
            one=True,
        )["status"]
        == "active"
    )
    assert (
        store.q(
            "SELECT status FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s",
            (t, old["process_id"]),
            one=True,
        )["status"]
        != "retired"
    )
    assert (
        workspaces.published(t)["W01"]["code"] == "pp_targets_fy"
    )  # restored, still not preferred


def test_retire_pp_w01_on_an_organisation_without_it_changes_nothing(qarnet):
    t = qarnet["tenant"]
    p = R.plan(t)
    assert all(
        p[k] == []
        for k in (
            "templates",
            "running_processes",
            "open_work_items",
            "workspaces",
            "projects",
        )
    )
    out = R.retire(t, "admin_q", "Nothing to retire on this organisation.")
    assert set(out["retired"].values()) == {0}
    with pytest.raises(HTTPException) as e:
        R.restore(t, "admin_q", "Restore without a run id.", "retire-ppw01-none")
    assert e.value.status_code == 404


def test_cli_plan_prints_ids(qarnet, capsys):
    R.main(["plan", qarnet["tenant"]])
    out = capsys.readouterr().out
    assert '"template_code": "pp_w01_annual_budget"' in out
    R.main([])
    assert "retire_pp_w01 plan" in capsys.readouterr().out
