"""Model governance: roles, separation of duties, approvals and production authorisation, enforced on the server.

Tiers (a product classification, not a legal one):
  1 Exploratory      experiments and internal research; forecasts are labelled exploratory and never official.
  2 Decision support approved analyses and dashboards; independent validation, business owner sign-off and an approver.
  3 Material use     as tier 2 plus a second, different approver and a shorter approval expiry.

Four eyes, in every approval mode (an organisation's choice of who approves never lets one person do both sides):
  - the developer of a model version (who created it or started the experiment that produced it) may not approve,
    validate, sign off, override its acceptance criteria, deploy it or roll back to it;
  - the person who wrote a prediction specification may not approve it, and may not name themselves its business owner;
  - nobody grants themselves a governance role;
  - tier 1 is never authorised for production; a tier-3 version needs two different approvers, in both modes;
  - changing the approval mode needs a reason and is audited; switching to administrator approval (the weaker mode) is
    refused while any model version is in an approval flow (submitted or validated);
  - an official forecast run needs the role forecast operator, approver or administrator (a scheduler runs it as
    SYSTEM_ACTOR, from code only, never from a request).

Rules:
  - the validator of a version may not approve it;
  - the business owner named in the specification signs off for the business;
  - production authorisation needs: an approved specification, a passed data quality gate, every acceptance
    criterion met, a passed independent validation, the sign-off and the approvals of its tier; it pins the version
    and supersedes (never deletes) the previous deployment; it expires after the tier's approval period;
  - the approval expires the tier's number of days after the (latest) approver approval, not after deployment; an
    expired approval cannot be deployed or rolled back to, and an active deployment past it is set to expired;
  - a rollback re-activates an earlier approved version whose approval has not expired, with a reason;
  - an administrator may override a failed acceptance criterion with a written reason, before deployment; an override
    never skips validation, sign-off or approvals, and it is recorded (pi_override, append-only) and audited;
  - every decision needs a reason and is written to the audit trail.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import risk, store, tracking

ROLES = ("model_developer", "validator", "approver", "forecast_operator")
FORECAST_ROLES = ("forecast_operator", "approver", "admin")  # who may make an official forecast run
SYSTEM_ACTOR = "system:scheduler"  # the identity of a scheduled official run; never accepted from a request
IN_FLOW = ("submitted", "validated")  # a version waiting on validation or approval


def roles_of(tenant_id: str, user_id: str) -> set[str]:
    rows = store.q("SELECT role FROM pi_role WHERE tenant_id=%s AND user_id=%s", (tenant_id, user_id))
    out = {r["role"] for r in rows}
    if tenancy.is_org_admin(user_id, tenant_id):
        out |= {"admin", "model_developer"}
    return out


def need(tenant_id: str, user_id: str, *roles: str, why: str | None = None) -> set[str]:
    have = roles_of(tenant_id, user_id)
    if not have & set(roles):
        raise HTTPException(403, why or f"This needs the role {' or '.join(r.replace('_', ' ') for r in roles)}.")
    return have


def developers_of(tenant_id: str, mv: dict[str, Any]) -> set[str]:
    """Who built this version: whoever created it and whoever started the experiment that produced it."""
    out = {mv.get("created_by")}
    if mv.get("experiment_id") is not None:
        exp = store.q("SELECT started_by FROM pi_experiment WHERE id=%s AND tenant_id=%s", (mv["experiment_id"], tenant_id), one=True)
        if exp:
            out.add(exp["started_by"])
    return {u for u in out if u}


def solo_admin(tenant_id: str, actor: str) -> bool:
    """Administrator mode: one administrator may take the whole decision (validation, sign-off, approval) alone — but
    never on a model they built or a specification they wrote (screen audit 20 Nov 2026; not_developer)."""
    return approval_mode(tenant_id) == "admin" and "admin" in roles_of(tenant_id, actor)


def only_admin(tenant_id: str, user: str) -> bool:
    """The single-administrator exception (product owner, 10 Nov 2026; restored 20 Nov 2026, "Restore exception"):
    in administrator mode, a developer who is the organisation's only administrator may decide on their own model or
    specification, audited with a reason and flagged as a self-approval. With a second administrator, four eyes."""
    if approval_mode(tenant_id) != "admin" or not tenancy.is_org_admin(user, tenant_id):
        return False
    return not any(u != user and tenancy.is_org_admin(u, tenant_id) for u in tenancy.people_of(tenant_id))


def not_developer(tenant_id: str, actor: str, mv: dict[str, Any], what: str) -> None:
    """Four eyes: the developer of a version never takes a decision about it, an administrator included (screen
    audit 20 Nov 2026) — except the organisation's only administrator in administrator mode (only_admin)."""
    if actor in developers_of(tenant_id, mv) and not only_admin(tenant_id, actor):
        raise HTTPException(403, f"You built this model, so another person must {what}.")


def self_decision(tenant_id: str, actor: str, mv: dict[str, Any]) -> bool:
    """Whether this decision is a self-approval under the single-administrator exception (flagged in the audit)."""
    return actor in developers_of(tenant_id, mv) and only_admin(tenant_id, actor)


def counted_developers(tenant_id: str, mv: dict[str, Any]) -> set[str]:
    """Whose approvals do not count: the developers of the version, unless one is the only administrator."""
    return {u for u in developers_of(tenant_id, mv) if not only_admin(tenant_id, u)}


def _reason(reason: str | None) -> str:
    if not reason or len(reason.strip()) < 8:
        raise HTTPException(422, "A reason of at least a few words is required.")
    return reason.strip()


def _version(tenant_id: str, mv_id: int) -> dict[str, Any]:
    mv = store.q("SELECT * FROM pi_model_version WHERE id=%s AND tenant_id=%s", (mv_id, tenant_id), one=True)
    if not mv:
        raise HTTPException(404, "No such model version.")
    return mv


def _spec(tenant_id: str, spec_id: int) -> dict[str, Any]:
    s = store.q("SELECT * FROM pi_spec WHERE id=%s AND tenant_id=%s", (spec_id, tenant_id), one=True)
    if not s:
        raise HTTPException(404, "No such prediction specification.")
    return s


def _parse_ts(v: Any) -> datetime | None:
    if v is None:
        return None
    t = v if isinstance(v, datetime) else datetime.fromisoformat(str(v))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def approval_mode(tenant_id: str) -> str:
    """Who approves models in this organisation: "admin" (the default: an administrator who did not build the version
    approves it, with a reason; that approval stands for validation, sign-off and approval) or "separated" (validator,
    business owner and approver are different people, when an administrator chose it in Settings). Both modes keep four
    eyes and the tier rules."""
    return "separated" if store.settings(tenant_id).get("approval_mode") == "separated" else "admin"


def set_approval_mode(tenant_id: str, actor: str, mode: str, reason: str) -> dict[str, Any]:
    need(tenant_id, actor, "admin")
    if mode not in ("admin", "separated"):
        raise HTTPException(422, "mode is admin or separated")
    reason = _reason(reason)
    before = approval_mode(tenant_id)
    if mode == before:
        return {"mode": mode}
    if mode == "admin":
        # the weaker mode: refused while any version waits on validation or approval, so a flow cannot be shortened midway
        row = store.q("SELECT count(*) AS n FROM pi_model_version WHERE tenant_id=%s AND NOT is_baseline AND status IN ('submitted','validated')",
                      (tenant_id,), one=True)
        n = int(row["n"]) if row else 0
        if n:
            raise HTTPException(409, f"Switching to administrator approval is refused while {n} model version{'s are' if n != 1 else ' is'} "
                                     "in an approval flow (submitted or validated). Finish or reject them first.")
    from . import policy  # the policy keys live in their own versioned table, not in this row

    cfg = {**{k: v for k, v in store.settings(tenant_id).items() if k not in policy.FIELDS}, "approval_mode": mode}
    store.q("""INSERT INTO pi_setting (tenant_id, config, updated_by) VALUES (%s,%s,%s)
               ON CONFLICT (tenant_id) DO UPDATE SET config=EXCLUDED.config, updated_by=EXCLUDED.updated_by, updated_at=now()""",
            (tenant_id, store.j({k: v for k, v in cfg.items()}), actor))
    store.audit(tenant_id, actor, "approval_mode_changed", "setting", None, {"from": before, "mode": mode, "reason": reason})
    return {"mode": mode}


def admin_approve(tenant_id: str, actor: str, mv_id: int, decision: str, reason: str) -> dict[str, Any]:
    """Administrator mode: an administrator who did not build the version approves (or rejects) it, with a reason. The
    approval stands for validation, sign-off and approval; a tier-3 version needs two different administrators."""
    need(tenant_id, actor, "admin")
    if approval_mode(tenant_id) != "admin":
        raise HTTPException(409, "This organisation approves models with separate roles (validator, owner, approver).")
    if decision not in ("approve", "reject"):
        raise HTTPException(422, "decision is approve or reject")
    mv = _version(tenant_id, mv_id)
    not_developer(tenant_id, actor, mv, "approve it")
    if mv["is_baseline"]:
        raise HTTPException(409, "A baseline is a reference, not a candidate for production.")
    if mv["status"] not in ("candidate", "submitted", "validated", "rejected"):
        raise HTTPException(409, f"This version is {mv['status']}.")
    tier = int(_spec(tenant_id, mv["spec_id"])["config"].get("approval_tier", 2))
    if decision == "approve" and tier < 2:
        raise HTTPException(409, "This prediction is tier 1 (exploratory): it is never approved for production.")
    if decision == "approve" and actor in _approvers(tenant_id, mv_id, counted_developers(tenant_id, mv)):
        raise HTTPException(409, "You already approved this version; a second approval must come from someone else.")
    reason = _reason(reason)
    store.q("INSERT INTO pi_approval (tenant_id, model_version_id, role, decision, reason, by_user) VALUES (%s,%s,'admin',%s,%s,%s)",
            (tenant_id, mv_id, decision, reason, actor))
    if decision == "reject":
        store.q("UPDATE pi_model_version SET status='rejected' WHERE id=%s", (mv_id,))
    elif len(_approvers(tenant_id, mv_id, counted_developers(tenant_id, mv))) >= _approvers_needed(tier):
        store.q("UPDATE pi_model_version SET status='approved' WHERE id=%s", (mv_id,))
    store.audit(tenant_id, actor, f"admin_{decision}d" if decision == "approve" else "admin_rejected", "model_version", mv_id,
                {"reason": reason, "single_admin": actor in developers_of(tenant_id, mv),
                 "self_approval": self_decision(tenant_id, actor, mv)})
    return state(tenant_id, mv_id)


def _approvers_needed(tier: int) -> int:
    return 2 if tier >= 3 else 1


def _approvers(tenant_id: str, mv_id: int, devs: set[str], aps: list[dict[str, Any]] | None = None) -> set[str]:
    """The different people (never a developer of the version) whose latest approval decision on it is approve."""
    if aps is None:
        aps = store.q("SELECT * FROM pi_approval WHERE model_version_id=%s AND tenant_id=%s ORDER BY at, id", (mv_id, tenant_id))
    latest: dict[str, str] = {}
    for a in aps:
        if a["role"] in ("approver", "admin"):
            latest[a["by_user"]] = a["decision"]
    return {u for u, d in latest.items() if d == "approve" and u not in devs}


def approval_window(tenant_id: str, mv_id: int, tier: int) -> dict[str, Any]:
    """When the version's approval was given (the latest approver approval) and when it expires (+ the tier's days)."""
    row = store.q("SELECT max(at) AS at FROM pi_approval WHERE model_version_id=%s AND tenant_id=%s AND role IN ('approver','admin') AND decision='approve'",
                  (mv_id, tenant_id), one=True)
    approved_at = _parse_ts(row["at"]) if row else None
    if approved_at is None:
        return {"approved_at": None, "expires_at": None, "expired": False}
    days = int(store.settings(tenant_id)["approval_expiry_days"].get(str(tier), 365))
    expires_at = approved_at + timedelta(days=days)
    return {"approved_at": approved_at.isoformat(), "expires_at": expires_at.isoformat(), "expired": expires_at <= datetime.now(timezone.utc)}


def acceptance_view(acc: dict[str, Any], overrides: list[dict[str, Any]], tier: int = 2) -> tuple[list[dict[str, Any]], bool, str]:
    """The acceptance criteria with their overrides: (list, ok, detail). ok when every criterion is met or overridden;
    from tier 2 a risk check that was not measured is not met (PF-P1-03)."""
    by_criterion = {o["criterion"]: o for o in overrides}  # ordered by time: the latest override of a criterion wins
    out = []
    for c in acc.get("criteria") or []:
        met = risk.criterion_met(c, tier)
        o = None if met else by_criterion.get(c["criterion"])
        out.append({"criterion": c["criterion"], "required": c.get("required"), "observed": c.get("observed"), "pass": met,
                    **({"not_measured": True} if c.get("risk_status") == "not_measured" else {}),
                    "overridden": {"by": o["by_user"], "reason": o["reason"], "at": o["at"]} if o else None})
    if not out:  # a baseline (reference only) or evidence without criteria
        ok = bool(acc.get("all_pass"))
        return out, ok, "met" if ok else "not met"
    unmet = [c for c in out if not c["pass"] and not c["overridden"]]
    n_over = sum(1 for c in out if c["overridden"])
    if unmet:
        return out, False, f"{len(unmet)} of {len(out)} not met"
    return out, True, f"met with {n_over} override{'s' if n_over != 1 else ''}" if n_over else "met"


def state(tenant_id: str, mv_id: int) -> dict[str, Any]:
    """Where a version stands in the approval flow, with what still blocks production. Decisions taken by a developer of
    the version never count (four eyes, also for rows written before the rule)."""
    mv = _version(tenant_id, mv_id)
    spec = _spec(tenant_id, mv["spec_id"])
    tier = int(spec["config"].get("approval_tier", 2))
    devs = developers_of(tenant_id, mv)
    val = store.q("SELECT * FROM pi_validation WHERE model_version_id=%s ORDER BY at DESC LIMIT 1", (mv_id,), one=True)
    aps = store.q("SELECT * FROM pi_approval WHERE model_version_id=%s ORDER BY at", (mv_id,))
    ds = store.q("SELECT quality_status FROM pi_dataset WHERE id=%s", (mv["evidence"].get("dataset_id"),), one=True)
    signoff = next((a for a in reversed(aps) if a["role"] == "business_owner"), None)
    approvers = _approvers(tenant_id, mv_id, counted_developers(tenant_id, mv), aps)
    needed = _approvers_needed(tier)
    rejections = [a for a in aps if a["decision"] == "reject"]
    overrides = store.q("SELECT criterion, reason, by_user, at FROM pi_override WHERE model_version_id=%s AND tenant_id=%s ORDER BY at, id",
                        (mv_id, tenant_id))
    acceptance, acc_ok, acc_detail = acceptance_view(mv["evidence"].get("acceptance") or {}, overrides, tier)
    window = approval_window(tenant_id, mv_id, tier)
    items = [
        {"item": "Prediction specification approved", "ok": spec["status"] == "approved"},
        {"item": "Model documentation (passport) complete", "ok": True},
        {"item": "Data quality checks", "ok": bool(ds) and ds["quality_status"] != "fail", "detail": ds["quality_status"] if ds else None},
        {"item": "Rolling backtests and acceptance criteria", "ok": acc_ok, "detail": acc_detail},
    ]
    if approval_mode(tenant_id) == "admin":
        # administrator mode: one decision by someone who did not build the version stands for validation, sign-off and
        # approval; tier rules still hold (tier 1 never, tier 3 two different people)
        adm = next((a for a in reversed(aps) if a["role"] in ("admin", "approver")), None)
        rejected = bool(adm and adm["decision"] == "reject")
        if tier >= 2:
            items.append({"item": "Administrator approval" + (" (two different people)" if tier >= 3 else ""),
                          "ok": len(approvers) >= needed and not rejected,
                          "detail": "reject" if rejected else f"{len(approvers)} of {needed}" if approvers else "pending"})
        else:
            items.append({"item": "Tier 1 (exploratory): never authorised for production", "ok": False})
        blocked = [i["item"] for i in items if not i["ok"]]
        if window["expired"]:
            blocked.append(f"Approval expired on {window['expires_at'][:10]}")
        return {"tier": tier, "mode": "admin", "items": items, "blocked_by": blocked,
                "can_deploy": not blocked and mv["status"] == "approved", "validation": val, "approvals": aps,
                "acceptance": acceptance, "overrides": overrides, "approval": window}
    independent_val = bool(val and val["conclusion"] == "pass" and val["validator"] not in devs)
    items.append({"item": "Independent validation", "ok": independent_val, "detail": val["conclusion"] if val else "pending"})
    if tier >= 2:
        items.append({"item": "Business owner sign-off", "ok": bool(signoff and signoff["decision"] == "approve" and signoff["by_user"] not in devs),
                      "detail": signoff["decision"] if signoff else "pending"})
        items.append({"item": f"Approval ({needed} approver{'s' if needed > 1 else ''})",
                      "ok": len(approvers) >= needed,
                      "detail": f"{len(approvers)} of {needed}"})
    else:
        items.append({"item": "Tier 1 (exploratory): never authorised for production", "ok": False})
    blocked = [i["item"] for i in items if not i["ok"]] + (["Rejected by " + rejections[-1]["role"].replace("_", " ")] if rejections else [])
    if window["expired"]:
        blocked.append(f"Approval expired on {window['expires_at'][:10]}")
    return {"tier": tier, "mode": "separated", "items": items, "blocked_by": blocked, "can_deploy": not blocked and mv["status"] in ("approved", "validated"),
            "validation": val, "approvals": aps, "acceptance": acceptance, "overrides": overrides, "approval": window}


def submit(tenant_id: str, actor: str, mv_id: int) -> dict[str, Any]:
    mv = _version(tenant_id, mv_id)
    have = need(tenant_id, actor, "model_developer", "admin")
    if mv["is_baseline"]:
        raise HTTPException(409, "A baseline is a reference, not a candidate for production.")
    if mv["status"] != "candidate":
        raise HTTPException(409, f"This version is {mv['status']}, not a candidate.")
    if actor != mv["created_by"] and "admin" not in have:
        raise HTTPException(403, "Only the developer of this version (or an administrator) submits it.")
    store.q("UPDATE pi_model_version SET status='submitted' WHERE id=%s", (mv_id,))
    store.audit(tenant_id, actor, "submitted_for_validation", "model_version", mv_id)
    return state(tenant_id, mv_id)


def validate(tenant_id: str, actor: str, mv_id: int, checklist: list[dict[str, Any]], conclusion: str, reason: str) -> dict[str, Any]:
    mv = _version(tenant_id, mv_id)
    need(tenant_id, actor, "validator")
    not_developer(tenant_id, actor, mv, "validate it")
    if mv["status"] not in ("submitted", "validated", "rejected"):
        raise HTTPException(409, "Only a submitted version can be validated.")
    if store.q("SELECT 1 FROM pi_approval WHERE model_version_id=%s AND role='approver' AND decision='approve'", (mv_id,)):
        raise HTTPException(409, "This version is already approved; it can no longer be validated.")
    if conclusion not in ("pass", "fail"):
        raise HTTPException(422, "conclusion is pass or fail")
    reason = _reason(reason)
    store.q("INSERT INTO pi_validation (tenant_id, model_version_id, checklist, conclusion, reason, validator) VALUES (%s,%s,%s,%s,%s,%s)",
            (tenant_id, mv_id, store.j(checklist), conclusion, reason, actor))
    store.q("UPDATE pi_model_version SET status=%s WHERE id=%s", ("validated" if conclusion == "pass" else "rejected", mv_id))
    store.audit(tenant_id, actor, f"validation_{conclusion}", "model_version", mv_id,
                {"reason": reason, "self_approval": self_decision(tenant_id, actor, mv)})
    return state(tenant_id, mv_id)


def signoff(tenant_id: str, actor: str, mv_id: int, decision: str, reason: str) -> dict[str, Any]:
    mv = _version(tenant_id, mv_id)
    spec = _spec(tenant_id, mv["spec_id"])
    if spec["config"].get("business_owner", {}).get("user_id") != actor:
        raise HTTPException(403, "Only the business owner named in the specification signs off.")
    not_developer(tenant_id, actor, mv, "sign it off for the business")
    return _decide(tenant_id, actor, mv, "business_owner", decision, reason)


def approve(tenant_id: str, actor: str, mv_id: int, decision: str, reason: str) -> dict[str, Any]:
    mv = _version(tenant_id, mv_id)
    need(tenant_id, actor, "approver")
    not_developer(tenant_id, actor, mv, "approve it")
    if store.q("SELECT 1 FROM pi_validation WHERE model_version_id=%s AND validator=%s", (mv_id, actor)):
        raise HTTPException(403, "Separation of duties: a validator of a version cannot also approve it.")
    if mv["status"] not in ("validated", "approved"):
        raise HTTPException(409, "A version is approved after a passed independent validation.")
    if store.q("SELECT 1 FROM pi_approval WHERE model_version_id=%s AND role='approver' AND by_user=%s AND decision='approve'", (mv_id, actor)):
        raise HTTPException(409, "You already approved this version; a second approval must come from someone else.")
    out = _decide(tenant_id, actor, mv, "approver", decision, reason)
    st = state(tenant_id, mv_id)
    if decision == "approve" and all(i["ok"] for i in st["items"] if "Approval" in i["item"]):
        store.q("UPDATE pi_model_version SET status='approved' WHERE id=%s", (mv_id,))
    return out


def _decide(tenant_id: str, actor: str, mv: dict[str, Any], role: str, decision: str, reason: str) -> dict[str, Any]:
    if decision not in ("approve", "reject"):
        raise HTTPException(422, "decision is approve or reject")
    reason = _reason(reason)
    store.q("INSERT INTO pi_approval (tenant_id, model_version_id, role, decision, reason, by_user) VALUES (%s,%s,%s,%s,%s,%s)",
            (tenant_id, mv["id"], role, decision, reason, actor))
    if decision == "reject":
        store.q("UPDATE pi_model_version SET status='rejected' WHERE id=%s", (mv["id"],))
    store.audit(tenant_id, actor, f"{role}_{decision}", "model_version", mv["id"],
                {"reason": reason, "self_approval": self_decision(tenant_id, actor, mv)})
    return state(tenant_id, mv["id"])


def deploy(tenant_id: str, actor: str, mv_id: int, reason: str) -> dict[str, Any]:
    need(tenant_id, actor, *(("approver", "admin") if approval_mode(tenant_id) == "admin" else ("approver",)))
    mv = _version(tenant_id, mv_id)
    not_developer(tenant_id, actor, mv, "take it to production")
    reason = _reason(reason)
    spec = _spec(tenant_id, mv["spec_id"])
    with store.tx() as cur:
        # serialise every production change of this prediction on its specification row
        cur.execute("SELECT id FROM pi_spec WHERE id=%s AND tenant_id=%s FOR UPDATE", (spec["id"], tenant_id))
        st = state(tenant_id, mv_id)
        cur.execute("SELECT status FROM pi_model_version WHERE id=%s", (mv_id,))
        status = cur.fetchone()["status"]
        if st["blocked_by"] or status != "approved":
            raise HTTPException(409, "Production authorisation is blocked: " + "; ".join(st["blocked_by"] or ["the version is not approved"]))
        expires_at = st["approval"]["expires_at"]
        if not expires_at or _parse_ts(expires_at) <= datetime.now(timezone.utc):
            raise HTTPException(409, "The approval of this version has expired; it needs a new approval.")
        cur.execute("UPDATE pi_deployment SET status='superseded', ended_at=now(), ended_reason=%s WHERE spec_id=%s AND status='active'",
                    (f"Superseded by {mv['version_label']}", spec["id"]))
        cur.execute("UPDATE pi_model_version SET status='approved' WHERE spec_id=%s AND status='deployed'", (spec["id"],))
        cur.execute("""INSERT INTO pi_deployment (tenant_id, spec_id, model_version_id, status, authorized_by, reason, expires_at)
                       VALUES (%s,%s,%s,'active',%s,%s,%s) RETURNING *""", (tenant_id, spec["id"], mv_id, actor, reason, expires_at))
        dep = store.row(cur.fetchone())
        cur.execute("UPDATE pi_model_version SET status='deployed' WHERE id=%s", (mv_id,))
    store.audit(tenant_id, actor, "production_authorised", "model_version", mv_id,
                {"deployment": dep["id"], "reason": reason, "approval_expires_at": expires_at,
                 "self_approval": self_decision(tenant_id, actor, mv)})
    tracking.mirror_spec_safe(tenant_id, spec["id"])
    return dep


def rollback(tenant_id: str, actor: str, spec_id: int, to_version: int, reason: str) -> dict[str, Any]:
    need(tenant_id, actor, "approver")
    reason = _reason(reason)
    mv = _version(tenant_id, to_version)
    not_developer(tenant_id, actor, mv, "put it back in production")
    _spec(tenant_id, spec_id)
    with store.tx() as cur:
        cur.execute("SELECT id FROM pi_spec WHERE id=%s AND tenant_id=%s FOR UPDATE", (spec_id, tenant_id))
        cur.execute("SELECT model_version_id FROM pi_deployment WHERE spec_id=%s AND status='active'", (spec_id,))
        active = cur.fetchone()
        if not active:
            raise HTTPException(409, "Nothing is in production to roll back from.")
        if active["model_version_id"] == to_version:
            raise HTTPException(409, "This version is already in production.")
        cur.execute("SELECT 1 FROM pi_deployment WHERE model_version_id=%s", (to_version,))
        if mv["spec_id"] != spec_id or not cur.fetchone():
            raise HTTPException(409, "Roll back only to a version this prediction ran in production before.")
        st = state(tenant_id, to_version)
        cur.execute("SELECT status FROM pi_model_version WHERE id=%s", (to_version,))
        if st["blocked_by"] or cur.fetchone()["status"] != "approved":
            raise HTTPException(409, "Roll back only to an approved version whose approval still holds: "
                                + "; ".join(st["blocked_by"] or ["the version is not approved"]))
        expires_at = st["approval"]["expires_at"]
        if not expires_at or _parse_ts(expires_at) <= datetime.now(timezone.utc):
            raise HTTPException(409, "The approval of that version has expired; it needs a new approval.")
        cur.execute("UPDATE pi_deployment SET status='rolled_back', ended_at=now(), ended_reason=%s WHERE spec_id=%s AND status='active'",
                    (reason, spec_id))
        cur.execute("UPDATE pi_model_version SET status='approved' WHERE spec_id=%s AND status='deployed'", (spec_id,))
        cur.execute("""INSERT INTO pi_deployment (tenant_id, spec_id, model_version_id, status, authorized_by, reason, expires_at)
                       VALUES (%s,%s,%s,'active',%s,%s,%s) RETURNING *""",
                    (tenant_id, spec_id, to_version, actor, f"Rollback: {reason}", expires_at))
        dep = store.row(cur.fetchone())
        cur.execute("UPDATE pi_model_version SET status='deployed' WHERE id=%s", (to_version,))
    store.audit(tenant_id, actor, "rollback", "spec", spec_id, {"to_version": to_version, "reason": reason, "approval_expires_at": expires_at,
                                                          "self_approval": self_decision(tenant_id, actor, mv)})
    tracking.mirror_spec_safe(tenant_id, spec_id)
    return dep


def expire_deployments(tenant_id: str, actor: str = "system") -> list[dict[str, Any]]:
    """Active deployments past their approval expiry are set to expired (the version goes back to approved) and audited."""
    gone = store.q("""UPDATE pi_deployment SET status='expired', ended_at=now(), ended_reason='Approval expired'
                      WHERE tenant_id=%s AND status='active' AND expires_at IS NOT NULL AND expires_at <= now() RETURNING *""", (tenant_id,))
    for d in gone or []:
        store.q("UPDATE pi_model_version SET status='approved' WHERE id=%s AND status='deployed'", (d["model_version_id"],))
        store.audit(tenant_id, actor, "deployment_expired", "spec", d["spec_id"],
                    {"deployment": d["id"], "model_version": d["model_version_id"], "expired_at": d["expires_at"]})
        tracking.mirror_spec_safe(tenant_id, d["spec_id"])
    return gone or []


def override(tenant_id: str, actor: str, mv_id: int, criterion: str, reason: str) -> dict[str, Any]:
    """An administrator overrides one failed acceptance criterion with a written reason. It never skips validation,
    sign-off or approvals, and it is not possible once the version has been deployed."""
    need(tenant_id, actor, "admin")
    mv = _version(tenant_id, mv_id)
    not_developer(tenant_id, actor, mv, "override its acceptance criteria")
    if mv["status"] == "deployed" or store.q("SELECT 1 FROM pi_deployment WHERE model_version_id=%s", (mv_id,)):
        raise HTTPException(409, "This version has been deployed; its acceptance criteria can no longer be overridden.")
    tier = int(_spec(tenant_id, mv["spec_id"])["config"].get("approval_tier", 2))
    failing = [c["criterion"] for c in (mv["evidence"].get("acceptance") or {}).get("criteria") or []
               if not risk.criterion_met(c, tier)]
    if criterion not in failing:
        raise HTTPException(422, "Only a failed acceptance criterion of this version can be overridden (name it exactly).")
    if store.q("SELECT 1 FROM pi_override WHERE model_version_id=%s AND criterion=%s", (mv_id, criterion)):
        raise HTTPException(409, "This criterion is already overridden.")
    reason = _reason(reason)
    store.q("INSERT INTO pi_override (tenant_id, model_version_id, criterion, reason, by_user) VALUES (%s,%s,%s,%s,%s)",
            (tenant_id, mv_id, criterion, reason, actor))
    store.audit(tenant_id, actor, "acceptance_overridden", "model_version", mv_id,
                {"criterion": criterion, "reason": reason, "self_approval": self_decision(tenant_id, actor, mv)})
    return state(tenant_id, mv_id)


def assign_role(tenant_id: str, admin: str, user_id: str, role: str, on: bool) -> None:
    need(tenant_id, admin, "admin")
    if role not in ROLES:
        raise HTTPException(422, "Unknown role.")
    if on and user_id == admin:
        raise HTTPException(403, "You cannot give yourself a governance role; another administrator must grant it.")
    if tenancy.for_user(user_id) is None or tenancy.for_user(user_id).tenant_id != tenant_id:
        raise HTTPException(403, "That person works for another organisation.")
    if on:
        store.q("INSERT INTO pi_role (tenant_id, user_id, role, assigned_by) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                (tenant_id, user_id, role, admin))
    else:
        store.q("DELETE FROM pi_role WHERE tenant_id=%s AND user_id=%s AND role=%s", (tenant_id, user_id, role))
    store.audit(tenant_id, admin, "role_granted" if on else "role_removed", "person", user_id, {"role": role})


# ----------------------------------------------------------------------------------------------- specifications


def check_business_owner(actor: str, owner_user_id: str) -> None:
    """The person who writes a specification may not name themselves its business owner."""
    if owner_user_id == actor:
        raise HTTPException(403, "You are writing this specification, so its business owner must be another person.")


def approve_spec(tenant_id: str, actor: str, spec_id: int, reason: str) -> dict[str, Any]:
    """An administrator or an approver who did not write the specification approves it (target, horizon, owner, tier,
    acceptance criteria), with a reason."""
    need(tenant_id, actor, "admin", "approver")
    reason = _reason(reason)
    s = _spec(tenant_id, spec_id)
    if s["created_by"] == actor and not only_admin(tenant_id, actor):
        raise HTTPException(403, "You wrote this specification, so another person must approve it.")
    store.q("UPDATE pi_spec SET status='approved', approved_by=%s, approved_at=now() WHERE id=%s", (actor, s["id"]))
    store.audit(tenant_id, actor, "spec_approved", "spec", spec_id,
                {"reason": reason, "self_approval": s["created_by"] == actor})
    return _spec(tenant_id, spec_id)
