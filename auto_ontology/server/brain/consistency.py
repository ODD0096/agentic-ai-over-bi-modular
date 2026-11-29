"""Company Brain · one certified figure on every surface (ROADMAP V3.1 M7 B-05).

WS4, WS5, the Performance dashboard and the Chief of Staff each compute or read the figure they show. Before any of
them presents it as the approved figure, it asks here: is this value, at this version, the certified fact? The answer
is one of six states, and only ``CERTIFIED`` carries a certified value:

- ``CERTIFIED`` — the Brain holds this figure at this version: same value, same source version, with its approval.
- ``STALE`` — the source moved on (a new revision, a re-pinned release) after it was certified; the last certified
  value is given as history, never as current.
- ``PROJECTION_PENDING`` — approved, but its Brain projection is not written yet (the outbox waits, retries or failed).
- ``CONFLICT`` — the Brain and the source disagree at the same version (BRAIN-12): neither is certified until an
  administrator reprocesses it (Admin → Brain outbox).
- ``NOT_APPROVED`` — a draft or working version: no certified figure exists.
- ``UNAVAILABLE`` — the person may not read the certified fact (module or data scope), so nothing is confirmed.

Nothing here writes: the module records stay the source, the outbox the only projector.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from . import facts as F

State = Literal["CERTIFIED", "STALE", "PROJECTION_PENDING", "CONFLICT", "NOT_APPROVED", "UNAVAILABLE"]

MESSAGES: dict[str, str] = {  # each follows its state's label ("Certified", "Not current", …) on the screen
    "CERTIFIED": "The Company Brain holds this value at this version.",
    "STALE": "The figures changed after approval, so the certified value is out of date: approve it again to certify "
             "the new figure.",
    "PROJECTION_PENDING": "Approved, but the Company Brain has not recorded it yet.",
    "CONFLICT": "The Company Brain and the source disagree on this figure at the same version, so neither is shown as "
                "certified. An administrator reprocesses it in Admin → Brain outbox.",
    "NOT_APPROVED": "A working figure, not a certified one.",
    "UNAVAILABLE": "You have no access to the certified figure.",
}


class Certified(BaseModel):
    state: State
    message: str
    business_object_id: str | None = None
    #: the certified value — only when the state is CERTIFIED
    certified_value: float | None = None
    #: the value certified earlier (STALE) or stored against this version (CONFLICT): history, never current
    last_certified_value: float | None = None
    shown_value: float | None = None
    source_version: str | None = None
    shown_version: str | None = None
    approved_by: str | None = None
    approved_by_name: str | None = None
    as_of: str | None = None


def _close(a: float | None, b: float | None) -> bool:
    return a is None or b is None or abs(float(a) - float(b)) <= F.TOLERANCE * max(1.0, abs(float(b)) * 1e-6)


def _name(uid: str | None) -> str | None:
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    return approved.approver_name(uid)


def judge(fact: F.Fact | None, shown_value: float | None = None, shown_version: str | None = None, *,
          approved: bool = True, readable: bool = True, business_object_id: str | None = None) -> Certified:
    """The state of a figure a surface shows against its certified fact (None: no fact for it)."""
    base = {"business_object_id": fact.business_object_id if fact else business_object_id,
            "shown_value": shown_value, "shown_version": shown_version}
    if not readable:
        return Certified(state="UNAVAILABLE", message=MESSAGES["UNAVAILABLE"], **base)
    if fact is None:
        state = "PROJECTION_PENDING" if approved else "NOT_APPROVED"
        return Certified(state=state, message=MESSAGES[state], **base)
    who = {"approved_by": fact.approved_by, "approved_by_name": _name(fact.approved_by),
           "source_version": fact.source_version, "as_of": fact.as_of}
    state: State = fact.certification
    if state == "CERTIFIED" and shown_version and shown_version != fact.source_version:
        state = "STALE"  # the surface shows another version than the one certified
    elif state == "CERTIFIED" and not _close(fact.certified_value, shown_value):
        state = "CONFLICT"  # same version, another value
    if state == "PROJECTION_PENDING":
        return Certified(state=state, message=MESSAGES[state], **base, **who)
    if state == "CERTIFIED":
        return Certified(state=state, message=MESSAGES[state], certified_value=fact.certified_value, **base, **who)
    return Certified(state=state, message=MESSAGES[state], last_certified_value=fact.certified_value, **base, **who)


# ----------------------------------------------------------------------------------------------- WS4 variance cases


def variance_cases(tenant_id: str, uid: str | None, cases: list[dict[str, Any]]) -> dict[str, Certified]:
    """Per WS4 case, the state of the variance it shows (its current value and source version) against the Brain."""
    readable = F._may_read(tenant_id, uid)  # noqa: SLF001
    got = {f.business_object_id: f for f in F.variance_facts(tenant_id, uid)} if readable else {}
    out = {}
    for c in cases:
        r = c.get("review") or {}
        accepted = c.get("state") == "closed" and r.get("accepted_revision") == c.get("revision")
        bid = f"variance:{c['id']}"
        fact = got.get(bid)  # accepted once and revised since: the Brain reads its fact as STALE
        out[c["id"]] = judge(fact, None if c.get("variance") is None else float(c["variance"]), c.get("source_hash"),
                             approved=accepted, readable=readable, business_object_id=bid)
    return out


# ----------------------------------------------------------------------------------------------- WS5 released outlook


def released_outlook(tenant_id: str, uid: str | None, plan_id: str | None, input_hash: str | None,
                     ebitda_fy: float | None, periods: list[str]) -> Certified:
    """The state of the forward EBITDA a WS5 screen shows for ``plan_id`` (the sum of its forward months) against the
    released outlook's certified group EBITDA for the same months."""
    plan = F.released_plan(tenant_id)
    bid = f"outlook:{plan_id}:group:ebitda" if plan_id else None
    if not plan or plan["id"] != plan_id:
        return judge(None, ebitda_fy, input_hash, approved=False, business_object_id=bid)
    got = [f for f in F.outlook_facts(tenant_id, uid) if f.entity_id == "group"]
    if not got:
        return judge(None, ebitda_fy, input_hash, readable=False, business_object_id=bid)
    if any(f.certification == "PROJECTION_PENDING" for f in got):
        return judge(None, ebitda_fy, input_hash, business_object_id=bid)
    months = {f.period: f for f in got if f.metric_id == "pl:ebitda" and f.period in set(periods)}
    if len(months) < len(periods):  # a forward month without its certified figure
        return judge(None, ebitda_fy, input_hash, business_object_id=bid)
    stale = any(f.certification == "STALE" for f in months.values())
    one = next(iter(months.values()))
    total = F.Fact(**{**one.model_dump(exclude={"object", "object_type"}), "business_object_id": bid,
                      "period": f"{periods[0]}..{periods[-1]}", "certified_value": sum(
                          f.certified_value or 0.0 for f in months.values()),
                      "certification": "STALE" if stale else "CERTIFIED"})
    return judge(total, ebitda_fy, input_hash)
