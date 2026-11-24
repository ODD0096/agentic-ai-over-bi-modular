"""The final agent review after every gate, and the FP&A Head's powers and limits, on PostgreSQL
(Budgeting & FP&A spec v2.0 §G, §H; tests GATE-01…09, SEC-03, SEC-04).

The review agent is a stand-in that answers what each test needs (nothing, an advisory, a blocker, an outage, a
claim without evidence); the store, the runtime, the outbox worker, the controls and the policy are the real ones.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.work import decisions, gate_review, permissions, runtime, store, templates

from .conftest import ORG_A, ORG_B, FakeTenant, run_worker

TPL = {
    "id": "gate_test", "title": "Gate test", "module_id": "budgeting_fpa", "startable_by": ["fpa_analyst"],
    "instance_setup": {"form": {"type": "object", "required": ["amount"], "properties": {"amount": {"type": "number"}}}},
    "steps": [
        {"key": "start", "type": "START", "next": "work"},
        {"key": "work", "type": "HUMAN_FORM", "stage": "Prepare", "title": "Prepare", "assignee": {"role": "fpa_analyst"},
         "form": {"type": "object", "properties": {"note": {"type": "string"}}}, "next": "g1"},
        {"key": "g1", "type": "HUMAN_APPROVAL", "stage": "Prepare", "title": "G1 · First gate",
         "assignee": {"role": "financial_controller", "exclude": ["submitters"]},
         "gate": {"id": "G1", "name": "First gate", "controls": [{"name": "field_within",
                                                                  "params": {"field": "amount", "max": 100}}],
                  "hard_controls": ["field_within"], "rework": "work"},
         "routes": [{"key": "approve", "title": "Approve", "next": "g2"},
                    {"key": "send_back", "title": "Send back", "next": "work", "rework": True}]},
        {"key": "g2", "type": "HUMAN_APPROVAL", "stage": "Committee", "title": "G2 · Committee",
         "assignee": {"role": "investment_committee"},
         "gate": {"id": "G2", "name": "Committee", "independent_signoff": True, "controls": []},
         "routes": [{"key": "approve", "title": "Approve", "next": "done"}]},
        {"key": "done", "type": "END"},
    ],
}


def _out(findings=(), summary="Checked."):
    return gate_review.ReviewOut(summary=summary, checked=[1, 2, 3], findings=[gate_review.Finding(**f) for f in findings])


@pytest.fixture
def org(world, monkeypatch):
    tenants = {ORG_A: FakeTenant(ORG_A, "Alpha Group", ("budgeting_fpa", "operations")),
               ORG_B: FakeTenant(ORG_B, "Beta Energy", ("budgeting_fpa",))}
    monkeypatch.setattr(tenancy, "_load", lambda t: tenants.get(t))
    monkeypatch.setattr(templates, "_tenant", lambda t: tenants[t])
    for u, r in (("ana", "fpa_analyst"), ("ben", "financial_controller"), ("cora", "head_fpa"),
                 ("dan", "investment_committee")):
        permissions.grant(ORG_A, "admin_a", u, r, True, "test set-up")
    permissions.grant(ORG_B, "admin_b", "zed", "head_fpa", True, "test set-up")
    world.answers = [_out()]

    def agent(a, system, user):
        x = world.answers.pop(0) if len(world.answers) > 1 else world.answers[0]
        if isinstance(x, Exception):
            raise x
        return x, {"model": "stub"}

    monkeypatch.setattr(gate_review, "AGENT", agent)
    t = templates.create_draft(ORG_A, "admin_a", TPL)
    templates.publish(ORG_A, "admin_a", t["id"], "first version for the test", t["draft_rev"])
    return templates.get_template(ORG_A, t["id"])


def _to_gate(tpl, amount=50, starter="ana"):
    p = runtime.start(ORG_A, starter, tpl["id"], "FY budget gate test", {"amount": amount})
    st = store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key='work'",
                 (ORG_A, p["id"]), one=True)
    it = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND step_instance_id=%s", (ORG_A, st["id"]), one=True)
    runtime.submit(ORG_A, starter, p["id"], st["id"], {"note": "done"}, it["version"])
    return p, _gate_item(p, "g1")


def _gate_item(p, key):
    return store.q("""SELECT w.* FROM work_item w JOIN process_step_instance s ON s.tenant_id=w.tenant_id
                       AND s.id=w.step_instance_id WHERE w.tenant_id=%s AND w.process_id=%s AND s.step_key=%s
                       AND w.state='AWAITING_APPROVAL' ORDER BY w.created_at DESC LIMIT 1""", (ORG_A, p["id"], key), one=True)


def _decide(item, user, route="approve"):
    return decisions.decide(ORG_A, user, item["id"], option_id=None, option_key=route,
                            rationale="Reviewed the figures and the controls.", expected_version=item["version"],
                            idempotency_key=f"t-{uuid.uuid4().hex[:12]}")


def _step(p, key):
    return store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key=%s "
                   "ORDER BY iteration DESC LIMIT 1", (ORG_A, p["id"], key), one=True)


def _review(p):
    return store.q("SELECT * FROM gate_review WHERE tenant_id=%s AND process_id=%s ORDER BY created_at DESC, id DESC LIMIT 1",
                   (ORG_A, p["id"]), one=True)


def _request(p):
    return store.q("SELECT * FROM gate_review_request WHERE tenant_id=%s AND process_id=%s ORDER BY created_at DESC, id DESC "
                   "LIMIT 1", (ORG_A, p["id"]), one=True)


def _key() -> str:
    return f"k-{uuid.uuid4().hex[:12]}"


def test_gate01_a_human_approval_waits_for_the_final_review(org):
    p, g = _to_gate(org)
    out = _decide(g, "ben")
    assert out["next_step"] is None and out["review_request"]
    assert _step(p, "g1")["status"] == "reviewing"
    assert _step(p, "g2") is None  # nothing moved on yet
    assert _request(p)["status"] == "queued"


def test_gate02_pass_moves_on_only_after_the_policy(org, world):
    p, g = _to_gate(org)
    _decide(g, "ben")
    run_worker()
    rv = _review(p)
    assert rv["status"] == "PASS" and rv["next_gate_allowed"]
    assert all(c["status"] == "PASS" for c in rv["controls"])
    assert _step(p, "g1")["status"] == "completed" and _step(p, "g2")["status"] == "waiting"
    # even without findings the review records the exact version, the checks and the run
    assert rv["candidate_hash"] and rv["prompt_version"].startswith("gate_final_review@") and rv["model_trace"]["model"]


def test_gate04_a_hallucinated_pass_does_not_beat_a_hard_control(org, world):
    p, g = _to_gate(org, amount=500)  # above the gate's hard limit of 100
    world.answers = [_out(summary="All good, PASS.")]
    _decide(g, "ben")
    run_worker()
    rv = _review(p)
    assert rv["status"] == "BLOCKER" and not rv["overridable"] and not rv["next_gate_allowed"]
    assert _step(p, "g1")["status"] == "reviewing" and _step(p, "g2") is None
    with pytest.raises(HTTPException) as e:  # GATE-06: not even the FP&A Head
        gate_review.resolve(ORG_A, "cora", _request(p)["id"], "override_business", "Business needs this approved now.", _key())
    assert e.value.status_code == 422 and e.value.detail["code"] == "HARD_CONTROL_FAILED"
    # a rework task went to the decider
    assert store.q("SELECT 1 FROM work_item WHERE tenant_id=%s AND process_id=%s AND source_system='postgate' "
                   "AND human_owner_id='ben'", (ORG_A, p["id"]))


def test_gate03_an_advisory_waits_for_the_head(org, world):
    p, g = _to_gate(org)
    world.answers = [_out([{"severity": "advisory", "checklist_item": 4, "claim": "The rationale names no source.",
                            "evidence_refs": ["D1"]}])]
    _decide(g, "ben")
    run_worker()
    rq = _request(p)
    assert _review(p)["status"] == "ADVISORY" and _step(p, "g1")["status"] == "reviewing"
    with pytest.raises(HTTPException) as e:
        gate_review.resolve(ORG_A, "ben", rq["id"], "accept_advisory", "I accept the advisory finding myself.", _key())
    assert e.value.status_code == 403
    out = gate_review.resolve(ORG_A, "cora", rq["id"], "accept_advisory", "Source is the approved budget pack.", _key())
    assert out["resolution"]["action"] == "accept_advisory"
    assert _step(p, "g1")["status"] == "completed" and _step(p, "g2")["status"] == "waiting"


def test_gate05_the_head_overrides_a_business_blocker_with_a_reason(org, world):
    p, g = _to_gate(org)
    world.answers = [_out([{"severity": "blocker", "checklist_item": 5, "claim": "An unresolved variance remains open.",
                            "evidence_refs": ["P1"]}]), _out()]
    _decide(g, "ben")
    run_worker()
    rq = _request(p)
    assert _review(p)["status"] == "BLOCKER" and _review(p)["overridable"]
    with pytest.raises(HTTPException):
        gate_review.resolve(ORG_A, "cora", rq["id"], "override_business", "short", _key())  # a reason is required
    gate_review.resolve(ORG_A, "cora", rq["id"], "override_business", "Variance explained in the board pack.", _key())
    run_worker()  # the override gets its own final review: only the deterministic controls decide now
    rv = _review(p)
    assert rv["mode"] == "override" and rv["status"] == "PASS"
    shown = gate_review.for_process(ORG_A, p["id"])[0]  # the follow-up review says whose override, and why
    assert shown["mode"] == "override" and shown["requested_by"]["action"] == "override_business"
    assert shown["requested_by"]["actor_id"] == "cora" and "board pack" in shown["requested_by"]["reason"]
    assert _step(p, "g2")["status"] == "waiting"
    ev = store.q("SELECT event_type, actor_id, payload FROM work_event WHERE tenant_id=%s AND process_id=%s "
                 "AND event_type='gate_resolution'", (ORG_A, p["id"]))
    assert ev and ev[0]["actor_id"] == "cora" and ev[0]["payload"]["candidate_hash"] == rq["candidate_hash"]
    assert store.verify_chain(ORG_A)["ok"]


def test_a_claim_without_evidence_is_not_counted(org, world):
    p, g = _to_gate(org)
    world.answers = [_out([{"severity": "blocker", "checklist_item": 6, "claim": "Revenue looks overstated.",
                            "evidence_refs": ["X9"]}])]
    _decide(g, "ben")
    run_worker()
    rv = _review(p)
    assert rv["status"] == "PASS" and rv["unsupported"] and not rv["findings"]


def test_gate07_a_version_change_before_the_review_makes_it_stale(org, world):
    p, g = _to_gate(org)
    _decide(g, "ben")
    with store.tx() as cur:  # the decided content changes before the worker reviews it
        cur.execute("UPDATE process_instance SET setup = setup || '{\"amount\": 60}' WHERE tenant_id=%s AND id=%s",
                    (ORG_A, p["id"]))
    run_worker()
    assert _review(p)["status"] == "STALE"
    assert _request(p)["status"] == "stale"
    g1 = _step(p, "g1")
    assert g1["iteration"] == 2 and g1["status"] == "waiting"  # the gate is decided again, on the new version


def test_gate08_an_outage_is_never_a_pass_and_retries_are_idempotent(org, world):
    p, g = _to_gate(org)
    world.answers = [gate_review.ReviewUnavailable("timeout"), _out()]
    _decide(g, "ben")
    run_worker()
    assert _request(p)["status"] == "unavailable" and _review(p)["status"] == "UNAVAILABLE"
    assert _step(p, "g1")["status"] == "reviewing" and _step(p, "g2") is None
    gate_review.resolve(ORG_A, "ben", _request(p)["id"], "retry", "The model service is back now.", _key())
    run_worker()
    run_worker()
    finals = store.q("SELECT * FROM gate_review WHERE tenant_id=%s AND process_id=%s AND status='PASS'", (ORG_A, p["id"]))
    assert len(finals) == 1 and _step(p, "g2")["status"] == "waiting"
    assert store.q("SELECT count(*) AS n FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key='g2'",
                   (ORG_A, p["id"]), one=True)["n"] == 1


def test_sec03_an_admin_without_the_head_grant_decides_nothing(org):
    p, g = _to_gate(org)
    with pytest.raises(HTTPException) as e:
        _decide(g, "admin_a")
    assert e.value.status_code == 403


def test_sec04_the_head_decides_any_business_gate_of_their_own_organisation(org, world):
    p, g = _to_gate(org)
    _decide(g, "cora")  # owned by the controllers' queue, decided by the FP&A Head
    run_worker()
    assert _step(p, "g2")["status"] == "waiting"
    g2 = _gate_item(p, "g2")
    with pytest.raises(HTTPException) as e:  # an independent sign-off is not the Head's
        _decide(g2, "cora")
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # another organisation's Head sees nothing here
        decisions.decide(ORG_B, "zed", g2["id"], option_id=None, option_key="approve", rationale="Approving across.",
                         expected_version=g2["version"], idempotency_key=_key())
    assert e.value.status_code == 404


def test_gate06_segregation_of_duties_binds_the_head_too(org):
    p = runtime.start(ORG_A, "ana", org["id"], "SoD test", {"amount": 10})
    permissions.grant(ORG_A, "admin_a", "cora", "fpa_analyst", True, "the Head also prepares here")
    st = _step(p, "work")
    it = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND step_instance_id=%s", (ORG_A, st["id"]), one=True)
    store.q("UPDATE work_item SET human_owner_id='cora' WHERE tenant_id=%s AND id=%s", (ORG_A, it["id"]))
    it = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND id=%s", (ORG_A, it["id"]), one=True)
    runtime.submit(ORG_A, "cora", p["id"], st["id"], {"note": "prepared by the Head"}, it["version"])
    g = _gate_item(p, "g1")
    with pytest.raises(HTTPException) as e:
        _decide(g, "cora")
    assert e.value.status_code == 403 and "Segregation" in str(e.value.detail)


def test_send_back_is_not_reviewed_and_reopen_makes_a_new_draft(org, world):
    p, g = _to_gate(org)
    _decide(g, "ben", route="send_back")
    assert _request(p) is None and _step(p, "work")["iteration"] == 2
    st = _step(p, "work")
    it = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND step_instance_id=%s", (ORG_A, st["id"]), one=True)
    runtime.submit(ORG_A, "ana", p["id"], st["id"], {"note": "fixed"}, it["version"])
    _decide(_gate_item(p, "g1"), "ben")
    run_worker()
    assert _step(p, "g2")["status"] == "waiting"
    with pytest.raises(HTTPException):
        gate_review.reopen(ORG_A, "ben", p["id"], "g1", "Controller wants to reopen this gate.", _key())
    before = store.q("SELECT count(*) AS n FROM decision_record WHERE tenant_id=%s AND process_id=%s", (ORG_A, p["id"]),
                     one=True)["n"]
    gate_review.reopen(ORG_A, "cora", p["id"], "g1", "New information from the board meeting.", _key())
    assert _step(p, "g2")["status"] == "superseded" and _step(p, "work")["status"] == "waiting"
    assert _step(p, "work")["iteration"] == 3
    assert store.q("SELECT count(*) AS n FROM decision_record WHERE tenant_id=%s AND process_id=%s", (ORG_A, p["id"]),
                   one=True)["n"] == before  # earlier records unchanged


def test_stage_line_groups_steps_and_shows_the_review_mark(org, world):
    p, g = _to_gate(org)
    _decide(g, "ben")
    proc = store.q("SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s", (ORG_A, p["id"]), one=True)
    v = runtime.version(ORG_A, proc["template_version_id"])
    st = runtime.stages(ORG_A, proc, v["definition"])
    assert [s["title"] for s in st] == ["Prepare", "Committee"]
    assert st[0]["gate"]["review"] == "running" and st[0]["state"] == "current"
    run_worker()
    st = runtime.stages(ORG_A, proc, v["definition"])
    assert st[0]["state"] == "done" and st[0]["gate"]["review"] == "passed" and st[1]["state"] == "current"


def test_an_override_clears_a_failing_business_control_but_never_a_hard_one(org, world, monkeypatch):
    from auto_ontology.server.work import gates

    # a business (non-hard) control that fails: the Head may take it on with a reason
    monkeypatch.setitem(gates.REGISTRY, "always_fails", gates.Check("always_fails", "A business check", {},
                                                                    lambda c, p: gates.Result(False, "no", "fails")))
    tpl = {**TPL, "id": "gate_soft"}
    tpl["steps"] = [dict(s) for s in TPL["steps"]]
    g1 = next(s for s in tpl["steps"] if s["key"] == "g1")
    g1["gate"] = {**g1["gate"], "controls": [*g1["gate"]["controls"], {"name": "always_fails"}]}
    t = templates.create_draft(ORG_A, "admin_a", tpl)
    templates.publish(ORG_A, "admin_a", t["id"], "soft control variant for the test", t["draft_rev"])
    p, g = _to_gate(templates.get_template(ORG_A, t["id"]))
    _decide(g, "ben")
    run_worker()
    assert _review(p)["status"] == "BLOCKER" and _review(p)["overridable"]
    gate_review.resolve(ORG_A, "cora", _request(p)["id"], "override_business", "Accepted: the unit submits next week.", _key())
    run_worker()
    rv = _review(p)
    assert rv["mode"] == "override" and rv["status"] == "PASS"
    assert any(c["control_id"] == "always_fails" and c["status"] == "FAIL" for c in rv["controls"])  # still on record
    assert _step(p, "g2")["status"] == "waiting"
