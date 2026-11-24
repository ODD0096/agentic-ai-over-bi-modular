"""Budget Control (spec v2.0 D3, W03; FIN-04): how much budget is left after booked actuals and open commitments.

Per budget code (cost centre × account): ``available = approved budget + approved transfers − booked actuals −
open PO commitments − open PRs (when the policy says a PR reserves budget)``. The PR → PO → goods receipt → invoice
lineage comes from the organisation's warehouse and is matched by ``engine.budget.match_commitments``, which never
counts an amount twice. Spend is positive here (expense lines carry a negative profit effect in the warehouse and in
plans, so they are negated on the way in). Commitments are budget, not cash.

A transfer is a request (``fpa_transfer``) decided in a W03 workspace; when its gates pass it is approved and then
applied — an internal budget movement, never an ERP posting.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import budget as B

from . import data, plans, scope as sc, settings, store

EXPENSE_LINES = ("cogs", "personnel", "other_opex")


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def _codes(tenant_id: str) -> dict[str, dict[str, Any]]:
    return {c["budget_code"]: c for c in data.read(tenant_id, "budget_code")}


def _code_of(codes: dict[str, dict[str, Any]]) -> dict[tuple[str, str], str]:
    return {(c["cost_center_id"], c["account_id"]): code for code, c in codes.items()}


def position(tenant_id: str, s: sc.Scope, fiscal_year: int | None = None) -> dict[str, Any]:
    """The budget position of every code in the caller's scope for the year of the actuals cutoff."""
    cut = data.cutoff(tenant_id)
    fy = fiscal_year or (int(cut[:4]) if cut else date.today().year)
    h = data.hierarchy(tenant_id)
    cfg = settings.model(tenant_id)
    codes = _codes(tenant_id)
    by_key = _code_of(codes)
    visible = {code for code, c in codes.items() if s.allows(cost_center_id=c["cost_center_id"], h=h)}
    plan = plans.budget_for_year(tenant_id, fy, ("approved", "published"))
    approved: dict[str, float] = {}
    if plan:
        for r in plans.lines(tenant_id, plan["id"]):
            code = by_key.get((r["cost_center_id"], r["account_id"]))
            if code in visible and r["line"] in EXPENSE_LINES:
                approved[code] = approved.get(code, 0.0) - float(r["amount"])
    actuals: dict[str, float] = {}
    for r in data.read(tenant_id, "pl_actual"):
        if not str(r["period"]).startswith(str(fy)) or r["line"] not in EXPENSE_LINES:
            continue
        code = by_key.get((r["cost_center_id"], r["account_id"]))
        if code in visible:
            actuals[code] = actuals.get(code, 0.0) - float(r["amount"])
    tr_rows = store.q("SELECT * FROM fpa_transfer WHERE tenant_id=%s ORDER BY requested_at", (tenant_id,))
    transfers = B.net_transfers([{**t, "amount": float(t["amount"]),
                                  "status": "approved" if t["state"] in ("approved", "applied") else t["state"]}
                                 for t in tr_rows])
    in_scope = lambda r: r.get("budget_code") in visible  # noqa: E731
    po_rows = data.read(tenant_id, "po_line")
    # receipts and invoices against orders outside the reader's scope are not theirs: left in, they would read as
    # "invoiced without a known PO line" (the order is known, just not to this reader)
    hidden = {str(r["po_id"]) for r in po_rows if not in_scope(r)} - {str(r["po_id"]) for r in po_rows if in_scope(r)}
    mine = lambda r: r.get("po_id") is None or str(r["po_id"]) not in hidden  # noqa: E731
    commits = B.match_commitments([r for r in data.read(tenant_id, "pr_line") if in_scope(r)],
                                  [r for r in po_rows if in_scope(r)],
                                  [r for r in data.read(tenant_id, "goods_receipt") if mine(r)],
                                  [r for r in data.read(tenant_id, "ap_invoice") if mine(r)])
    periods = [p for p in data.periods(tenant_id) if str(p["period"]).startswith(str(fy))]
    elapsed = (sum(1 for p in periods if p.get("status") == "closed") / len(periods)) if periods else None
    pos = B.availability(approved, {k: v for k, v in transfers.items() if k in visible}, actuals, commits,
                         cfg.treasury.pr_reserves_budget, near_exhausted_pct=cfg.treasury.near_exhausted_pct,
                         elapsed_share=elapsed or None)
    for r in pos["rows"]:
        c = codes.get(r["budget_code"], {})
        cc = h["cost_centers"].get(c.get("cost_center_id"), {})
        r.update({"description": c.get("description"), "cost_center_id": c.get("cost_center_id"),
                  "cost_center": cc.get("cc_name"), "bu_id": cc.get("bu_id"),
                  "bu_name": (h["bus"].get(cc.get("bu_id")) or {}).get("bu_name"), "account_id": c.get("account_id")})
    tot = pos["totals"]
    risky = [r for r in pos["rows"] if r["status"] in ("overspent", "near_exhausted")]
    return {
        "fiscal_year": fy, "cutoff": cut, "plan": plan, "policy": pos.get("policy"),
        "needs": None if plan else f"No approved budget for {fy}: budget control needs one.",
        "tiles": [
            {"id": "approved_incl_transfers", "label": "Approved budget incl. transfers", "value": tot["budget"],
             "unit": "currency",
             "basis": f"Approved {plan['name'] if plan else 'budget'} spend lines + approved transfers"},
            {"id": "booked_actuals", "label": "Booked actuals", "value": tot["booked_actuals"], "unit": "currency",
             "basis": f"Spend booked in the general ledger, {fy} up to {cut}"},
            {"id": "open_commitments", "label": "Open commitments", "value": tot["open_commitments"], "unit": "currency",
             "basis": "Open purchase orders" + (" + open requisitions (they reserve budget)"
                                                 if cfg.treasury.pr_reserves_budget else "")},
            {"id": "available", "label": "Available budget", "value": tot["available"], "unit": "currency",
             "basis": "Approved + transfers − actuals − open commitments", "badge": len(risky),
             "badge_label": f"{len(risky)} code{'s' if len(risky) != 1 else ''} overspent or near exhausted"},
        ],
        "rows": pos["rows"], "totals": tot,
        "exceptions": B.top_exceptions(pos, n=5),
        "commitment_exceptions": commits["exceptions"][:50],
        "commitments": {"totals": commits["totals"],
                        "po_lines": [x for x in commits["po_lines"] if x.get("budget_code") in visible][:500],
                        "pr_lines": [x for x in commits["pr_lines"] if x.get("budget_code") in visible][:500]},
        "transfers": _named([t for t in tr_rows if t["source_code"] in visible or t["dest_code"] in visible], tenant_id),
    }


def preview_transfer(tenant_id: str, s: sc.Scope, source_code: str, dest_code: str, amount: float) -> dict[str, Any]:
    pos = position(tenant_id, s)
    by = {r["budget_code"]: r for r in pos["rows"]}
    if source_code not in by or dest_code not in by:
        raise _err(404, "NOT_FOUND", "Both budget codes must be in your scope.")
    return B.transfer_effect(pos["rows"], source_code, dest_code, amount)


def request_transfer(tenant_id: str, s: sc.Scope, source_code: str, dest_code: str, amount: float, reason: str,
                     idempotency_key: str) -> dict[str, Any]:
    """A budget owner (or FP&A) requests a transfer; it is decided in a W03 workspace."""
    if not (s.can("fpa:transfer:request") or s.can("fpa:workspace:create")):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:transfer:request", "requesting a budget transfer"), permission="fpa:transfer:request")
    if len((reason or "").strip()) < 10:
        raise _err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    key = (idempotency_key or "").strip()
    if not 8 <= len(key) <= 120:
        raise _err(422, "MISSING_INPUT", "An idempotency key of 8 to 120 characters.")
    prior = store.q("SELECT * FROM fpa_transfer WHERE tenant_id=%s AND idempotency_key=%s", (tenant_id, key), one=True)
    if prior:
        return {"transfer": prior, "replayed": True}
    eff = preview_transfer(tenant_id, s, source_code, dest_code, amount)
    if not eff.get("ok"):
        raise _err(422, eff.get("error", "INSUFFICIENT_AVAILABLE"), eff.get("message", "The transfer is not possible."),
                   effect=eff)
    with store.tx() as cur:
        tid = store.next_id(cur, tenant_id, "fpa_transfer", "bt")
        cur.execute("INSERT INTO fpa_transfer (tenant_id, id, source_code, dest_code, amount, reason, state, requested_by, "
                    "before, after, idempotency_key) VALUES (%s,%s,%s,%s,%s,%s,'requested',%s,%s,%s,%s)",
                    (tenant_id, tid, source_code, dest_code, Decimal(str(amount)).quantize(Decimal("0.01")),
                     reason.strip(), s.user_id, store.j({"source": eff["source"]["before"], "dest": eff["dest"]["before"]}),
                     store.j({"source": eff["source"]["after"], "dest": eff["dest"]["after"]}), key))
        store.event(cur, tenant_id, "fpa_transfer_requested", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-transfer:{tid}", reason=reason.strip()[:300], origin_service="fpa",
                    payload={"transfer": tid, "source": source_code, "dest": dest_code, "amount": float(amount)})
    return {"transfer": store.q("SELECT * FROM fpa_transfer WHERE tenant_id=%s AND id=%s", (tenant_id, tid), one=True),
            "effect": eff, "replayed": False}


def set_transfer_state(cur: Any, tenant_id: str, transfer_id: str, state: str, actor: str) -> None:
    """Called when W03's gates pass: G3 → approved, G4 → applied (once: applying twice is refused by the control)."""
    cur.execute("UPDATE fpa_transfer SET state=%s, decided_by=coalesce(decided_by, %s), decided_at=coalesce(decided_at, now()), "
                "version=version+1 WHERE tenant_id=%s AND id=%s", (state, actor, tenant_id, transfer_id))
    store.event(cur, tenant_id, f"fpa_transfer_{state}", actor_type="human", actor_id=actor,
                correlation_id=f"fpa-transfer:{transfer_id}", origin_service="fpa", payload={"transfer": transfer_id})


def _named(rows: list[dict[str, Any]], tenant_id: str) -> list[dict[str, Any]]:
    """Labels only: the requester's and decider's names from the organisation's directory (ids stay on the row)."""
    try:
        from auto_ontology.server.work import items  # noqa: PLC0415

        who = {k: (v.get("name") or k) for k, v in items.people(tenant_id).items()}
    except Exception:  # noqa: BLE001 — the directory is a label source; the ids are the record
        who = {}
    return [{**r, "requested_by_name": who.get(r.get("requested_by") or ""),
             "decided_by_name": who.get(r.get("decided_by") or "")} for r in rows]
