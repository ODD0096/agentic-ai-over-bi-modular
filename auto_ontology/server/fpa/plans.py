"""Plan versions: budgets and forecasts people build in the app (spec v2.0 D2.1, F3 W01; ADR-FPA-003).

A plan version holds budget lines (entity × BU × cost centre × account × month), top-down targets per business unit
and the owners' submissions. Rules kept here:
  * only a draft is edited; an approved or published version is frozen (its content hash is recorded when the gate
    passes, and a published snapshot must equal it — W01 G6);
  * an owner edits only rows in their scope and only while their submission is open;
  * every write is compare-and-set on the row version, in one transaction with its audit event;
  * the gap between targets and the bottom-up proposal is shown, never plugged (``engine.budget.reconcile_targets``).
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from fastapi import HTTPException

from modules.budgeting_fpa.engine import budget as B

from . import data, scope as sc, settings, store

LINE_KEY = ("entity_id", "bu_id", "cost_center_id", "account_id", "period")


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def plans(tenant_id: str, kind: str | None = None) -> list[dict[str, Any]]:
    args: list[Any] = [tenant_id]
    extra = ""
    if kind:
        extra = " AND kind=%s"
        args.append(kind)
    return store.q(f"SELECT * FROM fpa_plan WHERE tenant_id=%s{extra} ORDER BY fiscal_year DESC NULLS LAST, created_at DESC",
                   args)


def get_plan(tenant_id: str, plan_id: str) -> dict[str, Any]:
    p = store.q("SELECT * FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, plan_id), one=True)
    if not p:
        raise _err(404, "NOT_FOUND", "No such plan version.")
    return p


def budget_for_year(tenant_id: str, fiscal_year: int, statuses: tuple[str, ...]) -> dict[str, Any] | None:
    rows = store.q("SELECT * FROM fpa_plan WHERE tenant_id=%s AND kind='budget' AND fiscal_year=%s AND status = ANY(%s) "
                   "ORDER BY created_at DESC LIMIT 1", (tenant_id, fiscal_year, list(statuses)))
    return rows[0] if rows else None


def lines(tenant_id: str, plan_id: str) -> list[dict[str, Any]]:
    return store.q("SELECT * FROM fpa_budget_line WHERE tenant_id=%s AND plan_id=%s ORDER BY entity_id, bu_id, "
                   "cost_center_id, account_id, period", (tenant_id, plan_id))


def content(tenant_id: str, plan_id: str) -> dict[str, Any]:
    """What a plan version IS, for hashing: its lines and targets (not its status or who touched it)."""
    ls = [[r["entity_id"], r["bu_id"], r["cost_center_id"], r["account_id"], r["line"], r["period"],
           f"{Decimal(str(r['amount'])):.2f}"] for r in lines(tenant_id, plan_id)]
    ts = [[r["bu_id"], r["line"], f"{Decimal(str(r['amount'])):.2f}"] for r in store.q(
        "SELECT bu_id, line, amount FROM fpa_target WHERE tenant_id=%s AND plan_id=%s ORDER BY bu_id, line",
        (tenant_id, plan_id))]
    return {"plan_id": plan_id, "lines": ls, "targets": ts}


def plan_hash(tenant_id: str, plan_id: str) -> str:
    return store.sha256(content(tenant_id, plan_id))


def totals(rows: list[dict[str, Any]]) -> dict[str, float]:
    out: dict[str, Decimal] = {}
    for r in rows:
        out[r["line"]] = out.get(r["line"], Decimal(0)) + Decimal(str(r["amount"]))
    return {k: float(v) for k, v in sorted(out.items())}


# ----------------------------------------------------------------------------------------------- the Budget tab


def budget_view(tenant_id: str, s: sc.Scope, fiscal_year: int | None = None) -> dict[str, Any]:
    """Planning → Budget: the cycle's draft against its targets and the approved reference, within the caller's scope."""
    h = data.hierarchy(tenant_id)
    cut = data.cutoff(tenant_id)
    fy = fiscal_year or (int(cut[:4]) + 1 if cut else None)
    draft = budget_for_year(tenant_id, fy, ("draft", "submitted", "approved", "published")) if fy else None
    ref = budget_for_year(tenant_id, fy - 1, ("approved", "published")) if fy else None
    if not draft:
        return {"fiscal_year": fy, "plan": None, "reference": ref, "needs": "No budget version for this year yet.",
                "tiles": [], "lines": [], "submissions": [], "gaps": []}
    ls = s.filter(lines(tenant_id, draft["id"]), h)
    ref_ls = s.filter(lines(tenant_id, ref["id"]), h) if ref else []
    targets = [t for t in store.q("SELECT bu_id, line, amount FROM fpa_target WHERE tenant_id=%s AND plan_id=%s",
                                  (tenant_id, draft["id"])) if s.allows(bu_id=t["bu_id"], h=h)]
    subs = [x for x in store.q("SELECT * FROM fpa_submission WHERE tenant_id=%s AND plan_id=%s ORDER BY bu_id",
                               (tenant_id, draft["id"])) if s.allows(bu_id=x["bu_id"], h=h)]
    submitted = {x["bu_id"] for x in subs if x["state"] in ("submitted", "accepted")}
    # the target's line (revenue, or EBITDA where the cycle is planned at that level)
    tline = max({t["line"] for t in targets} or {"revenue"}, key=lambda ln: sum(1 for t in targets if t["line"] == ln))
    bottom: list[dict[str, Any]] = []
    for r in ls:
        if r["bu_id"] in submitted:
            ln = r["line"]
            if tline == "ebitda" and ln in ("revenue", "cogs", "personnel", "other_opex"):
                ln = "ebitda"  # EBITDA = revenue + cogs + personnel + other_opex (effect-on-profit signs)
            bottom.append({"bu_id": r["bu_id"], "line": ln, "period": r["period"], "amount": float(r["amount"])})
    with_lines = {b["bu_id"] for b in bottom}
    for x in subs:  # a submission stated as a total for the target's line, where it has no lines
        if x["bu_id"] in submitted and x["bu_id"] not in with_lines and x.get("submitted_amount") is not None:
            bottom.append({"bu_id": x["bu_id"], "line": x.get("line") or tline, "period": "FY",
                           "amount": float(x["submitted_amount"])})
    rec = B.reconcile_targets([{"bu_id": t["bu_id"], "line": t["line"], "amount": float(t["amount"])} for t in targets],
                              bottom)
    acc = data.accounts(tenant_id)
    # one row per budget line (entity × BU × cost centre × account) with its months and the comparisons
    by: dict[tuple, dict[str, Any]] = {}
    for r in ls:
        k = (r["entity_id"], r["bu_id"], r["cost_center_id"], r["account_id"])
        row = by.setdefault(k, {"entity_id": k[0], "bu_id": k[1], "cost_center_id": k[2], "account_id": k[3],
                                "account": (acc.get(k[3]) or {}).get("account_name", k[3]), "line": r["line"],
                                "owner_email": r["owner_email"], "months": {}, "proposal": 0.0, "reference": None,
                                "version": {}})
        row["months"][r["period"]] = float(r["amount"])
        row["proposal"] += float(r["amount"])
        row["version"][r["period"]] = r["version"]
    for r in ref_ls:
        k = (r["entity_id"], r["bu_id"], r["cost_center_id"], r["account_id"])
        if k in by:
            by[k]["reference"] = (by[k]["reference"] or 0.0) + float(r["amount"])
    rows = sorted(by.values(), key=lambda x: (x["bu_id"], x["cost_center_id"], x["account_id"]))
    who = _names_by_email(tenant_id)
    ccs = h.get("cost_centers", {})
    for row in rows:
        row["vs_reference"] = None if row["reference"] is None else row["proposal"] - row["reference"]
        row["owner_name"] = who.get((row["owner_email"] or "").lower())
        # labels for a reader: the unit's and the cost centre's names, never their codes (the ids stay for the keys)
        row["bu_name"] = (h["bus"].get(row["bu_id"]) or {}).get("bu_name", row["bu_id"])
        row["cost_center_name"] = (ccs.get(row["cost_center_id"]) or {}).get("cc_name") or row["cost_center_id"]
    grp_target = sum(float(t["amount"]) for t in targets if t["line"] == tline)
    grp_prop = sum(b["amount"] for b in bottom if b["line"] == tline)
    lname = "EBITDA" if tline == "ebitda" else tline
    open_subs = [x for x in subs if x["state"] not in ("submitted", "accepted")]
    in_subs = [x for x in subs if x["state"] in ("submitted", "accepted")]
    grp_target_in = sum(float(t["amount"]) for t in targets if t["line"] == tline and t["bu_id"] in submitted)
    names = {b: v.get("bu_name", b) for b, v in h["bus"].items()}
    gaps = sorted((g for g in rec.get("rows", []) if g.get("gap") is not None and g["line"] == tline),
                  key=lambda g: abs(g["gap"]), reverse=True)[:5]
    return {
        "fiscal_year": fy, "plan": draft, "reference": ref, "cutoff": cut,
        "tiles": [
            {"id": "group_target", "label": "Group target", "value": grp_target, "unit": "currency",
             "basis": f"Sum of the top-down {lname} targets per business unit in {draft['name']}"},
            {"id": "submitted_proposal", "label": "Submitted proposal", "value": grp_prop, "unit": "currency",
             "of_target": grp_target, "units_in": len(in_subs), "units_total": len(subs),
             "basis": f"Sum of the {lname} of the business units that submitted (their lines, or the total they stated "
                      f"where they have no lines): {len(in_subs)} of {len(subs)} units"},
            {"id": "gap_to_target", "label": "Gap to target, submitted units",
             "value": grp_prop - grp_target_in if in_subs else None, "unit": "currency",
             "units_in": len(in_subs), "units_total": len(subs),
             "basis": "Submitted proposal − the targets of the same submitted units (shown, never plugged). Units that "
                      "have not submitted are left out of both sides, so the gap compares like with like"},
            {"id": "open_submissions", "label": "Open submissions", "value": len(open_subs), "unit": "count",
             "basis": f"Business units whose submission is not submitted or accepted, of {len(subs)}"},
        ],
        "lines": rows,
        "submissions": [{**x, "bu_name": names.get(x["bu_id"], x["bu_id"]),
                         "owner_name": who.get((x.get("owner_email") or "").lower())} for x in subs],
        "gaps": [{**g, "bu_name": names.get(g["bu_id"], g["bu_id"])} for g in gaps],
        # P6: the units that have not submitted yet, so a chart can show them as "not submitted" instead of leaving
        # them out without a word
        "not_submitted": [{"bu_id": x["bu_id"], "bu_name": names.get(x["bu_id"], x["bu_id"]), "state": x["state"],
                           "target": sum(float(t["amount"]) for t in targets
                                         if t["bu_id"] == x["bu_id"] and t["line"] == tline) or None}
                          for x in open_subs],
        "reconciliation": rec.get("totals"), "target_line": tline,
        "editable": draft["status"] == "draft" and s.can("fpa:plan:edit"),
    }


# ----------------------------------------------------------------------------------------------- changing a draft


def _names_by_email(tenant_id: str) -> dict[str, str]:
    """Labels only: the organisation's people by e-mail (lower case) → name; empty when the directory is unreachable."""
    from auto_ontology.server.work import items  # noqa: PLC0415

    try:
        return {(p.get("email") or "").lower(): p["name"] for p in items.people(tenant_id).values() if p.get("email")}
    except Exception:  # noqa: BLE001 — a label lookup never blocks the budget view
        return {}


def _owner_may_edit(tenant_id: str, s: sc.Scope, plan_id: str, bu_id: str) -> None:
    if "fpa:plan:approve" in s.perms or "fpa:workspace:create" in s.perms and "budget_owner" not in s.roles:
        return  # FP&A (Head, analyst) edits any line in scope of a draft
    sub = store.q("SELECT state FROM fpa_submission WHERE tenant_id=%s AND plan_id=%s AND bu_id=%s",
                  (tenant_id, plan_id, bu_id), one=True)
    allow_after = settings.model(tenant_id).planning.allow_owner_edit_after_submit
    if sub and sub["state"] in ("submitted", "accepted") and not allow_after:
        raise _err(409, "STALE_VERSION", "This business unit's submission was handed in: ask FP&A to return it first.")


def edit_lines(tenant_id: str, s: sc.Scope, plan_id: str, changes: list[dict[str, Any]], reason: str) -> dict[str, Any]:
    """Change draft budget lines (each with the version the person saw). All or nothing."""
    if not s.can("fpa:plan:edit"):
        raise _err(403, "ACCESS_DENIED", sc.denied("fpa:plan:edit", "editing a budget"), permission="fpa:plan:edit")
    p = get_plan(tenant_id, plan_id)
    if p["status"] != "draft":
        raise _err(409, "STALE_VERSION", f"This version is {p['status']}: only a draft is edited.")
    if not changes or len(changes) > 2000:
        raise _err(422, "MISSING_INPUT", "Send 1 to 2000 changes.")
    cut = data.cutoff(tenant_id)
    h = data.hierarchy(tenant_id)
    acc = data.accounts(tenant_id)
    for c in changes:
        if not data.is_period(c.get("period")):
            raise _err(422, "MISSING_INPUT", f"Bad period {c.get('period')}.")
        if cut and c["period"] <= cut:
            raise _err(422, "HARD_CONTROL_FAILED", f"{c['period']} is a closed month: closed actuals never change.")
        if not s.allows(c.get("entity_id"), c.get("bu_id"), c.get("cost_center_id"), h):
            raise _err(403, "ACCESS_DENIED", "A line is outside your scope.")
        if c.get("account_id") not in acc:
            raise _err(422, "MISSING_INPUT", f"Unknown account {c.get('account_id')}.")
        _owner_may_edit(tenant_id, s, plan_id, c["bu_id"])
    done = 0
    with store.tx() as cur:
        for c in changes:
            amount = Decimal(str(c["amount"])).quantize(Decimal("0.01"))
            line = acc[c["account_id"]]["line"]
            cur_row = cur.execute(
                "SELECT version, amount FROM fpa_budget_line WHERE tenant_id=%s AND plan_id=%s AND entity_id=%s AND bu_id=%s "
                "AND cost_center_id=%s AND account_id=%s AND period=%s FOR UPDATE",
                (tenant_id, plan_id, c["entity_id"], c["bu_id"], c["cost_center_id"], c["account_id"], c["period"])).fetchone()
            if cur_row:
                if c.get("expected_version") is not None and cur_row["version"] != c["expected_version"]:
                    raise _err(409, "STALE_VERSION", f"Someone changed {c['account_id']} {c['period']} since you opened it.")
                cur.execute("UPDATE fpa_budget_line SET amount=%s, updated_by=%s, updated_at=now(), version=version+1 "
                            "WHERE tenant_id=%s AND plan_id=%s AND entity_id=%s AND bu_id=%s AND cost_center_id=%s "
                            "AND account_id=%s AND period=%s",
                            (amount, s.user_id, tenant_id, plan_id, c["entity_id"], c["bu_id"], c["cost_center_id"],
                             c["account_id"], c["period"]))
            else:
                cur.execute("INSERT INTO fpa_budget_line (tenant_id, plan_id, entity_id, bu_id, cost_center_id, account_id, "
                            "line, period, amount, updated_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                            (tenant_id, plan_id, c["entity_id"], c["bu_id"], c["cost_center_id"], c["account_id"], line,
                             c["period"], amount, s.user_id))
            done += 1
        cur.execute("UPDATE fpa_plan SET version=version+1 WHERE tenant_id=%s AND id=%s", (tenant_id, plan_id))
        store.event(cur, tenant_id, "fpa_budget_edited", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-plan:{plan_id}", reason=(reason or "")[:300], origin_service="fpa",
                    payload={"plan": plan_id, "lines": done})
    return {"changed": done, "plan_hash": plan_hash(tenant_id, plan_id)}


def spread_line(tenant_id: str, s: sc.Scope, plan_id: str, key: dict[str, Any], total: float, method: str,
                reason: str) -> dict[str, Any]:
    """Spread a yearly amount over the plan's months (largest-remainder rounding: the months add up exactly)."""
    p = get_plan(tenant_id, plan_id)
    fy = p["fiscal_year"]
    periods = [f"{fy}-{m:02d}" for m in range(1, 13)]
    cut = data.cutoff(tenant_id)
    periods = [x for x in periods if not cut or x > cut]
    if not periods:
        raise _err(422, "HARD_CONTROL_FAILED", "Every month of this year is closed.")
    weights = None
    if method == "profile":
        # last year's actual profile of the same line in the same business unit, when there is one
        prior = [r for r in data.read(tenant_id, "pl_actual") if r["bu_id"] == key["bu_id"] and
                 r["account_id"] == key["account_id"] and str(r["period"]).startswith(str(fy - 1))]
        by_m = {f"{fy}-{str(r['period'])[5:7]}": 0.0 for r in prior}
        for r in prior:
            by_m[f"{fy}-{str(r['period'])[5:7]}"] += abs(float(r["amount"]))
        weights = [by_m.get(x, 0.0) for x in periods]
        if not any(weights):
            method, weights = "even", None
        else:
            method = "weights"
    res = B.spread(total, periods, method=method, weights=weights, decimals=2)
    amounts = {ln["period"]: ln["amount"] for ln in res["lines"]}
    changes = [{**key, "period": per, "amount": amt} for per, amt in amounts.items()]
    out = edit_lines(tenant_id, s, plan_id, changes, reason or f"Spread {total} ({method})")
    return {**out, "spread": amounts, "method": method}


def set_submission(tenant_id: str, s: sc.Scope, plan_id: str, bu_id: str, state: str, note: str = "") -> dict[str, Any]:
    """An owner submits; FP&A returns or accepts."""
    h = data.hierarchy(tenant_id)
    if not s.allows(bu_id=bu_id, h=h):
        raise _err(403, "ACCESS_DENIED", "That business unit is outside your scope.")
    sub = store.q("SELECT * FROM fpa_submission WHERE tenant_id=%s AND plan_id=%s AND bu_id=%s", (tenant_id, plan_id, bu_id),
                  one=True)
    if not sub:
        raise _err(404, "NOT_FOUND", "No submission for that business unit.")
    allowed = {"submitted": {"not_started", "in_progress", "returned"}, "in_progress": {"not_started", "returned"},
               "returned": {"submitted"}, "accepted": {"submitted"}}
    if sub["state"] not in allowed.get(state, set()):
        raise _err(409, "STALE_VERSION", f"A submission that is {sub['state']} cannot become {state}.")
    if state in ("returned", "accepted") and not s.can("fpa:workspace:create"):
        raise _err(403, "ACCESS_DENIED", "FP&A returns or accepts a submission.")
    if state == "submitted" and not store.q("SELECT 1 FROM fpa_budget_line WHERE tenant_id=%s AND plan_id=%s AND bu_id=%s "
                                            "LIMIT 1", (tenant_id, plan_id, bu_id)):
        raise _err(422, "MISSING_INPUT", "There are no budget lines for this business unit yet.")
    with store.tx() as cur:
        cur.execute("UPDATE fpa_submission SET state=%s, note=%s, submitted_at=CASE WHEN %s='submitted' THEN now() "
                    "ELSE submitted_at END, submitted_by=CASE WHEN %s='submitted' THEN %s ELSE submitted_by END, "
                    "version=version+1 WHERE tenant_id=%s AND plan_id=%s AND bu_id=%s",
                    (state, note[:1000], state, state, s.user_id, tenant_id, plan_id, bu_id))
        store.event(cur, tenant_id, f"fpa_submission_{state}", actor_type="human", actor_id=s.user_id,
                    correlation_id=f"fpa-plan:{plan_id}", reason=note[:300] or None, origin_service="fpa",
                    payload={"plan": plan_id, "bu": bu_id, "from": sub["state"], "to": state})
    return store.q("SELECT * FROM fpa_submission WHERE tenant_id=%s AND plan_id=%s AND bu_id=%s", (tenant_id, plan_id, bu_id),
                   one=True)


# ----------------------------------------------------------------------------------------------- freezing (gates)


def freeze(cur: Any, tenant_id: str, plan_id: str, actor: str, status: str, review_id: str | None) -> dict[str, Any]:
    """Called when a gate passes: G5 approves (records the content hash), G6 publishes (a snapshot that must equal the
    approved hash — checked again by the G6 control). Inside the gate's transaction."""
    h = store.sha256(content(tenant_id, plan_id))
    rows = lines(tenant_id, plan_id)
    if status == "approved":
        cur.execute("UPDATE fpa_plan SET status='approved', frozen_hash=%s, totals=%s, approved_by=%s, approved_at=now(), "
                    "version=version+1 WHERE tenant_id=%s AND id=%s", (h, store.j(totals(rows)), actor, tenant_id, plan_id))
    elif status == "published":
        p = store.row(cur.execute("SELECT * FROM fpa_plan WHERE tenant_id=%s AND id=%s", (tenant_id, plan_id)).fetchone())
        if p["frozen_hash"] != h:
            raise _err(409, "HARD_CONTROL_FAILED", "The budget changed after approval: it is approved again first.")
        sid = store.next_id(cur, tenant_id, "fpa_artifact_snapshot", "snap")
        cur.execute("INSERT INTO fpa_artifact_snapshot (tenant_id, id, kind, ref, content_hash, totals, content, created_by) "
                    "VALUES (%s,%s,'budget_published',%s,%s,%s,%s,%s)",
                    (tenant_id, sid, plan_id, h, store.j(totals(rows)), store.j(content(tenant_id, plan_id)), actor))
        cur.execute("UPDATE fpa_plan SET status='published', published_by=%s, published_at=now(), version=version+1 "
                    "WHERE tenant_id=%s AND id=%s", (actor, tenant_id, plan_id))
    store.event(cur, tenant_id, f"fpa_plan_{status}", actor_type="human", actor_id=actor,
                correlation_id=f"fpa-plan:{plan_id}", origin_service="fpa",
                payload={"plan": plan_id, "hash": h, "review": review_id})
    return {"plan": plan_id, "status": status, "hash": h}
