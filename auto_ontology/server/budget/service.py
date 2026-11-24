"""Budget Development & Submission (Step 07 §3, §5–§8): the budget cycle of a "Budget submissions" project.

One cycle per Work process of the template ``pp_budget_submissions_fy``, bound at opening to the organisation's
**approved target set** for the fiscal year (Step 06: a target revision ``APPROVED_FOR_BUDGET_SUBMISSIONS`` by a passed
G1 and its post-gate review — pinned by revision id and content hash). Without one nothing opens (423
``NO_APPROVED_TARGET``). Then:

* **BU tasks** (BD-03): one Work task per eligible business unit of the target set, owned by the unit's accountable
  budget owner from the ERP master data (a member holding the budget owner role with that unit in scope). No unowned
  unit: the cycle does not open (409 ``UNASSIGNED_BU``);
* **owner revisions** (BD-06…BD-11): every save is an immutable revision with its content and line-set hashes; the
  owner submits an exact revision (hash-checked, every hard validation passing); a submitted revision is never edited;
* **independent review** (BD-12): an FP&A reviewer — never the owner or an author of the revision — accepts, returns or
  requests evidence; a return opens a new revision, the old one stays readable;
* **per-unit exceptions** (§3.3): typed, individually decided by the Head of FP&A (never the proposer), expiring, never
  a replacement amount, never for a hard data or financial-control failure;
* **G2** (BD-13…15): the frozen SubmissionCompletionManifest (expected = accepted ∪ waived) is the gate candidate; the
  Head of FP&A decides in Work on exactly its hash; the post-gate review re-checks it; only a passed G2 records
  ``G2_ACCEPTED``;
* **G3** (BD-16…20): a calculation run on exactly the G2-accepted candidate (P&L, target reconciliation, tie-outs
  account → unit → entity → group, full FY calendar) is the gate candidate; the financial controller decides on its
  hash; a passed G3 records ``RECONCILED_DRAFT`` — a reconciled draft for the later G4 challenge, never an approved or
  published budget. Balance sheet and cash flow of the exact budget are not computed (no budget-to-driver mapping is
  published): the run says so (``CALCULATED_WITH_LIMITATIONS``) and no forecast is substituted.

Authority comes from the signed request; budget permissions (``budget:*``) from Work roles; data scope from
``fpa_scope``. A budget owner sees and edits only their own unit. Concurrency: ``expected_revision`` on every write
(428 without it, 409 ``STALE_REVISION`` when stale); idempotency keys (same key + same body → the first answer; same key
+ other body → 409). Ledger: hash-chained ``work_event`` with ``origin_service = finance_budget``.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Callable

import psycopg
from fastapi import HTTPException

from auto_ontology.server.fpa import data
from auto_ontology.server.fpa import scope as sc

from . import calc, flags, store

log = logging.getLogger(__name__)

ORIGIN = "finance_budget"
SCHEMA = "ff.budget_submission.v1"
CYCLE_SCHEMA = "ff.budget.cycle.v1"
RUN_SCHEMA = "ff.budget.g3_run.v1"
PREPARE = "budget:cycle:prepare"
EDIT = "budget:submission:edit"
SUBMIT = "budget:submission:submit"
REVIEW = "budget:submission:review"
EXC_PROPOSE = "budget:exception:propose"
EXC_DECIDE = "budget:exception:decide"
CALCULATE = "budget:calculation:run"
REASON_CODES = (
    "LATE_SUBMISSION",
    "NO_SUBMISSION",
    "NO_EVIDENCE",
    "SCOPE_CONFLICT",
    "MISSING_DRIVER",
    "INCOMPLETE_MONTHS",
    "MISSING_GL_ACCOUNT",
    "SOURCE_STALE",
    "DATA_QUALITY_BLOCK",
    "FINANCIAL_CONTROL_BREACH",
)
REASON_LABELS = {
    "LATE_SUBMISSION": "Late submission",
    "NO_SUBMISSION": "No submission",
    "NO_EVIDENCE": "Evidence missing",
    "SCOPE_CONFLICT": "Scope conflict",
    "MISSING_DRIVER": "Driver missing",
    "INCOMPLETE_MONTHS": "Months incomplete",
    "MISSING_GL_ACCOUNT": "Account missing",
    "SOURCE_STALE": "Source out of date",
    "DATA_QUALITY_BLOCK": "Data quality block",
    "FINANCIAL_CONTROL_BREACH": "Financial control breach",
}
STATUS_LABELS = {
    "NOT_STARTED": "Not started",
    "IN_PROGRESS": "In progress",
    "READY_TO_SUBMIT": "Ready to submit",
    "SUBMITTED": "With FP&A for review",
    "RETURNED": "Returned for rework",
    "ACCEPTED": "Accepted",
    "WAIVED_WITH_AUTHORIZED_EXCEPTION": "Waived by an authorised exception",
}
CYCLE_LABELS = {
    "SUBMISSIONS_COLLECTING": "Collecting business unit budgets",
    "G2_REVIEW": "With the Head of FP&A (G2)",
    "G2_ACCEPTED": "Submissions accepted at G2",
    "G3_REVIEW": "With the financial controller (G3)",
    "RECONCILED_DRAFT": "Reconciled draft · awaits the challenge round",
}
ACKS = {
    "waived_units": "Some business units are waived by an authorised exception: their targets are not covered by a "
    "submission and are excluded from the submitted total.",
    "gaps_to_target": "Some business units are not within materiality of their approved targets: the gaps stay "
    "visible and go to the challenge round.",
    "three_statements_not_verified": "The balance sheet and cash flow of this exact budget are not computed (no "
    "published budget-to-driver mapping): only the P&L, the target reconciliation and the tie-outs are verified.",
    "controller_prepared_unit": "You submitted a business unit's budget in this candidate: you confirm the arithmetic "
    "of the whole draft, not the business case of your own unit.",
    "draft_not_approved_budget": "This confirms a reconciled draft only: the budget is not approved or published "
    "(G4 challenge, G5 approval and G6 publication follow in their own process).",
}
_memo: dict[str, Any] = {}


def _count(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def require_enabled() -> None:
    if not flags.enabled():
        raise _err(
            503,
            "NOT_ENABLED",
            "Budget submissions are switched off (FF_BUDGET_SUBMISSIONS_V1=0). Nothing was changed.",
        )


def clear_memo() -> None:
    _memo.clear()


def _calc(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except calc.CalcError as exc:
        raise _err(422, exc.code, exc.message, **exc.extra) from exc


# ----------------------------------------------------------------------------------------------- access


def scope(tenant_id: str, user_id: str) -> sc.Scope:
    require_enabled()
    return sc.require(tenant_id, user_id, "fpa:read")


def _names(tenant_id: str) -> dict[str, str]:
    from auto_ontology.server.work import items  # noqa: PLC0415

    try:
        return {u: (p.get("name") or u) for u, p in items.people(tenant_id).items()}
    except Exception:  # noqa: BLE001 — a missing directory shows "a member", never an error
        return {}


def _covers_cycle(tenant_id: str, s: sc.Scope, cycle: dict[str, Any]) -> bool:
    if s.all:
        return True
    h = data.hierarchy(tenant_id)
    return set(cycle["content"]["scope"]["entity_ids"]) <= set(s.allowed_entities(h))


def workspace_of(tenant_id: str, project_id: str) -> dict[str, Any] | None:
    for w in store.q(
        "SELECT * FROM fpa_workspace WHERE tenant_id=%s AND project_id=%s ORDER BY created_at DESC",
        (tenant_id, project_id),
    ):
        if (w.get("artifact") or {}).get("kind") == "budget_cycle":
            return w
    return None


def ws_of_process(tenant_id: str, process_id: str) -> dict[str, Any] | None:
    w = store.q(
        "SELECT * FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s",
        (tenant_id, process_id),
        one=True,
    )
    return w if w and (w.get("artifact") or {}).get("kind") == "budget_cycle" else None


def _project(
    tenant_id: str, user_id: str, project_id: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    p, procs = ps._visible(tenant_id, user_id, project_id)  # noqa: SLF001
    ws = workspace_of(tenant_id, project_id)
    if not ws:
        raise _err(
            422,
            "NOT_A_BUDGET_PROJECT",
            "This project was not started from the 'Budget submissions' process: it has no budget cycle.",
        )
    proc = next((r for r in procs if r["id"] == ws["process_id"]), None)
    if not proc:
        raise _err(
            422, "NOT_A_BUDGET_PROJECT", "The project's budget process was not found."
        )
    return p, ws, proc


def _cycle_row(tenant_id: str, cycle_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM finance_budget_cycle WHERE tenant_id=%s AND id=%s",
        (tenant_id, cycle_id),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such budget cycle.")
    return r


def cycle_for_process(tenant_id: str, process_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM finance_budget_cycle WHERE tenant_id=%s AND process_id=%s",
        (tenant_id, process_id),
        one=True,
    )


def _cycle_for_project(tenant_id: str, project_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM finance_budget_cycle WHERE tenant_id=%s AND project_id=%s ORDER BY created_at DESC LIMIT 1",
        (tenant_id, project_id),
        one=True,
    )


def _group_cycle(
    tenant_id: str, user_id: str, cycle_id: str
) -> tuple[sc.Scope, dict[str, Any]]:
    """The cycle, for a reader who sees its project and every entity in it (FP&A, Head, controller, auditor)."""
    s = scope(tenant_id, user_id)
    c = _cycle_row(tenant_id, cycle_id)
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    ps._visible(tenant_id, user_id, c["project_id"])  # noqa: SLF001
    if not _covers_cycle(tenant_id, s, c):
        raise _err(
            403,
            "SCOPE_GRANULARITY" if not s.entities and not s.all else "ACCESS_DENIED",
            "This budget cycle covers entities outside your FP&A scope: you see your own business unit's task only.",
        )
    return s, c


def _sub_row(tenant_id: str, submission_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM finance_budget_submission WHERE tenant_id=%s AND id=%s",
        (tenant_id, submission_id),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such budget submission.")
    return r


def _unit_access(
    tenant_id: str, user_id: str, submission_id: str
) -> tuple[sc.Scope, dict[str, Any], dict[str, Any], bool]:
    """A unit's submission for its owner (own unit only) or a group reader. Anyone else: 404 (no existence leak)."""
    s = scope(tenant_id, user_id)
    sub = _sub_row(tenant_id, submission_id)
    c = _cycle_row(tenant_id, sub["cycle_id"])
    group = _covers_cycle(tenant_id, s, c)
    own = sub["owner_id"] == user_id and s.allows(
        bu_id=sub["bu_id"], h=data.hierarchy(tenant_id)
    )
    if not (group or own):
        raise _err(404, "NOT_FOUND", "No such budget submission.")
    return s, c, sub, group


# ----------------------------------------------------------------------------------------------- idempotency


def _replay(
    tenant_id: str, key: str, op: str, request_hash: str
) -> dict[str, Any] | None:
    if not key or not 8 <= len(key) <= 120:
        raise _err(
            422,
            "IDEMPOTENCY_KEY_REQUIRED",
            "Give an idempotency_key of 8 to 120 characters.",
        )
    r = store.q(
        "SELECT * FROM finance_budget_request WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
        one=True,
    )
    if not r:
        return None
    if r["operation"] != op or r["request_hash"] != request_hash:
        raise _err(
            409,
            "IDEMPOTENCY_KEY_REUSED",
            "This idempotency key was used for a different request: nothing was written.",
        )
    return {**r["response"], "replayed": True}


def _remember(
    cur: Any,
    tenant_id: str,
    key: str,
    op: str,
    request_hash: str,
    actor: str,
    response: dict[str, Any],
) -> None:
    cur.execute(
        "INSERT INTO finance_budget_request (tenant_id, idempotency_key, request_hash, operation, actor, response) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (tenant_id, key, request_hash, op, actor, store.j(response)),
    )


def _once(
    tenant_id: str,
    key: str,
    op: str,
    request_hash: str,
    fn: Callable[[], dict[str, Any]],
) -> dict[str, Any]:
    hit = _replay(tenant_id, key, op, request_hash)
    if hit:
        return hit
    try:
        return fn()
    except psycopg.errors.UniqueViolation:
        hit = _replay(tenant_id, key, op, request_hash)
        if hit:
            return hit
        raise _err(
            409, "STALE_REVISION", "Someone changed this a moment ago: reload it first."
        ) from None


def _req(**kw: Any) -> str:
    return store.sha256({k: v for k, v in kw.items()})


# ----------------------------------------------------------------------------------------------- the approved target set


def approved_target_set(tenant_id: str, fiscal_year: int) -> dict[str, Any] | None:
    """The organisation's newest target revision approved for budget submissions for the FY (Step 06 G1 passed), with
    its package and approval decision — or None. Its content must still match its hash (else it is not used)."""
    from auto_ontology.server.targets import service as tsv  # noqa: PLC0415
    from auto_ontology.server.targets import store as tstore  # noqa: PLC0415

    r = tstore.q(
        "SELECT r.*, p.project_id AS target_project_id, p.process_id AS target_process_id, p.fiscal_year AS fy, "
        "d.id AS approval_id, d.work_decision_id, d.created_at AS approved_at, d.actor AS approved_by "
        "FROM fpa_target_decision d JOIN fpa_target_revision r ON r.tenant_id=d.tenant_id AND r.id=d.revision_id "
        "JOIN fpa_target_package p ON p.tenant_id=r.tenant_id AND p.id=r.package_id "
        "WHERE d.tenant_id=%s AND d.kind='APPROVED_FOR_BUDGET_SUBMISSIONS' AND p.fiscal_year=%s "
        "ORDER BY d.created_at DESC LIMIT 1",
        (tenant_id, int(fiscal_year)),
        one=True,
    )
    if not r:
        return None
    if tsv._hash_content(r["content"]) != r["content_hash"]:  # noqa: SLF001
        log.warning("approved target revision %s does not match its hash", r["id"])
        return None
    return r


def _unit_targets(
    content: dict[str, Any], bu_ids: list[str]
) -> dict[str, dict[str, str | None]]:
    out: dict[str, dict[str, str | None]] = {
        b: {"REV_FY": None, "EBITDA_FY": None, "CAPEX_FY": None} for b in bu_ids
    }
    for mid, a in (content.get("allocations") or {}).items():
        for ch in a.get("children") or []:
            if ch.get("bu_id") in out and mid in out[ch["bu_id"]]:
                out[ch["bu_id"]][mid] = ch.get("value")
    return out


def target_gate(tenant_id: str, fiscal_year: int | None) -> dict[str, Any]:
    """For the wizard and the Project Space: is an approved target set there for this FY?"""
    if not fiscal_year:
        return {"ok": False, "message": "Choose the fiscal year."}
    try:
        store.ensure()
        t = approved_target_set(tenant_id, int(fiscal_year))
    except Exception:  # noqa: BLE001 — unreadable: not ready, never a guess
        log.warning("target set unreadable for %s", tenant_id, exc_info=True)
        t = None
    if not t:
        return {
            "ok": False,
            "message": f"No target set is approved for FY{fiscal_year}: budget submissions start from a target set "
            "the Head of FP&A approved at G1 (the 'Set financial targets' project).",
        }
    return {
        "ok": True,
        "package_id": t["package_id"],
        "revision": t["revision_no"],
        "content_hash": t["content_hash"],
        "approved_at": t["approved_at"],
        "message": f"Approved target set FY{fiscal_year} (revision {t['revision_no']}).",
    }


# ----------------------------------------------------------------------------------------------- master data


def _units(tenant_id: str, bu_ids: list[str]) -> list[dict[str, Any]]:
    h = data.hierarchy(tenant_id)
    out = []
    for b in bu_ids:
        v = h["bus"].get(b) or {}
        ccs = sorted(c for c, x in h["cost_centers"].items() if x.get("bu_id") == b)
        out.append(
            {
                "bu_id": b,
                "entity_id": v.get("entity_id"),
                "name": v.get("bu_name") or b,
                "owner_email": str(v.get("owner_email") or "").lower() or None,
                "cost_center_ids": ccs,
                "cc_names": {c: h["cost_centers"][c].get("cc_name") or c for c in ccs},
            }
        )
    return out


def _accounts(tenant_id: str) -> dict[str, dict[str, Any]]:
    return data.accounts(tenant_id)


def _budget_accounts(tenant_id: str) -> list[dict[str, Any]]:
    return [
        {
            "account_id": a,
            "code": v.get("account_code"),
            "name": v.get("account_name") or a,
            "line": calc.line_of(v),
            "line_label": calc.LINE_LABELS.get(calc.line_of(v) or "", ""),
            "sign": "positive" if calc.line_of(v) in calc.REVENUE_LINES else "negative",
        }
        for a, v in sorted(
            _accounts(tenant_id).items(),
            key=lambda kv: str(kv[1].get("account_code") or kv[0]),
        )
        if calc.line_of(v)
    ]


def _owner_for(tenant_id: str, unit: dict[str, Any]) -> tuple[str | None, str | None]:
    """The unit's accountable owner: the member whose e-mail the ERP names, holding the budget owner role, with the
    unit in their data scope. (owner, why-not)."""
    from auto_ontology.server.work import items, permissions  # noqa: PLC0415

    if not unit.get("owner_email"):
        return None, f"{unit['name']} has no budget owner in the ERP master data."
    people = items.people(tenant_id)
    uid = next(
        (
            u
            for u, p in people.items()
            if str(p.get("email") or "").lower() == unit["owner_email"]
        ),
        None,
    )
    if not uid:
        return (
            None,
            f"{unit['name']}'s budget owner is not a member of the organisation.",
        )
    if "budget_owner" not in permissions.roles_of(tenant_id, uid):
        return (
            None,
            f"{people[uid].get('name', uid)} does not hold the budget owner role.",
        )
    h = data.hierarchy(tenant_id)
    if not sc.of(tenant_id, uid).allows(bu_id=unit["bu_id"], h=h):
        return (
            None,
            f"{people[uid].get('name', uid)} has no data scope on {unit['name']}.",
        )
    return uid, None


# ----------------------------------------------------------------------------------------------- state


def _latest_rev(tenant_id: str, submission_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM finance_budget_revision WHERE tenant_id=%s AND submission_id=%s ORDER BY revision_no DESC LIMIT 1",
        (tenant_id, submission_id),
        one=True,
    )


def _reviews(tenant_id: str, revision_ids: list[str]) -> list[dict[str, Any]]:
    if not revision_ids:
        return []
    return store.q(
        "SELECT * FROM finance_budget_review WHERE tenant_id=%s AND revision_id = ANY(%s) ORDER BY created_at",
        (tenant_id, revision_ids),
    )


def _lines(rev: dict[str, Any] | None) -> dict[calc.Key, Decimal]:
    return calc.lines_from_json((rev or {}).get("content", {}).get("lines") or [])


def _exceptions(tenant_id: str, cycle_id: str) -> list[dict[str, Any]]:
    return store.q(
        "SELECT e.*, d.id AS decision_id, d.decision, d.decided_by, d.reason AS decision_reason, "
        "d.created_at AS decided_at FROM finance_budget_exception e LEFT JOIN finance_budget_exception_decision d "
        "ON d.tenant_id=e.tenant_id AND d.exception_id=e.id WHERE e.tenant_id=%s AND e.cycle_id=%s ORDER BY e.created_at",
        (tenant_id, cycle_id),
    )


def _valid_waiver(
    e: dict[str, Any], pol: dict[str, Any], today: date | None = None
) -> bool:
    today = today or date.today()
    rb = (
        e["review_by"]
        if isinstance(e["review_by"], date)
        else date.fromisoformat(str(e["review_by"])[:10])
    )
    return (
        e.get("decision") == "APPROVED"
        and e["reason_code"] in pol["waivable_reason_codes"]
        and e["decided_by"] != e["proposed_by"]
        and rb >= today
    )


def _unit_of(cycle: dict[str, Any], bu_id: str) -> dict[str, Any]:
    return next(u for u in cycle["content"]["units"] if u["bu_id"] == bu_id)


def _targets_dec(cycle: dict[str, Any], bu_id: str) -> dict[str, Decimal | None]:
    t = cycle["content"]["unit_targets"].get(bu_id) or {}
    return {k: (None if v is None else Decimal(str(v))) for k, v in t.items()}


def sub_state(
    tenant_id: str,
    cycle: dict[str, Any],
    sub: dict[str, Any],
    exc: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """A unit's derived status (never stored): from its latest revision, the reviews on it and an authorised waiver."""
    rev = _latest_rev(tenant_id, sub["id"])
    revs = []
    if rev:
        revs = store.q(
            "SELECT id, revision_no, content_hash, line_set_hash, created_by FROM finance_budget_revision "
            "WHERE tenant_id=%s AND submission_id=%s ORDER BY revision_no",
            (tenant_id, sub["id"]),
        )
    rv = _reviews(tenant_id, [rev["id"]]) if rev else []
    kinds = {r["kind"]: r for r in rv}
    lines = _lines(rev)
    pol = cycle["content"]["policy"]
    unit = _unit_of(cycle, sub["bu_id"])
    accounts = _accounts(tenant_id)
    checks = calc.validate(
        lines,
        unit,
        accounts,
        cycle["content"]["calendar"]["budget_periods"],
        _targets_dec(cycle, sub["bu_id"]),
        pol["materiality_gap_pct"],
    )
    summ = calc.summary(checks)
    last = max(
        (r for r in rv if r["kind"] in ("ACCEPTED", "RETURNED", "EVIDENCE_REQUESTED")),
        key=lambda r: r["created_at"],
        default=None,
    )
    if last and last["kind"] in ("RETURNED", "EVIDENCE_REQUESTED"):
        st = "RETURNED"
    elif last and last["kind"] == "ACCEPTED":
        st = "ACCEPTED"
    elif "SUBMITTED" in kinds:
        st = "SUBMITTED"
    elif not lines:
        st = "NOT_STARTED"
    else:
        st = "READY_TO_SUBMIT" if summ["ready"] else "IN_PROGRESS"
    exc = exc if exc is not None else _exceptions(tenant_id, cycle["id"])
    waiver = next(
        (
            e
            for e in reversed(exc)
            if e["bu_id"] == sub["bu_id"] and _valid_waiver(e, pol)
        ),
        None,
    )
    if waiver and st != "ACCEPTED":
        st = "WAIVED_WITH_AUTHORIZED_EXCEPTION"
    by = calc.by_line(lines, accounts)
    return {
        "submission_id": sub["id"],
        "bu_id": sub["bu_id"],
        "entity_id": sub["entity_id"],
        "owner_id": sub["owner_id"],
        "work_item_id": sub["work_item_id"],
        "status": st,
        "status_label": STATUS_LABELS[st],
        "revision": rev,
        "revision_id": (rev or {}).get("id"),
        "revision_no": (rev or {}).get("revision_no", 0),
        "content_hash": (rev or {}).get("content_hash"),
        "line_set_hash": (rev or {}).get("line_set_hash"),
        "authors": {r["created_by"] for r in revs},
        "submitted_by": (kinds.get("SUBMITTED") or {}).get("actor"),
        "review_id": (kinds.get("ACCEPTED") or {}).get("id")
        if st == "ACCEPTED"
        else None,
        "reviewed_by": (kinds.get("ACCEPTED") or {}).get("actor")
        if st == "ACCEPTED"
        else None,
        "last_review": last,
        "reviews": rv,
        "lines": lines,
        "checks": checks,
        "summary": summ,
        "pl": calc.pl(by),
        "by_line": by,
        "exception": (
            {
                "id": waiver["id"],
                "reason_code": waiver["reason_code"],
                "decision_id": waiver["decision_id"],
                "decided_by": waiver["decided_by"],
                "review_by": str(waiver["review_by"]),
                "exposure": waiver["exposure"],
            }
            if waiver
            else None
        ),
    }


def _subs(tenant_id: str, cycle_id: str) -> list[dict[str, Any]]:
    return store.q(
        "SELECT * FROM finance_budget_submission WHERE tenant_id=%s AND cycle_id=%s ORDER BY bu_id",
        (tenant_id, cycle_id),
    )


def states(tenant_id: str, cycle: dict[str, Any]) -> list[dict[str, Any]]:
    exc = _exceptions(tenant_id, cycle["id"])
    return [sub_state(tenant_id, cycle, s, exc) for s in _subs(tenant_id, cycle["id"])]


def current_manifest(tenant_id: str, cycle: dict[str, Any]) -> dict[str, Any]:
    return calc.manifest(
        cycle, states(tenant_id, cycle), cycle["content"]["policy"]["hash"]
    )


def latest_manifest(tenant_id: str, cycle_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM finance_budget_g2_manifest WHERE tenant_id=%s AND cycle_id=%s ORDER BY manifest_no DESC LIMIT 1",
        (tenant_id, cycle_id),
        one=True,
    )


def gate_row(tenant_id: str, cycle_id: str, gate_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM finance_budget_gate WHERE tenant_id=%s AND cycle_id=%s AND gate_id=%s ORDER BY created_at DESC "
        "LIMIT 1",
        (tenant_id, cycle_id, gate_id),
        one=True,
    )


def accepted_manifest(tenant_id: str, cycle_id: str) -> dict[str, Any] | None:
    g = gate_row(tenant_id, cycle_id, "G2")
    if not g:
        return None
    return store.q(
        "SELECT * FROM finance_budget_g2_manifest WHERE tenant_id=%s AND id=%s",
        (tenant_id, g["ref_id"]),
        one=True,
    )


def latest_run(
    tenant_id: str, cycle_id: str, *, submitted_only: bool = True
) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM finance_budget_run WHERE tenant_id=%s AND cycle_id=%s"
        + (" AND submitted" if submitted_only else "")
        + " ORDER BY run_no DESC LIMIT 1",
        (tenant_id, cycle_id),
        one=True,
    )


def g3_run(tenant_id: str, cycle_id: str) -> dict[str, Any] | None:
    """The G3 candidate: the latest submitted run on exactly the G2-accepted manifest."""
    m = accepted_manifest(tenant_id, cycle_id)
    r = latest_run(tenant_id, cycle_id)
    return r if m and r and r["manifest_hash"] == m["content_hash"] else None


def cycle_status(tenant_id: str, cycle: dict[str, Any]) -> str:
    if gate_row(tenant_id, cycle["id"], "G3"):
        return "RECONCILED_DRAFT"
    if gate_row(tenant_id, cycle["id"], "G2"):
        return "G3_REVIEW" if g3_run(tenant_id, cycle["id"]) else "G2_ACCEPTED"
    m = latest_manifest(tenant_id, cycle["id"])
    if m and m["content_hash"] == current_manifest(tenant_id, cycle)["candidate_hash"]:
        return "G2_REVIEW"
    return "SUBMISSIONS_COLLECTING"


def _guard_collecting(tenant_id: str, cycle: dict[str, Any]) -> None:
    if gate_row(tenant_id, cycle["id"], "G2"):
        raise _err(
            409,
            "G2_ACCEPTED_LOCKED",
            "The submissions were accepted at G2: they are frozen for the calculation. A change goes through the "
            "challenge round (G4) in a new revision.",
        )


# ----------------------------------------------------------------------------------------------- open the cycle


def _step_item(tenant_id: str, process_id: str, step_key: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT w.* FROM work_item w JOIN process_step_instance s ON s.tenant_id=w.tenant_id AND "
        "s.id=w.step_instance_id WHERE w.tenant_id=%s AND w.process_id=%s AND s.step_key=%s AND "
        "s.status='waiting' AND w.state NOT IN ('COMPLETED','CANCELED') ORDER BY s.started_at DESC LIMIT 1",
        (tenant_id, process_id, step_key),
        one=True,
    )


def _submit_step(
    tenant_id: str,
    user_id: str,
    process_id: str,
    step_key: str,
    form: dict[str, Any],
    what: str,
) -> dict[str, Any]:
    from auto_ontology.server.work import runtime  # noqa: PLC0415

    item = _step_item(tenant_id, process_id, step_key)
    if not item:
        return {
            "submitted": False,
            "reason": f"The process is not at '{what}'.",
            "next": None,
        }
    if item["human_owner_id"] != user_id:
        return {
            "submitted": False,
            "reason": f"'{what}' belongs to its owner in Work: they submit it there.",
            "next": f"The owner of '{what}' submits it in Work.",
        }
    try:
        runtime.submit(
            tenant_id,
            user_id,
            process_id,
            item["step_instance_id"],
            form,
            item["version"],
        )
        return {"submitted": True, "next": None}
    except HTTPException as exc:
        d = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        return {
            "submitted": False,
            "reason": d.get("message"),
            "next": f"Submit '{what}' in Work.",
        }


def _proc_row(tenant_id: str, process_id: str) -> dict[str, Any]:
    return (
        store.q(
            "SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s",
            (tenant_id, process_id),
            one=True,
        )
        or {}
    )


def _task(
    cur: Any,
    tenant_id: str,
    actor: str,
    cycle: dict[str, Any],
    unit: dict[str, Any],
    owner: str,
) -> dict[str, Any]:
    from auto_ontology.server.work import items  # noqa: PLC0415

    fy = cycle["fiscal_year"]
    t = cycle["content"]["unit_targets"].get(unit["bu_id"]) or {}
    title = f"Budget FY{fy} · {unit['name']}"
    brief = (
        f"Prepare the FY{fy} monthly budget of {unit['name']} (Jan–Dec {fy}) on its cost centres and accounts, "
        "against the approved targets for the unit, and submit the exact revision for FP&A review. Revenue positive, "
        "costs negative; a missing month is not zero. "
        + (
            "Approved targets are set for this unit."
            if any(v is not None for v in t.values())
            else ""
        )
    )
    wi = cur.execute(
        """INSERT INTO work_item (tenant_id, type, title, description, module_id, project_id, state, priority,
               human_owner_id, created_by, labels, impact, source_system, source_id)
           VALUES (%s,'task',%s,%s,'budgeting_fpa',%s,'READY',2,%s,%s,%s,%s,'frontier',%s) RETURNING *""",
        (
            tenant_id,
            title[:200],
            brief[:4000],
            cycle["project_id"],
            owner,
            actor,
            ["budget submission", unit["name"]],
            store.j(
                {
                    "budget_cycle": cycle["id"],
                    "budget_unit": unit["bu_id"],
                    "fiscal_year": fy,
                    "target_hash": cycle["target_hash"],
                    "is_approved_budget": False,
                }
            ),
            f"budget:{cycle['id']}:{unit['bu_id']}",
        ),
    ).fetchone()
    cur.execute(
        "INSERT INTO work_assignment (tenant_id, work_item_id, actor_type, actor_id, responsibility, assigned_by) "
        "VALUES (%s,%s,'human',%s,'accountable',%s)",
        (tenant_id, wi["id"], owner, actor),
    )
    store.event(
        cur,
        tenant_id,
        "task_created",
        actor_type="human",
        actor_id=actor,
        correlation_id=f"budget:{cycle['id']}",
        work_item_id=wi["id"],
        after_state="READY",
        payload={
            "title": title,
            "owner": owner,
            "type": "task",
            "origin": ORIGIN,
            "project": cycle["project_id"],
        },
    )
    items.notify(
        cur,
        tenant_id,
        owner,
        wi["id"],
        "assigned",
        f"New task for you: {title}",
        f"assigned:{wi['id']}:{owner}",
    )
    return wi


def open_cycle(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """BD-01…BD-04: bind the project's cycle to the approved target set and create one owner task per unit (once)."""
    s = scope(tenant_id, user_id)
    if not s.can(PREPARE):
        raise _err(403, "ACCESS_DENIED", sc.denied(PREPARE, "opening a budget cycle"))
    project_id = str(body.get("project_id") or "")
    _p, ws, proc = _project(tenant_id, user_id, project_id)
    existing = cycle_for_process(tenant_id, proc["id"])
    if existing:
        return {**cycle_view(tenant_id, user_id, existing["id"]), "existing": True}
    if proc.get("status") != "running":
        raise _err(
            409,
            "WORK_ROUTE_CONFLICT",
            f"The budget process is {proc.get('status') or 'missing'}.",
        )
    fy = int(ws["fiscal_year"])
    t = approved_target_set(tenant_id, fy)
    if not t:
        raise _err(
            423,
            "NO_APPROVED_TARGET",
            target_gate(tenant_id, fy)["message"] + " Nothing was created.",
        )
    tc = t["content"]
    ents = list((tc.get("scope") or {}).get("entity_ids") or [])
    h = data.hierarchy(tenant_id)
    if not (s.all or set(ents) <= set(s.allowed_entities(h))):
        raise _err(
            403,
            "SCOPE_GRANULARITY",
            "Opening a group budget cycle needs an FP&A scope covering every entity.",
        )
    bu_ids = sorted((tc.get("scope") or {}).get("bu_ids") or [])
    if not bu_ids:
        raise _err(
            422,
            "UNASSIGNED_BU",
            "The approved target set names no business unit: there is nothing to budget.",
        )
    cal = calc.calendar(
        fy, (tc.get("calendar") or {}).get("actuals_cutoff") or data.cutoff(tenant_id)
    )
    probs = calc.calendar_problems(cal)
    if probs:
        raise _err(422, "INVALID_ACCOUNT_PERIOD", " ".join(probs))
    units = _units(tenant_id, bu_ids)
    missing = []
    for u in units:
        owner, why = _owner_for(tenant_id, u)
        u["owner_id"] = owner
        if not owner:
            missing.append(why)
    if missing:
        raise _err(
            409,
            "UNASSIGNED_BU",
            "Every business unit needs its accountable budget owner before the cycle opens: "
            + " ".join(missing),
            units=missing,
        )
    pol = flags.policy()
    content = {
        "schema": CYCLE_SCHEMA,
        "tenant_id": tenant_id,
        "project_id": project_id,
        "process_id": proc["id"],
        "template_version_id": proc.get("template_version_id"),
        "fiscal_year": fy,
        "currency": t["content"].get("currency")
        or sc.tenant_of(tenant_id).reporting_currency
        or "AED",
        "amount_unit": "currency_units",
        "calendar": cal,
        "target_ref": {
            "package_id": t["package_id"],
            "revision_no": t["revision_no"],
            "revision_id": t["id"],
            "content_hash": t["content_hash"],
            "approval_id": t["approval_id"],
            "work_decision_id": t["work_decision_id"],
            "project_id": t["target_project_id"],
            "status": "APPROVED_FOR_BUDGET_SUBMISSIONS",
        },
        "baseline_ref": {
            "id": tc["baseline_ref"]["id"],
            "hash": tc["baseline_ref"]["hash"],
            "use_class": tc["baseline_ref"].get("use_class"),
        },
        "scope": {"entity_ids": sorted(ents), "bu_ids": bu_ids},
        "units": [
            {
                k: u[k]
                for k in (
                    "bu_id",
                    "entity_id",
                    "name",
                    "owner_id",
                    "cost_center_ids",
                    "cc_names",
                )
            }
            for u in units
        ],
        "unit_targets": _unit_targets(tc, bu_ids),
        "policy": {**pol, "hash": calc.chash(pol)},
    }
    chash_ = calc.chash(content)
    key = str(body.get("idempotency_key") or "")
    req = _req(op="open", project=project_id)

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"budget_open:{tenant_id}:{proc['id']}",),
            )
            again = cur.execute(
                "SELECT * FROM finance_budget_cycle WHERE tenant_id=%s AND process_id=%s",
                (tenant_id, proc["id"]),
            ).fetchone()
            if again:
                cyc = store.row(again)
            else:
                cid = store.next_id(cur, tenant_id, "finance_budget_cycle", "bc")
                cyc = store.row(
                    cur.execute(
                        "INSERT INTO finance_budget_cycle (tenant_id, id, project_id, process_id, fiscal_year, currency, "
                        "target_package_id, target_revision_id, target_hash, target_decision_id, baseline_id, "
                        "baseline_hash, policy_hash, content, content_hash, created_by) VALUES "
                        "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                        (
                            tenant_id,
                            cid,
                            project_id,
                            proc["id"],
                            fy,
                            content["currency"],
                            t["package_id"],
                            t["id"],
                            t["content_hash"],
                            t["work_decision_id"],
                            content["baseline_ref"]["id"],
                            content["baseline_ref"]["hash"],
                            content["policy"]["hash"],
                            store.j(content),
                            chash_,
                            user_id,
                        ),
                    ).fetchone()
                )
                for u in units:
                    wi = _task(cur, tenant_id, user_id, cyc, u, u["owner_id"])
                    sid = store.next_id(
                        cur, tenant_id, "finance_budget_submission", "bs"
                    )
                    cur.execute(
                        "INSERT INTO finance_budget_submission (tenant_id, id, cycle_id, bu_id, entity_id, owner_id, "
                        "work_item_id, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                        (
                            tenant_id,
                            sid,
                            cyc["id"],
                            u["bu_id"],
                            u["entity_id"],
                            u["owner_id"],
                            wi["id"],
                            user_id,
                        ),
                    )
                store.event(
                    cur,
                    tenant_id,
                    "finance.budget.cycle_opened",
                    actor_type="human",
                    actor_id=user_id,
                    correlation_id=f"budget:{cyc['id']}",
                    origin_service=ORIGIN,
                    process_id=proc["id"],
                    after_state="SUBMISSIONS_COLLECTING",
                    payload={
                        "cycle": cyc["id"],
                        "project": project_id,
                        "fiscal_year": fy,
                        "target_package": t["package_id"],
                        "target_revision": t["revision_no"],
                        "target_hash": t["content_hash"],
                        "units": bu_ids,
                        "cycle_hash": chash_,
                        "is_approved_budget": False,
                    },
                    idempotency_key=f"budget_cycle_opened:{cyc['id']}",
                )
            resp = {
                "cycle_id": cyc["id"],
                "project_id": project_id,
                "existing": bool(again),
            }
            _remember(cur, tenant_id, key, "open", req, user_id, resp)
        return resp

    r = _once(tenant_id, key, "open", req, go)
    work = _submit_step(
        tenant_id,
        user_id,
        proc["id"],
        "open",
        {"opened": True},
        "Open the budget cycle",
    )
    return {
        **cycle_view(tenant_id, user_id, r["cycle_id"]),
        "existing": bool(r.get("existing")),
        "work_step": work,
    }


# ----------------------------------------------------------------------------------------------- owner writes


def _guard_owner(
    tenant_id: str, user_id: str, submission_id: str, perm: str, what: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    s, c, sub, _group = _unit_access(tenant_id, user_id, submission_id)
    if not s.can(perm):
        raise _err(403, "ACCESS_DENIED", sc.denied(perm, what))
    if sub["owner_id"] != user_id:
        raise _err(
            403,
            "ACCESS_DENIED",
            "Only the business unit's accountable budget owner changes or submits its budget.",
        )
    _guard_collecting(tenant_id, c)
    st = sub_state(tenant_id, c, sub)
    return c, sub, st


def _expect(st: dict[str, Any], expected: Any) -> None:
    if expected is None:
        raise _err(
            428,
            "PRECONDITION_REQUIRED",
            "Name the revision you edited (expected_revision).",
        )
    if int(expected) != st["revision_no"]:
        raise _err(
            409,
            "STALE_REVISION",
            f"The budget is at revision {st['revision_no']}, not {expected}: reload it first (nothing was saved).",
            expected=expected,
            current=st["revision_no"],
        )


def _insert_revision(
    cur: Any,
    tenant_id: str,
    user_id: str,
    c: dict[str, Any],
    sub: dict[str, Any],
    n: int,
    lines: dict[calc.Key, Decimal],
    kind: str,
    reason: str,
    req: str | None,
    parent: int | None,
) -> dict[str, Any]:
    unit = _unit_of(c, sub["bu_id"])
    accounts = _accounts(tenant_id)
    lsh = calc.line_set_hash(lines)
    content = {
        "schema_version": SCHEMA,
        "tenant_id": tenant_id,
        "cycle_id": c["id"],
        "project_id": c["project_id"],
        "process_id": c["process_id"],
        "submission_id": sub["id"],
        "revision_no": n,
        "fiscal_year": c["fiscal_year"],
        "periods": c["content"]["calendar"]["budget_periods"],
        "entity_id": sub["entity_id"],
        "bu_id": sub["bu_id"],
        "currency": c["currency"],
        "amount_unit": "currency_units",
        "target_set_ref": c["target_package_id"],
        "target_set_revision_hash": c["target_hash"],
        "baseline_ref": c["baseline_id"],
        "baseline_hash": c["baseline_hash"],
        "unit_targets": c["content"]["unit_targets"].get(sub["bu_id"]),
        "owner_id": sub["owner_id"],
        "line_set_hash": lsh,
        "lines": calc.lines_to_json(lines),
        "workforce_ref": None,
        "capex_ref": None,
        "value_class": "OWNER_DRAFT",
    }
    h = calc.chash(content)
    rid = store.next_id(cur, tenant_id, "finance_budget_revision", "br")
    row = store.row(
        cur.execute(
            "INSERT INTO finance_budget_revision (tenant_id, id, submission_id, revision_no, parent_revision, change_kind, "
            "reason, content, content_hash, line_set_hash, target_hash, request_hash, created_by) VALUES "
            "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
            (
                tenant_id,
                rid,
                sub["id"],
                n,
                parent,
                kind,
                reason[:1000],
                store.j(content),
                h,
                lsh,
                c["target_hash"],
                req,
                user_id,
            ),
        ).fetchone()
    )
    for (cc, acct, per), v in lines.items():
        cur.execute(
            "INSERT INTO finance_budget_line (tenant_id, revision_id, entity_id, bu_id, cost_center_id, account_id, line, "
            "period, amount) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                tenant_id,
                rid,
                sub["entity_id"],
                sub["bu_id"],
                cc,
                acct,
                calc.line_of(accounts.get(acct)) or "unmapped",
                per,
                v,
            ),
        )
    store.event(
        cur,
        tenant_id,
        "finance.budget.revision_created",
        actor_type="human",
        actor_id=user_id,
        correlation_id=f"budget:{c['id']}",
        origin_service=ORIGIN,
        work_item_id=sub["work_item_id"],
        reason=reason[:300],
        after_state="OWNER_DRAFT",
        payload={
            "cycle": c["id"],
            "submission": sub["id"],
            "bu": sub["bu_id"],
            "revision": n,
            "revision_id": rid,
            "change": kind,
            "content_hash": h,
            "line_set_hash": lsh,
            "project": c["project_id"],
        },
    )
    cur.execute(
        "UPDATE work_item SET state='IN_PROGRESS', updated_at=now(), version=version+1 WHERE tenant_id=%s AND id=%s "
        "AND state IN ('READY')",
        (tenant_id, sub["work_item_id"]),
    )
    _ = unit
    return row


def save_lines(
    tenant_id: str,
    user_id: str,
    submission_id: str,
    body: dict[str, Any],
    *,
    kind: str = "lines",
) -> dict[str, Any]:
    """BD-06 / §7.2: an atomic batch of line changes → a new revision (every change valid, or nothing is written)."""
    c, sub, st = _guard_owner(
        tenant_id, user_id, submission_id, EDIT, "editing a budget"
    )
    reason = str(body.get("reason") or "").strip() or (
        "Lines updated." if kind == "lines" else kind
    )
    key = str(body.get("idempotency_key") or "")
    req = _req(
        op=kind,
        sub=submission_id,
        body={k: v for k, v in body.items() if k != "idempotency_key"},
    )
    hit = _replay(tenant_id, key, f"{kind}:{submission_id}", req)
    if hit:
        return hit
    _expect(st, body.get("expected_revision"))
    if st["status"] == "SUBMITTED":
        raise _err(
            409,
            "SUBMITTED_LOCKED",
            "The submitted revision is with FP&A for review: it is not edited.",
        )
    if st["status"] == "ACCEPTED":
        raise _err(409, "ACCEPTED_IMMUTABLE", "The accepted revision is never edited.")
    unit = _unit_of(c, sub["bu_id"])
    accounts = _accounts(tenant_id)
    periods = c["content"]["calendar"]["budget_periods"]
    changes = body.get("changes") or []
    if not changes:
        raise _err(422, "MISSING_INPUT", "Give at least one line change.")
    checked = _calc(
        lambda: [calc.check_change(ch, unit, accounts, periods) for ch in changes]
    )
    new = _calc(lambda: calc.apply_changes(st["lines"], checked))

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"budget_rev:{tenant_id}:{submission_id}",),
            )
            now = cur.execute(
                "SELECT coalesce(max(revision_no),0) AS n FROM finance_budget_revision WHERE tenant_id=%s AND submission_id=%s",
                (tenant_id, submission_id),
            ).fetchone()["n"]
            if now != st["revision_no"]:
                raise _err(
                    409,
                    "STALE_REVISION",
                    "Someone saved this budget a moment ago: reload it first.",
                )
            row = _insert_revision(
                cur,
                tenant_id,
                user_id,
                c,
                sub,
                now + 1,
                new,
                kind,
                reason,
                req,
                st["revision_no"] or None,
            )
            resp = {
                "submission_id": submission_id,
                "new_revision_id": row["id"],
                "revision_no": row["revision_no"],
                "draft_hash": row["content_hash"],
                "changed_line_count": len(checked),
            }
            _remember(
                cur, tenant_id, key, f"{kind}:{submission_id}", req, user_id, resp
            )
        return resp

    resp = _once(tenant_id, key, f"{kind}:{submission_id}", req, go)
    v = submission_view(tenant_id, user_id, submission_id)
    return {
        **resp,
        "validation_status": "READY" if v["summary"]["ready"] else "INCOMPLETE",
        "submission": v,
    }


def spread_preview(
    tenant_id: str, user_id: str, submission_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """BD-07: an exact annual-to-month spread (no write): 12 months that sum to the annual amount to the cent."""
    _s, c, sub, _g = _unit_access(tenant_id, user_id, submission_id)
    unit = _unit_of(c, sub["bu_id"])
    periods = c["content"]["calendar"]["budget_periods"]
    accounts = _accounts(tenant_id)
    _calc(
        lambda: calc.check_change(
            {
                "cost_center_id": body.get("cost_center_id"),
                "account_id": body.get("account_id"),
                "period": periods[0],
                "amount": body.get("annual_amount"),
            },
            unit,
            accounts,
            periods,
        )
    )
    parts = _calc(
        lambda: calc.spread(
            body.get("annual_amount"),
            periods,
            str(body.get("method") or "even"),
            body.get("weights"),
        )
    )
    return {
        "cost_center_id": body.get("cost_center_id"),
        "account_id": body.get("account_id"),
        "method": body.get("method") or "even",
        "annual_amount": calc.s(calc.money(body.get("annual_amount"))),
        "months": [
            {"period": p, "label": calc.month_label(p), "amount": calc.s(v)}
            for p, v in zip(periods, parts)
        ],
        "sum": calc.s(sum(parts, calc.ZERO)),
        "ties": True,
        "committed": False,
    }


def spread_apply(
    tenant_id: str, user_id: str, submission_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    pv = spread_preview(tenant_id, user_id, submission_id, body)
    changes = [
        {
            "cost_center_id": pv["cost_center_id"],
            "account_id": pv["account_id"],
            "period": m["period"],
            "amount": m["amount"],
        }
        for m in pv["months"]
    ]
    return save_lines(
        tenant_id,
        user_id,
        submission_id,
        {
            "expected_revision": body.get("expected_revision"),
            "changes": changes,
            "reason": str(
                body.get("reason")
                or f"Annual amount spread {pv['method']} over the twelve months."
            ),
            "idempotency_key": body.get("idempotency_key"),
        },
        kind="spread",
    )


def submit(
    tenant_id: str, user_id: str, submission_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """BD-11: the owner submits the exact revision they validated (hash-checked; every hard validation passing)."""
    c, sub, st = _guard_owner(
        tenant_id, user_id, submission_id, SUBMIT, "submitting a budget"
    )
    key = str(body.get("idempotency_key") or "")
    rationale = str(body.get("rationale") or "").strip()
    req = _req(
        op="submit",
        sub=submission_id,
        rev=body.get("expected_revision"),
        h=body.get("expected_content_hash"),
        r=rationale,
    )
    hit = _replay(tenant_id, key, f"submit:{submission_id}", req)
    if hit:
        return hit
    _expect(st, body.get("expected_revision"))
    if body.get("expected_content_hash") != st["content_hash"]:
        raise _err(
            409,
            "STALE_REVISION",
            "The revision you reviewed is not this content: reload it.",
            expected=body.get("expected_content_hash"),
            current=st["content_hash"],
        )
    if st["status"] in ("SUBMITTED", "ACCEPTED"):
        raise _err(409, "SUBMITTED_LOCKED", "This revision is already submitted.")
    if not st["summary"]["ready"]:
        raise _err(
            422,
            "HARD_CONTROL_FAILED",
            "The budget is not complete: "
            + "; ".join(
                x["detail"]
                for x in st["checks"]
                if x["severity"] == "HARD" and x["outcome"] == "FAIL"
            ),
            hard_failures=st["summary"]["hard_failures"],
        )
    _calc(lambda: calc.reason(rationale, "rationale for FP&A"))
    rev = st["revision"]

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            ev = store.event(
                cur,
                tenant_id,
                "finance.budget.submission_submitted",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"budget:{c['id']}",
                origin_service=ORIGIN,
                work_item_id=sub["work_item_id"],
                reason=rationale[:300],
                before_state=st["status"],
                after_state="SUBMITTED",
                payload={
                    "cycle": c["id"],
                    "submission": sub["id"],
                    "bu": sub["bu_id"],
                    "revision": rev["revision_no"],
                    "revision_id": rev["id"],
                    "content_hash": rev["content_hash"],
                    "target_hash": c["target_hash"],
                    "project": c["project_id"],
                    "is_approved_budget": False,
                },
                idempotency_key=f"budget_submitted:{rev['id']}",
            )
            rid = store.next_id(cur, tenant_id, "finance_budget_review", "brv")
            cur.execute(
                "INSERT INTO finance_budget_review (tenant_id, id, revision_id, kind, actor, actor_role, reason, "
                "content_hash, event_id) VALUES (%s,%s,%s,'SUBMITTED',%s,'budget_owner',%s,%s,%s)",
                (
                    tenant_id,
                    rid,
                    rev["id"],
                    user_id,
                    rationale,
                    rev["content_hash"],
                    ev["id"],
                ),
            )
            cur.execute(
                "UPDATE work_item SET state='IN_REVIEW', updated_at=now(), version=version+1 WHERE tenant_id=%s AND id=%s "
                "AND state NOT IN ('COMPLETED','CANCELED')",
                (tenant_id, sub["work_item_id"]),
            )
            resp = {
                "submission_id": submission_id,
                "revision_no": rev["revision_no"],
                "revision_id": rev["id"],
                "content_hash": rev["content_hash"],
                "status": "SUBMITTED",
                "event_id": ev["id"],
                "next": "FP&A reviews the exact revision; it is accepted, returned with a reason, or evidence is requested.",
            }
            _remember(
                cur, tenant_id, key, f"submit:{submission_id}", req, user_id, resp
            )
        return resp

    return {
        **_once(tenant_id, key, f"submit:{submission_id}", req, go),
        "is_approved_budget": False,
    }


# ----------------------------------------------------------------------------------------------- FP&A review


def review(
    tenant_id: str, user_id: str, submission_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """BD-12: an independent FP&A reviewer accepts, returns or requests evidence on the exact submitted revision."""
    s, c, sub, group = _unit_access(tenant_id, user_id, submission_id)
    if not group or not s.can(REVIEW):
        raise _err(
            403, "ACCESS_DENIED", sc.denied(REVIEW, "reviewing budget submissions")
        )
    _guard_collecting(tenant_id, c)
    decision = str(body.get("decision") or "")
    if decision not in ("accept", "return", "request_evidence"):
        raise _err(
            400, "BAD_REQUEST", "The decision is accept, return or request_evidence."
        )
    why = _calc(lambda: calc.reason(body.get("reason")))
    key = str(body.get("idempotency_key") or "")
    req = _req(
        op="review",
        sub=submission_id,
        d=decision,
        h=body.get("expected_content_hash"),
        r=why,
    )
    hit = _replay(tenant_id, key, f"review:{submission_id}", req)
    if hit:
        return hit
    st = sub_state(tenant_id, c, sub)
    if (
        user_id == sub["owner_id"]
        or user_id in st["authors"]
        or user_id == st["submitted_by"]
    ):
        raise _err(
            403,
            "SEGREGATION_OF_DUTIES",
            "You own, prepared or submitted this budget: an independent FP&A reviewer decides on it.",
        )
    if body.get("expected_content_hash") != st["content_hash"]:
        raise _err(
            409,
            "STALE_REVISION",
            "The revision changed since you opened it: review the new one.",
            expected=body.get("expected_content_hash"),
            current=st["content_hash"],
        )
    if decision == "accept" and st["status"] != "SUBMITTED":
        raise _err(
            409,
            "WORK_ROUTE_CONFLICT",
            f"Only a submitted revision is accepted (this one is {st['status_label'].lower()}).",
        )
    if decision != "accept" and st["status"] not in ("SUBMITTED", "ACCEPTED"):
        raise _err(
            409,
            "WORK_ROUTE_CONFLICT",
            "Only a submitted or accepted revision is returned.",
        )
    if decision == "accept" and not st["summary"]["ready"]:
        raise _err(
            422,
            "HARD_CONTROL_FAILED",
            "The revision fails a hard validation: it cannot be accepted.",
            hard_failures=st["summary"]["hard_failures"],
        )
    kind = {
        "accept": "ACCEPTED",
        "return": "RETURNED",
        "request_evidence": "EVIDENCE_REQUESTED",
    }[decision]
    rev = st["revision"]

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            ev = store.event(
                cur,
                tenant_id,
                f"finance.budget.submission_{kind.lower()}",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"budget:{c['id']}",
                origin_service=ORIGIN,
                work_item_id=sub["work_item_id"],
                reason=why[:300],
                before_state=st["status"],
                after_state="ACCEPTED" if kind == "ACCEPTED" else "RETURNED",
                payload={
                    "cycle": c["id"],
                    "submission": sub["id"],
                    "bu": sub["bu_id"],
                    "revision": rev["revision_no"],
                    "revision_id": rev["id"],
                    "content_hash": rev["content_hash"],
                    "project": c["project_id"],
                    "is_approved_budget": False,
                },
                idempotency_key=f"budget_review:{rev['id']}:{kind}",
            )
            rid = store.next_id(cur, tenant_id, "finance_budget_review", "brv")
            cur.execute(
                "INSERT INTO finance_budget_review (tenant_id, id, revision_id, kind, actor, actor_role, reason, "
                "content_hash, event_id) VALUES (%s,%s,%s,%s,%s,'fpa_reviewer',%s,%s,%s)",
                (
                    tenant_id,
                    rid,
                    rev["id"],
                    kind,
                    user_id,
                    why,
                    rev["content_hash"],
                    ev["id"],
                ),
            )
            if kind == "ACCEPTED":
                cur.execute(
                    "UPDATE work_item SET state='COMPLETED', completed_at=now(), updated_at=now(), version=version+1 "
                    "WHERE tenant_id=%s AND id=%s AND state NOT IN ('COMPLETED','CANCELED')",
                    (tenant_id, sub["work_item_id"]),
                )
            else:
                cur.execute(
                    "UPDATE work_item SET state='READY', completed_at=NULL, blocked_reason=NULL, updated_at=now(), "
                    "version=version+1 WHERE tenant_id=%s AND id=%s AND state <> 'CANCELED'",
                    (tenant_id, sub["work_item_id"]),
                )
                from auto_ontology.server.work import items  # noqa: PLC0415

                items.notify(
                    cur,
                    tenant_id,
                    sub["owner_id"],
                    sub["work_item_id"],
                    "returned",
                    f"Your budget was returned: {why[:160]}",
                    f"budget_returned:{rev['id']}:{kind}",
                )
            resp = {
                "submission_id": submission_id,
                "revision_no": rev["revision_no"],
                "content_hash": rev["content_hash"],
                "decision": kind,
                "review_id": rid,
                "event_id": ev["id"],
            }
            _remember(
                cur, tenant_id, key, f"review:{submission_id}", req, user_id, resp
            )
        return resp

    return _once(tenant_id, key, f"review:{submission_id}", req, go)


# ----------------------------------------------------------------------------------------------- exceptions


def propose_exception(
    tenant_id: str, user_id: str, cycle_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """§3.3: a typed exception for ONE unit; never an amount. The owner proposes for their own unit only."""
    s = scope(tenant_id, user_id)
    c = _cycle_row(tenant_id, cycle_id)
    if not s.can(EXC_PROPOSE):
        raise _err(
            403, "ACCESS_DENIED", sc.denied(EXC_PROPOSE, "proposing a budget exception")
        )
    bu = str(body.get("bu_id") or "")
    sub = store.q(
        "SELECT * FROM finance_budget_submission WHERE tenant_id=%s AND cycle_id=%s AND bu_id=%s",
        (tenant_id, cycle_id, bu),
        one=True,
    )
    group = _covers_cycle(tenant_id, s, c)
    if not sub or not (group or sub["owner_id"] == user_id):
        raise _err(404, "NOT_FOUND", "No such business unit in this budget cycle.")
    _guard_collecting(tenant_id, c)
    code = str(body.get("reason_code") or "")
    if code not in REASON_CODES:
        raise _err(
            400, "BAD_REQUEST", "Unknown reason code.", allowed=list(REASON_CODES)
        )
    detail = _calc(
        lambda: calc.reason(body.get("detail"), "description of the exception")
    )
    if any(k in body for k in ("amount", "estimate", "replacement_amount")):
        raise _err(
            422,
            "NO_REPLACEMENT_AMOUNT",
            "An exception never carries a replacement amount.",
        )
    st = sub_state(tenant_id, c, sub)
    if st["status"] == "ACCEPTED":
        raise _err(
            409,
            "WORK_ROUTE_CONFLICT",
            "The unit's budget is accepted: there is nothing to waive.",
        )
    pol = c["content"]["policy"]
    tg = c["content"]["unit_targets"].get(bu) or {}
    exposure = {
        "basis": "approved targets without a submission (not an estimate)",
        "targets": {k: v for k, v in tg.items() if k in calc.TARGET_METRICS},
        "currency": c["currency"],
    }
    review_by = date.today() + timedelta(days=int(pol["waiver_max_days"]))
    key = str(body.get("idempotency_key") or "")
    req = _req(op="exception", cycle=cycle_id, bu=bu, code=code, d=detail)

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            eid = store.next_id(cur, tenant_id, "finance_budget_exception", "bex")
            cur.execute(
                "INSERT INTO finance_budget_exception (tenant_id, id, cycle_id, bu_id, reason_code, detail, evidence_refs, "
                "proposed_treatment, exposure, target_hash, review_by, proposed_by) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,'excluded_from_submitted_total',%s,%s,%s,%s)",
                (
                    tenant_id,
                    eid,
                    cycle_id,
                    bu,
                    code,
                    detail,
                    store.j(list(body.get("evidence_refs") or [])[:20]),
                    store.j(exposure),
                    c["target_hash"],
                    review_by,
                    user_id,
                ),
            )
            store.event(
                cur,
                tenant_id,
                "finance.budget.exception_proposed",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"budget:{cycle_id}",
                origin_service=ORIGIN,
                reason=detail[:300],
                payload={
                    "cycle": cycle_id,
                    "exception": eid,
                    "bu": bu,
                    "reason_code": code,
                    "project": c["project_id"],
                },
            )
            resp = {
                "exception_id": eid,
                "bu_id": bu,
                "reason_code": code,
                "status": "PROPOSED",
                "review_by": review_by.isoformat(),
            }
            _remember(cur, tenant_id, key, "exception", req, user_id, resp)
        return resp

    return _once(tenant_id, key, "exception", req, go)


def decide_exception(
    tenant_id: str, user_id: str, cycle_id: str, exception_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """§3.3, BD-059…062: the Head of FP&A decides ONE unit's exception; never their own; never a hard-control waiver."""
    s, c = _group_cycle(tenant_id, user_id, cycle_id)
    if not s.can(EXC_DECIDE):
        raise _err(
            403, "ACCESS_DENIED", sc.denied(EXC_DECIDE, "deciding budget exceptions")
        )
    _guard_collecting(tenant_id, c)
    e = store.q(
        "SELECT * FROM finance_budget_exception WHERE tenant_id=%s AND cycle_id=%s AND id=%s",
        (tenant_id, cycle_id, exception_id),
        one=True,
    )
    if not e:
        raise _err(404, "NOT_FOUND", "No such exception.")
    decision = str(body.get("decision") or "")
    if decision not in ("approve", "reject"):
        raise _err(400, "BAD_REQUEST", "The decision is approve or reject.")
    why = _calc(lambda: calc.reason(body.get("reason")))
    if e["proposed_by"] == user_id:
        raise _err(
            403,
            "SEGREGATION_OF_DUTIES",
            "You proposed this exception: someone else decides it.",
        )
    pol = c["content"]["policy"]
    if decision == "approve" and e["reason_code"] not in pol["waivable_reason_codes"]:
        raise _err(
            422,
            "HARD_CONTROL_NOT_WAIVABLE",
            f"{REASON_LABELS[e['reason_code']]} is a data or financial-control failure: it is fixed, never waived.",
        )
    sub = store.q(
        "SELECT * FROM finance_budget_submission WHERE tenant_id=%s AND cycle_id=%s AND bu_id=%s",
        (tenant_id, cycle_id, e["bu_id"]),
        one=True,
    )
    if decision == "approve" and sub_state(tenant_id, c, sub)["status"] == "ACCEPTED":
        raise _err(
            409,
            "WORK_ROUTE_CONFLICT",
            "The unit's budget is accepted: there is nothing to waive.",
        )
    key = str(body.get("idempotency_key") or "")
    req = _req(op="exc_decide", e=exception_id, d=decision, r=why)

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            if cur.execute(
                "SELECT 1 FROM finance_budget_exception_decision WHERE tenant_id=%s AND exception_id=%s",
                (tenant_id, exception_id),
            ).fetchone():
                raise _err(409, "ALREADY_DECIDED", "This exception is already decided.")
            ev = store.event(
                cur,
                tenant_id,
                f"finance.budget.exception_{'approved' if decision == 'approve' else 'rejected'}",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"budget:{cycle_id}",
                origin_service=ORIGIN,
                reason=why[:300],
                work_item_id=sub["work_item_id"],
                payload={
                    "cycle": cycle_id,
                    "exception": exception_id,
                    "bu": e["bu_id"],
                    "reason_code": e["reason_code"],
                    "project": c["project_id"],
                    "replacement_amount": None,
                },
            )
            did = store.next_id(
                cur, tenant_id, "finance_budget_exception_decision", "bxd"
            )
            cur.execute(
                "INSERT INTO finance_budget_exception_decision (tenant_id, id, exception_id, decision, decided_by, reason, "
                "event_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    did,
                    exception_id,
                    "APPROVED" if decision == "approve" else "REJECTED",
                    user_id,
                    why,
                    ev["id"],
                ),
            )
            if decision == "approve":
                cur.execute(
                    "UPDATE work_item SET state='COMPLETED', completed_at=now(), updated_at=now(), version=version+1 "
                    "WHERE tenant_id=%s AND id=%s AND state NOT IN ('COMPLETED','CANCELED')",
                    (tenant_id, sub["work_item_id"]),
                )
            resp = {
                "exception_id": exception_id,
                "decision": "APPROVED" if decision == "approve" else "REJECTED",
                "decision_id": did,
            }
            _remember(
                cur, tenant_id, key, f"exc_decide:{exception_id}", req, user_id, resp
            )
        return resp

    return _once(tenant_id, key, f"exc_decide:{exception_id}", req, go)


# ----------------------------------------------------------------------------------------------- G2


def prepare_g2(
    tenant_id: str, user_id: str, cycle_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """BD-13: freeze the completion manifest (every expected unit accepted or validly waived) and submit 'Collect' in
    Work. An incomplete manifest is shown, never frozen (409 BLOCKED_INCOMPLETE)."""
    s, c = _group_cycle(tenant_id, user_id, cycle_id)
    if not s.can(PREPARE):
        raise _err(403, "ACCESS_DENIED", sc.denied(PREPARE, "preparing G2"))
    _guard_collecting(tenant_id, c)
    m = current_manifest(tenant_id, c)
    if m["status"] != "READY_FOR_G2":
        raise _err(
            409,
            "BLOCKED_INCOMPLETE",
            "The submissions are not complete: " + " ".join(m["problems"]),
            manifest=m,
        )
    key = str(body.get("idempotency_key") or "")
    note = str(body.get("note") or "").strip()
    req = _req(op="g2", cycle=cycle_id, h=m["candidate_hash"])
    hit = _replay(tenant_id, key, f"g2:{cycle_id}", req)
    if not hit:

        def go() -> dict[str, Any]:
            with store.tx() as cur:
                cur.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s))",
                    (f"budget_g2:{tenant_id}:{cycle_id}",),
                )
                last = cur.execute(
                    "SELECT * FROM finance_budget_g2_manifest WHERE tenant_id=%s AND cycle_id=%s ORDER BY manifest_no DESC LIMIT 1",
                    (tenant_id, cycle_id),
                ).fetchone()
                if last and last["content_hash"] == m["candidate_hash"]:
                    mid, no = last["id"], last["manifest_no"]
                else:
                    no = (last["manifest_no"] if last else 0) + 1
                    mid = store.next_id(
                        cur, tenant_id, "finance_budget_g2_manifest", "bm"
                    )
                    cur.execute(
                        "INSERT INTO finance_budget_g2_manifest (tenant_id, id, cycle_id, manifest_no, content, content_hash, "
                        "created_by) VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (
                            tenant_id,
                            mid,
                            cycle_id,
                            no,
                            store.j(m),
                            m["candidate_hash"],
                            user_id,
                        ),
                    )
                    store.event(
                        cur,
                        tenant_id,
                        "finance.budget.g2_manifest_frozen",
                        actor_type="human",
                        actor_id=user_id,
                        correlation_id=f"budget:{cycle_id}",
                        origin_service=ORIGIN,
                        process_id=c["process_id"],
                        reason=note[:300] or None,
                        after_state="G2_REVIEW",
                        payload={
                            "cycle": cycle_id,
                            "manifest": mid,
                            "manifest_no": no,
                            "candidate_hash": m["candidate_hash"],
                            "accepted": len(m["accepted"]),
                            "waived": len(m["waived"]),
                            "project": c["project_id"],
                        },
                    )
                resp = {
                    "cycle_id": cycle_id,
                    "manifest_id": mid,
                    "manifest_no": no,
                    "candidate_hash": m["candidate_hash"],
                }
                _remember(cur, tenant_id, key, f"g2:{cycle_id}", req, user_id, resp)
            return resp

        hit = _once(tenant_id, key, f"g2:{cycle_id}", req, go)
    work = _submit_step(
        tenant_id,
        user_id,
        c["process_id"],
        "collect",
        {"manifest_frozen": True, **({"note": note[:2000]} if note else {})},
        "Collect and review the business unit budgets",
    )
    return {
        **hit,
        "status": "G2_REVIEW",
        "work_step": work,
        "is_approved_budget": False,
    }


# ----------------------------------------------------------------------------------------------- G3 calculation


def _accepted_inputs(
    tenant_id: str, c: dict[str, Any], man: dict[str, Any]
) -> list[dict[str, Any]]:
    out = []
    for a in man["content"]["accepted"]:
        rev = store.q(
            "SELECT * FROM finance_budget_revision WHERE tenant_id=%s AND id=%s",
            (tenant_id, a["submission_revision_id"]),
            one=True,
        )
        out.append(
            {
                "bu_id": a["bu_id"],
                "entity_id": _unit_of(c, a["bu_id"])["entity_id"],
                "revision": rev,
                "lines": _lines(rev),
            }
        )
    return out


def _line_rows_hash(tenant_id: str, revision_id: str) -> str:
    rows = store.q(
        "SELECT cost_center_id, account_id, period, amount FROM finance_budget_line WHERE tenant_id=%s AND revision_id=%s",
        (tenant_id, revision_id),
    )
    return calc.line_set_hash(
        {
            (r["cost_center_id"], r["account_id"], r["period"]): Decimal(
                str(r["amount"])
            ).quantize(calc.CENT)
            for r in rows
        }
    )


def evaluate_run(
    tenant_id: str, c: dict[str, Any], man: dict[str, Any]
) -> dict[str, Any]:
    """BD-16…18 / §8.3: the deterministic G3 calculation on exactly the G2-accepted candidate. Never a forecast."""
    accounts = _accounts(tenant_id)
    h = data.hierarchy(tenant_id)
    periods = c["content"]["calendar"]["budget_periods"]
    pol = c["content"]["policy"]
    acc = _accepted_inputs(tenant_id, c, man)
    tie = calc.candidate_tieouts(acc, accounts, h, periods)
    recon = []
    for b in man["content"]["expected_bu_ids"]:
        a = next((x for x in acc if x["bu_id"] == b), None)
        w = next((x for x in man["content"]["waived"] if x["bu_id"] == b), None)
        by = calc.by_line(a["lines"], accounts) if a else {}
        tg = _targets_dec(c, b)
        for mid in calc.TARGET_METRICS:
            row = calc.gap_row(
                mid,
                tg.get(mid),
                calc.metric_value(by, mid) if a else None,
                pol["materiality_gap_pct"],
            )
            recon.append(
                {
                    **row,
                    "bu_id": b,
                    "name": _unit_of(c, b)["name"],
                    "treatment": "accepted"
                    if a
                    else (w or {}).get("treatment", "unresolved"),
                }
            )
    ok_cross = calc.engine_cross_check(recon)
    sub_rows = [r for r in recon if r["treatment"] == "accepted"]

    def tot(rows: list[dict[str, Any]], f: str, mid: str) -> str | None:
        vs = [Decimal(r[f]) for r in rows if r["metric_id"] == mid and r[f] is not None]
        return calc.s(sum(vs, calc.ZERO)) if vs else None

    comparison = {
        mid: {
            "submitted_scope_target": tot(sub_rows, "target", mid),
            "submitted_scope_bottom_up": tot(sub_rows, "bottom_up", mid),
            "target_without_submission": tot(
                [r for r in recon if r["treatment"] != "accepted"], "target", mid
            ),
        }
        for mid in calc.TARGET_METRICS
    }
    for mid, v in comparison.items():
        g = None
        if (
            v["submitted_scope_target"] is not None
            and v["submitted_scope_bottom_up"] is not None
        ):
            g = calc.s(
                Decimal(v["submitted_scope_bottom_up"])
                - Decimal(v["submitted_scope_target"])
            )
        v["submitted_scope_gap"] = g
    # integrity of every accepted revision (content and normalised line rows recompute)
    integrity = all(
        calc.chash({k: v for k, v in a["revision"]["content"].items()})
        == a["revision"]["content_hash"]
        and _line_rows_hash(tenant_id, a["revision"]["id"])
        == a["revision"]["line_set_hash"]
        for a in acc
    )
    target_now = approved_target_set(tenant_id, c["fiscal_year"])
    target_current = bool(target_now) and target_now["content_hash"] == c["target_hash"]
    cur_man = current_manifest(tenant_id, c)
    waivers_ok = all(
        any(
            e["id"] == w["exception_id"] and _valid_waiver(e, pol)
            for e in _exceptions(tenant_id, c["id"])
        )
        for w in man["content"]["waived"]
    )
    statements_required = bool(pol.get("require_three_statements"))
    closed = {
        p["period"] for p in data.periods(tenant_id) if p.get("status") == "closed"
    }
    gap_units = sorted(
        {r["name"] for r in sub_rows if r["status"] in ("BELOW", "ABOVE")}
    )

    def ck(
        cid: str, title: str, ok: bool | None, detail: str, hard: bool = True
    ) -> dict[str, Any]:
        return {
            "id": cid,
            "title": title,
            "severity": "HARD" if hard else "ADVISORY",
            "outcome": "NOT_APPLICABLE" if ok is None else ("PASS" if ok else "FAIL"),
            "detail": detail,
        }

    checks = [
        ck(
            "budget_g3_candidate_hash_current",
            "Candidate and accepted revisions unchanged since G2",
            cur_man["candidate_hash"] == man["content_hash"] and integrity,
            "Every accepted revision and the completion manifest are exactly what G2 accepted."
            if cur_man["candidate_hash"] == man["content_hash"] and integrity
            else "A submission or exception changed since G2, or a revision does not match its hash.",
        ),
        ck(
            "budget_g3_target_version_current",
            "Approved target set unchanged",
            target_current,
            "The approved target set is the one the cycle was opened on."
            if target_current
            else "A different target set is approved now: the cycle's targets are stale.",
        ),
        ck(
            "budget_g3_full_calendar",
            f"Jan–Dec {c['fiscal_year']} complete; bridge months apart",
            not tie["months_missing"]
            and not calc.calendar_problems(c["content"]["calendar"]),
            f"Twelve budget months; the bridge months {', '.join(calc.month_label(p) for p in c['content']['calendar']['bridge_periods']) or '—'} are listed apart and never summed into the year."
            if not tie["months_missing"]
            else "Months without any budget: " + ", ".join(tie["months_missing"]),
        ),
        ck(
            "budget_g3_account_hierarchy",
            "Unique leaf grain on valid units, cost centres and accounts",
            tie["lines_outside_unit"] == 0
            and tie["duplicate_leaves"] == 0
            and "unmapped" not in tie["pl"],
            f"{tie['leaf_count']} leaf lines, each on its own unit's cost centre and a budgetable account.",
        ),
        ck(
            "budget_g3_line_arithmetic_tie",
            "Accounts → units → entities → group tie to the cent",
            all(tie["ties"].values()) and tie["unit_ties"],
            "Every level recomputed from the leaves equals the group total; no plug."
            if all(tie["ties"].values()) and tie["unit_ties"]
            else "A level does not tie: "
            + ", ".join(k for k, v in tie["ties"].items() if not v),
        ),
        ck(
            "budget_g3_consolidation",
            "No double count of parent and child",
            tie["duplicate_leaves"] == 0,
            "Each unit's lines count once; the group is the sum of the legal entities (no certified eliminations: a "
            "disclosed management roll-up).",
        ),
        ck(
            "budget_g3_finance_input_binding",
            "Financial statements from exactly this budget",
            False if statements_required else None,
            "No published budget-to-driver mapping: the balance sheet and cash flow of this exact budget are not "
            "computed and no forecast is substituted."
            + (
                " The policy requires them: G3 cannot pass."
                if statements_required
                else " Not required by policy; stated as a qualification."
            ),
        ),
        ck(
            "budget_g3_no_closed_period_changes",
            "No closed month budgeted",
            not (set(periods) & closed),
            "The budget months are all after the actuals cutoff; closed actuals are untouched.",
        ),
        ck(
            "budget_g3_no_unauthorized_waiver",
            "Waivers authorised and still valid",
            waivers_ok,
            f"{_count(len(man['content']['waived']), 'waiver')}, each decided by the Head of FP&A, still valid, for a "
            "waivable reason."
            if waivers_ok
            else "A waiver expired or was not validly decided.",
        ),
        ck(
            "budget_g3_scope_coverage",
            "Every expected unit accepted or waived",
            man["content"]["status"] == "READY_FOR_G2",
            f"{len(man['content']['accepted'])} accepted, {len(man['content']['waived'])} waived of "
            f"{len(man['content']['expected_bu_ids'])} expected.",
        ),
        ck(
            "budget_g3_reconciliation_engine_parity",
            "Gaps agree with the budget engine",
            ok_cross,
            "The target gaps equal the existing engine's reconciliation to the cent."
            if ok_cross
            else "The engine's reconciliation differs.",
        ),
        ck(
            "budget_g3_target_gap_disposition",
            "Material target gaps visible",
            None if not gap_units else False,
            (
                "Outside materiality: "
                + ", ".join(gap_units)
                + ". The gaps go to the challenge round; nothing is forced to zero."
            )
            if gap_units
            else "Every accepted unit is within materiality of its targets.",
            hard=False,
        ),
    ]
    hard_fail = [
        x["id"] for x in checks if x["severity"] == "HARD" and x["outcome"] == "FAIL"
    ]
    cand = {
        "manifest_hash": man["content_hash"],
        "accepted": [
            [
                a["bu_id"],
                a["revision"]["id"],
                a["revision"]["content_hash"],
                a["revision"]["line_set_hash"],
            ]
            for a in acc
        ],
        "waived": [[w["bu_id"], w["exception_id"]] for w in man["content"]["waived"]],
        "target_hash": c["target_hash"],
        "cycle_hash": c["content_hash"],
        "policy_hash": pol["hash"],
    }
    candidate_hash = calc.chash(cand)
    input_hash = calc.chash(
        {
            "candidate": candidate_hash,
            "leaves": [[a["bu_id"], calc.lines_to_json(a["lines"])] for a in acc],
            "targets": c["content"]["unit_targets"],
        }
    )
    output = {
        "schema_version": RUN_SCHEMA,
        "candidate_hash": candidate_hash,
        "g2_completion_hash": man["content_hash"],
        "approved_target_set_hash": c["target_hash"],
        "baseline_hash": c["baseline_hash"],
        "periods_budget": periods,
        "periods_bridge": c["content"]["calendar"]["bridge_periods"],
        "pl": tie["pl"],
        "monthly_pl": tie["monthly_pl"],
        "tieouts": {
            k: tie[k]
            for k in (
                "leaf_count",
                "ties",
                "unit_ties",
                "group_total",
                "by_entity",
                "by_business_unit",
                "by_account",
            )
        },
        "reconciliation": recon,
        "comparison": comparison,
        "three_statements": {
            "status": "UNVERIFIABLE",
            "finance_model_input_hash": None,
            "finance_model_result_hash": None,
            "reason": "No published budget-to-driver mapping (BudgetDriverMapping): the integrated balance sheet and cash "
            "flow are not computed from this budget; the working forecast is never used in its place.",
        },
        "status": "FAILED" if hard_fail else "CALCULATED_WITH_LIMITATIONS",
        "limitations": [
            "Balance sheet and cash flow not computed from this budget (no budget-to-driver mapping).",
            "Group = sum of the legal entities (no certified consolidation eliminations).",
            "CAPEX is not collected in this budget round: its approved targets are shown, not compared.",
        ],
    }
    return {
        "candidate_hash": candidate_hash,
        "input_hash": input_hash,
        "result_hash": calc.chash(output),
        "output": output,
        "checks": checks,
        "hard_failures": hard_fail,
    }


def calculate(
    tenant_id: str, user_id: str, cycle_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """BD-16…18: run the G3 calculation on exactly the G2-accepted manifest, store it, and — when every hard check
    passes — submit 'Calculate & reconcile' in Work with the run as the G3 candidate."""
    s, c = _group_cycle(tenant_id, user_id, cycle_id)
    if not (s.can(PREPARE) and s.can(CALCULATE)):
        raise _err(
            403, "ACCESS_DENIED", sc.denied(CALCULATE, "running the budget calculation")
        )
    man = accepted_manifest(tenant_id, cycle_id)
    if not man:
        raise _err(
            423,
            "WAITING_FOR_EVIDENCE",
            "G2 has not accepted the submissions yet: there is no candidate to calculate.",
        )
    if gate_row(tenant_id, cycle_id, "G3"):
        raise _err(
            409, "WORK_ROUTE_CONFLICT", "G3 already confirmed this reconciled draft."
        )
    key = str(body.get("idempotency_key") or "")
    note = str(body.get("note") or "").strip()
    ev = evaluate_run(tenant_id, c, man)
    req = _req(op="calc", cycle=cycle_id, h=ev["candidate_hash"], r=ev["result_hash"])

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"budget_run:{tenant_id}:{cycle_id}",),
            )
            n = cur.execute(
                "SELECT count(*) AS n FROM finance_budget_run WHERE tenant_id=%s AND cycle_id=%s",
                (tenant_id, cycle_id),
            ).fetchone()["n"]
            rid = store.next_id(cur, tenant_id, "finance_budget_run", "brun")
            cur.execute(
                "INSERT INTO finance_budget_run (tenant_id, id, cycle_id, run_no, manifest_id, manifest_hash, candidate_hash, "
                "input_hash, result_hash, status, engine_version, output, checks, hard_failures, submitted, created_by) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    rid,
                    cycle_id,
                    n + 1,
                    man["id"],
                    man["content_hash"],
                    ev["candidate_hash"],
                    ev["input_hash"],
                    ev["result_hash"],
                    ev["output"]["status"],
                    calc.ENGINE,
                    store.j(ev["output"]),
                    store.j(ev["checks"]),
                    store.j(ev["hard_failures"]),
                    not ev["hard_failures"],
                    user_id,
                ),
            )
            e = store.event(
                cur,
                tenant_id,
                "finance.budget.calculation_completed",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"budget:{cycle_id}",
                origin_service=ORIGIN,
                process_id=c["process_id"],
                reason=note[:300] or None,
                payload={
                    "cycle": cycle_id,
                    "run": rid,
                    "status": ev["output"]["status"],
                    "candidate_hash": ev["candidate_hash"],
                    "result_hash": ev["result_hash"],
                    "hard_failures": ev["hard_failures"],
                    "project": c["project_id"],
                },
            )
            resp = {
                "cycle_id": cycle_id,
                "run_id": rid,
                "run_no": n + 1,
                "status": ev["output"]["status"],
                "candidate_hash": ev["candidate_hash"],
                "result_hash": ev["result_hash"],
                "hard_failures": ev["hard_failures"],
                "event_id": e["id"],
            }
            _remember(cur, tenant_id, key, f"calc:{cycle_id}", req, user_id, resp)
        return resp

    r = _once(tenant_id, key, f"calc:{cycle_id}", req, go)
    if r["hard_failures"]:
        raise _err(
            424,
            "HARD_CONTROL_FAILED",
            "Hard controls fail: "
            + ", ".join(r["hard_failures"])
            + ". Nothing was submitted to G3.",
            hard_failures=r["hard_failures"],
            run_id=r["run_id"],
        )
    work = _submit_step(
        tenant_id,
        user_id,
        c["process_id"],
        "calculate",
        {"calculated": True, **({"note": note[:2000]} if note else {})},
        "Calculate and reconcile",
    )
    return {**r, "work_step": work, "is_approved_budget": False}


# ----------------------------------------------------------------------------------------------- the gate candidate (Work)


def _gate_phase(tenant_id: str, c: dict[str, Any]) -> str:
    return "G3" if gate_row(tenant_id, c["id"], "G2") else "G2"


def acknowledgements_required(
    tenant_id: str,
    c: dict[str, Any],
    gate: str,
    man: dict[str, Any] | None,
    run: dict[str, Any] | None,
    decider: str | None = None,
) -> list[str]:
    out = []
    if gate == "G2" and man:
        if man["content"]["waived"]:
            out.append("waived_units")
        st = states(tenant_id, c)
        if any(
            x["status"] == "ACCEPTED"
            and any(
                ch["id"].startswith("BV-A-") and ch["outcome"] == "FAIL"
                for ch in x["checks"]
                if ch["id"] != "BV-A-REVENUE"
            )
            for x in st
        ):
            out.append("gaps_to_target")
    if gate == "G3" and run:
        if not c["content"]["policy"].get("require_three_statements"):
            out.append("three_statements_not_verified")
        if decider and decider in g3_submitters(tenant_id, c, run):
            out.append("controller_prepared_unit")
        out.append("draft_not_approved_budget")
    return out


def g3_submitters(tenant_id: str, c: dict[str, Any], run: dict[str, Any]) -> set[str]:
    man = store.q(
        "SELECT * FROM finance_budget_g2_manifest WHERE tenant_id=%s AND id=%s",
        (tenant_id, run["manifest_id"]),
        one=True,
    )
    out = set()
    for a in (man or {}).get("content", {}).get("accepted") or []:
        out.add(a["submitted_by"])
        rows = store.q(
            "SELECT created_by FROM finance_budget_revision WHERE tenant_id=%s AND submission_id=%s",
            (tenant_id, a["submission_id"]),
        )
        out |= {r["created_by"] for r in rows}
    return out


def g2_reviewers(man: dict[str, Any]) -> set[str]:
    return {a["reviewed_by"] for a in man["content"]["accepted"]} | {
        a["submitted_by"] for a in man["content"]["accepted"]
    }


def candidate(tenant_id: str, proc: dict[str, Any]) -> dict[str, Any]:
    """The gate candidate (§8.2/§8.3): at G2 the frozen completion manifest; after G2 passed, the G3 calculation run on
    exactly the accepted manifest. Empty hash when nothing is frozen (the gate's own controls then fail closed)."""
    c = cycle_for_process(tenant_id, proc["id"])
    empty = {"kind": "budget_cycle", "ref": None, "hash": "", "totals": {}, "facts": []}
    if not c:
        return {
            **empty,
            "facts": [
                {
                    "id": "none",
                    "label": "Budget cycle",
                    "value": "No budget cycle opened yet",
                }
            ],
        }
    if _gate_phase(tenant_id, c) == "G2":
        m = latest_manifest(tenant_id, c["id"])
        if not m:
            return {
                **empty,
                "ref": c["id"],
                "gate": "G2",
                "facts": [
                    {
                        "id": "none",
                        "label": "Completion manifest",
                        "value": "Not frozen yet",
                    }
                ],
            }
        mc = m["content"]
        facts = [
            {
                "id": "cycle",
                "label": "Budget cycle",
                "value": f"{c['id']} FY{c['fiscal_year']}",
            },
            {
                "id": "targets",
                "label": "Approved target set",
                "value": f"{c['target_package_id']} ({c['target_hash'][7:19]})",
            },
            {
                "id": "manifest",
                "label": "Completion manifest",
                "value": f"{m['id']} no. {m['manifest_no']}",
            },
            {"id": "accepted", "label": "Accepted units", "value": len(mc["accepted"])},
            {"id": "waived", "label": "Waived units", "value": len(mc["waived"])},
            {
                "id": "unresolved",
                "label": "Unresolved units",
                "value": len(mc["unresolved_bu_ids"]),
            },
        ]
        return {
            "kind": "budget_cycle",
            "gate": "G2",
            "ref": f"{c['id']}:{m['id']}",
            "manifest_id": m["id"],
            "hash": m["content_hash"],
            "fiscal_year": c["fiscal_year"],
            "currency": c["currency"],
            "target_hash": c["target_hash"],
            "totals": {"accepted": len(mc["accepted"]), "waived": len(mc["waived"])},
            "acknowledgements_required": acknowledgements_required(
                tenant_id, c, "G2", m, None
            ),
            "version": m["manifest_no"],
            "facts": facts,
        }
    r = g3_run(tenant_id, c["id"])
    if not r:
        return {
            **empty,
            "ref": c["id"],
            "gate": "G3",
            "facts": [
                {
                    "id": "none",
                    "label": "G3 calculation",
                    "value": "No calculation submitted on the accepted manifest",
                }
            ],
        }
    o = r["output"]
    facts = [
        {
            "id": "cycle",
            "label": "Budget cycle",
            "value": f"{c['id']} FY{c['fiscal_year']}",
        },
        {
            "id": "run",
            "label": "Calculation run",
            "value": f"{r['id']} ({o['status']})",
        },
        {"id": "manifest", "label": "G2 manifest", "value": r["manifest_hash"][7:19]},
        {"id": "revenue", "label": "Budget revenue", "value": o["pl"]["revenue"]},
        {"id": "ebitda", "label": "Budget EBITDA", "value": o["pl"]["ebitda"]},
        {
            "id": "statements",
            "label": "Balance sheet and cash flow",
            "value": o["three_statements"]["status"],
        },
    ] + [
        {"id": f"check.{x['id']}", "label": x["title"], "value": x["outcome"]}
        for x in r["checks"]
    ]
    return {
        "kind": "budget_cycle",
        "gate": "G3",
        "ref": f"{c['id']}:{r['id']}",
        "run_id": r["id"],
        "hash": r["candidate_hash"],
        "fiscal_year": c["fiscal_year"],
        "currency": c["currency"],
        "target_hash": c["target_hash"],
        "result_hash": r["result_hash"],
        "control_manifest_ref": r["id"],
        "totals": {"revenue": o["pl"]["revenue"], "ebitda": o["pl"]["ebitda"]},
        "acknowledgements_required": acknowledgements_required(
            tenant_id, c, "G3", None, r
        ),
        "version": r["run_no"],
        "facts": facts,
    }


def recheck_candidate(
    tenant_id: str, c: dict[str, Any], gate: str, cand: dict[str, Any]
) -> str | None:
    """Re-derive the candidate from the current rows: None when it still holds, else why it is stale (TOCTOU, BD-R32)."""
    if gate == "G2":
        if current_manifest(tenant_id, c)["candidate_hash"] != cand["hash"]:
            return "A submission, review or exception changed after the manifest was frozen: freeze a new manifest."
        return None
    man = accepted_manifest(tenant_id, c["id"])
    if not man:
        return "G2 has not accepted the submissions."
    ev = evaluate_run(tenant_id, c, man)
    if ev["candidate_hash"] != cand["hash"]:
        return "The accepted submissions, the targets or the policy changed after the calculation: run it again."
    return None


def decision_guard(
    tenant_id: str,
    user_id: str,
    proc: dict[str, Any],
    step: dict[str, Any],
    route: str,
    extras: dict[str, Any],
) -> None:
    """Work calls this before confirming a decision on a Budgeting & FP&A gate. For the budget G2/G3 approving routes:
    the exact candidate hash, still current, independence (§7.4, BD-066/083/084) and the acknowledgements."""
    g = step.get("gate") if isinstance(step.get("gate"), dict) else None
    if (
        not g
        or g.get("id") not in ("G2", "G3")
        or not ws_of_process(tenant_id, proc["id"])
    ):
        return
    if not flags.enabled():
        raise _err(
            503, "NOT_ENABLED", "Budget submissions are switched off: the gate waits."
        )
    r = next((x for x in step.get("routes") or [] if x.get("key") == route), {})
    if r.get("rework"):
        return  # sending back is always possible
    c = cycle_for_process(tenant_id, proc["id"])
    cand = candidate(tenant_id, proc)
    if not c or not cand.get("hash") or cand.get("gate") != g["id"]:
        raise _err(409, "NO_CANDIDATE", f"Nothing is frozen for {g['id']} yet.")
    exp = extras.get("expected_candidate_hash")
    if not exp:
        raise _err(
            428,
            "CANDIDATE_HASH_REQUIRED",
            "Decide on the exact candidate: confirm its hash.",
        )
    if exp != cand["hash"]:
        raise _err(
            409,
            "STALE_CANDIDATE",
            "The candidate changed since you opened it: review the new one.",
            expected=exp,
            current=cand["hash"],
        )
    why = recheck_candidate(tenant_id, c, g["id"], cand)
    if why:
        raise _err(409, "STALE_CANDIDATE", why)
    if g["id"] == "G2":
        man = latest_manifest(tenant_id, c["id"])
        if user_id in g2_reviewers(man) or user_id in {
            s_["owner_id"] for s_ in _subs(tenant_id, c["id"])
        }:
            raise _err(
                403,
                "SEGREGATION_OF_DUTIES",
                "You reviewed, submitted or own a submission in this manifest: someone else decides G2.",
            )
    else:
        run = g3_run(tenant_id, c["id"])
        man = accepted_manifest(tenant_id, c["id"])
        g2 = gate_row(tenant_id, c["id"], "G2")
        if user_id in {a["reviewed_by"] for a in man["content"]["accepted"]} or (
            g2 and g2["decider"] == user_id
        ):
            raise _err(
                403,
                "SEGREGATION_OF_DUTIES",
                "You reviewed submissions or decided G2: an independent controller confirms G3.",
            )
        if run["hard_failures"]:
            raise _err(
                422,
                "HARD_CONTROL_FAILED",
                "Hard controls fail: G3 cannot be confirmed.",
                hard_failures=run["hard_failures"],
            )
        if c["content"]["policy"].get(
            "g3_strict_independence"
        ) and user_id in g3_submitters(tenant_id, c, run):
            raise _err(
                403,
                "SEGREGATION_OF_DUTIES",
                "You submitted a business unit's budget in this candidate: under the "
                "published independence policy someone else confirms G3.",
            )
    need = (
        acknowledgements_required(
            tenant_id, c, "G2", latest_manifest(tenant_id, c["id"]), None
        )
        if g["id"] == "G2"
        else acknowledgements_required(
            tenant_id, c, "G3", None, g3_run(tenant_id, c["id"]), user_id
        )
    )
    acks = set(extras.get("acknowledgements") or [])
    missing = [a for a in need if a not in acks]
    if missing:
        raise _err(
            422,
            "QUALIFICATIONS_NOT_ACKNOWLEDGED",
            "Acknowledge the candidate's qualifications before deciding.",
            missing=missing,
            labels={m: ACKS.get(m, m) for m in missing},
        )


def on_gate_passed(
    cur: Any,
    tenant_id: str,
    proc: dict[str, Any],
    gate_id: str,
    review_id: str | None,
    decider: str,
) -> None:
    """G2/G3 passed its post-gate review: record exactly the decided candidate (G2_ACCEPTED / RECONCILED_DRAFT) in the
    review's transaction (idempotent). G3 also records the handoff reference toward the G4 challenge (§8.6)."""
    if gate_id not in ("G2", "G3"):
        return
    rv = (
        cur.execute(
            "SELECT decision_id, candidate_hash FROM gate_review WHERE tenant_id=%s AND id=%s",
            (tenant_id, review_id),
        ).fetchone()
        if review_id
        else None
    )
    if not rv:
        raise RuntimeError(
            f"{gate_id} passed without a review record: nothing is recorded."
        )
    c = cur.execute(
        "SELECT * FROM finance_budget_cycle WHERE tenant_id=%s AND process_id=%s",
        (tenant_id, proc["id"]),
    ).fetchone()
    if not c:
        raise RuntimeError("No budget cycle for this process.")
    if gate_id == "G2":
        ref = cur.execute(
            "SELECT id FROM finance_budget_g2_manifest WHERE tenant_id=%s AND cycle_id=%s AND content_hash=%s ORDER BY manifest_no DESC LIMIT 1",
            (tenant_id, c["id"], rv["candidate_hash"]),
        ).fetchone()
    else:
        ref = cur.execute(
            "SELECT id FROM finance_budget_run WHERE tenant_id=%s AND cycle_id=%s AND candidate_hash=%s AND submitted ORDER BY run_no DESC LIMIT 1",
            (tenant_id, c["id"], rv["candidate_hash"]),
        ).fetchone()
    if not ref:
        raise RuntimeError(
            f"The {gate_id} candidate decided on was not found: nothing is recorded."
        )
    if cur.execute(
        "SELECT 1 FROM finance_budget_gate WHERE tenant_id=%s AND cycle_id=%s AND gate_id=%s AND candidate_hash=%s",
        (tenant_id, c["id"], gate_id, rv["candidate_hash"]),
    ).fetchone():
        return
    man = cur.execute(
        "SELECT manifest_hash FROM decision_evidence_manifest WHERE tenant_id=%s AND decision_record_id=%s",
        (tenant_id, rv["decision_id"]),
    ).fetchone()
    kind = "G2_ACCEPTED" if gate_id == "G2" else "RECONCILED_DRAFT"
    payload: dict[str, Any] = {
        "cycle": c["id"],
        "gate": gate_id,
        "candidate_hash": rv["candidate_hash"],
        "ref": ref["id"],
        "decided_by": decider,
        "gate_review": review_id,
        "decision_manifest_hash": (man or {}).get("manifest_hash"),
        "project": c["project_id"],
        "is_approved_budget": False,
        "is_published_budget": False,
    }
    if gate_id == "G3":
        run = cur.execute(
            "SELECT * FROM finance_budget_run WHERE tenant_id=%s AND id=%s",
            (tenant_id, ref["id"]),
        ).fetchone()
        payload["reconciled_budget_draft_ref"] = {
            "targetset_hash": c["target_hash"],
            "g2_manifest_hash": run["manifest_hash"],
            "budget_candidate_hash": run["candidate_hash"],
            "finance_result_hash": run["result_hash"],
            "control_receipts": run["id"],
            "g3_decision_id": rv["decision_id"],
            "open_business_gap_refs": sorted(
                {
                    r["bu_id"]
                    for r in run["output"]["reconciliation"]
                    if r["status"] in ("BELOW", "ABOVE")
                }
            ),
            "next": "G4 challenge & revise (later process); the budget is not approved or published.",
        }
    ev = store.event(
        cur,
        tenant_id,
        "finance.budget.g2_accepted"
        if gate_id == "G2"
        else "finance.budget.reconciled_draft",
        actor_type="system",
        actor_id=ORIGIN,
        correlation_id=f"budget:{c['id']}",
        origin_service=ORIGIN,
        process_id=proc["id"],
        decision_id=rv["decision_id"],
        after_state=kind,
        payload=payload,
        idempotency_key=f"budget_gate:{c['id']}:{gate_id}:{rv['candidate_hash']}",
    )
    gid = store.next_id(cur, tenant_id, "finance_budget_gate", "bg")
    cur.execute(
        "INSERT INTO finance_budget_gate (tenant_id, id, cycle_id, gate_id, kind, candidate_hash, ref_id, work_decision_id, "
        "gate_review_id, decision_manifest_hash, decider, event_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            tenant_id,
            gid,
            c["id"],
            gate_id,
            kind,
            rv["candidate_hash"],
            ref["id"],
            rv["decision_id"],
            review_id,
            (man or {}).get("manifest_hash"),
            decider,
            ev["id"],
        ),
    )


# ----------------------------------------------------------------------------------------------- views


def _unit_public(
    c: dict[str, Any],
    st: dict[str, Any],
    names: dict[str, str],
    accounts: dict[str, Any],
    *,
    figures: bool = True,
) -> dict[str, Any]:
    unit = _unit_of(c, st["bu_id"])
    tg = c["content"]["unit_targets"].get(st["bu_id"]) or {}
    pol = c["content"]["policy"]
    gaps = [
        calc.gap_row(
            mid,
            None if tg.get(mid) is None else Decimal(str(tg[mid])),
            calc.metric_value(st["by_line"], mid),
            pol["materiality_gap_pct"],
        )
        for mid in calc.TARGET_METRICS
    ]
    return {
        "submission_id": st["submission_id"],
        "bu_id": st["bu_id"],
        "name": unit["name"],
        "owner_id": st["owner_id"],
        "owner_name": names.get(st["owner_id"], "a member"),
        "work_item_id": st["work_item_id"],
        "status": st["status"],
        "status_label": st["status_label"],
        "revision": st["revision_no"],
        "content_hash": st["content_hash"],
        "targets": tg if figures else None,
        "pl": st["pl"] if figures else None,
        "gaps": gaps if figures else [],
        "hard_failures": st["summary"]["hard_failures"],
        "last_review": (
            {
                "kind": st["last_review"]["kind"],
                "reason": st["last_review"]["reason"],
                "by_name": names.get(st["last_review"]["actor"], "a member"),
                "at": st["last_review"]["created_at"],
            }
            if st["last_review"]
            else None
        ),
        "exception": st["exception"],
    }


def cycle_view(tenant_id: str, user_id: str, cycle_id: str) -> dict[str, Any]:
    s, c = _group_cycle(tenant_id, user_id, cycle_id)
    names = _names(tenant_id)
    accounts = _accounts(tenant_id)
    sts = states(tenant_id, c)
    man_now = calc.manifest(c, sts, c["content"]["policy"]["hash"])
    frozen = latest_manifest(tenant_id, cycle_id)
    run = latest_run(tenant_id, cycle_id, submitted_only=False)
    status = cycle_status(tenant_id, c)
    exc = _exceptions(tenant_id, cycle_id)
    pol = c["content"]["policy"]
    g2 = gate_row(tenant_id, cycle_id, "G2")
    g3 = gate_row(tenant_id, cycle_id, "G3")
    counts: dict[str, int] = {}
    for x in sts:
        counts[x["status"]] = counts.get(x["status"], 0) + 1
    collect_item = _step_item(tenant_id, c["process_id"], "collect")
    calc_item = _step_item(tenant_id, c["process_id"], "calculate")

    def a(ok: bool, why: str | None) -> dict[str, Any]:
        return {"allowed": ok, "why": None if ok else why}

    return {
        "cycle_id": c["id"],
        "project_id": c["project_id"],
        "process_id": c["process_id"],
        "fiscal_year": c["fiscal_year"],
        "currency": c["currency"],
        "calendar": c["content"]["calendar"],
        "scope": c["content"]["scope"],
        "target_ref": c["content"]["target_ref"],
        "baseline_ref": c["content"]["baseline_ref"],
        "policy": pol,
        "cycle_hash": c["content_hash"],
        "status": status,
        "status_label": CYCLE_LABELS[status],
        "counts": counts,
        "units": [_unit_public(c, x, names, accounts) for x in sts],
        "manifest": {
            "current": man_now,
            "frozen": (
                {
                    "id": frozen["id"],
                    "manifest_no": frozen["manifest_no"],
                    "hash": frozen["content_hash"],
                    "current": frozen["content_hash"] == man_now["candidate_hash"],
                }
                if frozen
                else None
            ),
        },
        "exceptions": [
            {
                "id": e["id"],
                "bu_id": e["bu_id"],
                "name": _unit_of(c, e["bu_id"])["name"],
                "reason_code": e["reason_code"],
                "reason_label": REASON_LABELS[e["reason_code"]],
                "detail": e["detail"],
                "proposed_by_name": names.get(e["proposed_by"], "a member"),
                "review_by": str(e["review_by"]),
                "decision": e.get("decision"),
                "decided_by_name": names.get(e["decided_by"])
                if e.get("decided_by")
                else None,
                "valid": _valid_waiver(e, pol),
                "waivable": e["reason_code"] in pol["waivable_reason_codes"],
                "exposure": e["exposure"],
                "can_decide": s.can(EXC_DECIDE)
                and e["proposed_by"] != user_id
                and not e.get("decision")
                and not g2,
            }
            for e in exc
        ],
        "run": (
            {
                "id": run["id"],
                "run_no": run["run_no"],
                "status": run["status"],
                "candidate_hash": run["candidate_hash"],
                "result_hash": run["result_hash"],
                "submitted": run["submitted"],
                "checks": run["checks"],
                "hard_failures": run["hard_failures"],
                "output": run["output"],
                "created_at": run["created_at"],
            }
            if run
            else None
        ),
        "gates": {
            "G2": (
                {
                    "decided_by_name": names.get(g2["decider"], "a member"),
                    "candidate_hash": g2["candidate_hash"],
                    "at": g2["created_at"],
                }
                if g2
                else None
            ),
            "G3": (
                {
                    "decided_by_name": names.get(g3["decider"], "a member"),
                    "candidate_hash": g3["candidate_hash"],
                    "at": g3["created_at"],
                }
                if g3
                else None
            ),
        },
        "actions": {
            "review": a(
                s.can(REVIEW) and not g2,
                "Reviewing needs the FP&A analyst role."
                if not s.can(REVIEW)
                else "G2 accepted the submissions.",
            ),
            "propose_exception": a(
                s.can(EXC_PROPOSE) and not g2,
                "Proposing an exception needs an FP&A role."
                if not s.can(EXC_PROPOSE)
                else "G2 accepted the submissions.",
            ),
            "prepare_g2": a(
                s.can(PREPARE)
                and not g2
                and man_now["status"] == "READY_FOR_G2"
                and bool(collect_item)
                and (collect_item or {}).get("human_owner_id") == user_id,
                "Preparing G2 needs the FP&A analyst role."
                if not s.can(PREPARE)
                else "G2 already accepted the submissions."
                if g2
                else "Every business unit must be accepted or validly waived first."
                if man_now["status"] != "READY_FOR_G2"
                else "The process is not at 'Collect and review'."
                if not collect_item
                else "Only the owner of 'Collect and review' prepares G2.",
            ),
            "calculate": a(
                s.can(PREPARE)
                and s.can(CALCULATE)
                and bool(g2)
                and not g3
                and bool(calc_item)
                and (calc_item or {}).get("human_owner_id") == user_id,
                "Running the calculation needs the FP&A analyst role."
                if not (s.can(PREPARE) and s.can(CALCULATE))
                else "G2 has not accepted the submissions yet."
                if not g2
                else "G3 already confirmed the reconciled draft."
                if g3
                else "The process is not at 'Calculate and reconcile'."
                if not calc_item
                else "Only the owner of 'Calculate and reconcile' runs it.",
            ),
        },
        "value_class": "RECONCILED_BUDGET_DRAFT"
        if g3
        else "SUBMISSION_ACCEPTED"
        if g2
        else "OWNER_SUBMITTED",
        "is_approved_budget": False,
        "is_published_budget": False,
    }


def _grid(
    c: dict[str, Any],
    sub: dict[str, Any],
    lines: dict[calc.Key, Decimal],
    accounts: dict[str, Any],
) -> list[dict[str, Any]]:
    unit = _unit_of(c, sub["bu_id"])
    periods = c["content"]["calendar"]["budget_periods"]
    keys = sorted({(cc, a) for cc, a, _p in lines})
    out = []
    for cc, a in keys:
        months = [calc.s(lines.get((cc, a, p))) for p in periods]
        given = [Decimal(m) for m in months if m is not None]
        out.append(
            {
                "cost_center_id": cc,
                "cost_center": unit["cc_names"].get(cc, cc),
                "account_id": a,
                "account": (accounts.get(a) or {}).get("account_name") or a,
                "line": calc.line_of(accounts.get(a)),
                "line_label": calc.LINE_LABELS.get(
                    calc.line_of(accounts.get(a)) or "", ""
                ),
                "months": months,
                "annual": calc.s(sum(given, calc.ZERO)) if given else None,
                "complete": len(given) == len(periods),
            }
        )
    return out


def submission_view(
    tenant_id: str, user_id: str, submission_id: str, revision_no: int | None = None
) -> dict[str, Any]:
    """The BU Budget Editor (§10.2): the unit's latest (or an exact) revision, its targets, grid, validation and actions.
    The owner sees their own unit only; no other unit's or group figure is in the answer."""
    s, c, sub, group = _unit_access(tenant_id, user_id, submission_id)
    names = _names(tenant_id)
    accounts = _accounts(tenant_id)
    st = sub_state(tenant_id, c, sub)
    rev = st["revision"]
    lines = st["lines"]
    if revision_no is not None and revision_no != st["revision_no"]:
        rev = store.q(
            "SELECT * FROM finance_budget_revision WHERE tenant_id=%s AND submission_id=%s AND revision_no=%s",
            (tenant_id, submission_id, revision_no),
            one=True,
        )
        if not rev:
            raise _err(404, "NOT_FOUND", "No such revision.")
        lines = _lines(rev)
    unit = _unit_of(c, sub["bu_id"])
    periods = c["content"]["calendar"]["budget_periods"]
    g2 = gate_row(tenant_id, c["id"], "G2")
    owner = sub["owner_id"] == user_id
    editable = (
        owner
        and s.can(EDIT)
        and not g2
        and st["status"] not in ("SUBMITTED", "ACCEPTED")
        and (revision_no in (None, st["revision_no"]))
    )

    def a(ok: bool, why: str | None) -> dict[str, Any]:
        return {"allowed": ok, "why": None if ok else why}

    revs = store.q(
        "SELECT id, revision_no, change_kind, reason, content_hash, created_by, created_at FROM finance_budget_revision "
        "WHERE tenant_id=%s AND submission_id=%s ORDER BY revision_no DESC",
        (tenant_id, submission_id),
    )
    rv_all = _reviews(tenant_id, [r["id"] for r in revs])
    reviewer_ok = (
        group
        and s.can(REVIEW)
        and not owner
        and user_id not in st["authors"]
        and user_id != st["submitted_by"]
        and not g2
    )
    return {
        "submission_id": submission_id,
        "cycle_id": c["id"],
        "project_id": c["project_id"],
        "fiscal_year": c["fiscal_year"],
        "currency": c["currency"],
        "bu_id": sub["bu_id"],
        "name": unit["name"],
        "owner_id": sub["owner_id"],
        "owner_name": names.get(sub["owner_id"], "a member"),
        "periods": [{"period": p, "label": calc.month_label(p)} for p in periods],
        "bridge_periods": c["content"]["calendar"]["bridge_periods"],
        "cost_centers": [
            {"cost_center_id": cc, "name": unit["cc_names"].get(cc, cc)}
            for cc in unit["cost_center_ids"]
        ],
        "accounts": _budget_accounts(tenant_id),
        "targets": c["content"]["unit_targets"].get(sub["bu_id"]),
        "target_ref": {
            k: c["content"]["target_ref"][k]
            for k in ("package_id", "revision_no", "content_hash")
        },
        "status": st["status"],
        "status_label": st["status_label"],
        "revision": (rev or {}).get("revision_no", 0),
        "latest_revision": st["revision_no"],
        "content_hash": (rev or {}).get("content_hash"),
        "line_set_hash": (rev or {}).get("line_set_hash"),
        "grid": _grid(c, sub, lines, accounts),
        "monthly": calc.monthly(lines, periods),
        "pl": calc.pl(calc.by_line(lines, accounts)),
        "checks": st["checks"],
        "summary": st["summary"],
        "gaps": _unit_public(c, st, names, accounts)["gaps"],
        "last_review": _unit_public(c, st, names, accounts)["last_review"],
        "exception": st["exception"],
        "history": [
            {
                "revision": r["revision_no"],
                "change_kind": r["change_kind"],
                "reason": r["reason"],
                "content_hash": r["content_hash"],
                "by_name": names.get(r["created_by"], "a member"),
                "at": r["created_at"],
                "reviews": [
                    {
                        "kind": x["kind"],
                        "reason": x["reason"],
                        "by_name": names.get(x["actor"], "a member"),
                        "at": x["created_at"],
                    }
                    for x in rv_all
                    if x["revision_id"] == r["id"]
                ],
            }
            for r in revs
        ],
        "actions": {
            "edit": a(
                editable,
                "Only the unit's budget owner edits an open revision."
                if not owner
                else "G2 accepted the submissions."
                if g2
                else f"The revision is {st['status_label'].lower()}.",
            ),
            "submit": a(
                editable and st["summary"]["ready"] and s.can(SUBMIT),
                "Complete every hard validation first."
                if editable
                else "Only the unit's budget owner submits an open revision.",
            ),
            "review": a(
                reviewer_ok and st["status"] == "SUBMITTED",
                "An independent FP&A reviewer decides on a submitted revision."
                if not reviewer_ok
                else "Nothing is submitted for review.",
            ),
            "return": a(
                reviewer_ok and st["status"] in ("SUBMITTED", "ACCEPTED"),
                "An independent FP&A reviewer returns a submitted or accepted revision.",
            ),
        },
        "value_class": {
            "ACCEPTED": "SUBMISSION_ACCEPTED",
            "SUBMITTED": "OWNER_SUBMITTED",
        }.get(st["status"], "OWNER_DRAFT"),
        "is_approved_budget": False,
    }


def project_view(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    """The Project Space card: the cycle (if any), the target-set gate and whether the reader may open the cycle."""
    s = scope(tenant_id, user_id)
    try:
        _p, ws, proc = _project(tenant_id, user_id, project_id)
    except HTTPException as exc:
        if exc.status_code == 422:
            return {"project_id": project_id, "applies": False}
        raise
    c = cycle_for_process(tenant_id, proc["id"])
    open_item = _step_item(tenant_id, proc["id"], "open")
    gate = target_gate(tenant_id, ws.get("fiscal_year"))
    out: dict[str, Any] = {
        "project_id": project_id,
        "applies": True,
        "fiscal_year": ws.get("fiscal_year"),
        "target_gate": gate,
        "cycle": None,
        "can_open": False,
        "why_not": None,
    }
    if c:
        if _covers_cycle(tenant_id, s, c):
            v = cycle_view(tenant_id, user_id, c["id"])
            out["cycle"] = {
                k: v[k]
                for k in (
                    "cycle_id",
                    "status",
                    "status_label",
                    "counts",
                    "fiscal_year",
                    "currency",
                    "target_ref",
                )
            }
            out["cycle"]["units"] = [
                {
                    k: u[k]
                    for k in ("bu_id", "name", "status", "status_label", "owner_name")
                }
                for u in v["units"]
            ]
        else:
            mine = store.q(
                "SELECT id, bu_id FROM finance_budget_submission WHERE tenant_id=%s AND cycle_id=%s AND owner_id=%s",
                (tenant_id, c["id"], user_id),
            )
            out["own_submissions"] = [
                {"submission_id": m["id"], "bu_id": m["bu_id"]} for m in mine
            ]
        return out
    can = s.can(PREPARE) and gate["ok"] and proc.get("status") == "running"
    out["can_open"] = can and bool(open_item)
    out["why_not"] = (
        None
        if out["can_open"]
        else "Opening the cycle needs the FP&A analyst role."
        if not s.can(PREPARE)
        else gate["message"]
        if not gate["ok"]
        else "The process is not at 'Open the budget cycle'."
    )
    return out


def task_view(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any]:
    """Which budget card a Task Cockpit item shows: a unit's editor, the cycle (open / collect / calculate), a G2/G3
    approval — or ``applies: false``."""
    require_enabled()
    it = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND id=%s",
        (tenant_id, item_id),
        one=True,
    )
    if not it:
        return {"applies": False}
    imp = it.get("impact") or {}
    if imp.get("budget_cycle") and imp.get("budget_unit"):
        sub = store.q(
            "SELECT id FROM finance_budget_submission WHERE tenant_id=%s AND work_item_id=%s",
            (tenant_id, item_id),
            one=True,
        )
        return {
            "applies": bool(sub),
            "kind": "submission",
            "submission_id": (sub or {}).get("id"),
        }
    if not it.get("process_id") or not ws_of_process(tenant_id, it["process_id"]):
        return {"applies": False}
    step = store.q(
        "SELECT step_key FROM process_step_instance WHERE tenant_id=%s AND id=%s",
        (tenant_id, it.get("step_instance_id")),
        one=True,
    )
    key = (step or {}).get("step_key")
    c = cycle_for_process(tenant_id, it["process_id"])
    if key in ("g2", "g3"):
        return {"applies": True, "kind": "approval", "gate": key.upper()}
    return {
        "applies": True,
        "kind": "cycle",
        "step": key,
        "project_id": it.get("project_id"),
        "cycle_id": (c or {}).get("id"),
    }


def approval_view(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any]:
    """The Task Cockpit G2/G3 card (§8.5): exact candidate and hash, four headline figures, controls, findings, the
    template's routes, the acknowledgements — and whether this person may decide."""
    require_enabled()
    it = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND id=%s",
        (tenant_id, item_id),
        one=True,
    )
    if (
        not it
        or it.get("type") != "approval"
        or not it.get("process_id")
        or not ws_of_process(tenant_id, it["process_id"])
    ):
        return {"applies": False}
    step = store.q(
        "SELECT * FROM process_step_instance WHERE tenant_id=%s AND id=%s",
        (tenant_id, it["step_instance_id"]),
        one=True,
    )
    if not step or step["step_key"] not in ("g2", "g3"):
        return {"applies": False}
    c = cycle_for_process(tenant_id, it["process_id"])
    if not c:
        return {
            "applies": True,
            "gate": step["step_key"].upper(),
            "note": "No budget cycle is open yet.",
            "can_decide": False,
        }
    _s, c = _group_cycle(tenant_id, user_id, c["id"])
    from auto_ontology.server.work import gates, runtime  # noqa: PLC0415

    proc = _proc_row(tenant_id, it["process_id"])
    gate = step["step_key"].upper()
    cand = candidate(tenant_id, proc)
    tv = runtime.version(tenant_id, proc["template_version_id"])
    sdef = next(
        (x for x in tv["definition"]["steps"] if x["key"] == step["step_key"]), {}
    )
    controls = []
    gates.load_providers()
    for name in (sdef.get("gate") or {}).get("controls") or []:
        chk = gates.REGISTRY.get(name)
        if not chk:
            continue
        try:
            res = chk.run(gates.Ctx(tenant_id, proc, it, candidate=cand), {})
            controls.append(
                {"id": name, "title": chk.label, "passed": res.ok, "detail": res.detail}
            )
        except Exception:  # noqa: BLE001
            controls.append(
                {
                    "id": name,
                    "title": chk.label,
                    "passed": False,
                    "detail": "Could not be run.",
                }
            )
    controls = [
        x
        for x in controls
        if x["id"] not in ("bs_g2_decider_independent", "bs_g3_controller_independent")
    ]
    hard_block = [x for x in controls if not x["passed"]]
    cv = cycle_view(tenant_id, user_id, c["id"])
    if gate == "G2":
        man = cv["manifest"]["current"]
        heads = [
            {
                "label": "Business units expected",
                "value": len(man["expected_bu_ids"]),
                "format": "count",
            },
            {"label": "Accepted", "value": len(man["accepted"]), "format": "count"},
            {"label": "Waived", "value": len(man["waived"]), "format": "count"},
            {
                "label": "Unresolved",
                "value": len(man["unresolved_bu_ids"]),
                "format": "count",
            },
        ]
        findings = [
            {
                "id": f"gap.{u['bu_id']}.{g['metric_id']}",
                "detail": f"{u['name']} · {g['label']}: {g['gap_pct']}% {'above' if g['status'] == 'ABOVE' else 'below'} the approved target.",
            }
            for u in cv["units"]
            for g in u["gaps"]
            if g["status"] in ("ABOVE", "BELOW")
        ][:5]
        findings += [
            {
                "id": f"waiver.{w['bu_id']}",
                "detail": f"{_unit_of(c, w['bu_id'])['name']} waived ({REASON_LABELS[w['reason_code']]}): its targets are not covered by a submission.",
            }
            for w in man["waived"]
        ]
    else:
        run = cv["run"] or {}
        o = run.get("output") or {}
        cmp_ = o.get("comparison") or {}
        heads = [
            {
                "label": "Budget revenue",
                "value": (o.get("pl") or {}).get("revenue"),
                "format": "money",
            },
            {
                "label": "Budget EBITDA",
                "value": (o.get("pl") or {}).get("ebitda"),
                "format": "money",
            },
            {
                "label": "EBITDA gap to target (submitted units)",
                "value": (cmp_.get("EBITDA_FY") or {}).get("submitted_scope_gap"),
                "format": "money",
            },
            {
                "label": "Target without a submission (EBITDA)",
                "value": (cmp_.get("EBITDA_FY") or {}).get("target_without_submission"),
                "format": "money",
            },
        ]
        findings = [
            {"id": x["id"], "detail": x["detail"]}
            for x in run.get("checks") or []
            if x["outcome"] != "PASS"
        ][:5]
    routes = [
        {
            "key": r["key"],
            "title": r.get("title") or r["key"],
            "rework": bool(r.get("rework")),
        }
        for r in sdef.get("routes") or []
    ]
    need = cand.get("acknowledgements_required") or []
    if gate == "G3" and user_id and cv["run"]:
        need = acknowledgements_required(
            tenant_id, c, "G3", None, g3_run(tenant_id, c["id"]), user_id
        )
    can = it["state"] == "AWAITING_APPROVAL" and it.get("human_owner_id") == user_id
    return {
        "applies": True,
        "gate": gate,
        "title": f"{gate} · "
        + (
            "Accept the business unit submissions"
            if gate == "G2"
            else "Confirm the reconciled draft"
        ),
        "cycle": {
            k: cv[k]
            for k in (
                "cycle_id",
                "fiscal_year",
                "currency",
                "status",
                "status_label",
                "target_ref",
            )
        },
        "candidate": {k: cand.get(k) for k in ("ref", "hash", "version", "gate")},
        "expected_candidate_hash": cand.get("hash"),
        "headline": heads,
        "controls": controls,
        "hard_blockers": hard_block,
        "findings": findings,
        "acknowledgements": [{"key": k, "label": ACKS[k]} for k in need],
        "allowed_options": routes,
        "recommendation": None,
        "units": [
            {k: u[k] for k in ("bu_id", "name", "status", "status_label", "gaps")}
            for u in cv["units"]
        ],
        "run": cv["run"] if gate == "G3" else None,
        "work_item_version": it["version"],
        "can_decide": can,
        "why_not": None
        if can
        else "Only the step's owner decides it while it awaits approval.",
        "next_if_approved": (
            "The post-gate review re-checks exactly this manifest; then the analyst runs the G3 calculation."
            if gate == "G2"
            else "The post-gate review re-checks exactly this run; the result is a reconciled draft for the challenge round — "
            "not an approved or published budget."
        ),
        "is_approved_budget": False,
    }


def reconciliation(tenant_id: str, user_id: str, cycle_id: str) -> dict[str, Any]:
    """Target vs submitted per unit (live from the latest revisions; accepted and waived kept apart) and the latest
    G3 run's reconciliation when there is one."""
    _s, c = _group_cycle(tenant_id, user_id, cycle_id)
    names = _names(tenant_id)
    accounts = _accounts(tenant_id)
    rows = []
    for x in states(tenant_id, c):
        u = _unit_public(c, x, names, accounts)
        for g in u["gaps"]:
            rows.append(
                {
                    **g,
                    "bu_id": u["bu_id"],
                    "name": u["name"],
                    "status_of_unit": x["status"],
                }
            )
    run = latest_run(tenant_id, cycle_id)
    return {
        "cycle_id": cycle_id,
        "currency": c["currency"],
        "live": rows,
        "run": (
            {
                "id": run["id"],
                "reconciliation": run["output"]["reconciliation"],
                "comparison": run["output"]["comparison"],
            }
            if run
            else None
        ),
        "note": "A unit without a submission has no gap (not zero); waived units stay outside the submitted total.",
    }


def audit(tenant_id: str, user_id: str, cycle_id: str) -> dict[str, Any]:
    _s, c = _group_cycle(tenant_id, user_id, cycle_id)
    names = _names(tenant_id)
    rows = store.q(
        "SELECT id, event_type, actor_id, actor_type, occurred_at, before_state, after_state, reason, payload FROM work_event "
        "WHERE tenant_id=%s AND correlation_id=%s ORDER BY id",
        (tenant_id, f"budget:{cycle_id}"),
    )
    return {
        "cycle_id": cycle_id,
        "events": [
            {
                **r,
                "actor_name": names.get(
                    r["actor_id"],
                    "the system" if r["actor_type"] == "system" else "a member",
                ),
            }
            for r in rows
        ],
    }


def project_status(tenant_id: str, project_id: str) -> str | None:
    try:
        store.ensure()
        c = _cycle_for_project(tenant_id, project_id)
    except Exception:  # noqa: BLE001 — a missing store is an absent artifact, never an error page
        return None
    if not c:
        return None
    return cycle_status(tenant_id, c).lower()


def reconciled_hash(tenant_id: str, project_id: str) -> str | None:
    c = _cycle_for_project(tenant_id, project_id)
    g = gate_row(tenant_id, c["id"], "G3") if c else None
    return g["candidate_hash"] if g else None


def project_references(tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    """Project Space → Artifacts & evidence: the cycle, its manifests and runs as references (no figures)."""
    try:
        store.ensure()
        c = _cycle_for_project(tenant_id, project_id)
    except Exception:  # noqa: BLE001
        log.warning("budget references unreadable for %s", tenant_id, exc_info=True)
        return []
    if not c:
        return []
    out = [
        {
            "type": "budget_cycle",
            "id": c["id"],
            "title": f"Budget cycle FY{c['fiscal_year']}",
            "status": cycle_status(tenant_id, c).lower(),
            "hash": c["content_hash"],
            "detail": f"On the approved target set {c['target_package_id']} ({c['target_hash'][7:19]}).",
        }
    ]
    for m in store.q(
        "SELECT id, manifest_no, content_hash, created_at FROM finance_budget_g2_manifest WHERE tenant_id=%s AND cycle_id=%s ORDER BY manifest_no DESC",
        (tenant_id, c["id"]),
    )[:5]:
        out.append(
            {
                "type": "budget_g2_manifest",
                "id": m["id"],
                "title": f"G2 completion manifest no. {m['manifest_no']}",
                "hash": m["content_hash"],
                "at": m["created_at"],
            }
        )
    for r in store.q(
        "SELECT id, run_no, status, candidate_hash, created_at FROM finance_budget_run WHERE tenant_id=%s AND cycle_id=%s ORDER BY run_no DESC",
        (tenant_id, c["id"]),
    )[:5]:
        out.append(
            {
                "type": "budget_run",
                "id": r["id"],
                "title": f"G3 calculation run no. {r['run_no']}",
                "status": r["status"].lower(),
                "hash": r["candidate_hash"],
                "at": r["created_at"],
            }
        )
    return out


def latest_cycle(tenant_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM finance_budget_cycle WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1",
        (tenant_id,),
        one=True,
    )


def latest_for_reader(tenant_id: str, user_id: str) -> dict[str, Any]:
    """The organisation's latest cycle for the widget pop-up, if the reader may see it (no existence disclosure)."""
    s = scope(tenant_id, user_id)
    c = latest_cycle(tenant_id)
    if not c or not _covers_cycle(tenant_id, s, c):
        return {"cycle_id": None}
    return {"cycle_id": c["id"], "project_id": c["project_id"]}
