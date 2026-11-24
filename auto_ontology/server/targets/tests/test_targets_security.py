"""Security, authority and agents of Target Processing (Step 06 §8.3–8.4, §10, §17.4–17.5): the HTTP contract (no
authority in a body, typed errors, cross-tenant 404), roles (a data steward or a BU owner prepares nothing, sees no
group figure), the rollback switch, and the agents (drafts only, read/propose, no Text-to-SQL, no approval tool)."""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from auto_ontology.server import agents_registry, text_sql_policy
from auto_ontology.server.targets import agent
from auto_ontology.server.targets import service as T

from .conftest import k
from .test_targets_flow import TARGETS, code, open_pkg


def _client(uid: str, tenant_id: str) -> TestClient:
    from auto_ontology.server.targets.router import router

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


def test_http_contract_authority_is_never_in_the_body_and_errors_are_typed(tp):
    t = tp["tenant"]
    c = _client(tp["analyst"], t)
    assert c.get("/api/targets/v1/state").json()["targets_v1"] is True
    r = c.post(
        "/api/targets/v1/packages",
        json={
            "project_id": tp["project"],
            "idempotency_key": k(),
            "tenant_id": "org_beta",
        },
    )
    assert (
        r.status_code == 422
    )  # an authority field in the body is refused, never trusted
    r = c.post(
        "/api/targets/v1/packages",
        json={"project_id": tp["project"], "idempotency_key": k()},
    )
    assert r.status_code == 201, r.text
    pid = r.json()["package_id"]
    assert (
        c.get("/api/targets/v1/definitions?fiscal_year=2027").json()["metrics"][0][
            "metric_id"
        ]
        == "REV_FY"
    )
    r = c.post(
        f"/api/targets/v1/packages/{pid}/targets:save",
        json={
            "expected_revision": 1,
            "targets": TARGETS,
            "reason": "Through the API.",
            "idempotency_key": k(),
            "status": "APPROVED_FOR_BUDGET_SUBMISSIONS",
        },
    )
    assert r.status_code == 422  # a status in the body is not a field
    r = c.post(
        f"/api/targets/v1/packages/{pid}/targets:save",
        json={
            "expected_revision": 1,
            "targets": TARGETS,
            "reason": "Through the API.",
            "idempotency_key": k(),
        },
    )
    assert r.status_code == 201 and r.json()["revision"] == 2
    r = c.post(
        f"/api/targets/v1/packages/{pid}/targets:save",
        json={
            "expected_revision": 1,
            "targets": TARGETS,
            "reason": "Stale tab.",
            "idempotency_key": k(),
        },
    )
    assert r.status_code == 409 and r.json()["detail"]["code"] == "STALE_REVISION"
    r = c.post(
        f"/api/targets/v1/packages/{pid}/allocations:preview",
        json={
            "expected_revision": 2,
            "metric_id": "CASH_YE",
            "method": "EQUAL",
            "rationale": "Split the cash.",
        },
    )
    assert (
        r.status_code == 422 and r.json()["detail"]["code"] == "NON_ADDITIVE_ALLOCATION"
    )
    r = c.post(
        f"/api/targets/v1/packages/{pid}/calculate", json={"expected_revision": 2}
    )
    assert r.status_code == 201 and "TP-H08" in r.json()["summary"]["hard_failures"]
    assert (
        c.get(f"/api/targets/v1/packages/{pid}/validation").json()["run"]["run_no"] == 1
    )
    assert (
        c.get(f"/api/targets/v1/projects/{tp['project']}").json()["package"][
            "package_id"
        ]
        == pid
    )
    assert (
        c.get(f"/api/targets/v1/packages/{pid}/decision-brief").json()["recommendation"]
        is None
    )
    assert (
        c.get(f"/api/targets/v1/approved/{tp['process']}").json()["detail"]["code"]
        == "NOT_APPROVED"
    )
    # another organisation's id: 404, nothing disclosed
    other = _client("zed", "org_beta")
    for path in (
        f"/api/targets/v1/packages/{pid}",
        f"/api/targets/v1/projects/{tp['project']}",
    ):
        r = other.get(path)
        assert r.status_code in (403, 404) and "Revenue" not in r.text
    assert _client("outsider", t).get(
        f"/api/targets/v1/packages/{pid}"
    ).status_code in (403, 404)


def test_tp044_tp046_tp047_roles_and_scope(tp):
    t = tp["tenant"]
    steward = tp["steward"]  # Data Steward: reads FP&A, prepares and approves no target
    with pytest.raises(HTTPException) as e:
        T.create(t, steward, {"project_id": tp["project"], "idempotency_key": k()})
    assert e.value.status_code in (403, 404)
    pkg = open_pkg(tp)
    with pytest.raises(
        HTTPException
    ) as e:  # a business-unit owner: no group figure (TP-047)
        T.get(t, tp["bu_owner"], pkg["package_id"])
    assert e.value.status_code in (403, 404)
    with pytest.raises(HTTPException) as e:
        T.save_targets(
            t,
            tp["controller"],
            pkg["package_id"],
            {
                "expected_revision": 1,
                "targets": TARGETS,
                "reason": "Controller tries to set targets.",
                "idempotency_key": k(),
            },
        )
    assert code(e)[0] == 403  # a Financial Controller reviews, never prepares targets
    view = T.get(t, tp["controller"], pkg["package_id"])  # …but may read them
    assert (
        view["actions"]["edit"]["allowed"] is False
        and view["actions"]["submit"]["allowed"] is False
    )


def test_flag_off_is_a_typed_503_and_gate_checks_fail_closed(tp, monkeypatch):
    t = tp["tenant"]
    pkg = open_pkg(tp)
    monkeypatch.setenv("FF_TARGETS_V1", "0")
    r = _client(tp["analyst"], t).get(f"/api/targets/v1/packages/{pkg['package_id']}")
    assert r.status_code == 503 and r.json()["detail"]["code"] == "NOT_ENABLED"
    from auto_ontology.server.work import gates, store

    gates.load_providers()
    proc = store.q(
        "SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s",
        (t, tp["process"]),
        one=True,
    )
    res = gates.preview(gates.Ctx(t, proc), "tp_package_submitted")
    assert res["ok"] is False and res["unavailable"]
    monkeypatch.setenv("FF_TARGETS_V1", "1")
    assert (
        T.get(t, tp["analyst"], pkg["package_id"])["revision"] == 1
    )  # nothing deleted while off


def test_tp064_tp067_tp069_agents_read_and_propose_only_and_never_sql(tp):
    pol = agent.tool_policy()
    assert "data.sql_read" not in pol["tools"] and pol["text_to_sql"] is False
    assert set(pol["authority"]) == {"read", "propose"}
    assert not any(x.endswith(("approve", "submit", "save")) for x in pol["tools"])
    with pytest.raises(text_sql_policy.TextSqlRefused):
        agent.require_no_sql()
    a = agents_registry.LOGICAL_BY_ID["ff.fpa.target_advisor"]
    assert set(a.authority) <= {"read", "propose"} and a.status == "draft"
    with pytest.raises(HTTPException) as e:
        agent.draft_prompts(tp["tenant"], tp["head"], "")
    assert e.value.status_code == 403
    out = agent.draft_prompts(tp["tenant"], "admin_q", "")
    assert len(out["drafts"]) == 6 and {d["status"] for d in out["drafts"]} == {"draft"}
    assert {d["prompt_key"] for d in out["drafts"]} >= {
        "budgeting_fpa/ff_target_advisor",
        "budgeting_fpa/ff_targets_g1_decision_preparer",
    }
    assert all(not d["policy_findings"] for d in out["drafts"]), out["drafts"]
    from auto_ontology.server.ai_governance import revisions

    body = revisions.shipped_body("budgeting_fpa/ff_targets_advisor")
    assert "never fabricate values" in body and "Do not approve targets" in body
    g1 = revisions.shipped_body("budgeting_fpa/ff_targets_g1_decision_preparer")
    assert (
        "3-step target-setting process" in g1
        and "W01 G1 (Set Scope & Targets)" not in g1
    )
