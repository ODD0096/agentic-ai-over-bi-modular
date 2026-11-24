"""Gate 06: every route is for an administrator of the caller's own organisation; another organisation's ids are not
found on any route (graph, node, impact, runs, events, export); no-store; bounds; the feature switch."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from auto_ontology.server import tenancy
from auto_ontology.server.flow import router as flow
from auto_ontology.server.flow.tests.fixtures import (
    CEDAR,
    QARNET,
    T0,
    FakeReader,
    model_call,
    sidekick_run,
)

USERS = {
    "q-admin": (QARNET, True),
    "q-member": (QARNET, False),
    "c-admin": (CEDAR, True),
}


@pytest.fixture
def client(
    reader: FakeReader, monkeypatch: pytest.MonkeyPatch
) -> tuple[TestClient, list[Any]]:
    denials: list[Any] = []

    def require(request: Any) -> Any:
        uid = request.headers.get(tenancy.USER_HEADER)
        if uid not in USERS:
            raise HTTPException(403, "no organisation")
        return USERS[uid][0]

    monkeypatch.setattr(tenancy, "require", require)
    monkeypatch.setattr(
        tenancy,
        "is_org_admin",
        lambda uid, tid: (
            uid in USERS and USERS[uid][1] and USERS[uid][0].tenant_id == tid
        ),
    )
    monkeypatch.setattr(tenancy, "record_denial", lambda *a: denials.append(a))
    monkeypatch.setattr(flow, "READER", reader)
    monkeypatch.setattr(flow, "_hits", {})
    reader.sidekick[QARNET.tenant_id] = [sidekick_run("sk_q")]
    reader.model[(QARNET.tenant_id, "sk_q")] = [model_call(1, "cos.chief_of_staff", T0)]
    app = FastAPI()
    app.include_router(flow.router, prefix="/api")
    return TestClient(app), denials


def get(c: TestClient, uid: str, path: str, **params: Any) -> Any:
    return c.get(
        f"/api/admin/data-ops/flow{path}",
        params=params,
        headers={tenancy.USER_HEADER: uid},
    )


ROUTES = [
    ("/facets", {}),
    ("/graph", {"view": "module", "module_id": "budgeting_fpa"}),
    ("/agent-runs", {}),
    ("/agent-runs/sk_q/events", {}),
]


def test_a_member_who_is_not_an_administrator_is_refused_everywhere(
    client: tuple[TestClient, list[Any]],
) -> None:
    c, denials = client
    for path, params in ROUTES:
        assert get(c, "q-member", path, **params).status_code == 403
    r = c.post(
        "/api/admin/data-ops/flow/export",
        json={
            "view": "module",
            "module_id": "budgeting_fpa",
            "graph_version": "abcdef",
        },
        headers={tenancy.USER_HEADER: "q-member"},
    )
    assert r.status_code == 403
    assert len(denials) == len(ROUTES) + 1 and all(
        d[2] == "admin:data-ops:flow" for d in denials
    )
    assert get(c, "stranger", "/facets").status_code == 403


def test_responses_are_private_and_never_cached(
    client: tuple[TestClient, list[Any]],
) -> None:
    c, _ = client
    r = get(c, "q-admin", "/graph", view="module", module_id="budgeting_fpa")
    assert r.status_code == 200 and r.headers["cache-control"] == "private, no-store"
    body = r.json()
    assert body["policy_version"] and body["as_of"] and body["graph_version"]


def test_another_organisations_ids_are_not_found_on_any_route(
    client: tuple[TestClient, list[Any]],
) -> None:
    c, _ = client
    q = get(c, "q-admin", "/graph", view="module", module_id="budgeting_fpa").json()
    foreign = next(n["id"] for n in q["nodes"] if n["label"] == "Finance Actuals")
    # Cedarline has the same module, pipeline and run ids, but not Qarnet's node ids, threads or runs
    assert (
        get(
            c, "c-admin", f"/nodes/{foreign}", view="module", module_id="budgeting_fpa"
        ).status_code
        == 404
    )
    assert (
        get(
            c,
            "c-admin",
            "/impact",
            node_id=foreign,
            view="module",
            module_id="budgeting_fpa",
        ).status_code
        == 404
    )
    assert (
        get(c, "c-admin", "/graph", view="lineage", subject_id=foreign).status_code
        == 404
    )
    assert (
        get(
            c,
            "c-admin",
            "/graph",
            view="agent",
            agent_id="cos.chief_of_staff",
            run_id="sk_q",
        ).status_code
        == 404
    )
    assert get(c, "c-admin", "/agent-runs/sk_q/events").status_code == 404
    assert get(c, "c-admin", "/agent-runs").json()["runs"] == []
    own = get(c, "c-admin", "/graph", view="module", module_id="budgeting_fpa").json()
    assert not {n["id"] for n in own["nodes"]} & {n["id"] for n in q["nodes"]}
    facets = get(c, "c-admin", "/facets").json()
    assert facets["organisation"] == "Cedarline" and foreign not in str(facets)


def test_node_detail_and_impact_for_the_callers_own_graph(
    client: tuple[TestClient, list[Any]],
) -> None:
    c, _ = client
    q = get(c, "q-admin", "/graph", view="module", module_id="budgeting_fpa").json()
    fa = next(n["id"] for n in q["nodes"] if n["label"] == "Finance Actuals")
    d = get(
        c,
        "q-admin",
        f"/nodes/{fa}",
        view="module",
        module_id="budgeting_fpa",
        tab="quality",
    ).json()
    assert d["tab"] == "quality" and set(d["tabs"]) == {
        "overview",
        "quality",
        "lineage",
        "runs",
        "usage",
        "access",
    }
    imp = get(
        c, "q-admin", "/impact", node_id=fa, view="module", module_id="budgeting_fpa"
    ).json()
    assert imp["affected"] and imp["direction"] == "downstream"


def test_bounds_and_bad_input_are_refused(client: tuple[TestClient, list[Any]]) -> None:
    c, _ = client
    assert (
        get(
            c, "q-admin", "/graph", view="module", module_id="budgeting_fpa", depth=9
        ).status_code
        == 422
    )
    assert (
        get(
            c, "q-admin", "/graph", view="module", module_id="budgeting_fpa", limit=500
        ).status_code
        == 422
    )
    assert get(c, "q-admin", "/graph", view="everything").status_code == 422
    assert (
        get(c, "q-admin", "/graph", view="module", module_id="x'; drop").status_code
        == 422
    )
    assert get(c, "q-admin", "/graph", view="module").status_code == 422
    assert (
        get(
            c,
            "q-admin",
            "/graph",
            view="module",
            module_id="budgeting_fpa",
            as_of="2999-01-01",
        ).status_code
        == 422
    )
    assert get(c, "q-admin", "/agent-runs/sk_q/events", limit=1000).status_code == 422
    assert (
        get(
            c, "q-admin", "/graph", view="module", module_id="no_such_module"
        ).status_code
        == 404
    )


def test_export_rebuilds_the_same_view_and_refuses_a_stale_version(
    client: tuple[TestClient, list[Any]],
) -> None:
    c, _ = client
    q = get(c, "q-admin", "/graph", view="module", module_id="budgeting_fpa").json()
    h = {tenancy.USER_HEADER: "q-admin"}
    body = {"view": "module", "module_id": "budgeting_fpa"}
    ok = c.post(
        "/api/admin/data-ops/flow/export",
        json={**body, "graph_version": q["graph_version"]},
        headers=h,
    )
    assert (
        ok.status_code == 200
        and ok.json()["nodes"] == q["nodes"]
        and ok.json()["legend"]
    )
    stale = c.post(
        "/api/admin/data-ops/flow/export",
        json={**body, "graph_version": "000000"},
        headers=h,
    )
    assert (
        stale.status_code == 409
        and stale.json()["detail"]["code"] == "REVISION_MISMATCH"
    )


def test_the_rate_limit_and_the_feature_switch(
    client: tuple[TestClient, list[Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    c, _ = client
    monkeypatch.setattr(flow, "RATE_PER_MIN", 2)
    assert get(c, "q-admin", "/agent-runs").status_code == 200
    assert get(c, "q-admin", "/agent-runs").status_code == 200
    assert get(c, "q-admin", "/agent-runs").status_code == 429
    monkeypatch.setenv("FRONTIER_FLOW_EXPLORER", "0")
    assert get(c, "c-admin", "/facets").status_code == 404
