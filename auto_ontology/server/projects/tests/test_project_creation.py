"""Step 04 — project creation and work assignment, W01 Annual Budget FY2027 for Qarnet Energy Group.

Real runs on PostgreSQL (throw-away database) against the Qarnet demo warehouse: the store, its triggers and hash
chain, the transactions, the Work runtime and the FP&A writer are the real ones. Test ids name the review rows
(S04-R4-xx) and the spec's cases (P4-Txx) they prove.
"""

from __future__ import annotations

import threading

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from auto_ontology.server.fpa import data, eligibility, scope as sc, workspaces
from auto_ontology.server.projects import readiness, service
from auto_ontology.server.work import (
    permissions,
    prework,
    runtime,
    store,
    templates,
)
from auto_ontology.server.work.tests.conftest import run_worker

from .conftest import key

QRN = "qarnet_energy_group"


def body(q: dict, **kw) -> dict:
    return {
        "template_key": "W01",
        "name": "Annual Budget FY2027",
        "fiscal_year": 2027,
        "entity_scope": q["entities"],
        "actuals_cutoff": "2026-10",
        **kw,
    }


def create_body(p: dict, b: dict, **kw) -> dict:
    return {
        **b,
        "template_version_id": p["template"]["version_id"],
        "plan_hash": p["plan_hash"],
        "accept_plan": True,
        "idempotency_key": key(),
        **kw,
    }


def counts(t: str) -> dict[str, int]:
    return {
        tb: store.q(
            f"SELECT count(*) AS n FROM {tb} WHERE tenant_id=%s", (t,), one=True
        )["n"]  # noqa: S608
        for tb in (
            "work_project",
            "process_instance",
            "fpa_workspace",
            "work_project_request",
            "work_item",
            "fpa_plan",
        )
    }


def code(exc: pytest.ExceptionInfo) -> str:
    d = exc.value.detail
    return d.get("code") if isinstance(d, dict) else str(d)


def second_analyst(q: dict) -> str:
    """A second FP&A analyst with scope on everything (the strategy analyst, given the role by an administrator)."""
    u = q["ids"]["noura.aldhaheri@qarnet.example"]
    permissions.grant(
        q["tenant"], "admin_q", u, "fpa_analyst", True, "Second analyst for the test"
    )
    return u


# ----------------------------------------------------------------------------------------------- screen 1


def test_p4t01_catalogue_reads_only_and_says_why_not(qarnet):
    t = qarnet["tenant"]
    before = counts(t)
    cat = {c["key"]: c for c in service.templates_for(t, qarnet["analyst"])}
    # Step 06 owner decision (13 Nov 2026): the annual budget cycle opens with the 3-step target-setting process
    assert cat["W01"]["can_start"] and cat["W01"]["stage_count"] == 3
    assert [g for g in cat["W01"]["gates"]] == ["G1"]
    assert [g["stage"] for g in cat["W01"]["stages"]] == [
        "Analyze performance & baseline",
        "Define financial targets",
        "Review & approve targets",
    ]
    assert (
        "W02" not in cat
    )  # the legacy fpa_w02 template is retired; no P&P W02 exists yet
    p = service.plan(t, qarnet["analyst"], body(qarnet))
    assert (
        p["template"]["code"] == "pp_targets_fy"
    )  # never the retired fpa_w01_annual_budget nor the removed six-stage copy
    bo = {c["key"]: c for c in service.templates_for(t, qarnet["bu_owner"])}
    assert (
        bo["W01"]["code"] == "NOT_AUTHORIZED"
    )  # a budget owner may not start an annual budget
    assert (
        service.templates_for("org_alpha", "ana") == []
    )  # module off for that organisation
    assert counts(t) == before  # choosing a template writes nothing


def test_p4t02_unauthorised_creator_gets_403_and_nothing_is_written(qarnet):
    t = qarnet["tenant"]
    before = counts(t)
    for who in (qarnet["steward"], "outsider"):
        with pytest.raises(HTTPException) as e:
            service.plan(t, who, body(qarnet))
        assert e.value.status_code == 403
        with pytest.raises(HTTPException) as e:
            service.create(
                t,
                who,
                {
                    **body(qarnet),
                    "template_version_id": "x",
                    "idempotency_key": key(),
                    "accept_plan": True,
                },
            )
        assert e.value.status_code == 403
    assert counts(t) == before


# ----------------------------------------------------------------------------------------------- S04-R4-01 scope


def test_r4_01_exact_scope_unit_grant_never_covers_entity_steps(qarnet):
    """P4-T03/T04: a business-unit grant inside an entity does not cover an entity-wide step; partial entity grants
    do not cover a multi-entity project."""
    t, h = qarnet["tenant"], qarnet["hierarchy"]
    bo = qarnet["bu_owner"]
    s_bo = sc.of(t, bo)
    unit_entity = h["bus"][sorted(s_bo.bus)[0]]["entity_id"]
    ok, why = eligibility.covers(
        s_bo, {"level": "entity", "entities": [unit_entity]}, h
    )
    assert (
        not ok and "business-unit" in why
    )  # the old _covers said yes here (any overlap)
    assert not workspaces._covers(t, bo, [unit_entity], h)
    two = qarnet["entities"][:2]
    part = sc.Scope(t, "x", set(), set(), entities={two[0]})
    assert not eligibility.covers(part, {"level": "entity", "entities": two}, h)[0]
    assert eligibility.covers(
        sc.Scope(t, "x", set(), set(), entities=set(two)),
        {"level": "entity", "entities": two},
        h,
    )[0]
    assert eligibility.covers(s_bo, {"level": "bu", "bus": sorted(s_bo.bus)}, h)[
        0
    ]  # their own unit: yes
    # give the unit owner the analyst role: still not eligible for any W01 step, and naming them is a scope conflict
    permissions.grant(t, "admin_q", bo, "fpa_analyst", True, "Unit owner made analyst")
    p = service.plan(t, qarnet["head"], body(qarnet, owners={"baseline": bo}))
    st = next(x for g in p["stages"] for x in g["steps"] if x["key"] == "baseline")
    assert bo not in [c["user_id"] for c in st["candidates"]]
    assert any(
        i["user_id"] == bo and "data scope" in i["why"] for i in st["ineligible"]
    )
    assert st["conflict"]["code"] == "SCOPE" and not p["ready_to_create"]
    before = counts(t)
    with pytest.raises(HTTPException) as e:
        service.create(
            t, qarnet["head"], create_body(p, body(qarnet, owners={"baseline": bo}))
        )
    assert e.value.status_code == 409 and code(e) == "SCOPE_CHANGED"
    assert counts(t) == before
    # and a unit owner with the analyst role cannot START a multi-entity budget either
    bp = service.plan(t, bo, body(qarnet))
    assert any("outside your FP&A scope" in b["message"] for b in bp["blocking_errors"])


def test_r4_01_p4t12_scope_revoked_between_plan_and_create_blocks_create(qarnet):
    t = qarnet["tenant"]
    a2 = second_analyst(qarnet)
    b = body(qarnet, owners={"baseline": a2})
    p = service.plan(t, qarnet["head"], b)
    assert p["ready_to_create"], p["blocking_errors"]
    sc.grant(t, "admin_q", a2, "all", "*", False, "Scope withdrawn after planning")
    before = counts(t)
    with pytest.raises(HTTPException) as e:
        service.create(t, qarnet["head"], create_body(p, b))
    assert (e.value.status_code, code(e)) == (409, "SCOPE_CHANGED")
    assert counts(t) == before


def test_r4_01_p4t11_role_revoked_between_plan_and_create_blocks_create(qarnet):
    t = qarnet["tenant"]
    a2 = second_analyst(qarnet)
    b = body(qarnet, owners={"baseline": a2})
    p = service.plan(t, qarnet["head"], b)
    permissions.grant(
        t, "admin_q", a2, "fpa_analyst", False, "Role withdrawn after planning"
    )
    before = counts(t)
    with pytest.raises(HTTPException) as e:
        service.create(t, qarnet["head"], create_body(p, b))
    assert (e.value.status_code, code(e)) == (422, "INVALID_ASSIGNMENT")
    assert counts(t) == before


def _through_baseline(t: str, q: dict, project_id: str, pid: str, monkeypatch) -> None:
    """Stage 1 of the target-setting process: the baseline prepared, certified and accepted (Step 05), then the
    analyst's form submitted — the system validation opens "Define financial targets"."""
    from auto_ontology.server.targets.tests.conftest import (
        accept_baseline,
        stub_review,
        submit_baseline_step,
    )

    stub_review(monkeypatch)
    accept_baseline(q, project_id)
    submit_baseline_step(q, pid)


def _through_g1(t: str, q: dict, project_id: str, pid: str, monkeypatch) -> None:
    """All three steps: baseline accepted, the exact target revision submitted, G1 approved by the Head of FP&A with
    its hash and acknowledgements, the post-gate review passed."""
    from auto_ontology.server.targets.tests import test_targets_flow as F
    from auto_ontology.server.targets.tests.conftest import item_at

    _through_baseline(t, q, project_id, pid, monkeypatch)
    tp = {**q, "project": project_id, "process": pid}
    pkg = F.ready(tp, F.open_pkg(tp)["package_id"])
    F.submit(tp, pkg)
    F.approve(tp, item_at(t, pid, "approve"), pkg["content_hash"])
    run_worker()


@pytest.mark.parametrize("revoke", ["role", "scope"])
def test_r4_01_r4_09_p4t11_revoked_before_activation_blocks_the_step(
    qarnet, monkeypatch, revoke
):
    """The planned owner of a later step loses the role (or the scope) after creation: when the step activates it is
    BLOCKED with the reason and an audited event — never silently handed to someone else."""
    t = qarnet["tenant"]
    a2 = second_analyst(qarnet)
    b = body(qarnet, owners={"baseline": qarnet["analyst"], "define": a2})
    p = service.plan(t, qarnet["analyst"], b)
    out = service.create(t, qarnet["analyst"], create_body(p, b))
    if revoke == "role":
        permissions.grant(
            t, "admin_q", a2, "fpa_analyst", False, "Moved to another team"
        )
    else:
        sc.grant(t, "admin_q", a2, "all", "*", False, "Scope withdrawn")
    _through_baseline(t, qarnet, out["project_id"], out["process_id"], monkeypatch)
    it = store.q(
        """SELECT w.* FROM work_item w JOIN process_step_instance s ON s.id=w.step_instance_id
                     WHERE w.tenant_id=%s AND w.process_id=%s AND s.step_key='define'""",
        (t, out["process_id"]),
        one=True,
    )
    assert it is not None, "the define step was not activated"
    assert it["state"] == "BLOCKED" and it["human_owner_id"] is None
    assert "planned for this step" in it["blocked_reason"]
    ev = store.q(
        "SELECT * FROM work_event WHERE tenant_id=%s AND event_type='assignment_revalidation_failed' "
        "AND work_item_id=%s",
        (t, it["id"]),
        one=True,
    )
    assert ev and ev["payload"]["planned_owner"] == a2
    ppl = service.people(t, qarnet["analyst"], out["project_id"])
    col = next(s for s in ppl["steps"] if s["key"] == "define")
    assert (
        col["eligible_now"]["eligible"] is False and col["items"][0]["blocked_reason"]
    )


def test_r4_01_role_queue_is_narrowed_to_exact_scope(qarnet):
    """A step without a planned owner goes to the role queue — only of people whose scope covers it exactly."""
    t = qarnet["tenant"]
    bo = qarnet["bu_owner"]
    permissions.grant(t, "admin_q", bo, "fpa_analyst", True, "Unit owner made analyst")
    a2 = second_analyst(qarnet)
    out = service.create(
        t,
        qarnet["head"],
        create_body(service.plan(t, qarnet["head"], body(qarnet)), body(qarnet)),
    )
    it = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND process_id=%s",
        (t, out["process_id"]),
        one=True,
    )
    assert it["human_owner_id"] is None and it["assignee_role"] == "fpa_analyst"
    ev = store.q(
        "SELECT payload FROM work_event WHERE tenant_id=%s AND event_type='task_created' AND work_item_id=%s",
        (t, it["id"]),
        one=True,
    )
    assert set(ev["payload"]["queue"]) == {
        qarnet["analyst"],
        a2,
    }  # the unit owner is not in the queue


def test_r4_09_evidence_is_not_read_for_an_owner_who_lost_scope(qarnet):
    t = qarnet["tenant"]
    b = body(qarnet, owners={"baseline": qarnet["analyst"]})
    p = service.plan(t, qarnet["analyst"], b)
    out = service.create(t, qarnet["analyst"], create_body(p, b))
    it = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND process_id=%s",
        (t, out["process_id"]),
        one=True,
    )
    assert it["human_owner_id"] == qarnet["analyst"]
    sc.grant(t, "admin_q", qarnet["analyst"], "all", "*", False, "Scope withdrawn")
    r = prework.request(t, qarnet["analyst"], it["id"])
    prework.run(t, r["run"]["id"])
    run = store.q(
        "SELECT * FROM agent_work_run WHERE tenant_id=%s AND id=%s",
        (t, r["run"]["id"]),
        one=True,
    )
    assert run["run_state"] == "FAILED" and "nothing was read" in run["error"]
    assert not store.q(
        "SELECT 1 FROM evidence_reference WHERE tenant_id=%s AND subject_id=%s",
        (t, it["id"]),
    )
    v = prework.package_view(
        t, qarnet["analyst"], it["id"]
    )  # the viewer's scope is re-checked at read
    assert v["package"] is None and "Evidence hidden" in v["scope_denied"]
    assert prework.package_view(t, qarnet["head"], it["id"]).get("scope_denied") is None


# ----------------------------------------------------------------------------------------------- S04-R4-02 / R4-15


def test_r4_02_r4_15_p4t42_readiness_is_never_falsely_green(qarnet, monkeypatch):
    t = qarnet["tenant"]
    p = service.plan(t, qarnet["analyst"], body(qarnet))
    states = {i["data_need"]: i["state"] for i in p["readiness"]["items"]}
    assert set(states) == {
        "legal_entity",
        "business_unit",
        "cost_center",
        "gl_account",
        "pl_actual",
        "fiscal_period",
    }
    assert set(states.values()) == {
        "NOT_VERIFIED"
    }  # rows present, nothing certified: never VERIFIED_READY
    assert {b["id"] for b in p["readiness"]["badges"]} == {
        "warehouse_seeded",
        "outlook_missing",
    }
    assert (
        p["readiness"]["start"]["allowed"]
        and p["readiness"]["start"]["data_review_required"]
    )
    cert = p["readiness"]["certification"]
    assert cert["state"] == "BLOCKED" and set(cert["blocks"]) == {
        "baseline_signoff",
        "target_approval",
    }
    for action in (
        "baseline_signoff",
        "target_approval",
    ):  # R4-03: the blocking contract for official actions
        with pytest.raises(HTTPException) as e:
            readiness.require_certified(t, action)
        assert (e.value.status_code, code(e)) == (422, "NOT_CERTIFIED")
    out = service.create(t, qarnet["analyst"], create_body(p, body(qarnet)))
    assert out["data_review_required"]
    sp = service.space(t, qarnet["analyst"], out["project_id"])
    assert sp["data_review_required"] and sp["certification"]["state"] == "BLOCKED"
    # the production path: NOT_VERIFIED blocks initiation too, explicitly
    monkeypatch.setenv(readiness.START_POLICY_FLAG, "1")
    strict = service.plan(t, qarnet["analyst"], body(qarnet))
    assert not strict["ready_to_create"] and any(
        b["kind"] == "data" for b in strict["blocking_errors"]
    )
    with pytest.raises(HTTPException) as e:
        service.create(t, qarnet["analyst"], create_body(strict, body(qarnet)))
    assert (e.value.status_code, code(e)) == (422, "DATA_NOT_READY")


def test_r4_02_p4t06_missing_rows_stale_report_and_no_report(qarnet, monkeypatch):
    t = qarnet["tenant"]
    real = data.read
    monkeypatch.setattr(
        data,
        "read",
        lambda tid, e, **kw: [] if e == "pl_actual" else real(tid, e, **kw),
    )
    r = readiness.assess(t, ["pl_actual", "legal_entity"], "2026-10")
    assert {i["data_need"]: i["state"] for i in r["items"]}[
        "pl_actual"
    ] == "MISSING" and not r["start"]["allowed"]
    monkeypatch.setattr(data, "read", real)
    ev = readiness.evidence(t)
    monkeypatch.setattr(readiness, "evidence", lambda tid: {**ev, "cutoff": "2026-09"})
    assert {
        i["state"] for i in readiness.assess(t, ["pl_actual"], "2026-10")["items"]
    } == {"STALE"}
    monkeypatch.setattr(readiness, "evidence", lambda tid: None)
    r = readiness.assess(t, ["pl_actual"], "2026-10")
    assert {i["state"] for i in r["items"]} == {
        "NOT_VERIFIED"
    } and readiness.certification(t)["state"] == "BLOCKED"
    monkeypatch.setattr(
        readiness,
        "evidence",
        lambda tid: {
            **ev,
            "checks": [
                {**c, "outcome": "FAILED"} if c["id"] == "DQ-08" else c
                for c in ev["checks"]
            ],
        },
    )
    assert {
        i["state"] for i in readiness.assess(t, ["pl_actual"], "2026-10")["items"]
    } == {"BLOCKED"}


def test_p4t05_open_month_cutoff_is_rejected(qarnet):
    p = service.plan(
        qarnet["tenant"], qarnet["analyst"], body(qarnet, actuals_cutoff="2026-11")
    )
    assert not p["ready_to_create"] and any(
        "not a closed month" in b["message"] for b in p["blocking_errors"]
    )


# ----------------------------------------------------------------------------------------------- S04-R4-05 idempotency


def test_r4_05_p4t16_p4t17_p4t18_idempotency(qarnet):
    t = qarnet["tenant"]
    b = body(qarnet)
    p = service.plan(t, qarnet["analyst"], b)
    cb = create_body(p, b)
    a = service.create(t, qarnet["analyst"], cb)
    again = service.create(t, qarnet["analyst"], dict(cb))
    assert again["replayed"] and (
        again["project_id"],
        again["process_id"],
        again["workspace_id"],
    ) == (a["project_id"], a["process_id"], a["workspace_id"])
    before = counts(t)
    with pytest.raises(
        HTTPException
    ) as e:  # same key, different body: refused, nothing written
        service.create(
            t, qarnet["analyst"], {**cb, "name": "Annual Budget FY2027 (changed)"}
        )
    assert (e.value.status_code, code(e)) == (
        409,
        "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_BODY",
    )
    with pytest.raises(HTTPException) as e:  # same key from another person: refused too
        service.create(t, qarnet["head"], dict(cb))
    assert e.value.status_code == 409
    assert counts(t) == before
    row = store.q(
        "SELECT * FROM work_project_request WHERE tenant_id=%s AND idempotency_key=%s",
        (t, cb["idempotency_key"]),
        one=True,
    )
    assert (
        row["request_hash"] == a["request_hash"]
        and row["project_id"] == a["project_id"]
    )
    with pytest.raises(
        Exception
    ):  # the request record is append-only  # noqa: B017,PT011
        store.q(
            "UPDATE work_project_request SET request_hash='x' WHERE tenant_id=%s", (t,)
        )
    # the legacy FP&A facade got the same rule
    s = sc.of(t, qarnet["analyst"])
    lk = key()
    workspaces.create(t, s, {**b, "idempotency_key": lk})
    with pytest.raises(HTTPException) as e:
        workspaces.create(t, s, {**b, "name": "Something else", "idempotency_key": lk})
    assert code(e) == "IDEMPOTENCY_KEY_REUSED_WITH_DIFFERENT_BODY"


def test_r4_05_p4t16_double_click_creates_once(qarnet):
    t = qarnet["tenant"]
    b = body(qarnet)
    cb = create_body(service.plan(t, qarnet["analyst"], b), b)
    before = counts(t)
    res: list = []

    def go() -> None:
        try:
            res.append(service.create(t, qarnet["analyst"], dict(cb)))
        except Exception as exc:  # noqa: BLE001
            res.append(exc)

    th = [threading.Thread(target=go) for _ in range(3)]
    for x in th:
        x.start()
    for x in th:
        x.join()
    assert all(isinstance(r, dict) for r in res), res
    assert (
        len({r["project_id"] for r in res}) == 1
        and sum(not r["replayed"] for r in res) == 1
    )
    after = counts(t)
    assert (
        after["work_project"] - before["work_project"] == 1
        and after["fpa_workspace"] - before["fpa_workspace"] == 1
    )


def test_p4t19_a_failed_create_writes_nothing(qarnet, monkeypatch):
    t = qarnet["tenant"]
    b = body(qarnet)
    cb = create_body(service.plan(t, qarnet["analyst"], b), b)
    before = counts(t)
    ev_before = store.q(
        "SELECT count(*) AS n FROM work_event WHERE tenant_id=%s", (t,), one=True
    )["n"]

    def boom(*a, **k):
        raise RuntimeError("runtime down")

    monkeypatch.setattr(runtime, "begin", boom)
    with pytest.raises(RuntimeError):
        service.create(t, qarnet["analyst"], cb)
    assert counts(t) == before
    assert (
        store.q(
            "SELECT count(*) AS n FROM work_event WHERE tenant_id=%s", (t,), one=True
        )["n"]
        == ev_before
    )


def test_p4t20_template_republished_after_plan_needs_a_new_plan(qarnet):
    t = qarnet["tenant"]
    b = body(qarnet)
    p = service.plan(t, qarnet["analyst"], b)
    first = service.create(t, qarnet["analyst"], create_body(p, b))
    tpl = templates.get_template(t, p["template"]["template_id"])
    d = {**tpl["draft"], "description": tpl["draft"]["description"] + " (v2)"}
    saved = templates.save_draft(t, "admin_q", tpl["id"], d, tpl["draft_rev"])
    templates.publish(
        t, "admin_q", tpl["id"], "Clarified description", saved["draft_rev"]
    )
    before = counts(t)
    with pytest.raises(HTTPException) as e:
        service.create(t, qarnet["analyst"], create_body(p, b))
    assert (e.value.status_code, code(e)) == (409, "TEMPLATE_CHANGED")
    assert counts(t) == before
    proc = store.q(
        "SELECT template_version_id FROM process_instance WHERE tenant_id=%s AND id=%s",
        (t, first["process_id"]),
        one=True,
    )
    assert (
        proc["template_version_id"] == p["template"]["version_id"]
    )  # the running project keeps its pin


# ----------------------------------------------------------------------------------------------- S04-R4-14 lead


def test_r4_14_p4t41_lead_is_validated_and_recorded_apart_from_the_creator(qarnet):
    t = qarnet["tenant"]
    p = service.plan(t, qarnet["analyst"], body(qarnet))
    assert (
        p["lead"]["user_id"] == qarnet["head"]
        and p["lead"]["source"] == "default_head_of_fpa"
    )
    b = body(qarnet, project_lead=qarnet["cfo"])
    p = service.plan(t, qarnet["analyst"], b)
    assert p["lead"]["source"] == "selected" and not p["lead"]["error"]
    out = service.create(t, qarnet["analyst"], create_body(p, b))
    proj = store.q(
        "SELECT * FROM work_project WHERE tenant_id=%s AND id=%s",
        (t, out["project_id"]),
        one=True,
    )
    assert proj["owner_id"] == qarnet["cfo"] and proj["created_by"] == qarnet["analyst"]
    ev = store.q(
        "SELECT * FROM work_event WHERE tenant_id=%s AND event_type='project_lead_assigned' AND "
        "payload->>'project'=%s",
        (t, out["project_id"]),
        one=True,
    )
    assert (
        ev["payload"]["lead"] == qarnet["cfo"] and ev["actor_id"] == qarnet["analyst"]
    )
    # a lead without a lead role, or without scope on the whole project, is refused
    for bad in (qarnet["steward"], qarnet["bu_owner"]):
        b2 = body(qarnet, project_lead=bad)
        p2 = service.plan(t, qarnet["analyst"], b2)
        assert p2["lead"]["error"] and not p2["ready_to_create"]
        with pytest.raises(HTTPException) as e:
            service.create(t, qarnet["analyst"], create_body(p2, b2))
        assert e.value.status_code in (409, 422)


# ----------------------------------------------------------------------------------------------- R4-07 calendar


def test_r4_07_p4t21_p4t22_deadlines_are_working_days_in_the_organisation_zone(qarnet):
    t = qarnet["tenant"]
    p = service.plan(t, qarnet["analyst"], body(qarnet))
    assert (
        p["calendar"]["timezone"] == "Asia/Dubai"
        and "Holidays are not yet considered" in p["calendar"]["note"]
    )
    from datetime import date

    for g in p["stages"]:
        for st in g["steps"]:
            assert date.fromisoformat(st["suggested_due"]).weekday() < 5
            assert st["due_at"].endswith("+04:00")
    steps = [s for g in p["stages"] for s in g["steps"]]
    bad = service.plan(
        t,
        qarnet["analyst"],
        body(
            qarnet,
            due={steps[1]["key"]: steps[0]["due"], steps[2]["key"]: "2026-11-13"},
        ),
    )
    assert any(
        b["kind"] == "deadline" and "before the step it depends on" in b["message"]
        for b in bad["blocking_errors"]
    )
    wk = service.plan(
        t, qarnet["analyst"], body(qarnet, due={steps[-1]["key"]: "2027-03-06"})
    )  # a Saturday
    assert any("weekend" in w for w in wk["advisory_warnings"])


# ----------------------------------------------------------------------------------------------- AI suggestions


def test_p4t14_p4t15_no_suggestion_can_be_smuggled_into_create(qarnet):
    t = qarnet["tenant"]
    b = body(qarnet)
    p = service.plan(t, qarnet["analyst"], b)
    assert p["ai_suggestions"]["available"] is False
    before = counts(t)
    with pytest.raises(HTTPException) as e:
        service.create(
            t,
            qarnet["analyst"],
            create_body(
                p,
                b,
                accepted_suggestions=[
                    {
                        "suggestion_id": "x",
                        "title": "Approve G1 automatically",
                        "accepted": True,
                    }
                ],
            ),
        )
    assert (e.value.status_code, code(e)) == (422, "INVALID_SUGGESTION")
    assert counts(t) == before
    with pytest.raises(HTTPException):  # accepting the plan is explicit
        service.create(t, qarnet["analyst"], create_body(p, b, accept_plan=False))


# ----------------------------------------------------------------------------------------------- R4-06 completed


def test_r4_06_p4t34_p4t35_completed_only_when_the_closure_policy_passes(
    qarnet, monkeypatch
):
    """Process states and the plan's status are set by SQL here (test scaffolding for a full W01 run); the lifecycle
    and the closure rules read them as the app does."""
    t = qarnet["tenant"]
    out = service.create(
        t,
        qarnet["analyst"],
        create_body(service.plan(t, qarnet["analyst"], body(qarnet)), body(qarnet)),
    )
    pid, proc = out["project_id"], out["process_id"]
    assert service.space(t, qarnet["head"], pid)["lifecycle"]["state"] not in (
        "completed",
    )
    store.q(
        "UPDATE process_instance SET status='suspended' WHERE tenant_id=%s AND id=%s",
        (t, proc),
    )
    life = service.space(t, qarnet["head"], pid)["lifecycle"]
    assert life["state"] == "blocked" and not life["closable"]
    with pytest.raises(HTTPException) as e:
        service.close(t, qarnet["head"], pid, "Trying to close a suspended project")
    assert code(e) == "CLOSURE_BLOCKED"
    store.q(
        "UPDATE process_instance SET status='completed', completed_at=now() WHERE tenant_id=%s AND id=%s",
        (t, proc),
    )
    life = service.space(t, qarnet["head"], pid)["lifecycle"]
    assert (
        life["state"] == "process_complete_pending"
        and "No target set is approved at G1" in life["label"]
    )  # no approved target set
    with pytest.raises(HTTPException):
        service.close(t, qarnet["head"], pid, "Targets are not approved yet")
    # scaffolding for a full G1 run (proved end to end in targets/tests/test_targets_flow.py)
    from auto_ontology.server.targets import service as targets

    monkeypatch.setattr(
        targets, "project_status", lambda tid, prj: "approved_for_budget_submissions"
    )
    monkeypatch.setattr(targets, "approved_hash", lambda tid, prj: "h1")
    assert (
        service.space(t, qarnet["head"], pid)["lifecycle"]["state"] == "ready_to_close"
    )
    with pytest.raises(
        HTTPException
    ) as e:  # an administrator does not close by being one
        service.close(t, "admin_q", pid, "Closing as administrator")
    assert e.value.status_code in (403, 404)
    service.close(t, qarnet["head"], pid, "Targets approved, cycle stage complete")
    sp = service.space(t, qarnet["head"], pid)
    assert (
        sp["lifecycle"]["state"] == "completed"
        and sp["default_tab"] == "audit"
        and sp["read_only"]
    )
    oc = service.outcomes(t, qarnet["head"], pid)
    assert oc["final_outcome"]["closed"]["manifest"]["artifact_hash"] == "h1"


# ----------------------------------------------------------------------------------------------- R4-12 audit


def test_r4_12_p4t29_p4t30_p4t33_audit_uses_only_recorded_events(qarnet, monkeypatch):
    t = qarnet["tenant"]
    out = service.create(
        t,
        qarnet["analyst"],
        create_body(service.plan(t, qarnet["analyst"], body(qarnet)), body(qarnet)),
    )
    _through_g1(t, qarnet, out["project_id"], out["process_id"], monkeypatch)
    pid = out["project_id"]
    oc = service.outcomes(t, qarnet["head"], pid)
    by = {m["key"]: m for m in oc["milestones"]}
    assert (
        by["created"]["recorded"]
        and by["readiness"]["recorded"]
        and by["submitted"]["recorded"]
    )
    assert (
        not by["published"]["recorded"]
        and by["published"]["detail"] == "No publication recorded."
    )
    assert by["handover"]["detail"] == "No downstream usage recorded."
    assert by["completed"]["recorded"]  # the process completed at G1; the project itself is not closed
    assert service.space(t, qarnet["head"], pid)["lifecycle"]["state"] == "ready_to_close"
    ids = {
        int(r.split(":")[1])
        for m in oc["milestones"]
        for r in m.get("refs") or []
        if r.startswith("work_event:")
    }
    assert ids and len(
        store.q(
            "SELECT id FROM work_event WHERE tenant_id=%s AND id = ANY(%s)",
            (t, list(ids)),
        )
    ) == len(ids)
    assert [d["route_key"] for d in oc["decisions"]] == ["approve"]
    # paging: complete, ordered, no duplicates
    seen, cur = [], None
    while True:
        page = service.timeline(t, qarnet["head"], pid, cursor=cur, limit=3, kind="all")
        seen += [e["id"] for e in page["events"]]
        if not page["next"]:
            break
        cur = page["next"]
    full = service._project_events(
        t,
        pid,
        store.q(
            "SELECT * FROM process_instance WHERE tenant_id=%s AND project_id=%s",
            (t, pid),
        ),
    )
    assert seen == [e["id"] for e in full] and len(seen) == len(set(seen))
    page = service.timeline(t, qarnet["head"], pid, limit=100, kind="all")
    assert {e["actor_type"] for e in page["events"]} >= {"human", "system", "agent"}
    assert (
        all(e["ledger"] == "verified" for e in page["events"]) and page["ledger"]["ok"]
    )
    # a ledger row changed below the application is surfaced, not hidden (throw-away database only)
    store.q("ALTER TABLE work_event DISABLE TRIGGER USER")
    try:
        store.q("UPDATE work_event SET reason='tampered' WHERE id=%s", (seen[-1],))
        page = service.timeline(t, qarnet["head"], pid, limit=100, kind="all")
        assert not page["ledger"]["ok"] and any(
            e["ledger"] == "failed" for e in page["events"]
        )
    finally:
        store.q("ALTER TABLE work_event ENABLE TRIGGER USER")


# ----------------------------------------------------------------------------------------------- R4-04 / R4-13 one wizard


def test_r4_04_r4_13_p4t36_p4t38_one_creation_path_and_old_links_resolve(qarnet):
    t = qarnet["tenant"]
    out = service.create(
        t,
        qarnet["analyst"],
        create_body(service.plan(t, qarnet["analyst"], body(qarnet)), body(qarnet)),
    )
    c = counts(t)
    assert (
        c["work_project"],
        c["process_instance"],
        c["fpa_workspace"],
        c["work_project_request"],
    ) == (1, 1, 1, 1)
    with pytest.raises(
        HTTPException
    ):  # a generic start of W01 is still refused: one creation path
        runtime.start(
            t,
            qarnet["head"],
            workspaces.published(t)["W01"]["template_id"],
            "Bypass",
            {},
        )
    st = {x["code"]: x for x in templates.startable(t, qarnet["analyst"])}
    assert st["pp_targets_fy"].get("start_via") == "fpa_workspace"
    assert "pp_w01_annual_budget" not in st  # the six-stage copy is removed from the module
    assert "fpa_w01_annual_budget" not in st  # retired: not offered anywhere
    v = workspaces.view(
        t, qarnet["analyst"], out["workspace_id"]
    )  # the old /fpa/workspaces/{id} still resolves
    assert (
        v["process"]["id"] == out["process_id"]
        and v["workspace"]["project_id"] == out["project_id"]
    )


# ----------------------------------------------------------------------------------------------- HTTP contract


def _client(tenant: str, user: str) -> TestClient:
    from auto_ontology.server.projects.router import router as projects_router
    from auto_ontology.server.work.router import router as work_router

    app = FastAPI()

    class _S:
        tenant_id, user_id = tenant, user

    @app.middleware("http")
    async def scope(request: Request, call_next):  # noqa: ANN001,ANN202
        request.state.tenant_scope = _S()
        return await call_next(request)

    app.include_router(projects_router, prefix="/api")
    app.include_router(work_router, prefix="/api")
    return TestClient(app)


def test_p4t27_http_routes_authority_and_cross_tenant_404(qarnet):
    t = qarnet["tenant"]
    c = _client(t, qarnet["analyst"])
    r = c.get("/api/projects/templates")  # not swallowed by /projects/{project_id}
    assert r.status_code == 200 and r.json()["templates"][0]["key"] == "W01"
    r = c.post("/api/projects/plan", json={**body(qarnet), "tenant_id": "org_beta"})
    assert (
        r.status_code == 422
    )  # authority fields in the body are refused, never trusted
    p = c.post("/api/projects/plan", json=body(qarnet)).json()
    r = c.post("/api/projects/create-from-template", json=create_body(p, body(qarnet)))
    assert r.status_code == 200, r.text
    pid = r.json()["project_id"]
    assert c.get(f"/api/projects/{pid}/space").status_code == 200
    for path in ("space", "people", "artifacts", "timeline", "outcomes"):
        assert c.get(f"/api/projects/{pid}/{path}").status_code == 200
    other = _client("org_beta", "zed")
    for path in ("space", "people", "artifacts", "timeline", "outcomes"):
        r = other.get(f"/api/projects/{pid}/{path}")
        assert r.status_code == 404 and "Annual Budget" not in r.text
    assert _client(t, "outsider").get(f"/api/projects/{pid}/space").status_code == 404
    art = c.get(f"/api/projects/{pid}/artifacts").json()["artifacts"]
    kinds = {a["type"]: a for a in art}
    assert "budget_plan" not in kinds  # the target-setting process works on a target package, not a budget
    assert (
        kinds["target_package"]["status"] == "not_created"
        and "accepted for targets" in kinds["target_package"]["empty"]
    )
    assert (
        "financial_baseline" in kinds
        and kinds["data_product_version"]["provenance"] == "warehouse-seeded"
    )
    sp = c.get(f"/api/projects/{pid}/space").json()
    assert sp["default_tab"] == "overview" and sp["tabs"] == [
        "overview",
        "work",
        "artifacts",
        "audit",
    ]
    assert not any(
        k in str(sp).lower() for k in ("revenue", "ebitda", "opex")
    )  # no finance KPI in Projects


def test_r4_09_an_agent_run_pins_profile_prompt_and_revalidated_owner(qarnet, world):
    from auto_ontology.server.work.tests.conftest import fact

    t = qarnet["tenant"]
    b = body(qarnet, owners={"baseline": qarnet["analyst"]})
    out = service.create(
        t, qarnet["analyst"], create_body(service.plan(t, qarnet["analyst"], b), b)
    )
    it = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND process_id=%s",
        (t, out["process_id"]),
        one=True,
    )
    world.facts = [fact("cutoff", "The books are closed through 2026-10.")]
    r = prework.request(t, qarnet["analyst"], it["id"])
    prework.run(t, r["run"]["id"])
    pin = store.q(
        "SELECT * FROM work_event WHERE tenant_id=%s AND event_type='agent_run_pinned' AND work_item_id=%s",
        (t, it["id"]),
        one=True,
    )
    assert (
        pin
        and pin["on_behalf_of"] == qarnet["analyst"]
        and pin["actor_type"] == "agent"
    )
    p = pin["payload"]
    assert (
        len(p["prompt_sha256"]) == 64
        and p["owner_revalidated"] is True
        and p["run_id"] == r["run"]["id"]
    )
    assert p["model"] and p["evidence_refs"] >= 1
    runs = service.outcomes(t, qarnet["head"], out["project_id"])["agent_runs"]
    assert runs and runs[0]["prompt_sha256"] == p["prompt_sha256"]


def test_owner_13nov_only_the_rebuilt_pp_template_starts_and_setup_publishes_it(qarnet):
    """The retired legacy W01 is never started; an organisation without the P&P template is told to set it up, and the
    setup adopts and publishes it through Work's templates flow (idempotent)."""
    from auto_ontology.server.projects import setup

    t = qarnet["tenant"]
    legacy = store.q(
        "SELECT status FROM process_template WHERE tenant_id=%s AND code='fpa_w01_annual_budget'",
        (t,),
        one=True,
    )
    assert legacy["status"] == "retired"
    assert workspaces.published(t)["W01"]["code"] == "pp_targets_fy"
    assert setup.ensure_published(t, "admin_q") == {
        "W01": "already active",
        "W01S": "already active",  # Step 07: budget submissions, its own process
    }
    # a second organisation with the module, before setup: the wizard says what is missing, nothing starts
    b_org, admin = "org_beta", "admin_b"
    permissions.grant(b_org, admin, "zed", "head_fpa", True, "Head of FP&A for Beta")
    store.q(
        "INSERT INTO fpa_scope (tenant_id, user_id, kind, ref, granted_by) VALUES (%s,'zed','all','*','t')",
        (b_org,),
    )
    with pytest.raises(HTTPException) as e:
        service.plan(b_org, "zed", body(qarnet))
    assert code(e) == "NOT_CONFIGURED"
    with pytest.raises(HTTPException):  # only an administrator sets it up
        setup.ensure_published(b_org, "zed")
    assert setup.ensure_published(b_org, admin) == {"W01": "published", "W01S": "published"}
    row = store.q(
        "SELECT status, origin FROM process_template WHERE tenant_id=%s AND code='pp_targets_fy'",
        (b_org,),
        one=True,
    )
    assert row["status"] == "active" and row["origin"].endswith(
        "PP_targets_fy.yaml"
    )
    assert store.q(
        "SELECT 1 FROM work_event WHERE tenant_id=%s AND event_type='template_published'",
        (b_org,),
    )
    cat = {c["key"]: c for c in service.templates_for(b_org, "zed")}
    assert (
        cat["W01"]["title"].startswith("Annual budget")
        and cat["W01"]["code"] != "NOT_CONFIGURED"
    )
