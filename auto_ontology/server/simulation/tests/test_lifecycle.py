"""SIM-F: immutable revisions and runs, idempotency, stale detection, rebase, selection and audit (spec 01 §7, §11;
SIM-19…22, SIM-28, SIM-36, SIM-43, SIM-44)."""

from __future__ import annotations

import psycopg
import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.fpa import store as fstore
from auto_ontology.server.projects import service as projects
from auto_ontology.server.simulation import baseline as BL
from auto_ontology.server.simulation import service as SV
from auto_ontology.server.work import store as wstore

from .helpers import adj, copy_plan, key, project, set_value


def _scenario(
    q,
    b,
    name="Conservative FY2027",
    kind="CONSERVATIVE",
    assumptions=None,
    project_id=None,
    user="head",
):
    return SV.create_scenario(
        q["tenant"],
        q[user],
        {
            "baseline_id": b["id"],
            "display_name": name,
            "scenario_kind": kind,
            "project_id": project_id,
            "assumptions": assumptions
            if assumptions is not None
            else [adj("price", "oe-ups", "2027-01", "PCT_CHANGE", -10.0)],
            "rationale": "Illustrative downside shock; requires business validation",
            "expected_baseline_hash": b["base_hash"],
            "idempotency_key": key(),
        },
    )


@pytest.fixture
def plan_and_base(qrn):
    t = qrn["tenant"]
    p = copy_plan(t, qrn["plan"])
    return t, p, BL.resolve(t, sc.of(t, qrn["head"]), p, 2027)


def test_create_revise_conflict_and_history_sim22(qrn, plan_and_base):
    t, _p, b = plan_and_base
    s = _scenario(qrn, b)
    assert s["revision"] == 1 and not s["group_wide"]
    sid = s["scenario_id"]
    r2 = SV.create_revision(
        t,
        qrn["head"],
        sid,
        {
            "assumptions": [adj("price", "oe-ups", "2027-01", "PCT_CHANGE", -12.0)],
            "rationale": "Deeper price shock",
            "expected_revision": 1,
            "idempotency_key": key(),
        },
    )
    assert r2["revision"] == 2 and r2["branch_hash"] != s["branch_hash"]
    with pytest.raises(HTTPException) as e:  # a parallel editor still on revision 1
        SV.create_revision(
            t,
            qrn["analyst"],
            sid,
            {
                "rationale": "Parallel edit on r1",
                "expected_revision": 1,
                "idempotency_key": key(),
            },
        )
    assert e.value.status_code == 409 and e.value.detail["code"] == "REVISION_CONFLICT"
    revs = fstore.q(
        "SELECT revision, branch_hash FROM fpa_scenario_revision WHERE tenant_id=%s AND scenario_id=%s "
        "ORDER BY revision",
        (t, sid),
    )
    assert [r["revision"] for r in revs] == [1, 2] and revs[0]["branch_hash"] == s[
        "branch_hash"
    ]
    with pytest.raises(psycopg.errors.RaiseException):
        fstore.q(
            "UPDATE fpa_scenario_revision SET rationale='x' WHERE tenant_id=%s AND scenario_id=%s",
            (t, sid),
        )
    # the legacy row mirrors the current revision (compatibility), the identity stays one row
    legacy = fstore.q(
        "SELECT * FROM fpa_scenario WHERE tenant_id=%s AND id=%s", (t, sid), one=True
    )
    assert (
        legacy["current_revision"] == 2
        and legacy["kind"] == "downside"
        and legacy["sim_kind"] == "CONSERVATIVE"
    )


def test_sim28_idempotent_create_and_run_and_conflicting_reuse(qrn, plan_and_base):
    t, _p, b = plan_and_base
    body = {
        "baseline_id": b["id"],
        "display_name": "Idempotent",
        "scenario_kind": "CUSTOM",
        "assumptions": [],
        "rationale": "Idempotency check case",
        "idempotency_key": key(),
    }
    a1 = SV.create_scenario(t, qrn["head"], dict(body))
    a2 = SV.create_scenario(t, qrn["head"], dict(body))
    assert a2["scenario_id"] == a1["scenario_id"] and a2["replayed"]
    with pytest.raises(HTTPException) as e:
        SV.create_scenario(t, qrn["head"], {**body, "display_name": "Another"})
    assert e.value.detail["code"] == "IDEMPOTENCY_CONFLICT"
    k = key()
    r1 = SV.record_run(t, qrn["head"], a1["scenario_id"], {"idempotency_key": k})
    r2 = SV.record_run(t, qrn["head"], a1["scenario_id"], {"idempotency_key": k})
    assert r1["run_id"] == r2["run_id"] and r2["replayed"]
    ev = fstore.q(
        "SELECT count(*) AS n FROM work_event WHERE tenant_id=%s AND payload->>'run'=%s",
        (t, r1["run_id"]),
        one=True,
    )
    assert ev["n"] == 1  # one run, one ledger event


def test_sim19_sim44_a_saved_revision_never_reruns_on_the_new_plan_and_reads_stale(
    qrn, plan_and_base
):
    t, p, b = plan_and_base
    sid = _scenario(qrn, b)["scenario_id"]
    run = SV.record_run(t, qrn["head"], sid, {"idempotency_key": key()})
    assert run["status"] == "QUALIFIED" and run["stale"]["stale"] is False
    set_value(t, p, "price", "oe-ups", "2027-02", 200.0)  # the source plan changes
    again = SV.get_run(t, qrn["head"], run["run_id"])
    assert again["status"] == "STALE" and again["recorded_status"] == "QUALIFIED"
    assert (
        again["result_hash"] == run["result_hash"]
    )  # the historical result is untouched
    rerun = SV.record_run(t, qrn["head"], sid, {"idempotency_key": key()})
    assert (
        rerun["result_hash"] == run["result_hash"]
    )  # still computed on the frozen base, not on the changed plan
    assert rerun["status"] == "STALE"
    with pytest.raises(HTTPException) as e:  # nothing new starts on a stale baseline
        _scenario(qrn, b, name="On a stale base")
    assert e.value.detail["code"] == "BASELINE_STALE"


def test_sim20_explicit_rebase_makes_a_new_revision_and_keeps_the_old(
    qrn, plan_and_base
):
    t, p, b = plan_and_base
    sid = _scenario(qrn, b)["scenario_id"]
    old_run = SV.record_run(t, qrn["head"], sid, {"idempotency_key": key()})
    set_value(t, p, "other_opex", "oe-ups", "2027-03", 160_000_000.0)
    b2 = BL.resolve(t, sc.of(t, qrn["head"]), p, 2027)
    pre = SV.rebase_preview(t, qrn["head"], sid, {"baseline_id": b2["id"]})
    assert (
        pre["old_baseline"]["id"] == b["id"] and pre["new_baseline"]["id"] == b2["id"]
    )
    assert (
        pre["old_result_hash"] != pre["new_result_hash"] and pre["stale_old"]["stale"]
    )
    with pytest.raises(HTTPException) as e:
        SV.create_revision(
            t,
            qrn["head"],
            sid,
            {
                "baseline_id": b2["id"],
                "rationale": "Rebase onto new plan",
                "expected_revision": 1,
                "idempotency_key": key(),
            },
        )
    assert e.value.detail["code"] == "REBASE_NOT_CONFIRMED"
    r2 = SV.create_revision(
        t,
        qrn["head"],
        sid,
        {
            "baseline_id": b2["id"],
            "confirm_rebase": True,
            "rationale": "Rebase onto new plan",
            "expected_revision": 1,
            "idempotency_key": key(),
        },
    )
    assert r2["revision"] == 2 and r2["rebase"]
    rv = fstore.q(
        "SELECT * FROM fpa_scenario_revision WHERE tenant_id=%s AND scenario_id=%s ORDER BY revision",
        (t, sid),
    )
    assert rv[0]["baseline_id"] == b["id"] and rv[1]["baseline_id"] == b2["id"]
    assert rv[1]["rebased_from_baseline"] == b["id"]
    assert (
        SV.get_run(t, qrn["head"], old_run["run_id"])["result_hash"]
        == old_run["result_hash"]
    )
    new_run = SV.record_run(t, qrn["head"], sid, {"idempotency_key": key()})
    assert new_run["revision"] == 2 and new_run["status"] == "QUALIFIED"


def test_sim21_duplicate_names_are_compared_by_id(qrn, plan_and_base):
    t, _p, b = plan_and_base
    a = _scenario(qrn, b, name="Same name")["scenario_id"]
    c = _scenario(
        qrn,
        b,
        name="Same name",
        assumptions=[adj("other_opex", "oe-dwn", "2027-01", "PCT_CHANGE", 5.0)],
    )
    cmp = SV.compare(
        t,
        qrn["head"],
        {"items": [{"scenario_id": a}, {"scenario_id": c["scenario_id"]}]},
    )
    keys = [col["key"] for col in cmp["columns"]]
    assert keys == [f"baseline:{b['id']}", f"{a}@r1", f"{c['scenario_id']}@r1"]
    assert cmp["ranking"] is None and "not ranked" in cmp["ranking_note"]
    ebitda = [
        next(k for k in col["kpis"] if k["kpi"] == "ebitda")
        for col in cmp["columns"][1:]
    ]
    assert ebitda[0]["scenario"]["covered"] != ebitda[1]["scenario"]["covered"]
    other = BL.resolve(
        t, sc.of(t, qrn["head"]), copy_plan(t, qrn["plan"], extend_to_dec=True), 2027
    )
    x = _scenario(qrn, other, name="Other base")["scenario_id"]
    with pytest.raises(HTTPException) as e:
        SV.compare(t, qrn["head"], {"items": [{"scenario_id": a}, {"scenario_id": x}]})
    assert e.value.detail["code"] == "NOT_COMPARABLE"


def test_sim36_sim43_selection_is_a_draft_reference_with_a_reconstructable_audit(
    qrn, plan_and_base
):
    t, _p, b = plan_and_base
    pr = project(t, qrn["head"])
    s = _scenario(qrn, b, project_id=pr)
    sid = s["scenario_id"]
    run = SV.record_run(t, qrn["head"], sid, {"idempotency_key": key()})
    with pytest.raises(
        HTTPException
    ) as e:  # an analyst may not select for a group target without group scope …
        SV.select_for_target(
            t,
            qrn["entity_user"],
            sid,
            {
                "project_id": pr,
                "run_id": run["run_id"],
                "rationale": "Candidate for review",
                "idempotency_key": key(),
            },
        )
    assert e.value.status_code in (403, 404)
    sel = SV.select_for_target(
        t,
        qrn["head"],
        sid,
        {
            "project_id": pr,
            "run_id": run["run_id"],
            "rationale": "Candidate for the W01 target review",
            "target_proposal_ref": "draft-target-package-1",
            "idempotency_key": key(),
        },
    )
    assert sel["status"] == "CANDIDATE" and sel["is_approved_target"] is False
    plan = fstore.q(
        "SELECT status FROM fpa_plan WHERE tenant_id=%s AND id='plan-fy2027-draft'",
        (t,),
        one=True,
    )
    assert plan["status"] == "draft"  # nothing was approved or published
    arts = projects.artifacts(t, qrn["head"], pr)["artifacts"]
    ref = next(a for a in arts if a["type"] == "scenario_selection")
    assert (
        ref["ref"] == sel["selection_id"]
        and ref["hash"] == run["result_hash"]
        and "not approved" in ref["status"]
    )
    act = SV.project_activity(t, qrn["head"], pr)["events"]
    types = [e["event_type"] for e in act]
    assert {
        "simulation_scenario_created",
        "simulation_run_recorded",
        "simulation_scenario_selected",
    } <= set(types)
    selected = next(e for e in act if e["event_type"] == "simulation_scenario_selected")
    assert selected["actor_type"] == "human" and selected["actor_id"] == qrn["head"]
    assert (
        selected["payload"]["result_hash"] == run["result_hash"]
        and selected["payload"]["is_approved_target"] is False
    )
    assert wstore.verify_chain(t)["ok"]
    tl = projects.timeline(t, qrn["head"], pr)["events"]
    assert "simulation_scenario_selected" in {e["event_type"] for e in tl}
    ev = SV.run_evidence(t, qrn["head"], run["run_id"])
    assert ev["baseline"]["id"] == b["id"] and ev["revision"]["revision"] == 1
    assert (
        ev["versions"]["engine"]
        and ev["ledger_events"][0]["event_type"] == "simulation_run_recorded"
    )
    assert "unknown" in ev["lineage"]["ontology"]
    # SIM-43: a blocked run can never back a target proposal
    with fstore.tx() as cur:
        cur.execute(
            "INSERT INTO fpa_scenario_run (tenant_id, id, scenario_id, kind, input_hash, result_hash, "
            "engine_version, config, summary, result, created_by, revision, baseline_id, mode, run_status) "
            "VALUES (%s,'run-blocked-x',%s,'preview','x','x','fpa-engine-1.0.0','{}','{}','{}',%s,1,%s,"
            "'WHAT_IF','BLOCKED')",
            (t, sid, qrn["head"], b["id"]),
        )
    with pytest.raises(HTTPException) as e:
        SV.select_for_target(
            t,
            qrn["head"],
            sid,
            {
                "project_id": pr,
                "run_id": "run-blocked-x",
                "rationale": "Should be refused",
                "idempotency_key": key(),
            },
        )
    assert e.value.detail["code"] == "RUN_NOT_USABLE"
