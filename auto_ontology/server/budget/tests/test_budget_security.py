"""Security, concurrency, widgets and agents of Budget Submissions (Step 07 §7, §9, §10; BD-001, BD-012, BD-015…BD-030,
BD-086…BD-092): the wizard refuses a cycle without an approved target set; a budget owner sees and edits only their
own unit and never accepts it; stale and replayed writes; atomic batches; the HTTP contract (no authority in a body,
typed errors); the widgets read the same figures and deny a unit-only reader; the agents draft, read and propose only."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from auto_ontology.server import text_sql_policy
from auto_ontology.server.budget import agent
from auto_ontology.server.budget import service as B
from auto_ontology.server.budget import store
from auto_ontology.server.widgets import execute, registry
from auto_ontology.server.work.tests.conftest import run_worker

from .conftest import budget_body, k
from .test_budget_flow import (
    code,
    fill,
    on_target_items,
    open_cycle,
    review_unit,
    submit_unit,
    subs,
)


def _client(uid: str, tenant_id: str) -> TestClient:
    from auto_ontology.server.budget.router import router

    app = FastAPI()

    @app.middleware("http")
    async def scope(request: Request, call_next):  # noqa: ANN001,ANN202
        class S:
            pass

        s = S()
        s.tenant_id, s.user_id = tenant_id, uid
        request.state.tenant_scope = s
        return await call_next(request)

    app.include_router(router, prefix="/api")
    return TestClient(app)


def test_bd001_no_project_and_no_cycle_without_an_approved_target_set(bq):
    from auto_ontology.server.projects import service as P

    tpl = {x["key"]: x for x in P.templates_for(bq["tenant"], bq["analyst"])}
    assert (
        tpl["W01S"]["can_start"]
        and "reconciled budget draft" in tpl["W01S"]["deliverable"]
    )
    assert tpl["W01"]["can_start"]  # the target-setting project type stays
    p = P.plan(bq["tenant"], bq["analyst"], budget_body(bq))
    assert not p["ready_to_create"]
    assert any(
        "No target set is approved for FY2027" in b["message"]
        for b in p["blocking_errors"]
    )
    assert B.target_gate(bq["tenant"], 2027)["ok"] is False


def test_bd015_bd030_owner_scope_self_review_concurrency_and_atomic_batches(bp):
    t = bp["tenant"]
    c = open_cycle(bp)
    run_worker()
    u = subs(bp, c)
    saeed, mariam = bp["owners"]["ob-ups"], bp["owners"]["ob-mid"]
    ups = u["ob-ups"]["submission_id"]
    # BD-015 / BD-091: an owner sees their own unit only — another unit is 404, the group cycle 403, no figures
    with pytest.raises(HTTPException) as e:
        B.submission_view(t, mariam, ups)
    assert code(e) == (404, "NOT_FOUND")
    with pytest.raises(HTTPException) as e:
        B.cycle_view(t, saeed, c["cycle_id"])
    assert e.value.status_code == 403
    pv = B.project_view(t, saeed, bp["project"])
    assert pv["cycle"] is None and pv["own_submissions"] == [
        {"submission_id": ups, "bu_id": "ob-ups"}
    ]
    # BD-018: someone without the owner's grant cannot edit, even FP&A
    with pytest.raises(HTTPException) as e:
        B.save_lines(
            t,
            bp["analyst"],
            ups,
            {"expected_revision": 0, "changes": [], "idempotency_key": k()},
        )
    assert e.value.status_code == 403
    v = B.submission_view(t, saeed, ups)
    cc = v["cost_centers"][0]["cost_center_id"]
    good = {
        "cost_center_id": cc,
        "account_id": "gl-400000",
        "period": "2027-05",
        "amount": "1000.00",
    }
    # BD-026: one invalid row → nothing written; BD-021 closed month; BD-019 unknown account; sign
    for bad in (
        {**good, "period": "2026-10"},
        {**good, "account_id": "gl-999999"},
        {**good, "amount": "-5"},
        {**good, "cost_center_id": "occ-mid-ops"},
    ):
        with pytest.raises(HTTPException) as e:
            B.save_lines(
                t,
                saeed,
                ups,
                {
                    "expected_revision": 0,
                    "changes": [good, bad],
                    "reason": "Batch.",
                    "idempotency_key": k(),
                },
            )
        assert e.value.status_code == 422, bad
    assert B.submission_view(t, saeed, ups)["latest_revision"] == 0
    # BD-023…025: precondition, stale revision, idempotent replay, key reuse with another body
    with pytest.raises(HTTPException) as e:
        B.save_lines(t, saeed, ups, {"changes": [good], "idempotency_key": k()})
    assert code(e) == (428, "PRECONDITION_REQUIRED")
    key = k()
    r1 = B.save_lines(
        t,
        saeed,
        ups,
        {
            "expected_revision": 0,
            "changes": [good],
            "reason": "May revenue.",
            "idempotency_key": key,
        },
    )
    r2 = B.save_lines(
        t,
        saeed,
        ups,
        {
            "expected_revision": 0,
            "changes": [good],
            "reason": "May revenue.",
            "idempotency_key": key,
        },
    )
    assert (
        r2["replayed"]
        and r2["new_revision_id"] == r1["new_revision_id"]
        and r1["revision_no"] == 1
    )
    with pytest.raises(HTTPException) as e:
        B.save_lines(
            t,
            saeed,
            ups,
            {
                "expected_revision": 0,
                "changes": [{**good, "amount": "2.00"}],
                "idempotency_key": key,
            },
        )
    assert code(e) == (409, "IDEMPOTENCY_KEY_REUSED")
    with pytest.raises(HTTPException) as e:
        B.save_lines(
            t,
            saeed,
            ups,
            {
                "expected_revision": 0,
                "changes": [{**good, "amount": "3.00"}],
                "idempotency_key": k(),
            },
        )
    assert code(e) == (409, "STALE_REVISION")
    # BD-027: an incomplete budget (one month) is never submitted
    v = B.submission_view(t, saeed, ups)
    assert v["status"] == "IN_PROGRESS" and "BV-H02" in v["summary"]["hard_failures"]
    with pytest.raises(HTTPException) as e:
        B.submit(
            t,
            saeed,
            ups,
            {
                "expected_revision": 1,
                "expected_content_hash": v["content_hash"],
                "rationale": "Please take it as it is.",
                "idempotency_key": k(),
            },
        )
    assert code(e) == (422, "HARD_CONTROL_FAILED")
    # complete it, submit; BD-016/017: the owner never accepts their own budget (no review grant, and SoD)
    fill(bp, ups, saeed, on_target_items(c, "ob-ups"))
    s1 = submit_unit(bp, ups, saeed)
    assert s1["status"] == "SUBMITTED"
    with pytest.raises(HTTPException) as e:
        review_unit(bp, ups, "accept", who=saeed)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # a submitted revision is locked
        B.save_lines(
            t,
            saeed,
            ups,
            {
                "expected_revision": s1["revision_no"],
                "changes": [good],
                "idempotency_key": k(),
            },
        )
    assert code(e) == (409, "SUBMITTED_LOCKED")
    # BD-017: Omar is controller AND Corporate's owner — he cannot review his own unit
    cor = u["ob-cor"]["submission_id"]
    fill(bp, cor, bp["controller"], on_target_items(c, "ob-cor"))
    submit_unit(bp, cor, bp["controller"])
    with pytest.raises(HTTPException) as e:
        review_unit(bp, cor, "accept", who=bp["controller"])
    assert e.value.status_code == 403
    acc = review_unit(bp, ups)
    assert acc["decision"] == "ACCEPTED"
    wi = store.q(
        "SELECT state FROM work_item WHERE tenant_id=%s AND id=%s",
        (t, u["ob-ups"]["work_item_id"]),
        one=True,
    )
    assert wi["state"] == "COMPLETED"
    with pytest.raises(
        HTTPException
    ) as e:  # BD-030: an accepted revision is never edited
        B.save_lines(
            t,
            saeed,
            ups,
            {
                "expected_revision": s1["revision_no"],
                "changes": [good],
                "idempotency_key": k(),
            },
        )
    assert code(e) == (409, "ACCEPTED_IMMUTABLE")


def test_http_contract_widgets_and_agents(bp, monkeypatch):
    t = bp["tenant"]
    c = _client(bp["analyst"], t)
    assert c.get("/api/budget/v1/state").json()["budget_submissions_v1"] is True
    r = c.post(
        "/api/budget/v1/cycles",
        json={
            "project_id": bp["project"],
            "idempotency_key": k(),
            "tenant_id": "org_beta",
        },
    )
    assert (
        r.status_code == 422
    )  # an authority field in a body is refused, never trusted
    r = c.post(
        "/api/budget/v1/cycles",
        json={"project_id": bp["project"], "idempotency_key": k()},
    )
    assert r.status_code == 201, r.text
    cyc = r.json()
    by = {x["bu_id"]: x for x in cyc["units"]}
    sid = by["ob-ups"]["submission_id"]
    owner = _client(bp["owners"]["ob-ups"], t)
    r = owner.post(
        f"/api/budget/v1/submissions/{sid}:submit",
        json={
            "expected_revision": 0,
            "expected_content_hash": "x",
            "rationale": "Accept me now please.",
            "idempotency_key": k(),
            "status": "ACCEPTED",
        },
    )
    assert r.status_code == 422  # a status in the body is not a field
    r = owner.post(
        f"/api/budget/v1/submissions/{sid}/spread:preview",
        json={
            "cost_center_id": "occ-x",
            "account_id": "gl-400000",
            "annual_amount": "100",
            "method": "even",
        },
    )
    assert r.status_code == 422 and r.json()["detail"]["code"] == "SCOPE_CONFLICT"
    v = owner.get(f"/api/budget/v1/submissions/{sid}").json()
    r = owner.post(
        f"/api/budget/v1/submissions/{sid}/spread:preview",
        json={
            "cost_center_id": v["cost_centers"][0]["cost_center_id"],
            "account_id": "gl-400000",
            "annual_amount": "100.00",
            "method": "even",
        },
    )
    pv = r.json()
    assert (
        r.status_code == 200
        and pv["sum"] == "100.00"
        and len(pv["months"]) == 12
        and pv["committed"] is False
    )
    other = _client(bp["owners"]["ob-mid"], t)
    assert other.get(f"/api/budget/v1/submissions/{sid}").status_code == 404
    assert _client(bp["analyst"], "org_beta").get(
        f"/api/budget/v1/cycles/{cyc['cycle_id']}"
    ).status_code in (403, 404)
    assert c.get("/api/budget/v1/latest").json()["cycle_id"] == cyc["cycle_id"]
    assert (
        owner.get("/api/budget/v1/latest").json()["cycle_id"] is None
    )  # no existence disclosure

    # widgets: same figures as the service, and a unit-only reader is denied (BD-091/092)
    execute.invalidate()

    def ev(user: str, lid: str, cfg: dict | None = None) -> dict:
        _st, rev = registry.readable(t, user, lid)
        return execute.evaluate(
            bp["tenants"][t], user, lid, rev, cfg or {}, use_cache=True
        ).model_dump()

    g = ev(bp["head"], "PLAN-05")
    assert g["data_status"] == "QUALIFIED" and len(g["rows"]) == 5
    assert all(x["value"] is None for x in g["rows"]) and any(
        "not zero" in x for x in g["limitations"]
    )
    assert g["series"][1]["value_class"] == "APPROVED_TARGET"
    for lid in ("PLAN-08", "PLAN-09", "CTRL-04"):
        assert ev(bp["head"], lid)["data_status"] == "EMPTY"
    for lid in ("PLAN-05", "PLAN-08", "PLAN-09", "CTRL-04"):
        x = ev(bp["owners"]["ob-ups"], lid)
        assert x["data_status"] == "ACCESS_DENIED" and x["rows"] == [], lid

    # agents: drafts only, read/propose tools, no approval tool, no Text-to-SQL in the background (BD-088…090)
    pol = agent.tool_policy()
    assert (
        pol["authority"] == ["read", "propose"] and "data.sql_read" in pol["forbidden"]
    )
    assert not {
        "budget.submit",
        "budget.review",
        "work.decide",
        "budget.lines_batch",
    } & set(pol["tools"])
    with pytest.raises(Exception):  # noqa: B017 — the background origin is refused Text-to-SQL
        agent.require_no_sql()
    assert text_sql_policy.allowed("agent_task") is False
    with pytest.raises(HTTPException) as e:
        agent.draft_prompts(t, bp["analyst"], "")
    assert e.value.status_code == 403
    out = agent.draft_prompts(t, "admin_q", "Step 07 drafts.")
    assert len(out["drafts"]) == 6 and {d["status"] for d in out["drafts"]} == {"draft"}
    assert {d["prompt_key"] for d in out["drafts"]} >= {
        "budgeting_fpa/ff_budget_owner_guide",
        "budgeting_fpa/ff_budget_g3_final_review",
    }
