"""The lever eligibility register (spec 02 §4.2 BudgetAndCommitments/OperatingConstraints, §5.3, §8.1; OPT-R04).

A lever value can only be proposed by the optimizer when an **approved** record says how much of that spend is
discretionary and uncommitted (opex) or contractually deferrable (capex), for which entity and months, with its
evidence. The browser never supplies a bound: the solver's caps come from here. Unknown spend is not eligible.

Four-eyes: a business person proposes (``fpa:optimization:lever:propose``), the Financial Controller approves
(``fpa:optimization:lever:approve``), never the proposer. Records are append-only rows — PROPOSE, APPROVE, REVOKE —
and the register's **version** (a hash of the effective records) is pinned in every problem revision, so a change of
eligibility makes the candidates built on the old version stale.
"""

from __future__ import annotations

import math
import re
from typing import Any

from auto_ontology.server.fpa import data

from . import common, registry, store

_PERIOD = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


def _rows(tenant_id: str) -> list[dict[str, Any]]:
    return store.q(
        "SELECT * FROM fpa_opt_eligibility WHERE tenant_id=%s ORDER BY created_at, id",
        (tenant_id,),
    )


def _fold(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every proposal with its state: PENDING, APPROVED or REVOKED (and who decided)."""
    decided: dict[str, dict[str, Any]] = {}
    for r in rows:
        if r["action"] in ("APPROVE", "REVOKE") and r["ref"]:
            decided.setdefault(r["ref"], {})[r["action"]] = r
    out = []
    for r in rows:
        if r["action"] != "PROPOSE":
            continue
        d = decided.get(r["id"], {})
        state = (
            "REVOKED" if "REVOKE" in d else "APPROVED" if "APPROVE" in d else "PENDING"
        )
        out.append(
            {
                "id": r["id"],
                "state": state,
                "lever_kind": r["lever_kind"],
                "entity_id": r["entity_id"],
                "period_from": r["period_from"],
                "period_to": r["period_to"],
                "max_amount_per_month": r["max_amount_per_month"],
                "max_share_pct": r["max_share_pct"],
                "basis": r["basis"],
                "label": r["label"],
                "evidence_ref": r["evidence_ref"],
                "owner_role": r["owner_role"],
                "reason": r["reason"],
                "proposed_by": r["actor"],
                "proposed_at": r["created_at"],
                "approved_by": (d.get("APPROVE") or {}).get("actor"),
                "approved_at": (d.get("APPROVE") or {}).get("created_at"),
                "revoked_by": (d.get("REVOKE") or {}).get("actor"),
            }
        )
    return out


def effective(tenant_id: str) -> list[dict[str, Any]]:
    return [r for r in _fold(_rows(tenant_id)) if r["state"] == "APPROVED"]


def version(records: list[dict[str, Any]]) -> str:
    keys = (
        "id",
        "lever_kind",
        "entity_id",
        "period_from",
        "period_to",
        "max_amount_per_month",
        "max_share_pct",
        "basis",
        "evidence_ref",
    )
    return store.sha256(
        sorted(({k: r[k] for k in keys} for r in records), key=lambda x: x["id"])
    )


def snapshot(tenant_id: str) -> tuple[list[dict[str, Any]], str]:
    recs = effective(tenant_id)
    return recs, version(recs)


def record_for(
    records: list[dict[str, Any]], kind: str, entity_id: str, period: str
) -> dict[str, Any] | None:
    for r in records:
        if (
            r["lever_kind"] == kind
            and r["entity_id"] == entity_id
            and r["period_from"] <= period <= r["period_to"]
        ):
            return r
    return None


def bound(record: dict[str, Any], planned: float) -> float:
    """The eligible amount of one entity-month: the smaller of the stated amount and the stated share of the
    planned value (``planned`` is the base's capex or other opex of that month, in currency units)."""
    caps = []
    if record.get("max_amount_per_month") is not None:
        caps.append(float(record["max_amount_per_month"]))
    if record.get("max_share_pct") is not None:
        caps.append(max(0.0, planned) * float(record["max_share_pct"]) / 100.0)
    return max(0.0, min([*caps, max(0.0, planned)]))


def list_records(tenant_id: str, user_id: str) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id)
    allowed = common.allowed_entities(tenant_id, s)
    recs = [
        r
        for r in _fold(_rows(tenant_id))
        if allowed is None or r["entity_id"] in allowed
    ]
    eff = effective(tenant_id)
    ents = data.hierarchy(tenant_id)["entities"]
    return {
        "entities": [
            {
                "id": k,
                "name": str(v.get("name") or v.get("entity_name") or v.get("legal_name") or k),
            }
            for k, v in sorted(ents.items())
            if allowed is None or k in allowed
        ],
        "records": recs,
        "version": version(eff),
        "approved": sum(r["state"] == "APPROVED" for r in recs),
        "pending": sum(r["state"] == "PENDING" for r in recs),
        "currency": common.ccy(tenant_id),
        "can_propose": "fpa:optimization:lever:propose" in s.perms,
        "can_approve": "fpa:optimization:lever:approve" in s.perms,
        "rule": "Only spend with an approved record can move. A business owner proposes; the Financial "
        "Controller approves (never the proposer).",
    }


def _finite(v: Any, what: str) -> float | None:
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise common.err(422, "NONFINITE_VALUE", f"{what} must be a finite number.")
    return float(v)


def propose(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id, "fpa:optimization:lever:propose")
    kind = str(body.get("lever_kind") or "")
    lv = registry.lever(kind)
    if not lv:
        raise common.err(
            422,
            "LEVER_NOT_ENABLED",
            f"{kind or 'That lever'} is not a P0 lever (P0: capex_defer, discretionary_opex_reduce).",
        )
    entity = str(body.get("entity_id") or "")
    h = data.hierarchy(tenant_id)
    if entity not in h["entities"]:
        raise common.err(422, "UNKNOWN_ENTITY", f"No entity {entity}.")
    if not s.allows(entity_id=entity, h=h):
        raise common.err(
            403, "SCOPE_DENIED", "That entity is outside your FP&A data scope."
        )
    pf, pt = str(body.get("period_from") or ""), str(body.get("period_to") or "")
    if not _PERIOD.match(pf) or not _PERIOD.match(pt) or pf > pt:
        raise common.err(
            422, "INVALID_PERIOD", "period_from and period_to are YYYY-MM, in order."
        )
    amount = _finite(body.get("max_amount_per_month"), "max_amount_per_month")
    share = _finite(body.get("max_share_pct"), "max_share_pct")
    if amount is None and share is None:
        raise common.err(
            422,
            "MISSING_INPUT",
            "Give max_amount_per_month (currency units) or max_share_pct of the planned value.",
        )
    if amount is not None and amount < 0:
        raise common.err(422, "OUT_OF_RANGE", "max_amount_per_month must be >= 0.")
    if share is not None and not 0 < share <= 100:
        raise common.err(422, "OUT_OF_RANGE", "max_share_pct lies in (0, 100].")
    basis = str(body.get("basis") or lv["eligibility_basis"])
    if basis != lv["eligibility_basis"]:
        raise common.err(
            422,
            "INVALID_BASIS",
            f"{kind} rests on {lv['eligibility_basis']} evidence.",
        )
    evidence = str(body.get("evidence_ref") or "").strip()
    label = str(body.get("label") or "").strip()
    reason = str(body.get("reason") or "").strip()
    if len(evidence) < 3 or len(label) < 3 or len(reason) < 10:
        raise common.err(
            422,
            "GOV_EVIDENCE_COMPLETE",
            "An eligibility record needs a label, an evidence reference (contract, budget line, "
            "classification) and a reason of at least 10 characters.",
        )
    key = str(body.get("idempotency_key") or "")
    req = store.sha256(
        {
            k: body.get(k)
            for k in (
                "lever_kind",
                "entity_id",
                "period_from",
                "period_to",
                "max_amount_per_month",
                "max_share_pct",
                "label",
                "evidence_ref",
                "reason",
            )
        }
    )

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            rid = store.next_id(cur, tenant_id, "fpa_opt_eligibility", "el")
            cur.execute(
                "INSERT INTO fpa_opt_eligibility (tenant_id, id, action, ref, lever_kind, entity_id, period_from, "
                "period_to, max_amount_per_month, max_share_pct, basis, label, evidence_ref, owner_role, reason, "
                "actor) VALUES (%s,%s,'PROPOSE',NULL,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    rid,
                    kind,
                    entity,
                    pf,
                    pt,
                    amount,
                    share,
                    basis,
                    label[:200],
                    evidence[:300],
                    str(body.get("owner_role") or "budget_owner")[:60],
                    reason[:600],
                    user_id,
                ),
            )
            store.event(
                cur,
                tenant_id,
                "optimization_lever_eligibility_proposed",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"opt-eligibility:{rid}",
                origin_service="optimization",
                reason=reason[:300],
                after_state="PENDING",
                payload={
                    "record": rid,
                    "lever_kind": kind,
                    "entity": entity,
                    "from": pf,
                    "to": pt,
                },
                idempotency_key=key,
            )
            resp = {"id": rid, "state": "PENDING"}
            common.remember(
                cur, tenant_id, key, "eligibility:propose", req, user_id, resp
            )
        return resp

    return common.once(tenant_id, key, "eligibility:propose", req, go)


def _decide(
    tenant_id: str, user_id: str, rid: str, action: str, reason: str
) -> dict[str, Any]:
    s = common.scope(tenant_id, user_id, "fpa:optimization:lever:approve")
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise common.err(422, "MISSING_INPUT", "Give a reason (at least 5 characters).")
    folded = {r["id"]: r for r in _fold(_rows(tenant_id))}
    rec = folded.get(rid)
    if rec is None:
        raise common.err(404, "NOT_FOUND", "No such eligibility record.")
    if not s.allows(entity_id=rec["entity_id"], h=data.hierarchy(tenant_id)):
        raise common.err(404, "NOT_FOUND", "No such eligibility record.")
    if action == "APPROVE":
        if rec["state"] != "PENDING":
            raise common.err(409, "NOT_PENDING", f"The record is {rec['state']}.")
        if rec["proposed_by"] == user_id:
            raise common.err(
                403,
                "SEGREGATION_OF_DUTIES",
                "The proposer of an eligibility record cannot approve it: a second person approves.",
            )
        clash = [
            r
            for r in folded.values()
            if r["state"] == "APPROVED"
            and r["lever_kind"] == rec["lever_kind"]
            and r["entity_id"] == rec["entity_id"]
            and not (
                r["period_to"] < rec["period_from"]
                or r["period_from"] > rec["period_to"]
            )
        ]
        if clash:
            raise common.err(
                409,
                "OVERLAP",
                f"An approved record ({clash[0]['id']}) already covers these months: revoke it first.",
            )
    elif rec["state"] != "APPROVED":
        raise common.err(409, "NOT_APPROVED", "Only an approved record can be revoked.")
    with store.tx() as cur:
        did = store.next_id(cur, tenant_id, "fpa_opt_eligibility", "el")
        cur.execute(
            "INSERT INTO fpa_opt_eligibility (tenant_id, id, action, ref, lever_kind, entity_id, period_from, "
            "period_to, max_amount_per_month, max_share_pct, basis, label, evidence_ref, owner_role, reason, actor) "
            "SELECT tenant_id, %s, %s, id, lever_kind, entity_id, period_from, period_to, max_amount_per_month, "
            "max_share_pct, basis, label, evidence_ref, owner_role, %s, %s FROM fpa_opt_eligibility "
            "WHERE tenant_id=%s AND id=%s",
            (did, action, reason[:600], user_id, tenant_id, rid),
        )
        store.event(
            cur,
            tenant_id,
            "optimization_lever_eligibility_approved"
            if action == "APPROVE"
            else "optimization_lever_eligibility_revoked",
            actor_type="human",
            actor_id=user_id,
            correlation_id=f"opt-eligibility:{rid}",
            origin_service="optimization",
            reason=reason[:300],
            before_state=rec["state"],
            after_state="APPROVED" if action == "APPROVE" else "REVOKED",
            payload={"record": rid, "decision": did},
        )
    return {
        "id": rid,
        "state": "APPROVED" if action == "APPROVE" else "REVOKED",
        "version": version(effective(tenant_id)),
    }


def approve(tenant_id: str, user_id: str, rid: str, reason: str) -> dict[str, Any]:
    return _decide(tenant_id, user_id, rid, "APPROVE", reason)


def revoke(tenant_id: str, user_id: str, rid: str, reason: str) -> dict[str, Any]:
    return _decide(tenant_id, user_id, rid, "REVOKE", reason)
