"""Gateway contract, policy and bounds (spec P1; cases H-04, H-14, H-17, H-19, H-20, H-22)."""

from __future__ import annotations

import threading
import time

import pytest
from pydantic import BaseModel

from auto_ontology.harness.contracts import EvidenceRef, StrictInput
from auto_ontology.harness.gateway import CapabilityError, CapabilitySpec, Gateway
from auto_ontology.harness.identity import IdentityError, context_for_user
from auto_ontology.harness.tests.helpers import BANK, ENERGY, ctx


class EchoIn(StrictInput):
    text: str


class EchoOut(BaseModel):
    text: str
    tenant_id: str


def _echo(c, inp):  # noqa: ANN001, ANN202
    return EchoOut(text=inp.text, tenant_id=c.tenant_id), [
        EvidenceRef(kind="insufficient_evidence", ref="none")
    ]


def _gateway(**kw) -> Gateway:  # noqa: ANN003
    gw = Gateway(**kw)
    gw.register(
        CapabilitySpec(
            "test.echo", "1.0.0", "read", "echo", EchoIn, EchoOut, _echo, timeout_s=2
        )
    )
    return gw


# --------------------------------------------------------------------------- identity (G-2)


def test_no_user_denied() -> None:
    with pytest.raises(IdentityError):
        context_for_user(
            "", tenant_lookup=lambda u: ENERGY, admin_check=lambda u: False
        )
    assert _gateway().invoke(None, "test.echo", {"text": "x"}).status == "denied"


def test_user_without_tenant_denied() -> None:
    with pytest.raises(IdentityError):
        context_for_user(
            "u-1", tenant_lookup=lambda u: None, admin_check=lambda u: False
        )


def test_context_comes_from_server_lookup_only() -> None:
    c = context_for_user(
        "u-1", tenant_lookup=lambda u: BANK, admin_check=lambda u: True
    )
    assert (c.tenant_id, c.databases, c.is_tenant_admin) == (
        "tenant_bank_test",
        ("bank_wh",),
        True,
    )
    assert "role:admin" in c.principals() and "user:u-1" in c.principals()


# --------------------------------------------------------------------------- input (G-3, G-6)


@pytest.mark.parametrize("field", ["tenant_id", "database", "user_id", "role"])
def test_body_tenant_rejected(field: str) -> None:
    r = _gateway().invoke(ctx(), "test.echo", {"text": "x", field: "tenant_bank_test"})
    assert r.status == "failed" and field in (r.error or "")
    assert r.output is None


def test_capability_cannot_declare_server_fields() -> None:
    class Bad(StrictInput):
        tenant_id: str

    with pytest.raises(ValueError, match="server-owned"):
        Gateway().register(CapabilitySpec("bad", "1", "read", "", Bad, EchoOut, _echo))


def test_schema_failure() -> None:
    r = _gateway().invoke(ctx(), "test.echo", {"text": 5})
    assert r.status == "failed" and "text" in (r.error or "")


def test_output_contract_enforced() -> None:
    gw = Gateway()
    gw.register(
        CapabilitySpec(
            "t.bad_out",
            "1",
            "read",
            "",
            EchoIn,
            EchoOut,
            lambda c, i: ({"text": 1}, []),
        )
    )
    assert gw.invoke(ctx(), "t.bad_out", {"text": "x"}).status == "failed"


# --------------------------------------------------------------------------- policy (G-4, G-5)


def test_unknown_capability_not_available() -> None:
    r = _gateway().invoke(ctx(), "data.sql_write", {"sql": "delete from x"})
    assert r.status == "not_available" and r.output is None


@pytest.mark.parametrize("authority", ["write", "approve", "publish", "admin"])
def test_write_authority_refused(authority: str) -> None:
    with pytest.raises(ValueError, match="not allowed"):
        Gateway().register(
            CapabilitySpec("t.w", "1", authority, "", EchoIn, EchoOut, _echo)
        )  # type: ignore[arg-type]


def test_not_configured_is_typed() -> None:
    gw = Gateway()
    gw.register(
        CapabilitySpec(
            "t.nc",
            "1",
            "read",
            "",
            EchoIn,
            EchoOut,
            _echo,
            availability=lambda c: "no source",
        )
    )
    r = gw.invoke(ctx(), "t.nc", {"text": "x"})
    assert (r.status, r.policy.reason) == ("not_configured", "no source")


# --------------------------------------------------------------------------- bounds (G-7, G-8)


def test_timeout() -> None:
    gw = Gateway()
    gw.register(
        CapabilitySpec(
            "t.slow",
            "1",
            "read",
            "",
            EchoIn,
            EchoOut,
            lambda c, i: (time.sleep(1.0), _echo(c, i))[1],
            timeout_s=0.2,
        )
    )
    t0 = time.perf_counter()
    r = gw.invoke(ctx(), "t.slow", {"text": "x"})
    assert r.status == "timeout" and time.perf_counter() - t0 < 0.9


def test_tenant_concurrency_bound() -> None:
    gate = threading.Event()
    gw = Gateway(max_concurrent_per_tenant=2)
    gw.register(
        CapabilitySpec(
            "t.hold",
            "1",
            "read",
            "",
            EchoIn,
            EchoOut,
            lambda c, i: (gate.wait(5), _echo(c, i))[1],
            timeout_s=5,
        )
    )
    results: list[str] = []
    threads = [
        threading.Thread(
            target=lambda: results.append(
                gw.invoke(ctx(), "t.hold", {"text": "x"}).status
            )
        )
        for _ in range(2)
    ]
    for t in threads:
        t.start()
    time.sleep(0.2)
    third = gw.invoke(ctx(), "t.hold", {"text": "x"})
    assert third.status == "blocked"
    gate.set()
    for t in threads:
        t.join()
    assert results == ["completed", "completed"]


def test_other_tenant_not_blocked_by_busy_tenant() -> None:
    gate = threading.Event()
    gw = Gateway(max_concurrent_per_tenant=1)
    gw.register(
        CapabilitySpec(
            "t.hold",
            "1",
            "read",
            "",
            EchoIn,
            EchoOut,
            lambda c, i: (
                gate.wait(5) if c.tenant_id == ENERGY.tenant_id else None,
                _echo(c, i),
            )[1],
            timeout_s=5,
        )
    )
    t = threading.Thread(target=lambda: gw.invoke(ctx(), "t.hold", {"text": "x"}))
    t.start()
    time.sleep(0.2)
    assert gw.invoke(ctx(), "t.hold", {"text": "x"}).status == "blocked"
    assert gw.invoke(ctx(BANK), "t.hold", {"text": "x"}).status == "completed"
    gate.set()
    t.join()


def test_timed_out_call_frees_its_slot() -> None:
    """Spec 2.1: a call that times out gives its organisation's slot back at once."""
    release = threading.Event()
    gw = Gateway(max_concurrent_per_tenant=1)
    gw.register(
        CapabilitySpec(
            "t.stuck",
            "1",
            "read",
            "",
            EchoIn,
            EchoOut,
            lambda c, i: (release.wait(5), _echo(c, i))[1],
            timeout_s=0.1,
        )
    )
    assert gw.invoke(ctx(), "t.stuck", {"text": "x"}).status == "timeout"
    assert gw.running(ctx().tenant_id) == 0
    assert gw.invoke(ctx(), "t.stuck", {"text": "x"}).status == "timeout"  # not "blocked"
    release.set()


def test_handler_refusal_is_typed_and_hides_internals() -> None:
    gw = Gateway()

    def boom(c, i):  # noqa: ANN001, ANN202
        raise RuntimeError("password=secret host=db")

    gw.register(CapabilitySpec("t.boom", "1", "read", "", EchoIn, EchoOut, boom))
    gw.register(
        CapabilitySpec(
            "t.no",
            "1",
            "read",
            "",
            EchoIn,
            EchoOut,
            lambda c, i: (_ for _ in ()).throw(
                CapabilityError("only SELECT", "denied")
            ),
        )
    )
    r = gw.invoke(ctx(), "t.boom", {"text": "x"})
    assert r.status == "failed" and "secret" not in r.model_dump_json()
    assert gw.invoke(ctx(), "t.no", {"text": "x"}).status == "denied"


# --------------------------------------------------------------------------- idempotency (G-9)


def test_idempotent_replay() -> None:
    calls: list[str] = []

    def propose(c, i):  # noqa: ANN001, ANN202
        calls.append(i.text)
        return EchoOut(text=i.text, tenant_id=c.tenant_id), []

    records: list = []
    gw = Gateway(recorder=lambda c, r, h: records.append(r), allow_propose=True)
    gw.register(
        CapabilitySpec("t.propose", "1", "propose", "", EchoIn, EchoOut, propose)
    )
    assert gw.invoke(ctx(), "t.propose", {"text": "a"}).status == "denied"  # no key
    first = gw.invoke(ctx(), "t.propose", {"text": "a"}, idempotency_key="key-000001")
    threads = [
        threading.Thread(
            target=lambda: gw.invoke(
                ctx(), "t.propose", {"text": "a"}, idempotency_key="key-000001"
            )
        )
        for _ in range(5)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    again = gw.invoke(ctx(), "t.propose", {"text": "a"}, idempotency_key="key-000001")
    assert calls == ["a"]  # one business action, however often it is replayed
    assert again.idempotent_replay and again.output == first.output
    assert first.execution_id in again.policy.reason
    assert (
        sum(1 for r in records if r.idempotent_replay) == 6
    )  # every replay is recorded too
    # same key, different input: refused, not silently replayed
    conflict = gw.invoke(
        ctx(), "t.propose", {"text": "b"}, idempotency_key="key-000001"
    )
    assert conflict.status == "failed" and calls == ["a"]
    # same key, another user or another tenant: a separate action, never someone else's result
    gw.invoke(
        ctx(user="u-other"), "t.propose", {"text": "a"}, idempotency_key="key-000001"
    )
    gw.invoke(ctx(BANK), "t.propose", {"text": "a"}, idempotency_key="key-000001")
    assert calls == ["a", "a", "a"]


def test_propose_not_registrable_by_default() -> None:
    with pytest.raises(ValueError, match="not enabled"):
        Gateway().register(
            CapabilitySpec("t.p", "1", "propose", "", EchoIn, EchoOut, _echo)
        )


def test_read_capability_refuses_idempotency_key() -> None:
    r = _gateway().invoke(
        ctx(), "test.echo", {"text": "x"}, idempotency_key="key-000001"
    )
    assert r.status == "failed" and r.output is None


def test_availability_error_is_typed() -> None:
    gw = Gateway()

    def broken(c):  # noqa: ANN001, ANN202
        raise RuntimeError("db down")

    gw.register(
        CapabilitySpec(
            "t.av", "1", "read", "", EchoIn, EchoOut, _echo, availability=broken
        )
    )
    assert gw.invoke(ctx(), "t.av", {"text": "x"}).status == "not_configured"
    assert gw.describe(ctx())[0].available is False


def test_events_and_record_carry_no_payload() -> None:
    events, records = [], []
    gw = _gateway(
        event_sink=events.append, recorder=lambda c, r, h: records.append((r, h))
    )
    gw.invoke(ctx(), "test.echo", {"text": "very-secret-input"})
    assert [e.kind for e in events] == ["requested", "policy", "started", "finished"]
    assert "very-secret-input" not in "".join(e.model_dump_json() for e in events)
    assert len(records) == 1 and len(records[0][1]) == 32
