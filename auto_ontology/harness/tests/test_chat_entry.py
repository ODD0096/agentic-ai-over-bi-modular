"""The chat entry point (ADR-14, T-9) and the answer label render path (ADR-15, F-12).

A chat turn opens only for a message typed in the composer, the gateway's record decides what a turn allows, a new
message ends the earlier turn, and a renderer shows the stored verification's label, never one of its own.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from auto_ontology.harness import answer_labels, identity, runtime
from auto_ontology.harness.capabilities import register_all
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.router import router
from auto_ontology.harness.tests.helpers import BANK, ENERGY, ctx
from auto_ontology.harness.verify import LabelError, claim_ref

H = {"x-auto-ontology-user-id": "u-1"}
COMPOSER = {**H, "x-harness-chat-entry": "composer"}
DATA_Q = "how many sales rows do we have per month"


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    tenants = {"u-1": ENERGY, "u-2": ENERGY, "u-bank": BANK}
    real = identity.context_for_user
    monkeypatch.setattr(
        identity,
        "context_for_user",
        lambda uid, **kw: real(
            uid,
            conversation_id=kw.get("conversation_id"),
            tenant_lookup=tenants.get,
            admin_check=lambda u: False,
        ),
    )
    monkeypatch.setattr(runtime, "_gateway", register_all(Gateway()))
    monkeypatch.setenv("FRONTIER_HARNESS_ENABLED", "1")
    return TestClient(app)


def _sql(client: TestClient, turn_id: str | None, headers: dict = H) -> dict:
    body = {"capability_id": "data.sql_read", "input": {"sql": "select 1"}}
    if turn_id:
        body["turn_id"] = turn_id
    return client.post("/api/harness/v1/invoke", headers=headers, json=body).json()


@pytest.fixture
def no_warehouse(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from auto_ontology.harness import capabilities as caps

    touched: list[str] = []

    def pool_for(db: str):  # noqa: ANN202
        touched.append(db)
        raise RuntimeError("warehouse not reached in this test")

    monkeypatch.setattr(caps, "pool_for", pool_for)
    return touched


def test_routes_404_with_the_flag_off(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("FRONTIER_HARNESS_ENABLED")
    assert (
        client.post(
            "/api/harness/v1/chat/turns", headers=COMPOSER, json={"message": DATA_Q}
        ).status_code
        == 404
    )
    assert (
        client.delete("/api/harness/v1/chat/turns/abcdefgh", headers=H).status_code
        == 404
    )
    assert (
        client.get("/api/harness/v1/verifications/v1/labels", headers=H).status_code
        == 404
    )


@pytest.mark.parametrize(
    "entry", [None, "", "tile", "suggestion", "agent", "composer2"]
)
def test_only_the_composer_opens_a_turn(client: TestClient, entry: str | None) -> None:
    headers = dict(H) if entry is None else {**H, "x-harness-chat-entry": entry}
    r = client.post(
        "/api/harness/v1/chat/turns", headers=headers, json={"message": DATA_Q}
    )
    assert r.status_code == 403 and "composer" in r.json()["detail"]


def test_body_cannot_set_the_turn(client: TestClient) -> None:
    for extra in (
        {"turn_id": "abcdefgh"},
        {"origin": "user_chat_turn"},
        {"data_question": True},
        {"basis": "explicit"},
    ):
        r = client.post(
            "/api/harness/v1/chat/turns",
            headers=COMPOSER,
            json={"message": DATA_Q, **extra},
        )
        assert r.status_code == 422, extra


def test_composer_turn_runs_sql_then_closes(
    client: TestClient, no_warehouse: list[str]
) -> None:
    r = client.post(
        "/api/harness/v1/chat/turns",
        headers=COMPOSER,
        json={"message": DATA_Q, "conversation_id": "c1"},
    )
    assert r.status_code == 201
    turn = r.json()
    assert (
        turn["data_question"] is True
        and turn["basis"] == "classified"
        and turn["max_calls"] == 8
    )
    out = _sql(client, turn["turn_id"])
    assert out["status"] != "denied", (
        out
    )  # admitted by policy; the warehouse stub then fails it
    assert no_warehouse
    assert (
        client.delete(
            f"/api/harness/v1/chat/turns/{turn['turn_id']}", headers=H
        ).status_code
        == 204
    )
    after = _sql(client, turn["turn_id"])
    assert after["status"] == "denied" and "direct_api" in after["policy"]["reason"]


def test_non_data_message_opens_a_turn_without_sql(
    client: TestClient, no_warehouse: list[str]
) -> None:
    turn = client.post(
        "/api/harness/v1/chat/turns",
        headers=COMPOSER,
        json={"message": "thanks, that is all"},
    ).json()
    assert turn["data_question"] is False
    out = _sql(client, turn["turn_id"])
    assert (
        out["status"] == "denied"
        and "not a question about the data" in out["policy"]["reason"]
    )
    assert no_warehouse == []


def test_explicit_mark_is_the_users_choice(client: TestClient) -> None:
    turn = client.post(
        "/api/harness/v1/chat/turns",
        headers=COMPOSER,
        json={"message": "and the other one?", "marked_as_data_question": True},
    ).json()
    assert turn["data_question"] is True and turn["basis"] == "explicit"


def test_forged_or_foreign_turn_ids_are_plain_api_calls(
    client: TestClient, no_warehouse: list[str]
) -> None:
    mine = client.post(
        "/api/harness/v1/chat/turns", headers=COMPOSER, json={"message": DATA_Q}
    ).json()["turn_id"]
    forged = _sql(client, "f" * 32)
    assert forged["status"] == "denied" and "direct_api" in forged["policy"]["reason"]
    other = _sql(
        client, mine, headers={"x-auto-ontology-user-id": "u-2"}
    )  # same tenant, another user
    assert other["status"] == "denied" and "direct_api" in other["policy"]["reason"]
    # and that user cannot close it either
    client.delete(
        f"/api/harness/v1/chat/turns/{mine}", headers={"x-auto-ontology-user-id": "u-2"}
    )
    assert _sql(client, mine)["status"] != "denied"
    assert (
        len(no_warehouse) == 1
    )  # only the owner's own call reached the warehouse stub


def test_a_new_message_ends_the_earlier_turn_in_that_conversation() -> None:
    gw = Gateway()
    base = ctx(ENERGY, "u-1")
    import dataclasses

    c1 = dataclasses.replace(base, conversation_id="c1")
    c2 = dataclasses.replace(base, conversation_id="c2")
    first = gw.open_turn(c1, message=DATA_Q)
    other = gw.open_turn(c2, message=DATA_Q)
    second = gw.open_turn(c1, message=DATA_Q)
    tid = lambda t: t.invocation.turn_id  # noqa: E731
    assert gw.resume_turn(base, tid(first)).invocation.origin == "direct_api"
    assert gw.resume_turn(base, tid(second)).invocation.origin == "user_chat_turn"
    assert gw.resume_turn(base, tid(other)).invocation.origin == "user_chat_turn"


def test_open_turns_per_user_are_bounded() -> None:
    gw = Gateway(max_open_turns_per_user=2)
    import dataclasses

    base = ctx(ENERGY, "u-1")
    turns = [
        gw.open_turn(dataclasses.replace(base, conversation_id=f"c{i}"), message=DATA_Q)
        for i in range(3)
    ]
    states = [
        gw.resume_turn(base, t.invocation.turn_id).invocation.origin for t in turns
    ]
    assert states == ["direct_api", "user_chat_turn", "user_chat_turn"]
    # another user's turns are untouched by this user's cap
    theirs = gw.open_turn(ctx(ENERGY, "u-2"), message=DATA_Q)
    assert (
        gw.resume_turn(ctx(ENERGY, "u-2"), theirs.invocation.turn_id).invocation.origin
        == "user_chat_turn"
    )


# --------------------------------------------------------------------------- the label render path (ADR-15)

STORED = {
    "partial": {
        "state": "partially_verified",
        "claims": [
            {"claim": claim_ref("c-ok"), "status": "verified"},
            {"claim": claim_ref("c-bad"), "status": "rejected"},
        ],
    },
    "full": {
        "state": "verified",
        "claims": [{"claim": claim_ref("c-ok"), "status": "verified"}],
    },
}


def _fetch(_ctx, vid):  # noqa: ANN001, ANN202
    return STORED.get(vid)


def test_labels_come_from_the_stored_record() -> None:
    got = answer_labels.labels(ctx(), "partial", fetch=_fetch)
    assert got["state"] == "partially_verified" and got["found"]
    assert got["claims"][claim_ref("c-bad")] == "rejected"
    missing = answer_labels.labels(ctx(), "nope", fetch=_fetch)
    assert missing == {
        "verification_id": "nope",
        "found": False,
        "state": "unverified",
        "claims": {},
    }


def test_a_stronger_label_is_refused() -> None:
    with pytest.raises(LabelError):
        answer_labels.check(ctx(), "partial", "verified", fetch=_fetch)
    with pytest.raises(LabelError):
        answer_labels.check(
            ctx(), "partial", "verified", claim_id="c-bad", fetch=_fetch
        )
    with pytest.raises(LabelError):
        answer_labels.check(ctx(), "nope", "verified", fetch=_fetch)
    with pytest.raises(LabelError):
        answer_labels.check(
            ctx(), "partial", "unverified", fetch=_fetch
        )  # a label must match the state
    assert (
        answer_labels.check(ctx(), "partial", "verified", claim_id="c-ok", fetch=_fetch)
        == "verified"
    )
    assert answer_labels.check(ctx(), "full", "verified", fetch=_fetch) == "verified"
    assert (
        answer_labels.check(ctx(), "nope", "unverified", fetch=_fetch) == "unverified"
    )


def test_labels_route_reads_the_store_for_this_user(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str, str]] = []

    def fetch(c, vid):  # noqa: ANN001, ANN202
        seen.append((c.tenant_id, c.user_id, vid))
        return STORED.get(vid)

    monkeypatch.setattr(answer_labels, "_default_fetch", fetch)
    r = client.get("/api/harness/v1/verifications/partial/labels", headers=H)
    assert r.status_code == 200 and r.json()["state"] == "partially_verified"
    assert seen == [(ENERGY.tenant_id, "u-1", "partial")]


def test_stored_verification_is_only_for_its_own_user_and_tenant(
    rag_schema: str,
) -> None:
    from types import SimpleNamespace

    from auto_ontology.harness.rag import store

    result = SimpleNamespace(
        verification_id="v-own",
        trace_id="t",
        state="verified",
        summary={},
        claims=[SimpleNamespace(claim_id="c-ok", status="verified", checks=[])],
    )
    store.record_verification(ctx(ENERGY, "u-1"), result)
    assert answer_labels.labels(ctx(ENERGY, "u-1"), "v-own")["state"] == "verified"
    assert answer_labels.labels(ctx(ENERGY, "u-2"), "v-own")["found"] is False
    assert answer_labels.labels(ctx(BANK, "u-1"), "v-own")["found"] is False
