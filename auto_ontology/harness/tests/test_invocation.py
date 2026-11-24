"""ADR-14: text-to-SQL / SQL runs only for the user's own chat prompt about the data (product owner, 9 Nov 2026).

Verbatim rule: "onthoud wel dat de text sql een tool is dat alleen gebruikt moet worden als ik een prompt stuur in
chat over de database".
"""

from __future__ import annotations

import dataclasses
import pathlib
import re

import pytest
from pydantic import BaseModel

from auto_ontology.harness import capabilities as caps
from auto_ontology.harness.contracts import EvidenceRef, Invocation, StrictInput
from auto_ontology.harness.gateway import CapabilitySpec, Gateway, looks_like_sql
from auto_ontology.harness.identity import (
    IdentityError,
    chat_turn_context,
    machine_context,
)
from auto_ontology.harness.intent import classify
from auto_ontology.harness.tests.helpers import BANK, ENERGY, chat_ctx, ctx

MACHINE_ORIGINS = [
    "direct_api",
    "proactive",
    "background",
    "scheduled",
    "tile_analysis",
    "refresh",
    "agent_pipeline",
]


class SqlIn(StrictInput):
    sql: str


class SqlOut(BaseModel):
    ran: bool


def _sql_gateway(calls: list[str], **kw) -> Gateway:  # noqa: ANN003
    def handler(c, inp):  # noqa: ANN001, ANN202
        calls.append(inp.sql)
        return SqlOut(ran=True), [EvidenceRef(kind="query_result", ref="sql:x")]

    gw = Gateway(**kw)
    gw.register(
        CapabilitySpec(
            "data.sql_read",
            "1.0.0",
            "read",
            "sql",
            SqlIn,
            SqlOut,
            handler,
            timeout_s=2,
            chat_data_turn_only=True,
        )
    )
    return gw


# --------------------------------------------------------------------------- allowed


def test_user_chat_turn_about_data_may_run_sql() -> None:
    calls: list[str] = []
    gw = _sql_gateway(calls)
    r = gw.invoke(
        chat_ctx(gw, message="hoeveel klanten hebben we in stage 3?"),
        "data.sql_read",
        {"sql": "select 1"},
    )
    assert r.status == "completed" and calls == ["select 1"]


def test_explicit_data_question_mark_is_accepted() -> None:
    calls: list[str] = []
    gw = _sql_gateway(calls)
    c = gw.open_turn(
        ctx(), message="kun je dit voor me nakijken", marked_as_data_question=True
    )
    assert c.invocation.basis == "explicit"
    assert gw.invoke(c, "data.sql_read", {"sql": "select 1"}).status == "completed"


def test_turn_id_is_generated_by_the_server() -> None:
    gw = _sql_gateway([])
    a, b = chat_ctx(gw), chat_ctx(gw)
    assert a.invocation.turn_id and a.invocation.turn_id != b.invocation.turn_id


# --------------------------------------------------------------------------- refused


@pytest.mark.parametrize("origin", MACHINE_ORIGINS)
def test_machine_callers_never_run_sql(origin: str) -> None:
    calls: list[str] = []
    c = ctx() if origin == "direct_api" else machine_context(ctx(), origin)  # type: ignore[arg-type]
    r = _sql_gateway(calls).invoke(c, "data.sql_read", {"sql": "select 1"})
    assert r.status == "denied" and origin in (r.policy.reason or "")
    assert calls == []  # the handler never ran


def test_default_context_is_not_a_chat_turn() -> None:
    assert ctx().invocation.origin == "direct_api"


def test_chat_turn_not_about_data_is_refused() -> None:
    calls: list[str] = []
    gw = _sql_gateway(calls)
    r = gw.invoke(
        chat_ctx(gw, message="summarise the diesel supply contract"),
        "data.sql_read",
        {"sql": "select 1"},
    )
    assert r.status == "denied" and "not a question about the data" in r.policy.reason
    assert calls == []


def test_turn_of_another_user_is_refused() -> None:
    calls: list[str] = []
    gw = _sql_gateway(calls)
    stolen = dataclasses.replace(chat_ctx(gw, user="u-alice"), user_id="u-bob")
    r = gw.invoke(stolen, "data.sql_read", {"sql": "select 1"})
    assert r.status == "denied" and calls == []


def test_turn_of_another_tenant_is_refused() -> None:
    calls: list[str] = []
    gw = _sql_gateway(calls)
    c = chat_ctx(gw, ENERGY)
    moved = dataclasses.replace(c, tenant_id=BANK.tenant_id, tenant=BANK)
    assert gw.invoke(moved, "data.sql_read", {"sql": "select 1"}).status == "denied"
    assert calls == []


def test_closed_turn_is_refused() -> None:
    """A sub-agent or follow-up job that kept the turn's context after the answer was sent gets nothing."""
    calls: list[str] = []
    gw = _sql_gateway(calls)
    c = chat_ctx(gw)
    assert gw.invoke(c, "data.sql_read", {"sql": "select 1"}).status == "completed"
    gw.close_turn(c)
    r = gw.invoke(c, "data.sql_read", {"sql": "select 2"})
    assert r.status == "denied" and "no open chat turn" in r.policy.reason
    assert calls == ["select 1"]


def test_turn_expires_as_a_backstop() -> None:
    calls: list[str] = []
    now = [1_000_000.0]
    gw = _sql_gateway(calls, turn_ttl_s=60, clock=lambda: now[0])
    c = chat_ctx(gw)
    assert gw.invoke(c, "data.sql_read", {"sql": "select 1"}).status == "completed"
    now[0] += 61
    r = gw.invoke(c, "data.sql_read", {"sql": "select 2"})
    assert r.status == "denied" and "ended" in r.policy.reason
    assert calls == ["select 1"]


def test_forged_context_cannot_widen_the_turn() -> None:
    """The gateway's record of the turn is the truth, not the fields of a copied context."""
    calls: list[str] = []
    now = [1_000_000.0]
    gw = _sql_gateway(calls, turn_ttl_s=60, clock=lambda: now[0])
    not_data = chat_ctx(gw, message="explain IFRS 9 staging")
    forged = dataclasses.replace(
        not_data,
        invocation=dataclasses.replace(
            not_data.invocation, data_question=True, basis="explicit"
        ),
    )
    assert gw.invoke(forged, "data.sql_read", {"sql": "select 1"}).status == "denied"
    made_up = dataclasses.replace(
        ctx(),
        invocation=Invocation(
            "user_chat_turn",
            turn_id="t-made-up",
            initiated_by="u-analyst",
            data_question=True,
        ),
    )
    assert gw.invoke(made_up, "data.sql_read", {"sql": "select 1"}).status == "denied"
    old = chat_ctx(gw)
    now[0] += 61
    refreshed = dataclasses.replace(
        old, invocation=dataclasses.replace(old.invocation, started_at=now[0])
    )
    assert gw.invoke(refreshed, "data.sql_read", {"sql": "select 1"}).status == "denied"
    assert calls == []


def test_calls_per_turn_are_capped() -> None:
    calls: list[str] = []
    gw = _sql_gateway(calls, max_calls_per_turn=2)
    c = chat_ctx(gw)
    statuses = [
        gw.invoke(c, "data.sql_read", {"sql": f"select {i}"}).status for i in range(3)
    ]
    assert statuses == ["completed", "completed", "denied"]
    info = {i.id: i for i in gw.describe(c)}
    assert (
        info["data.sql_read"].available is False
    )  # the used-up budget shows in describe too
    # a new turn from the same user starts a new budget
    assert (
        gw.invoke(chat_ctx(gw), "data.sql_read", {"sql": "select 9"}).status
        == "completed"
    )


def test_malformed_input_does_not_use_the_budget() -> None:
    calls: list[str] = []
    gw = _sql_gateway(calls, max_calls_per_turn=1)
    c = chat_ctx(gw)
    assert gw.invoke(c, "data.sql_read", {"nope": 1}).status == "failed"
    assert gw.invoke(c, "data.sql_read", {"sql": "select 1"}).status == "completed"


def test_refusal_comes_before_availability() -> None:
    probed: list[str] = []
    gw = Gateway()
    gw.register(
        CapabilitySpec(
            "data.sql_read",
            "1",
            "read",
            "x",
            SqlIn,
            SqlOut,
            lambda c, i: (SqlOut(ran=True), []),
            availability=lambda c: probed.append(
                "probe"
            ),  # e.g. a probe that would touch the warehouse
            chat_data_turn_only=True,
        )
    )
    assert (
        gw.invoke(
            machine_context(ctx(), "scheduled"), "data.sql_read", {"sql": "x"}
        ).status
        == "denied"
    )
    gw.describe(machine_context(ctx(), "scheduled"))
    assert probed == []


def test_other_capabilities_are_not_affected() -> None:
    class EchoIn(StrictInput):
        text: str

    class EchoOut(BaseModel):
        text: str

    gw = Gateway()
    gw.register(
        CapabilitySpec(
            "test.echo",
            "1.0.0",
            "read",
            "echo",
            EchoIn,
            EchoOut,
            lambda c, i: (EchoOut(text=i.text), []),
        )
    )
    assert (
        gw.invoke(
            machine_context(ctx(), "proactive"), "test.echo", {"text": "a"}
        ).status
        == "completed"
    )


def test_describe_marks_sql_unavailable_outside_a_data_chat_turn() -> None:
    gw = _sql_gateway([])
    info = {c.id: c for c in gw.describe(machine_context(ctx(), "scheduled"))}
    assert info["data.sql_read"].available is False
    info2 = {c.id: c for c in gw.describe(chat_ctx(gw))}
    assert info2["data.sql_read"].available is True


# --------------------------------------------------------------------------- the rule cannot be skipped


@pytest.mark.parametrize(
    "cid",
    [
        "data.sql_read",
        "Data.SQL_read",
        "data.run_sql",
        "data.text_to_sql",
        "data.texttosql",
        "data.query",
        "analytics.query",
        "warehouse.select",
        "bi.queries",
    ],
)
def test_sql_capabilities_must_be_chat_only(cid: str) -> None:
    assert looks_like_sql(cid)
    with pytest.raises(ValueError, match="ADR-14"):
        Gateway().register(
            CapabilitySpec(
                cid,
                "1",
                "read",
                "x",
                SqlIn,
                SqlOut,
                lambda c, i: (SqlOut(ran=True), []),
            )
        )


@pytest.mark.parametrize(
    "cid",
    [
        "ontology.search",
        "knowledge.search",
        "knowledge.fetch_evidence",
        "finance.verify",
    ],
)
def test_non_sql_ids_are_not_caught(cid: str) -> None:
    assert not looks_like_sql(cid)


def test_registered_sql_read_is_chat_only_and_never_reaches_the_warehouse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    touched: list[str] = []
    monkeypatch.setattr(caps, "pool_for", lambda db: touched.append(db))
    gw = caps.register_all(Gateway())
    assert gw.get("data.sql_read").chat_data_turn_only is True
    for origin in MACHINE_ORIGINS[1:]:
        r = gw.invoke(
            machine_context(ctx(BANK), origin), "data.sql_read", {"sql": "select 1"}
        )  # type: ignore[arg-type]
        assert r.status == "denied", origin
    assert touched == []


def test_sql_handler_checks_again_without_the_gateway(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Defence in depth: called directly (no gateway), the handler still refuses a machine context."""
    from auto_ontology.harness.gateway import CapabilityError

    touched: list[str] = []
    monkeypatch.setattr(caps, "pool_for", lambda db: touched.append(db))
    with pytest.raises(CapabilityError):
        caps.sql_read(
            machine_context(ctx(), "background"), caps.SqlReadIn(sql="select 1")
        )
    assert touched == []


def test_machine_context_cannot_claim_a_chat_turn() -> None:
    with pytest.raises(ValueError):
        machine_context(ctx(), "user_chat_turn")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        machine_context(ctx(), "chat")  # type: ignore[arg-type]


def test_chat_turn_needs_an_id() -> None:
    with pytest.raises(IdentityError):
        chat_turn_context(ctx(), turn_id=" ", message="how many rows")


@pytest.mark.parametrize("field", ["origin", "invocation", "turn_id", "data_question"])
def test_capability_cannot_declare_invocation_fields(field: str) -> None:
    """The names are reserved: a capability whose input declares one cannot even be registered."""
    model = type(f"In_{field}", (StrictInput,), {"__annotations__": {field: str}})
    with pytest.raises(ValueError, match="server-owned"):
        Gateway().register(
            CapabilitySpec(
                "test.x",
                "1",
                "read",
                "x",
                model,
                SqlOut,
                lambda c, i: (SqlOut(ran=True), []),
            )
        )


def test_only_the_gateway_builds_a_chat_turn() -> None:
    """Architecture check over the whole backend: a user_chat_turn invocation is built in identity.py only, and
    chat_turn_context is called by the gateway only."""
    root = pathlib.Path(__file__).resolve().parents[2]  # auto_ontology/
    builds = re.compile(
        r"""Invocation\(\s*(?:origin\s*=\s*)?["']user_chat_turn["']|origin\s*=\s*["']user_chat_turn["']"""
    )
    calls = re.compile(r"chat_turn_context\(")
    build_off, call_off = [], []
    for p in root.rglob("*.py"):
        if "tests" in p.parts:
            continue
        text = p.read_text(errors="ignore")
        rel = str(p.relative_to(root))
        if builds.search(text) and rel != "harness/identity.py":
            build_off.append(rel)
        if calls.search(text) and rel not in (
            "harness/identity.py",
            "harness/gateway.py",
        ):
            call_off.append(rel)
    assert build_off == [] and call_off == []
    assert Invocation().origin == "direct_api"


# --------------------------------------------------------------------------- the classifier


@pytest.mark.parametrize(
    "message",
    [
        "hoeveel klanten hebben we in stage 3?",
        "What was revenue in Q3 2026?",
        "show me the top 10 suppliers by spend",
        "query the database for open invoices",
        "Wat was de omzet vorige maand?",
        "geef me de lijst van kostenplaatsen",
        "what is our EBITDA margin this year",
        "compare forecast vs actuals per month",
        "laat me de omzet per regio zien",
        "welke leningen staan in stage 2",
        "geef me de cijfers van oktober",
        "which columns are in the sales table",
        "revenue in April 2026",
        "query the contracts table in the database",
    ],
)
def test_data_questions(message: str) -> None:
    assert classify(message).data_question, message


@pytest.mark.parametrize(
    "message",
    [
        "hoi, hoe gaat het?",
        "summarise the diesel supply contract",
        "what does the policy say about revenue recognition",
        "wat zegt het beleid over afschrijving",
        "write me an email to the CFO",
        "explain IFRS 9 staging",
        "who approves journals after close",
        "what is the data retention policy",
        "list the clauses in the contract",
        "give me the summary of the board memo",
        "compare the two supply contracts",
        "vergelijk deze twee contracten",
        "what does the records retention policy say",
        "put the summary in a table",
        "costs may rise next year",
        "what is the budget process for 2027",
        "hoeveel pagina's heeft het beleid",
        "",
    ],
)
def test_not_data_questions(message: str) -> None:
    assert not classify(message).data_question, message


def test_classifier_reason_never_contains_the_text() -> None:
    secret = "hoeveel salaris verdient Jan de Vries"
    assert "Jan" not in classify(secret).reason


def test_tenant_unchanged_by_chat_turn() -> None:
    gw = _sql_gateway([])
    c = chat_ctx(gw, BANK)
    assert c.tenant_id == BANK.tenant_id and c.databases == tuple(BANK.databases())
    assert chat_ctx(gw, ENERGY).tenant_id == ENERGY.tenant_id
