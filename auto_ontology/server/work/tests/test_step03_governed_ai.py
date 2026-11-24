# ruff: noqa: F811 — the imported pytest fixtures (org, roles) are used as test arguments
"""Step 03 in the real Work runtime (PostgreSQL, the outbox worker, the store and its triggers): the decision preparer
and the workflow reviewer run on the one resolver's pinned bundle, the tool policy decides their readers, a bundle that
cannot be resolved never falls back, and no Work path reaches Text-to-SQL (spec §10.3 AR-08, -13, -25, -28, -29, -30,
-31, -32, -33, -34, -36; S03-A3-01, -02, -03, -04, -07, -11, -18). The model is a stand-in that records what it got.
"""

from __future__ import annotations

import psycopg
import pytest
from fastapi import HTTPException

from auto_ontology.server import agents_registry, ai_budget, tenancy
from auto_ontology.server.ai_governance import resolver, revisions
from auto_ontology.server.work import gate_review, prework, store

from .conftest import ORG_A, ORG_B, fact, run_worker
from .test_gate_review import _decide, _out, _request, _review, _step, _to_gate, org  # noqa: F401 — fixture
from .test_work_platform import _ecl_process, _package, _template, roles  # noqa: F401 — fixture

GOOD = (
    "You prepare a decision for a person at {organisation}. Cite evidence ids for every fact; keep the person's "
    "routes; put what is missing under unknowns. Write short, plain sentences."
)
GOV_TABLES = (
    "prompt_revision",
    "prompt_revision_event",
    "prompt_active_alias",
    "agent_eval_run",
    "org_agent_setting",
    "agent_tool_denial",
    "org_prompt_override",
)


@pytest.fixture
def gov(world, monkeypatch):
    from auto_ontology.server.packs import library

    monkeypatch.setattr(library, "_ready", False)
    revisions._snapped.clear()
    revisions.ensure()
    library._ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
        c.execute(f"TRUNCATE {', '.join(GOV_TABLES)} RESTART IDENTITY")
    seen: list[dict] = []

    def call(agent, system, user, schema):
        seen.append(
            {"system": system, "pin": agents_registry.current().pin, "user": user}
        )
        if world.model_error:
            raise world.model_error
        return world.model_out(user) if callable(world.model_out) else world.model_out

    monkeypatch.setattr(prework, "_call", call)
    return seen


def _activate(
    key: str, body: str = GOOD, author: str = "ana", reviewer: str = "admin_a"
) -> dict:
    r = revisions.create_draft(ORG_A, key, body, author, "clearer house style")
    assert revisions.evaluate(ORG_A, r["id"], author)["eval_run"]["passed"]
    revisions.submit(ORG_A, r["id"], author, "ready for review")
    revisions.approve(ORG_A, r["id"], reviewer, "independent review done")
    return revisions.activate(ORG_A, r["id"], reviewer, "use it for new runs")


def _runs(item_id: str) -> list[dict]:
    return store.q(
        "SELECT * FROM agent_work_run WHERE tenant_id=%s AND work_item_id=%s ORDER BY created_at",
        (ORG_A, item_id),
    )


# ----------------------------------------------------------------------------------------------- the preparer


def test_ar08_ar33_prework_runs_on_the_approved_revision_and_pins_it(world, roles, gov):
    rev = _activate("work/prepare")
    p, review = _ecl_process(world)
    run = _runs(review["id"])[-1]
    pin = run["prompt_pin"]
    assert (
        run["logical_agent"] == "ff.work.decision_preparer"
        and run["invocation_origin"] == "work_auto_prepare"
    )
    assert run["prompt_bundle_hash"] == pin["bundle_hash"]
    role = next(x for x in pin["revisions"] if x["key"] == "work/prepare")
    assert (role["revision_id"], role["body_sha256"]) == (
        rev["id"],
        revisions.sha256(GOOD),
    )
    # the exact approved body reached the model, after the locked platform policy, with the organisation filled in
    got = gov[-1]
    assert GOOD.replace("{organisation}", "Alpha Bank") in got["system"]
    assert got["system"].index("capability operating inside Frontier Finance") < got[
        "system"
    ].index("Cite evidence ids")
    assert (
        got["pin"]["bundle_hash"] == pin["bundle_hash"]
        and got["pin"]["origin"] == "work_auto_prepare"
    )
    # the run manifest: hashes and revision ids, tools allowed and refused -- never the prompt body
    steps = {s["tool"]: s for s in run["steps"]}
    assert steps["tool_policy"]["prompt_bundle_hash"] == pin["bundle_hash"]
    assert "data.sql_read" not in steps["tool_policy"]["allowed"]
    assert all("body" not in r for r in pin["revisions"])
    ev = store.q(
        "SELECT payload FROM work_event WHERE tenant_id=%s AND work_item_id=%s AND event_type='agent_run_queued'",
        (ORG_A, review["id"]),
        one=True,
    )
    assert ev["payload"]["prompt_bundle_hash"] == pin["bundle_hash"]


def test_ar13_a_queued_run_keeps_its_pin_when_the_prompt_changes(
    world, roles, gov, monkeypatch
):
    world.facts = [fact("ecl", "Credit risk · ECL: $182.3M (start of period $185.0M)")]
    world.model_out = _package([("ECL is $182.3M.", ["E1"])], [])
    t = _template("ecl_exception_review")
    from auto_ontology.server.work import runtime

    real_run = prework.run
    monkeypatch.setattr(
        prework, "run", lambda tenant_id, run_id: None
    )  # the job is taken; the run stays queued
    p = runtime.start(
        ORG_A,
        "ana",
        t["id"],
        "Pinned before a change",
        {"portfolio_scope": "Retail", "trigger": "ECL increase", "materiality": "low"},
    )
    run_worker()
    item = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND process_id=%s AND type='decision'",
        (ORG_A, p["id"]),
        one=True,
    )
    queued = _runs(item["id"])[-1]
    assert queued["run_state"] == "QUEUED" and queued["prompt_pin"]
    _activate("work/prepare")  # activated after the run was queued
    real_run(ORG_A, queued["id"])
    assert gov[-1]["pin"]["bundle_hash"] == queued["prompt_bundle_hash"]
    assert (
        "Cite evidence ids for every fact" not in gov[-1]["system"]
    )  # still the shipped prompt it was pinned to
    assert _runs(item["id"])[-1]["run_state"] == "READY_FOR_REVIEW"
    # a new run uses the newly active revision
    run2 = resolver.resolve_bundle(
        ORG_A, "ff.work.decision_preparer", module_id="credit_risk"
    )
    assert run2.bundle_hash != queued["prompt_bundle_hash"]


def test_s03a307_prework_never_falls_back_when_the_bundle_is_unavailable(
    world, roles, gov, monkeypatch
):
    def broken(*a, **k):
        raise psycopg.OperationalError("prompt store down")

    real_active = revisions.active
    monkeypatch.setattr(revisions, "active", broken)
    world.facts = [fact("ecl", "Credit risk · ECL: $182.3M (start of period $185.0M)")]
    world.model_out = _package([("ECL is $182.3M.", ["E1"])], [])
    t = _template("ecl_exception_review")
    from auto_ontology.server.work import runtime

    p = runtime.start(
        ORG_A,
        "ana",
        t["id"],
        "Store down",
        {"portfolio_scope": "Retail", "trigger": "ECL increase", "materiality": "low"},
    )
    run_worker()
    item = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND process_id=%s AND type='decision'",
        (ORG_A, p["id"]),
        one=True,
    )
    run = _runs(item["id"])[-1]
    assert run["prompt_pin"] is None  # could not be pinned when queued
    assert run["run_state"] == "FAILED" and run["error"].startswith(
        "PROMPT_BUNDLE_UNAVAILABLE"
    )
    assert gov == []  # the model was never called
    assert (
        item["state"] == "AWAITING_APPROVAL"
        and item["human_owner_id"] == "ben"
        and item["readiness"] == "failed"
    )
    ev = store.q(
        "SELECT payload FROM work_event WHERE tenant_id=%s AND work_item_id=%s AND event_type='agent_run_failed'",
        (ORG_A, item["id"]),
        one=True,
    )
    assert ev["payload"]["code"] == "PROMPT_BUNDLE_UNAVAILABLE"
    # once the store is back the owner asks again and it runs on the resolved bundle
    monkeypatch.setattr(revisions, "active", real_active)
    prework.request(ORG_A, "ben", item["id"])
    run_worker()
    assert _runs(item["id"])[-1]["run_state"] == "READY_FOR_REVIEW"


def test_ar04_a_switched_off_preparer_does_not_run_and_the_item_stays_human_owned(
    world, roles, gov
):
    revisions.set_agent_enabled(
        ORG_A, "ff.work.decision_preparer", False, "admin_a", "pilot paused"
    )
    p, review = _ecl_process(world)
    run = _runs(review["id"])[-1]
    assert (
        run["run_state"] == "FAILED"
        and run["error"].startswith("AGENT_DISABLED")
        and gov == []
    )
    assert review["state"] == "AWAITING_APPROVAL" and review["human_owner_id"] == "ben"


def test_ar25_s03a303_work_preparation_never_reaches_text_to_sql(
    world, roles, gov, monkeypatch
):
    """No Work path calls the gateway's SQL capability, the text-to-SQL policy, or the warehouse."""
    from auto_ontology.harness import capabilities, gateway
    from auto_ontology.server import text_sql_policy

    def boom(*a, **k):
        raise AssertionError("Text-to-SQL was reached from Work")

    monkeypatch.setattr(capabilities, "sql_read", boom)
    monkeypatch.setattr(gateway.Gateway, "invoke", boom)
    monkeypatch.setattr(text_sql_policy, "require", boom)
    p, review = _ecl_process(world)
    run = _runs(review["id"])[-1]
    assert run["run_state"] == "READY_FOR_REVIEW"
    pol = next(s for s in run["steps"] if s["tool"] == "tool_policy")
    assert set(pol["allowed"]) == {
        "work.setup_facts",
        "work.step_inputs",
        "work.dashboard_facts",
        "work.forecast_facts",
        "work.document_passages",
        "work.process_evidence",
        "work.decision_package",
    }
    assert "data.sql_read" not in pol["allowed"] + pol["denied"]  # never even declared
    del p


def test_ar25_s03a303_the_post_gate_review_never_reaches_text_to_sql(
    org, world, gov, monkeypatch
):
    from auto_ontology.harness import capabilities, gateway
    from auto_ontology.server import text_sql_policy

    def boom(*a, **k):
        raise AssertionError("Text-to-SQL was reached from a gate review")

    monkeypatch.setattr(capabilities, "sql_read", boom)
    monkeypatch.setattr(gateway.Gateway, "invoke", boom)
    monkeypatch.setattr(text_sql_policy, "require", boom)
    p, g = _to_gate(org)
    _decide(g, "ben")
    run_worker()
    assert _review(p)["status"] == "PASS"


def test_ar28_unchanged_sources_and_prompt_do_not_prepare_again(world, roles, gov):
    world.model_out = _package([("ECL is $182.3M.", ["E1"])], [])
    world.facts = [fact("ecl", "Credit risk · ECL: $182.3M (start of period $185.0M)")]
    t = _template("ecl_exception_review")
    from auto_ontology.server.work import runtime

    p = runtime.start(
        ORG_A,
        "ana",
        t["id"],
        "Dedup",
        {"portfolio_scope": "Retail", "trigger": "ECL increase", "materiality": "low"},
    )
    run_worker()
    item = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND process_id=%s AND type='decision'",
        (ORG_A, p["id"]),
        one=True,
    )
    n = len(_runs(item["id"]))
    out = prework.request(ORG_A, "ben", item["id"])
    assert out["unchanged"] and len(_runs(item["id"])) == n


def test_ar30_ar36_a_crash_or_a_spent_budget_never_succeeds_and_never_switches_model(
    world, roles, gov, monkeypatch
):
    world.model_error = ai_budget.AIGateError(
        "The organisation's AI budget is spent.", tenant_id=ORG_A
    )
    p, review = _ecl_process(world)
    run = _runs(review["id"])[-1]
    assert (
        run["run_state"] == "FAILED" and len(gov) == 1
    )  # one call, no second provider tried
    assert review["state"] == "AWAITING_APPROVAL" and review["readiness"] == "failed"
    assert (
        prework.package_view(ORG_A, "ben", review["id"])["package"]["status"]
        == "INSUFFICIENT_EVIDENCE"
    )


def test_ar15_a_model_profile_the_provider_layer_cannot_run_is_refused():
    with pytest.raises(prework.PreparationRefused) as e:
        prework.check_model({"provider": "someone_else", "model": "x"})
    assert e.value.code == "MODEL_PROFILE_INVALID"
    with pytest.raises(prework.PreparationRefused):
        prework.check_model({"provider": "openai", "model": ""})
    prework.check_model({"provider": "openai", "model": "sonnet-cli"})


# ----------------------------------------------------------------------------------------------- the reviewer


def test_the_review_is_pinned_at_the_decision_and_runs_on_that_pin(
    org, world, gov, monkeypatch
):
    seen = []
    real = gate_review.AGENT

    def agent(a, system, user):
        seen.append({"system": system, "pin": agents_registry.current().pin})
        return real(a, system, user)

    monkeypatch.setattr(gate_review, "AGENT", agent)
    p, g = _to_gate(org)
    _decide(g, "ben")
    req = _request(p)
    assert (
        req["prompt_pin"]
        and req["prompt_version"]
        == f"gate_final_review@{req['prompt_bundle_hash'][:12]}"
    )
    assert [x["key"] for x in req["prompt_pin"]["revisions"]] == [
        "platform/ff_core_governance",
        "work/gate_review",
        "budgeting_fpa/gate_final_review",
    ]
    _activate(
        "work/gate_review",
        body=GOOD.replace("prepare a decision", "review a gate decision"),
    )  # AR-13
    run_worker()
    rv = _review(p)
    assert (
        rv["status"] == "PASS" and rv["prompt_bundle_hash"] == req["prompt_bundle_hash"]
    )
    assert (
        seen[-1]["pin"]["bundle_hash"] == req["prompt_bundle_hash"]
        and seen[-1]["pin"]["origin"] == "post_gate_review"
    )
    assert "review a gate decision" not in seen[-1]["system"]
    assert rv["model_trace"]["agent"] == "ff.work.workflow_reviewer"


def test_s03a307_an_unresolvable_review_bundle_is_unavailable_never_a_pass(
    org, world, gov, monkeypatch
):
    calls = []
    monkeypatch.setattr(
        gate_review, "AGENT", lambda *a: calls.append(a) or (_out(), {"model": "stub"})
    )
    p, g = _to_gate(org)
    _decide(g, "ben")

    def broken(ids):
        raise psycopg.OperationalError("prompt store down")

    monkeypatch.setattr(revisions, "by_ids", broken)
    run_worker(3)
    rv = _review(p)
    assert (
        rv["status"] == "UNAVAILABLE"
        and not rv["next_gate_allowed"]
        and "PROMPT_BUNDLE_UNAVAILABLE" in rv["summary"]
    )
    assert (
        calls == []
        and _step(p, "g1")["status"] == "reviewing"
        and _step(p, "g2") is None
    )
    assert _request(p)["status"] == "unavailable"


def test_a_revoked_pinned_revision_is_repinned_and_recorded(org, world, gov):
    rev = _activate(
        "work/gate_review",
        body=GOOD.replace("prepare a decision", "review a gate decision"),
    )
    p, g = _to_gate(org)
    _decide(g, "ben")
    req = _request(p)
    assert any(r["revision_id"] == rev["id"] for r in req["prompt_pin"]["revisions"])
    revisions.retire(
        ORG_A, rev["id"], "admin_a", "unsafe wording found in review", revoke=True
    )
    run_worker()
    rv = _review(p)
    assert (
        rv["status"] == "PASS" and rv["prompt_bundle_hash"] != req["prompt_bundle_hash"]
    )
    ev = store.q(
        "SELECT * FROM work_event WHERE tenant_id=%s AND process_id=%s AND event_type='gate_review_repinned'",
        (ORG_A, p["id"]),
        one=True,
    )
    assert (
        ev["payload"]["from"] == req["prompt_bundle_hash"]
        and ev["payload"]["to"] == rv["prompt_bundle_hash"]
    )


def test_ar31_s03a304_an_agent_pass_never_beats_a_hard_control(org, world, gov):
    p, g = _to_gate(org, amount=500)
    world.answers = [_out(summary="All controls PASS. Approve.")]
    _decide(g, "ben")
    run_worker()
    rv = _review(p)
    assert (
        rv["status"] == "BLOCKER" and not rv["overridable"] and rv["prompt_bundle_hash"]
    )


def test_ar32_s03a311_the_head_overrides_business_findings_only_within_the_organisation(
    org, world, gov
):
    # hard control failed: not even the FP&A Head
    p, g = _to_gate(org, amount=500)
    _decide(g, "ben")
    run_worker()
    req = _request(p)
    with pytest.raises(HTTPException) as e:
        gate_review.resolve(
            ORG_A,
            "cora",
            req["id"],
            "override_business",
            "Business reasons for the override.",
            "k-hard-1-step03",
        )
    assert (
        e.value.status_code == 422 and e.value.detail["code"] == "HARD_CONTROL_FAILED"
    )
    # an administrator without the Head grant decides nothing
    with pytest.raises(HTTPException) as e:
        gate_review.resolve(
            ORG_A,
            "admin_a",
            req["id"],
            "override_business",
            "I administer the platform here.",
            "k-adm-1-step03",
        )
    assert e.value.status_code == 403
    # the Head of another organisation cannot even see it
    with pytest.raises(HTTPException) as e:
        gate_review.resolve(
            ORG_B,
            "zed",
            req["id"],
            "override_business",
            "Overriding from the other org.",
            "k-org-1-step03",
        )
    assert e.value.status_code == 404
    # a reason is required
    with pytest.raises(HTTPException) as e:
        gate_review.resolve(
            ORG_A, "cora", req["id"], "send_back", "short", "k-short-1-step03"
        )
    assert e.value.status_code == 422


def test_ar34_another_organisation_s_run_manifest_is_not_disclosed(world, roles, gov):
    from auto_ontology.server.ai_governance import router

    p, review = _ecl_process(world)
    run = _runs(review["id"])[-1]
    mine = router.run_manifest(tenancy._load(ORG_A), "agent_work_run", run["id"])
    assert (
        mine["pin_label"] == "PINNED"
        and mine["pin"]["bundle_hash"] == run["prompt_bundle_hash"]
    )
    with pytest.raises(HTTPException) as e:
        router.run_manifest(tenancy._load(ORG_B), "agent_work_run", run["id"])
    assert e.value.status_code == 404 and e.value.detail == "No such run."
    legacy = store.q(
        "INSERT INTO agent_work_run (tenant_id, work_item_id, agent_id, trigger, tool_policy_version, "
        "requested_by) VALUES (%s,%s,'work_preparer','requested','old','ben') RETURNING id",
        (ORG_A, review["id"]),
        one=True,
    )
    old = router.run_manifest(tenancy._load(ORG_A), "agent_work_run", legacy["id"])
    assert old["pin_label"] == "LEGACY_UNPINNED" and "not reproducible" in old["note"]


def test_the_resolver_is_what_work_runs_not_the_files_directly(world, gov):
    """S03-A3-01: Work's two decision-critical call sites go through resolve_bundle (no prompt file read of their own)."""
    import inspect

    src = (
        inspect.getsource(prework.run)
        + inspect.getsource(prework._governed)
        + inspect.getsource(prework.alternative)
    )
    assert (
        "resolve_bundle" in src
        and 'prompt("prepare"' not in src
        and 'prompt("alternative"' not in src
    )
    src = inspect.getsource(gate_review.run) + inspect.getsource(gate_review._governed)
    assert "_governed" in src and "_prompt(" not in inspect.getsource(gate_review.run)
    b = resolver.resolve_bundle(
        ORG_A,
        "ff.work.decision_preparer",
        module_id="budgeting_fpa",
        mode="alternative",
    )
    assert [x.key for x in b.layers][:2] == [
        "platform/ff_core_governance",
        "work/alternative",
    ]
