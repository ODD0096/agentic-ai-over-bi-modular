"""Test helpers: a frozen Qarnet baseline, approved eligibility records (test data in the throw-away store) and
problem bodies."""

from __future__ import annotations

import uuid
from typing import Any

from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.optimization import eligibility as EL
from auto_ontology.server.simulation import baseline as BL

ENTS = ["oe-cor", "oe-dwn", "oe-mid", "oe-mkt", "oe-ups"]
FY = [f"2027-{m:02d}" for m in range(1, 11)]


def key() -> str:
    return f"k-{uuid.uuid4().hex}"


def baseline(qrn: dict[str, Any]) -> dict[str, Any]:
    t = qrn["tenant"]
    return BL.resolve(t, sc.of(t, qrn["head"]), qrn["plan"], 2027)


def approve(
    qrn: dict[str, Any],
    kind: str,
    entities: list[str] = ENTS,
    *,
    share: float | None = 30.0,
    amount: float | None = None,
    period_from: str = "2027-01",
    period_to: str = "2027-10",
) -> list[str]:
    """The analyst proposes, the Financial Controller approves (synthetic eligibility test data)."""
    t = qrn["tenant"]
    ids = []
    for e in entities:
        r = EL.propose(
            t,
            qrn["analyst"],
            {
                "lever_kind": kind,
                "entity_id": e,
                "period_from": period_from,
                "period_to": period_to,
                "max_share_pct": share,
                "max_amount_per_month": amount,
                "label": f"test {kind} {e}",
                "evidence_ref": f"TEST-EVIDENCE-{e}",
                "reason": "synthetic eligibility for the optimization tests",
                "idempotency_key": key(),
            },
        )
        EL.approve(t, qrn["controller"], r["id"], "checked against the test evidence")
        ids.append(r["id"])
    return ids


def body(b: dict[str, Any], **kw: Any) -> dict[str, Any]:
    out = {
        "baseline_id": b["id"],
        "expected_base_hash": b["base_hash"],
        "entity_scope": ENTS,
        "objective": "min_intervention_amount",
        "levers": [
            {"kind": "capex_defer", "defer_months": 3},
            {"kind": "discretionary_opex_reduce"},
        ],
        "accept_provisional_bridge": True,
        "title": "FY2027 liquidity check",
        "rationale": "Check whether FY2027 needs a liquidity intervention",
        "idempotency_key": key(),
    }
    out.update(kw)
    return out
