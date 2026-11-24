"""Target Processing (Step 06 §3, §6–§9, §12): the governed target package of a "Set financial targets" project.

One package per project and fiscal year; every change an immutable revision with its canonical content hash (§7.4);
every figure a person proposed or the engines computed, never a model. The package is bound to:

* the project's **accepted** Financial Baseline (Step 05 ``baseline.service.require_accepted``; pinned by id and content
  hash, recorded as a usage). A YTD-only baseline is a disclosed qualification, never a full year (TP-007/008);
* the Work process of the 3-step template ``pp_targets_fy``: the analyst submits the exact revision (it is frozen and
  the "Define financial targets" step is submitted in Work); G1 (Head of FP&A) decides on exactly that content hash —
  the gate candidate — and the post-gate review re-checks it; only a passed G1 marks it
  ``APPROVED_FOR_BUDGET_SUBMISSIONS`` (``on_g1_passed``). Nothing here approves a budget.

Authority: the organisation and person from the signed request; ``fpa:target:prepare`` to change a package; reading
needs ``fpa:read`` and an FP&A scope covering every entity of the package (a BU-only scope sees no group figure,
TP-047). Concurrency: ``expected_revision`` on every write (409 ``STALE_REVISION``); idempotency keys (same key, same
body → the first answer; same key, other body → 409). Ledger: hash-chained ``work_event`` with
``origin_service = finance_targets`` and ``payload.project``.
"""

from __future__ import annotations

import copy
import logging
import time
from decimal import Decimal
from typing import Any, Callable

import psycopg
from fastapi import HTTPException

from auto_ontology.server.fpa import data, plans
from auto_ontology.server.fpa import scope as sc

from . import calc, definitions as defs, flags, store

log = logging.getLogger(__name__)

ORIGIN = "finance_targets"
SCHEMA = "ff.targets.revision.v1"
PREPARE = "fpa:target:prepare"
STATUS_LABELS = {
    "DRAFT": "Draft targets · not approved",
    "CALCULATED": "Calculated · controls fail",
    "READY_FOR_REVIEW": "Ready to submit to G1",
    "SUBMITTED_TO_G1": "With the Head of FP&A (G1)",
    "RETURNED_FOR_REWORK": "Sent back for rework",
    "APPROVED_FOR_BUDGET_SUBMISSIONS": "Approved for budget submissions",
    "SUPERSEDED": "Superseded by a later revision",
    "STALE": "Baseline changed · rebase needed",
}
FIN_LABELS = {
    "FINANCIALLY_VERIFIED": "Financially verified",
    "NOT_FULLY_MODELLED": "Not financially validated",
    "SIMULATION_UNAVAILABLE": "Simulation unavailable · not evaluated",
}
ACKS = {
    "ytd_only_baseline": "The FY baseline is year to date only: the open months have no released outlook and no "
    "full-year figure is formed.",
    "not_financially_validated": "The targets are not financially validated (three statements not fully modelled for "
    "the fiscal year).",
    "group_is_sum_of_entities": "Group targets are a management roll-up of the legal entities (no certified "
    "consolidation eliminations).",
}
_refs_memo: dict[tuple[str, str, int], tuple[float, dict[str, Any]]] = {}
_TTL = 20.0



def _count(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")

def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def require_enabled() -> None:
    if not flags.enabled():
        raise _err(
            503,
            "NOT_ENABLED",
            "Target setting is switched off (FF_TARGETS_V1=0). Nothing was changed.",
        )


def clear_memo() -> None:
    _refs_memo.clear()


# ----------------------------------------------------------------------------------------------- access


def scope(tenant_id: str, user_id: str, perm: str = "fpa:read") -> sc.Scope:
    require_enabled()
    return sc.require(tenant_id, user_id, perm)


def _visible_entities(tenant_id: str, s: sc.Scope) -> set[str]:
    h = data.hierarchy(tenant_id)
    if s.all:
        return set(h["entities"])
    return set(s.allowed_entities(h))


def _names(tenant_id: str) -> dict[str, str]:
    from auto_ontology.server.work import items  # noqa: PLC0415

    try:
        return {u: (p.get("name") or u) for u, p in items.people(tenant_id).items()}
    except Exception:  # noqa: BLE001 — a missing directory shows "a member", never an error
        return {}


def _project(
    tenant_id: str, user_id: str, project_id: str
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """The project (visible to the reader), its target workspace and its process — else 404/422."""
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    p, procs = ps._visible(tenant_id, user_id, project_id)  # noqa: SLF001
    ws = workspace_of(tenant_id, project_id)
    if not ws:
        raise _err(
            422,
            "NOT_A_TARGET_PROJECT",
            "This project was not started from the 'Set financial targets' process: it has no target package.",
        )
    proc = next((r for r in procs if r["id"] == ws["process_id"]), None)
    if not proc:
        raise _err(
            422,
            "NOT_A_TARGET_PROJECT",
            "The project's target-setting process was not found.",
        )
    return p, ws, proc


def workspace_of(tenant_id: str, project_id: str) -> dict[str, Any] | None:
    for w in store.q(
        "SELECT * FROM fpa_workspace WHERE tenant_id=%s AND project_id=%s ORDER BY created_at DESC",
        (tenant_id, project_id),
    ):
        if (w.get("artifact") or {}).get("kind") == "target_package":
            return w
    return None


def _ws_of_process(tenant_id: str, process_id: str) -> dict[str, Any] | None:
    w = store.q(
        "SELECT * FROM fpa_workspace WHERE tenant_id=%s AND process_id=%s",
        (tenant_id, process_id),
        one=True,
    )
    return (
        w if w and (w.get("artifact") or {}).get("kind") == "target_package" else None
    )


def _package_row(tenant_id: str, package_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND id=%s",
        (tenant_id, package_id),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such target package.")
    return r


def _readable(
    tenant_id: str, user_id: str, package_id: str, perm: str = "fpa:read"
) -> tuple[sc.Scope, dict[str, Any]]:
    """The package, if the reader may see its project and every entity in it (403 without any figure otherwise)."""
    s = scope(tenant_id, user_id, perm)
    pkg = _package_row(tenant_id, package_id)
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    ps._visible(tenant_id, user_id, pkg["project_id"])  # noqa: SLF001
    ents = set(
        (_latest(tenant_id, package_id)["content"].get("scope") or {}).get("entity_ids")
        or []
    )
    if not ents <= _visible_entities(tenant_id, s):
        raise _err(
            403,
            "SCOPE_GRANULARITY" if not s.entities and not s.all else "ACCESS_DENIED",
            "This target package covers entities outside your FP&A scope: no group figure is shown.",
        )
    return s, pkg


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
        "SELECT * FROM fpa_target_request WHERE tenant_id=%s AND idempotency_key=%s",
        (tenant_id, key),
        one=True,
    )
    if not r:
        return None
    if r["operation"] != op or r["request_hash"] != request_hash:
        raise _err(
            409,
            "IDEMPOTENCY_KEY_REUSED",
            "This idempotency key was used for a different request: nothing was "
            "written.",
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
        "INSERT INTO fpa_target_request (tenant_id, idempotency_key, request_hash, operation, actor, response) "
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
            409,
            "STALE_REVISION",
            "Someone saved this package a moment ago: reload it first.",
        ) from None


def _calc(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except calc.CalcError as exc:
        raise _err(422, exc.code, exc.message, **exc.extra) from exc


# ----------------------------------------------------------------------------------------------- the references


def _eligible(tenant_id: str, entity_ids: list[str]) -> list[dict[str, Any]]:
    """The business units the package may allocate to: every unit of the package's entities (server-derived)."""
    h = data.hierarchy(tenant_id)
    ents = set(entity_ids)
    return [
        {"bu_id": b, "entity_id": v.get("entity_id"), "name": v.get("bu_name") or b}
        for b, v in sorted(h["bus"].items())
        if v.get("entity_id") in ents
    ]


def _baseline_row(tenant_id: str, baseline_id: str) -> dict[str, Any]:
    from auto_ontology.server.baseline import service as bsv  # noqa: PLC0415

    return bsv._row(tenant_id, baseline_id)  # noqa: SLF001


def _metric_lines(metric_id: str) -> tuple[str, ...]:
    return defs.CATALOG[metric_id]["budget_lines"]


def _present(
    metric_id: str, lines: dict[str, Decimal], *, closed_ledger: bool = False
) -> Decimal | None:
    """A metric's value in its presentation sign from P&L line sums (OPEX positive spend); None if a line is absent —
    unless ``closed_ledger``: a unit with postings in every closed month read, but none on a line, has a zero on it
    (source-attested by the complete closed ledger, not a filled gap)."""
    need = _metric_lines(metric_id)
    if not need or (not closed_ledger and any(ln not in lines for ln in need)):
        return None
    v = sum((lines.get(ln, Decimal(0)) for ln in need), Decimal(0))
    return -v if defs.CATALOG[metric_id]["sign"] < 0 else v


def references(tenant_id: str, content: dict[str, Any]) -> dict[str, Any]:
    """The comparison values (group, per metric) and the per-unit YTD actuals (allocation shares), from the pinned
    baseline package and the approved prior-year budget — read, never copied into a ledger; cached briefly."""
    bref = content["baseline_ref"]
    fy = content["fiscal_year"]
    key = (tenant_id, bref["id"], fy)
    hit = _refs_memo.get(key)
    if hit and time.monotonic() - hit[0] < _TTL:
        return hit[1]
    b = _baseline_row(tenant_id, bref["id"])
    ents = set(content["scope"]["entity_ids"])
    k = {x["kpi"]: x for x in b["results"]["kpis"]}
    pos = {x["kpi"]: x for x in b["results"].get("positions") or []}
    ytd_periods = set(b["periods"].get("current_ytd") or [])
    by_bu: dict[str, dict[str, Decimal]] = {}
    for r in data.read(tenant_id, "pl_actual"):
        if r["period"] in ytd_periods and r["entity_id"] in ents and r.get("bu_id"):
            d = by_bu.setdefault(r["bu_id"], {})
            d[r["line"]] = d.get(r["line"], Decimal(0)) + Decimal(str(r["amount"]))
    budget = plans.budget_for_year(tenant_id, fy - 1, ("approved", "published"))
    bud_lines: dict[str, Decimal] = {}
    if budget:
        for r in plans.lines(tenant_id, budget["id"]):
            if r["entity_id"] in ents:
                bud_lines[r["line"]] = bud_lines.get(r["line"], Decimal(0)) + Decimal(
                    str(r["amount"])
                )
    legacy = plans.budget_for_year(tenant_id, fy, ("draft", "submitted"))
    legacy_t: dict[str, dict[str, Decimal]] = {}
    if legacy:
        for t in store.q(
            "SELECT bu_id, line, amount FROM fpa_target WHERE tenant_id=%s AND plan_id=%s",
            (tenant_id, legacy["id"]),
        ):
            legacy_t.setdefault(t["line"], {})[t["bu_id"]] = Decimal(str(t["amount"]))

    def kv(name: str, field: str = "value") -> Decimal | None:
        x = k.get(name) or {}
        return calc.dec(x.get(field))

    out: dict[str, Any] = {
        "fiscal_year": fy,
        "missing_periods": (b["outlook"] or {}).get("missing_periods") or [],
        "ytd_window": calc.month_label(min(ytd_periods))
        + " – "
        + calc.month_label(max(ytd_periods))
        if ytd_periods
        else None,
        "cutoff_label": calc.month_label(b["cutoff"]),
        "metrics": {},
        "bu_ytd": {},
        "budget_ref": {
            "id": budget["id"],
            "name": budget.get("name"),
            "status": budget["status"],
        }
        if budget
        else None,
        "legacy_ref": {
            "id": legacy["id"],
            "name": legacy.get("name"),
            "status": legacy["status"],
        }
        if legacy
        else None,
    }
    for mid, m in defs.CATALOG.items():
        if m["aggregation"] == "SUM_FLOW":
            kpi = m.get("baseline_kpi")
            out["metrics"][mid] = {
                "budget_fy": _present(mid, bud_lines) if budget else None,
                "budget_note": f"{budget.get('name') or budget['id']}"
                if budget
                else f"No approved FY{fy - 1} budget exists.",
                "prior_fy": kv(kpi, "prior_fy") if kpi else None,
                "prior_fy_note": "From the accepted baseline (all twelve months closed)."
                if kpi and kv(kpi, "prior_fy") is not None
                else "Not every month of the prior year is closed.",
                "ytd": kv(kpi) if kpi else None,
                "legacy_draft": (
                    sum(legacy_t.get("ebitda", {}).values(), Decimal(0))
                    if mid == "EBITDA_FY" and legacy_t.get("ebitda")
                    else sum(legacy_t.get("revenue", {}).values(), Decimal(0))
                    if mid == "REV_FY" and legacy_t.get("revenue")
                    else None
                ),
                "legacy_by_bu": {
                    b2: calc.s(v)
                    for b2, v in (
                        legacy_t.get(
                            "ebitda"
                            if mid == "EBITDA_FY"
                            else "revenue"
                            if mid == "REV_FY"
                            else "-"
                        )
                        or {}
                    ).items()
                },
            }
            out["bu_ytd"][mid] = (
                {
                    bu: _present(mid, lines, closed_ledger=True)
                    for bu, lines in by_bu.items()
                }
                if m.get("budget_lines")
                else {}
            )
        elif m["aggregation"] == "LAST_STOCK":
            cash = pos.get("cash") or {}
            out["metrics"][mid] = {"cash_cutoff": calc.dec(cash.get("value"))}
    _refs_memo[key] = (time.monotonic(), out)
    return out


def comparisons(tenant_id: str, content: dict[str, Any]) -> list[dict[str, Any]]:
    refs = references(tenant_id, content)
    out = []
    for t in content.get("targets") or []:
        mid = t["metric_id"]
        r = {
            **refs["metrics"].get(mid, {}),
            "fiscal_year": refs["fiscal_year"],
            "missing_periods": refs["missing_periods"],
            "ytd_window": refs["ytd_window"],
            "cutoff_label": refs["cutoff_label"],
        }
        out.append(
            {
                "metric_id": mid,
                "label": defs.label(mid, content["fiscal_year"]),
                "value": t.get("value"),
                "rows": calc.comparisons(mid, calc.dec(t.get("value")), r),
            }
        )
    return out


# ----------------------------------------------------------------------------------------------- content


def _target_row(mid: str, fy: int, ccy: str) -> dict[str, Any]:
    m = defs.CATALOG[mid]
    return {
        "metric_id": mid,
        "scope_kind": "GROUP",
        "entity_id": None,
        "bu_id": None,
        "period_key": f"FY{fy}" if m["basis"] != "closing_stock" else f"{fy}-12",
        "value": None,
        "value_status": "MISSING",
        "unit": m["unit"],
        "currency": ccy if m["unit"] == "currency_units" else None,
        "basis": m["basis"],
        "aggregation": m["aggregation"],
        "value_class": "PROPOSED_TARGET",
        "rationale": None,
        "zero_attested": None,
    }


def _conditions(content: dict[str, Any]) -> list[str]:
    out = []
    bref = content.get("baseline_ref") or {}
    if bref.get("use_class") == "YTD_ONLY":
        out.append(
            "FY baseline is year to date only ("
            + str(bref.get("covered_label") or "closed months")
            + "); "
            + (
                ", ".join(
                    calc.month_label(p)
                    for p in bref.get("missing_outlook_periods") or []
                )
                or "open months"
            )
            + " have no released outlook and are never filled."
        )
    if (content.get("calendar") or {}).get("bridge_periods"):
        out.append(
            "The bridge months "
            + ", ".join(
                calc.month_label(p) for p in content["calendar"]["bridge_periods"]
            )
            + " are listed, not modelled: the opening position of the fiscal year is not projected."
        )
    out.append(
        "Group targets are a management roll-up of the legal entities (no certified eliminations)."
    )
    if any(
        a.get("method") in ("MANUAL_WEIGHTS", "MANUAL_AMOUNTS", "EQUAL")
        for a in (content.get("allocations") or {}).values()
    ):
        out.append(
            "Some allocations are a management choice (manual or equal): the Head of FP&A confirms them."
        )
    return out


def _hash_content(content: dict[str, Any]) -> str:
    """The canonical content hash (§7.4): everything that IS the revision — no display name, no clock, no actor."""
    return calc.chash({k: v for k, v in content.items() if k not in ("content_hash",)})


def _latest(tenant_id: str, package_id: str) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM fpa_target_revision WHERE tenant_id=%s AND package_id=%s ORDER BY revision_no DESC LIMIT 1",
        (tenant_id, package_id),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such target package.")
    return r


def _revision(tenant_id: str, package_id: str, n: int) -> dict[str, Any]:
    r = store.q(
        "SELECT * FROM fpa_target_revision WHERE tenant_id=%s AND package_id=%s AND revision_no=%s",
        (tenant_id, package_id, n),
        one=True,
    )
    if not r:
        raise _err(404, "NOT_FOUND", "No such revision.")
    return r


def _insert_revision(
    cur: Any,
    tenant_id: str,
    user_id: str,
    pkg: dict[str, Any],
    content: dict[str, Any],
    *,
    parent: int | None,
    kind: str,
    reason: str,
    request_hash: str | None,
) -> dict[str, Any]:
    content["conditions"] = _conditions(content)
    h = _hash_content(content)
    rid = store.next_id(cur, tenant_id, "fpa_target_revision", "tr")
    row = store.row(
        cur.execute(
            """INSERT INTO fpa_target_revision (tenant_id, id, package_id, revision_no, parent_revision, change_kind, reason,
               baseline_id, baseline_hash, calendar_hash, scope_hash, metric_set_hash, policy_hash, content,
               content_hash, request_hash, created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                tenant_id,
                rid,
                pkg["id"],
                content["revision_no"],
                parent,
                kind,
                reason[:1000],
                content["baseline_ref"]["id"],
                content["baseline_ref"]["hash"],
                content["calendar_hash"],
                content["scope_hash"],
                content["metric_set"]["hash"],
                content["policy"]["hash"],
                store.j(content),
                h,
                request_hash,
                user_id,
            ),
        ).fetchone()
    )
    for t in content["targets"]:
        cur.execute(
            """INSERT INTO fpa_target_line (tenant_id, revision_id, fiscal_year, metric_id, scope_kind, entity_id, bu_id,
                   period_key, value, value_status, unit, currency, basis, source_class)
               VALUES (%s,%s,%s,%s,'GROUP','','',%s,%s,%s,%s,%s,%s,'PROPOSED_TARGET')""",
            (
                tenant_id,
                rid,
                content["fiscal_year"],
                t["metric_id"],
                t["period_key"],
                t.get("value"),
                "PROPOSED" if t.get("value") is not None else "MISSING",
                t["unit"],
                t.get("currency"),
                t["basis"],
            ),
        )
    for mid, a in (content.get("allocations") or {}).items():
        for c in a.get("children") or []:
            cur.execute(
                """INSERT INTO fpa_target_line (tenant_id, revision_id, fiscal_year, metric_id, scope_kind, entity_id,
                       bu_id, period_key, value, value_status, unit, currency, basis, source_class)
                   VALUES (%s,%s,%s,%s,'BUSINESS_UNIT',%s,%s,%s,%s,'ALLOCATED',%s,%s,%s,%s)""",
                (
                    tenant_id,
                    rid,
                    content["fiscal_year"],
                    mid,
                    c.get("entity_id") or "",
                    c["bu_id"],
                    f"FY{content['fiscal_year']}",
                    c["value"],
                    defs.CATALOG[mid]["unit"],
                    content["currency"],
                    defs.CATALOG[mid]["basis"],
                    a["method"],
                ),
            )
    store.event(
        cur,
        tenant_id,
        "finance.target.revision_created",
        actor_type="human",
        actor_id=user_id,
        correlation_id=f"targets:{pkg['id']}",
        origin_service=ORIGIN,
        reason=reason[:300],
        after_state="DRAFT",
        payload={
            "package": pkg["id"],
            "revision": content["revision_no"],
            "revision_id": rid,
            "change": kind,
            "content_hash": h,
            "baseline": content["baseline_ref"]["id"],
            "project": pkg["project_id"],
            "is_official_target": False,
        },
    )
    return row


def _new_content(
    tenant_id: str,
    pkg: dict[str, Any],
    proc: dict[str, Any],
    bref: dict[str, Any],
    n: int,
    prior: dict[str, Any] | None,
) -> dict[str, Any]:
    fy = pkg["fiscal_year"]
    ents = list((bref.get("scope_ref") or {}).get("entity_ids") or [])
    bus = [c["bu_id"] for c in _eligible(tenant_id, ents)]
    cal = calc.calendar(fy, bref["cutoff"])
    pol = flags.policy()
    covered = bref.get("covered_actual_periods") or []
    content: dict[str, Any] = {
        "schema": SCHEMA,
        "tenant_id": tenant_id,
        "package_id": pkg["id"],
        "revision_no": n,
        "project_id": pkg["project_id"],
        "process_id": pkg["process_id"],
        "template_version_id": proc.get("template_version_id"),
        "fiscal_year": fy,
        "currency": pkg["currency"],
        "amount_unit": "currency_units",
        "calendar": cal,
        "calendar_hash": calc.chash(cal),
        "baseline_ref": {
            "id": bref["baseline_ref"],
            "hash": bref["baseline_content_hash"],
            "status": bref["baseline_status"],
            "use_class": bref["allowed_use_class"],
            "cutoff": bref["cutoff"],
            "accepted_decision_id": bref["accepted_decision_id"],
            "source_versions_hash": bref["source_versions_hash"],
            "covered_label": (
                calc.month_label(covered[0]) + " – " + calc.month_label(covered[-1])
            )
            if covered
            else None,
            "missing_outlook_periods": bref.get("missing_outlook_periods") or [],
            "provenance_tier": bref.get("provenance_tier"),
        },
        "bridge_ref": {
            "kind": "NOT_MODELLED",
            "periods": cal["bridge_periods"],
            "reason": "No released outlook for the bridge months: they are not filled (owner decision 13 Nov 2026).",
        },
        "scope": {
            "entity_ids": sorted(ents),
            "bu_ids": bus,
            "scope_kind": (bref.get("scope_ref") or {}).get("scope_kind") or "GROUP",
        },
        "metric_set": {"id": defs.METRIC_SET_ID, "hash": defs.metric_set_hash()},
        "policy": {**pol, "hash": calc.chash(pol)},
        "targets": [_target_row(m, fy, pkg["currency"]) for m in defs.SETTABLE],
        "allocations": {},
        "assumptions": [],
        "scenario_refs": [],
        "optimization_refs": [],
        "conditions": [],
    }
    content["scope_hash"] = calc.chash(content["scope"])
    if prior:  # a rebase keeps what the person decided; references that no longer hold are dropped and said so
        content["targets"] = copy.deepcopy(prior.get("targets") or content["targets"])
        content["allocations"] = {
            k: v
            for k, v in (prior.get("allocations") or {}).items()
            if v.get("method") != "PRIOR_YTD_SHARE"
        }
        content["assumptions"] = copy.deepcopy(prior.get("assumptions") or [])
    return content


# ----------------------------------------------------------------------------------------------- lifecycle


def _decisions(tenant_id: str, revision_ids: list[str]) -> list[dict[str, Any]]:
    if not revision_ids:
        return []
    return store.q(
        "SELECT * FROM fpa_target_decision WHERE tenant_id=%s AND revision_id = ANY(%s) ORDER BY created_at",
        (tenant_id, revision_ids),
    )


def _returned(tenant_id: str, process_id: str, since: Any) -> bool:
    """A submitted revision is returned when Work entered "Define financial targets" again after the submission (a
    send-back at G1 or in the post-gate review)."""
    return bool(
        store.q(
            "SELECT 1 FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key='define' AND "
            "started_at > %s LIMIT 1",
            (tenant_id, process_id, since),
            one=True,
        )
    )


def _last_run(tenant_id: str, revision_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM fpa_target_calc_run WHERE tenant_id=%s AND revision_id=%s ORDER BY run_no DESC LIMIT 1",
        (tenant_id, revision_id),
        one=True,
    )


def baseline_now(
    tenant_id: str, content: dict[str, Any]
) -> tuple[bool, str, dict[str, Any] | None]:
    """Is the pinned baseline still the project's accepted, current one? (TP-H01; never trusts a status string.)"""
    from auto_ontology.server.baseline import service as bsv  # noqa: PLC0415

    try:
        ref = bsv.require_accepted(tenant_id, content["project_id"])
    except HTTPException as exc:
        d = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        return False, str(d.get("message")), None
    pinned = content["baseline_ref"]
    if (
        ref["baseline_ref"] != pinned["id"]
        or ref["baseline_content_hash"] != pinned["hash"]
    ):
        return (
            False,
            (
                f"A newer baseline ({ref['baseline_ref']}) is accepted: rebase the targets on it."
            ),
            ref,
        )
    return (
        True,
        f"Baseline {pinned['id']} accepted for targets ({pinned['use_class'].replace('_', ' ').lower()}), "
        "sources unchanged.",
        ref,
    )


def status_of(
    tenant_id: str,
    pkg: dict[str, Any],
    rev: dict[str, Any],
    latest_no: int,
    decs: list[dict[str, Any]] | None = None,
    *,
    check_baseline: bool = True,
) -> str:
    decs = decs if decs is not None else _decisions(tenant_id, [rev["id"]])
    kinds = {d["kind"]: d for d in decs if d["revision_id"] == rev["id"]}
    if "APPROVED_FOR_BUDGET_SUBMISSIONS" in kinds:
        return "APPROVED_FOR_BUDGET_SUBMISSIONS"
    if "SUBMITTED_TO_G1" in kinds:
        return (
            "RETURNED_FOR_REWORK"
            if _returned(
                tenant_id, pkg["process_id"], kinds["SUBMITTED_TO_G1"]["created_at"]
            )
            else "SUBMITTED_TO_G1"
        )
    if rev["revision_no"] < latest_no:
        return "SUPERSEDED"
    if check_baseline and not baseline_now(tenant_id, rev["content"])[0]:
        return "STALE"
    run = _last_run(tenant_id, rev["id"])
    if not run:
        return "DRAFT"
    return (
        "READY_FOR_REVIEW"
        if not run["hard_failures"] and run["source_current"]
        else "CALCULATED"
    )


def _pending_submission(
    tenant_id: str, pkg: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The package's submitted revision still with G1 (not returned, not yet approved) — the G1 candidate."""
    for d in reversed(
        store.q(
            "SELECT d.* FROM fpa_target_decision d JOIN fpa_target_revision r ON r.tenant_id=d.tenant_id AND "
            "r.id=d.revision_id WHERE d.tenant_id=%s AND r.package_id=%s AND d.kind='SUBMITTED_TO_G1' ORDER BY d.created_at",
            (tenant_id, pkg["id"]),
        )
    ):
        rev = store.q(
            "SELECT * FROM fpa_target_revision WHERE tenant_id=%s AND id=%s",
            (tenant_id, d["revision_id"]),
            one=True,
        )
        if _returned(tenant_id, pkg["process_id"], d["created_at"]):
            return None
        return rev, d
    return None


def _approved(tenant_id: str, pkg: dict[str, Any]) -> dict[str, Any] | None:
    return store.q(
        "SELECT r.*, d.created_at AS approved_at, d.actor AS approved_by, d.work_decision_id FROM fpa_target_decision d "
        "JOIN fpa_target_revision r ON r.tenant_id=d.tenant_id AND r.id=d.revision_id WHERE d.tenant_id=%s AND "
        "r.package_id=%s AND d.kind='APPROVED_FOR_BUDGET_SUBMISSIONS' ORDER BY d.created_at DESC LIMIT 1",
        (tenant_id, pkg["id"]),
        one=True,
    )


def _guard_writable(
    tenant_id: str, pkg: dict[str, Any], latest: dict[str, Any], expected: Any
) -> None:
    if expected is None or int(expected) != latest["revision_no"]:
        raise _err(
            409,
            "STALE_REVISION",
            f"The package is at revision {latest['revision_no']}, not {expected}: reload it first (nothing was "
            "saved).",
            expected=expected,
            current=latest["revision_no"],
        )
    if _approved(tenant_id, pkg):
        raise _err(
            409,
            "APPROVED_IMMUTABLE",
            "The target set is approved for budget submissions: it is never edited. "
            "A change needs a new governed target revision and a new G1 decision.",
        )
    if _pending_submission(tenant_id, pkg):
        raise _err(
            409,
            "SUBMITTED_LOCKED",
            "The submitted revision is with the Head of FP&A (G1): it cannot change "
            "until it is sent back.",
        )


# ----------------------------------------------------------------------------------------------- public view


def _public(
    tenant_id: str,
    pkg: dict[str, Any],
    rev: dict[str, Any],
    *,
    user_id: str | None = None,
    with_comparisons: bool = True,
) -> dict[str, Any]:
    latest = _latest(tenant_id, pkg["id"])
    st = status_of(tenant_id, pkg, rev, latest["revision_no"])
    c = rev["content"]
    names = _names(tenant_id)
    run = _last_run(tenant_id, rev["id"])
    eligible = _eligible(tenant_id, c["scope"]["entity_ids"])
    bu_names = {e["bu_id"]: e["name"] for e in eligible}
    targets = []
    for t in c["targets"]:
        targets.append(
            {
                **t,
                "label": defs.label(t["metric_id"], c["fiscal_year"]),
                "headline": t["metric_id"] in defs.HEADLINE,
                "allocation": (c.get("allocations") or {}).get(t["metric_id"]),
                "allocation_state": calc.allocation_state(
                    c, t["metric_id"], {e["bu_id"] for e in eligible}
                )[1]
                if defs.CATALOG[t["metric_id"]]["aggregation"] == "SUM_FLOW"
                else "A group position: not split",
            }
        )
    ebitda, rev_ = calc.group_value(c, "EBITDA_FY"), calc.group_value(c, "REV_FY")
    out: dict[str, Any] = {
        "package_id": pkg["id"],
        "project_id": pkg["project_id"],
        "process_id": pkg["process_id"],
        "fiscal_year": c["fiscal_year"],
        "currency": c["currency"],
        "revision": rev["revision_no"],
        "revision_id": rev["id"],
        "latest_revision": latest["revision_no"],
        "content_hash": rev["content_hash"],
        "status": st,
        "status_label": STATUS_LABELS.get(st, st),
        "change_kind": rev["change_kind"],
        "reason": rev["reason"],
        "created_by": rev["created_by"],
        "created_by_name": names.get(rev["created_by"], "a member"),
        "created_at": rev["created_at"],
        "baseline": {
            **c["baseline_ref"],
            "label": f"Financial baseline · actuals to "
            f"{calc.month_label(c['baseline_ref']['cutoff'])}",
        },
        "calendar": c["calendar"],
        "bridge": c.get("bridge_ref"),
        "scope": {
            **c["scope"],
            "units": [
                {"bu_id": e["bu_id"], "name": e["name"], "entity_id": e["entity_id"]}
                for e in eligible
            ],
        },
        "targets": targets,
        "derived": {
            "ebitda_margin_pct": calc.margin(ebitda, rev_),
            "ebitda_margin_label": "EBITDA margin (EBITDA ÷ revenue, from the totals)",
        },
        "assumptions": c.get("assumptions") or [],
        "scenario_refs": c.get("scenario_refs") or [],
        "optimization_refs": c.get("optimization_refs") or [],
        "conditions": c.get("conditions") or [],
        "policy": c.get("policy"),
        "unit_names": bu_names,
        "is_official_target": st == "APPROVED_FOR_BUDGET_SUBMISSIONS",
        "is_approved_budget": False,
        "value_class": "APPROVED_TARGET"
        if st == "APPROVED_FOR_BUDGET_SUBMISSIONS"
        else "PROPOSED_TARGET",
        "calculation": None,
    }
    if run:
        out["calculation"] = {
            "run_id": run["id"],
            "run_no": run["run_no"],
            "at": run["created_at"],
            "checks": run["checks"],
            "summary": calc.summary(run["checks"]),
            "financial": run["output"].get("financial"),
            "source_current": run["source_current"],
            "result_hash": run["result_hash"],
        }
    if with_comparisons:
        try:
            out["comparisons"] = comparisons(tenant_id, c)
        except data.NeedsSetup as exc:
            out["comparisons"] = []
            out["comparisons_unavailable"] = str(exc)
    if user_id:
        out["actions"] = actions_for(
            tenant_id, user_id, pkg, rev, st, latest["revision_no"]
        )
    return out


def _define_item(tenant_id: str, process_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT w.* FROM work_item w JOIN process_step_instance s ON s.tenant_id=w.tenant_id AND "
        "s.id=w.step_instance_id WHERE w.tenant_id=%s AND w.process_id=%s AND s.step_key='define' AND "
        "s.status='waiting' AND w.state NOT IN ('COMPLETED','CANCELED') ORDER BY s.started_at DESC LIMIT 1",
        (tenant_id, process_id),
        one=True,
    )


def actions_for(
    tenant_id: str,
    user_id: str,
    pkg: dict[str, Any],
    rev: dict[str, Any],
    st: str,
    latest_no: int,
) -> dict[str, dict[str, Any]]:
    s = sc.of(tenant_id, user_id)
    can = s.can(PREPARE)
    latest = rev["revision_no"] == latest_no
    editable = latest and st in (
        "DRAFT",
        "CALCULATED",
        "READY_FOR_REVIEW",
        "RETURNED_FOR_REWORK",
        "STALE",
    )

    def a(ok: bool, why: str | None) -> dict[str, Any]:
        return {"allowed": ok, "why": None if ok else why}

    no_perm = "Changing targets needs the FP&A analyst or Head of FP&A role (fpa:target:prepare)."
    item = _define_item(tenant_id, pkg["process_id"])
    submit_why = None
    if st != "READY_FOR_REVIEW":
        submit_why = "Calculate the package first: every hard control must pass."
    elif not item:
        submit_why = "The process is not at 'Define financial targets'."
    elif item["human_owner_id"] != user_id:
        submit_why = (
            "Only the owner of the 'Define financial targets' task submits to G1."
        )
    return {
        "edit": a(
            can and editable and st != "STALE",
            no_perm if not can else "This revision cannot change now.",
        ),
        "calculate": a(
            can
            and latest
            and st not in ("SUBMITTED_TO_G1", "APPROVED_FOR_BUDGET_SUBMISSIONS"),
            no_perm if not can else "Only the latest open revision is calculated.",
        ),
        "rebase": a(
            can and st == "STALE", "Only a package whose baseline changed is rebased."
        ),
        "submit": a(can and submit_why is None, no_perm if not can else submit_why),
    }


# ----------------------------------------------------------------------------------------------- reads


def definitions_view(
    tenant_id: str, user_id: str, fiscal_year: int | None = None
) -> dict[str, Any]:
    scope(tenant_id, user_id)
    return {
        "metric_set": {"id": defs.METRIC_SET_ID, "hash": defs.metric_set_hash()},
        "metrics": defs.public(fiscal_year),
        "policy": flags.policy(),
        "allocation_methods": [
            {"method": k, "label": v} for k, v in calc.METHOD_LABELS.items()
        ],
    }


def _package_for_project(tenant_id: str, project_id: str) -> dict[str, Any] | None:
    return store.q(
        "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND project_id=%s ORDER BY created_at DESC LIMIT 1",
        (tenant_id, project_id),
        one=True,
    )


def project_view(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    """The Project Space card: the package (if any), whether the reader may create one, the baseline gate — calm."""
    s = scope(tenant_id, user_id)
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    ps._visible(tenant_id, user_id, project_id)  # noqa: SLF001
    ws = workspace_of(tenant_id, project_id)
    if not ws:
        return {"project_id": project_id, "applies": False}
    pkg = _package_for_project(tenant_id, project_id)
    from auto_ontology.server.baseline import service as bsv  # noqa: PLC0415

    try:
        bsv.require_accepted(tenant_id, project_id)
        base = {"accepted": True, "reason": None}
    except HTTPException as exc:
        d = exc.detail if isinstance(exc.detail, dict) else {}
        base = {
            "accepted": False,
            "reason": d.get("message") or "No accepted baseline.",
        }
    out: dict[str, Any] = {
        "project_id": project_id,
        "applies": True,
        "fiscal_year": ws["fiscal_year"],
        "baseline": base,
        "package": None,
        "can_create": bool(not pkg and s.can(PREPARE) and base["accepted"]),
    }
    if pkg:
        try:
            _s, _ = _readable(tenant_id, user_id, pkg["id"])
            out["package"] = _public(
                tenant_id,
                pkg,
                _latest(tenant_id, pkg["id"]),
                user_id=user_id,
                with_comparisons=False,
            )
        except HTTPException as exc:
            d = exc.detail if isinstance(exc.detail, dict) else {}
            out["package_hidden"] = d.get("message") or "Not available to you."
    return out


def get(tenant_id: str, user_id: str, package_id: str) -> dict[str, Any]:
    _s, pkg = _readable(tenant_id, user_id, package_id)
    return _public(tenant_id, pkg, _latest(tenant_id, package_id), user_id=user_id)


def get_revision(
    tenant_id: str, user_id: str, package_id: str, n: int
) -> dict[str, Any]:
    _s, pkg = _readable(tenant_id, user_id, package_id)
    return _public(tenant_id, pkg, _revision(tenant_id, package_id, n), user_id=user_id)


def revisions(tenant_id: str, user_id: str, package_id: str) -> dict[str, Any]:
    _s, pkg = _readable(tenant_id, user_id, package_id)
    rows = store.q(
        "SELECT * FROM fpa_target_revision WHERE tenant_id=%s AND package_id=%s ORDER BY revision_no DESC",
        (tenant_id, package_id),
    )
    decs = _decisions(tenant_id, [r["id"] for r in rows])
    names = _names(tenant_id)
    latest = rows[0]["revision_no"] if rows else 0
    return {
        "package_id": package_id,
        "revisions": [
            {
                "revision": r["revision_no"],
                "revision_id": r["id"],
                "change_kind": r["change_kind"],
                "reason": r["reason"],
                "content_hash": r["content_hash"],
                "created_by_name": names.get(r["created_by"], "a member"),
                "created_at": r["created_at"],
                "status": (
                    st := status_of(
                        tenant_id,
                        pkg,
                        r,
                        latest,
                        decs,
                        check_baseline=r["revision_no"] == latest,
                    )
                ),
                "status_label": STATUS_LABELS.get(st, st),
            }
            for r in rows
        ],
    }


# ----------------------------------------------------------------------------------------------- create


def create(tenant_id: str, user_id: str, body: dict[str, Any]) -> dict[str, Any]:
    """Open the project's target package on its accepted baseline (TP-001: no accepted baseline, no package)."""
    s = scope(tenant_id, user_id, PREPARE)
    if not s.can(PREPARE):
        raise _err(403, "ACCESS_DENIED", sc.denied(PREPARE, "setting targets"))
    project_id = str(body.get("project_id") or "")
    p, ws, proc = _project(tenant_id, user_id, project_id)
    from auto_ontology.server.baseline import service as bsv  # noqa: PLC0415

    bref = bsv.require_accepted(tenant_id, project_id)
    ents = set((bref.get("scope_ref") or {}).get("entity_ids") or [])
    if not ents <= _visible_entities(tenant_id, s):
        raise _err(
            403,
            "SCOPE_GRANULARITY",
            "Group targets need an FP&A scope covering every entity of the baseline.",
        )
    key = str(body.get("idempotency_key") or "")
    req = store.sha256({"project": project_id})
    existing = _package_for_project(tenant_id, project_id)
    if existing:
        return {
            **_public(
                tenant_id,
                existing,
                _latest(tenant_id, existing["id"]),
                user_id=user_id,
                with_comparisons=False,
            ),
            "existing": True,
        }

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"fpa_target_create:{tenant_id}:{project_id}",),
            )
            again = cur.execute(
                "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND project_id=%s",
                (tenant_id, project_id),
            ).fetchone()
            if again:
                pkg = store.row(again)
            else:
                pid = store.next_id(cur, tenant_id, "fpa_target_package", "tp")
                pkg = store.row(
                    cur.execute(
                        "INSERT INTO fpa_target_package (tenant_id, id, project_id, process_id, fiscal_year, currency, "
                        "baseline_id, baseline_hash, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                        (
                            tenant_id,
                            pid,
                            project_id,
                            proc["id"],
                            int(ws["fiscal_year"]),
                            sc.tenant_of(tenant_id).reporting_currency
                            or ws.get("currency")
                            or "AED",
                            bref["baseline_ref"],
                            bref["baseline_content_hash"],
                            user_id,
                        ),
                    ).fetchone()
                )
                content = _new_content(tenant_id, pkg, proc, bref, 1, None)
                _insert_revision(
                    cur,
                    tenant_id,
                    user_id,
                    pkg,
                    content,
                    parent=None,
                    kind="created",
                    reason="Target package opened on the accepted baseline.",
                    request_hash=req,
                )
                store.event(
                    cur,
                    tenant_id,
                    "finance.target.proposal_created",
                    actor_type="human",
                    actor_id=user_id,
                    correlation_id=f"targets:{pkg['id']}",
                    origin_service=ORIGIN,
                    after_state="DRAFT",
                    payload={
                        "package": pkg["id"],
                        "project": project_id,
                        "process": proc["id"],
                        "fiscal_year": pkg["fiscal_year"],
                        "baseline": bref["baseline_ref"],
                        "baseline_hash": bref["baseline_content_hash"],
                    },
                    idempotency_key=f"target_created:{pkg['id']}",
                )
            resp = {
                "package_id": pkg["id"],
                "project_id": project_id,
                "existing": bool(again),
            }
            _remember(cur, tenant_id, key, "create", req, user_id, resp)
        bsv.record_usage(
            tenant_id, user_id, bref["baseline_ref"], "target_package", pkg["id"]
        )
        return resp

    r = _once(tenant_id, key, "create", req, go)
    pkg = _package_row(tenant_id, r["package_id"])
    return {
        **_public(
            tenant_id,
            pkg,
            _latest(tenant_id, pkg["id"]),
            user_id=user_id,
            with_comparisons=False,
        ),
        "existing": bool(r.get("existing") or r.get("replayed")),
    }


# ----------------------------------------------------------------------------------------------- writes


def _writer(
    tenant_id: str, user_id: str, package_id: str
) -> tuple[sc.Scope, dict[str, Any], dict[str, Any]]:
    s, pkg = _readable(tenant_id, user_id, package_id)
    if not s.can(PREPARE):
        raise _err(403, "ACCESS_DENIED", sc.denied(PREPARE, "changing targets"))
    return s, pkg, _latest(tenant_id, package_id)


def _proc_row(tenant_id: str, process_id: str) -> dict[str, Any]:
    return (
        store.q(
            "SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s",
            (tenant_id, process_id),
            one=True,
        )
        or {}
    )


def _save(
    tenant_id: str,
    user_id: str,
    package_id: str,
    body: dict[str, Any],
    kind: str,
    change: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]],
    *,
    need_reason: bool = True,
) -> dict[str, Any]:
    """Every write: a new immutable revision from the latest, if it is the revision the person had open."""
    _s, pkg, latest = _writer(tenant_id, user_id, package_id)
    reason = str(body.get("reason") or "").strip()
    if need_reason and len(reason) < calc.MIN_REASON:
        raise _err(
            422,
            "MISSING_INPUT",
            f"Give a reason of at least {calc.MIN_REASON} characters.",
        )
    key = str(body.get("idempotency_key") or "")
    req = store.sha256(
        {
            "pkg": package_id,
            "kind": kind,
            "body": {k: v for k, v in body.items() if k != "idempotency_key"},
        }
    )
    hit = _replay(tenant_id, key, f"{kind}:{package_id}", req)
    if hit:
        return hit
    _guard_writable(tenant_id, pkg, latest, body.get("expected_revision"))
    ok, why, _ref = baseline_now(tenant_id, latest["content"])
    if not ok and kind != "rebase":
        raise _err(409, "BASELINE_SUPERSEDED", why + " Nothing was saved.")
    content = copy.deepcopy(latest["content"])
    content = change(content, pkg)
    content["revision_no"] = latest["revision_no"] + 1

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))",
                (f"fpa_target_rev:{tenant_id}:{package_id}",),
            )
            now = cur.execute(
                "SELECT max(revision_no) AS n FROM fpa_target_revision WHERE tenant_id=%s AND "
                "package_id=%s",
                (tenant_id, package_id),
            ).fetchone()["n"]
            if now != latest["revision_no"]:
                raise _err(
                    409,
                    "STALE_REVISION",
                    "Someone saved this package a moment ago: reload it first.",
                )
            row = _insert_revision(
                cur,
                tenant_id,
                user_id,
                pkg,
                content,
                parent=latest["revision_no"],
                kind=kind,
                reason=reason or kind,
                request_hash=req,
            )
            if kind == "allocation":
                store.event(
                    cur,
                    tenant_id,
                    "finance.target.allocation_updated",
                    actor_type="human",
                    actor_id=user_id,
                    correlation_id=f"targets:{package_id}",
                    origin_service=ORIGIN,
                    reason=reason[:300],
                    payload={
                        "package": package_id,
                        "revision": row["revision_no"],
                        "metric": body.get("metric_id"),
                        "method": body.get("method"),
                        "project": pkg["project_id"],
                    },
                )
            resp = {
                "package_id": package_id,
                "revision": row["revision_no"],
                "revision_id": row["id"],
                "content_hash": row["content_hash"],
                "status": "DRAFT",
            }
            _remember(cur, tenant_id, key, f"{kind}:{package_id}", req, user_id, resp)
        return resp

    resp = _once(tenant_id, key, f"{kind}:{package_id}", req, go)
    return {**resp, "package": get(tenant_id, user_id, package_id)}


def _apply_targets(
    content: dict[str, Any], items: list[dict[str, Any]]
) -> dict[str, Any]:
    by = {t["metric_id"]: t for t in content["targets"]}
    seen: set[str] = set()
    for it in items or []:
        mid = str(it.get("metric_id") or "")
        if mid not in defs.CATALOG:
            raise calc.CalcError(
                "UNKNOWN_METRIC",
                f"{mid or 'A metric'} is not a registered target metric.",
            )
        if not defs.CATALOG[mid]["settable"]:
            raise calc.CalcError(
                "DERIVED_METRIC",
                f"{defs.CATALOG[mid]['label']} follows from the totals: it is not set.",
            )
        if mid in seen:
            raise calc.CalcError(
                "INVALID_INPUT", f"{defs.CATALOG[mid]['label']} appears twice."
            )
        seen.add(mid)
        v = calc.money(it.get("value"), defs.CATALOG[mid]["label"])
        if v is not None and v < 0 and not defs.CATALOG[mid].get("signed_children"):
            raise calc.CalcError(
                "INVALID_AMOUNT",
                f"A {defs.CATALOG[mid]['label'].lower()} target is not negative.",
            )
        zero = str(it.get("zero_reason") or "").strip() or None
        if v is not None and v == 0 and (not zero or len(zero) < calc.MIN_REASON):
            raise calc.CalcError(
                "ZERO_NOT_ATTESTED",
                f"A zero {defs.CATALOG[mid]['label'].lower()} target needs a reason "
                "(missing is not zero).",
            )
        t = by[mid]
        t["value"] = calc.s(v)
        t["value_status"] = "PROPOSED" if v is not None else "MISSING"
        t["rationale"] = str(it.get("rationale") or "").strip() or None
        t["zero_attested"] = zero if v == 0 else None
    return content


def preview_targets(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Validate a prospective change without saving (§8.3): the comparisons and controls it would have."""
    _s, pkg, latest = _writer(tenant_id, user_id, package_id)
    if (
        body.get("expected_revision") is not None
        and int(body["expected_revision"]) != latest["revision_no"]
    ):
        raise _err(
            409,
            "STALE_REVISION",
            "The package changed: reload it first.",
            current=latest["revision_no"],
        )
    content = _calc(
        lambda: _apply_targets(
            copy.deepcopy(latest["content"]), body.get("targets") or []
        )
    )
    return {
        "package_id": package_id,
        "based_on_revision": latest["revision_no"],
        "saved": False,
        "comparisons": comparisons(tenant_id, content),
        "derived": {
            "ebitda_margin_pct": calc.margin(
                calc.group_value(content, "EBITDA_FY"),
                calc.group_value(content, "REV_FY"),
            )
        },
        "allocation_states": {
            m: calc.allocation_state(content, m, set(content["scope"]["bu_ids"]))[1]
            for m in defs.ALLOCATABLE
            if calc.group_value(content, m) is not None
        },
    }


def save_targets(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    items = body.get("targets") or []
    if not items:
        raise _err(422, "MISSING_INPUT", "Give at least one target.")
    return _save(
        tenant_id,
        user_id,
        package_id,
        body,
        "targets",
        lambda c, _p: _calc(lambda: _apply_targets(c, items)),
    )


def _allocation(
    tenant_id: str, content: dict[str, Any], body: dict[str, Any]
) -> dict[str, Any]:
    mid = str(body.get("metric_id") or "")
    if mid not in defs.CATALOG:
        raise _err(
            422,
            "UNKNOWN_METRIC",
            f"{mid or 'A metric'} is not a registered target metric.",
        )
    refs = references(tenant_id, content)["bu_ytd"].get(mid) or {}
    return _calc(
        lambda: calc.allocate(
            mid,
            calc.group_value(content, mid),
            str(body.get("method") or ""),
            _eligible(tenant_id, content["scope"]["entity_ids"]),
            weights=body.get("weights"),
            amounts=body.get("amounts"),
            references=refs,
            exclusions=body.get("exclusions"),
            adjustment=body.get("adjustment"),
            rationale=body.get("rationale"),
        )
    )


def preview_allocation(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    _s, _pkg, latest = _writer(tenant_id, user_id, package_id)
    if (
        body.get("expected_revision") is not None
        and int(body["expected_revision"]) != latest["revision_no"]
    ):
        raise _err(
            409,
            "STALE_REVISION",
            "The package changed: reload it first.",
            current=latest["revision_no"],
        )
    a = _allocation(tenant_id, latest["content"], body)
    return {
        "package_id": package_id,
        "based_on_revision": latest["revision_no"],
        "saved": False,
        "allocation": a,
    }


def save_allocation(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    def change(c: dict[str, Any], _p: dict[str, Any]) -> dict[str, Any]:
        a = _allocation(tenant_id, c, body)
        c.setdefault("allocations", {})[a["metric_id"]] = a
        return c

    return _save(tenant_id, user_id, package_id, body, "allocation", change)


ASSUMPTION_KINDS = ("DRIVER", "POLICY", "NOTE")


def save_assumptions(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    items = body.get("assumptions")
    if not isinstance(items, list) or len(items) > 50:
        raise _err(422, "MISSING_INPUT", "Give a list of at most 50 assumptions.")

    def change(c: dict[str, Any], _p: dict[str, Any]) -> dict[str, Any]:
        ents = set(c["scope"]["entity_ids"])
        out = []
        for i, a in enumerate(items):
            kind = str(a.get("kind") or "")
            if kind not in ASSUMPTION_KINDS:
                raise _err(
                    422,
                    "INVALID_INPUT",
                    f"Assumption {i + 1}: kind is one of {', '.join(ASSUMPTION_KINDS)}.",
                )
            label = str(a.get("label") or "").strip()
            if not 3 <= len(label) <= 160:
                raise _err(
                    422,
                    "MISSING_INPUT",
                    f"Assumption {i + 1}: a label of 3 to 160 characters.",
                )
            ent = a.get("entity_id")
            if ent and ent not in ents:
                raise _err(
                    422,
                    "UNKNOWN_SCOPE",
                    f"Assumption {i + 1}: the entity is outside the package's scope.",
                )
            value = None
            if kind == "DRIVER":
                if not a.get("unit") or not a.get("driver_ref"):
                    raise _err(
                        422,
                        "MISSING_INPUT",
                        f"Assumption {i + 1}: a driver needs its reference and its unit "
                        "(no unit, no number).",
                    )
                try:
                    value = format(Decimal(str(a.get("value"))), "f")
                except Exception as exc:  # noqa: BLE001
                    raise _err(
                        422,
                        "INVALID_AMOUNT",
                        f"Assumption {i + 1}: the value is not a number.",
                    ) from exc
            out.append(
                {
                    "key": f"A{i + 1}",
                    "kind": kind,
                    "label": label,
                    "driver_ref": a.get("driver_ref"),
                    "entity_id": ent,
                    "value": value,
                    "unit": a.get("unit"),
                    "owner_role": a.get("owner_role"),
                    "source": str(a.get("source") or "").strip() or None,
                    "rationale": str(a.get("rationale") or "").strip() or None,
                    # no driver of Qarnet's register is linked to the target arithmetic: a management assumption, no
                    # numeric impact claimed (§5.2 NO_CAUSAL_MODEL, TP-030)
                    "impact_status": "NO_CAUSAL_MODEL",
                    "value_class": "MANAGEMENT_ASSUMPTION",
                }
            )
        c["assumptions"] = out
        return c

    return _save(tenant_id, user_id, package_id, body, "assumptions", change)


def _scenario_ref(tenant_id: str, user_id: str, fy: int, run_id: str) -> dict[str, Any]:
    from auto_ontology.server.simulation import baseline as SB  # noqa: PLC0415
    from auto_ontology.server.simulation import service as SS  # noqa: PLC0415

    r = SS.get_run(tenant_id, user_id, run_id)
    if r["mode"] != "WHAT_IF":
        raise _err(
            422,
            "RUN_MISMATCH",
            "Only a what-if run of a scenario revision is attached.",
        )
    if r["status"] in ("BLOCKED", "FAILED", "STALE"):
        raise _err(
            409,
            "SCENARIO_STALE",
            f"The simulation run is {r['status'].lower()}: run it again on the current "
            "simulation baseline first.",
        )
    row = SB.get_row(tenant_id, r["baseline_ref"])
    if int(row["fiscal_year"]) != fy:
        raise _err(
            422,
            "SCENARIO_PERIOD_MISMATCH",
            f"The run simulates FY{row['fiscal_year']}, not FY{fy}.",
        )
    return {
        "kind": "scenario_run",
        "run_id": r["run_id"],
        "scenario_id": r["scenario_id"],
        "revision": r["revision"],
        "result_hash": r["result_hash"],
        "simulation_baseline": r["baseline_ref"],
        "coverage": r["coverage"],
        "periods_covered": r["periods_covered"],
        "status": r["status"],
        "window_label": r["window_label"],
        "value_class": "SIMULATION",
        "is_official": False,
    }


def attach_scenario(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    run_id = str(body.get("run_id") or "")

    def change(c: dict[str, Any], _p: dict[str, Any]) -> dict[str, Any]:
        ref = _scenario_ref(tenant_id, user_id, c["fiscal_year"], run_id)
        c["scenario_refs"] = [
            x for x in c.get("scenario_refs") or [] if x["run_id"] != run_id
        ] + [ref]
        return c

    return _save(tenant_id, user_id, package_id, body, "scenario", change)


def _optimization_ref(
    tenant_id: str, user_id: str, fy: int, cid: str
) -> dict[str, Any]:
    from auto_ontology.server.optimization import service as OS  # noqa: PLC0415
    from auto_ontology.server.simulation import baseline as SB  # noqa: PLC0415

    ev = OS.candidate_evidence(tenant_id, user_id, cid)
    c = ev["candidate"]
    if c["status"] != "VERIFIED" or c.get("hard_failures"):
        raise _err(
            422,
            "OPTIMIZATION_NOT_VERIFIED",
            "Only an independently verified option without a failed hard "
            "control is attached.",
        )
    if (ev.get("freshness") or {}).get("stale"):
        raise _err(
            409,
            "OPTIMIZATION_STALE",
            f"The optimization run is stale: {ev['freshness'].get('reason')}.",
        )
    row = SB.get_row(tenant_id, ev["baseline"]["id"])
    if int(row["fiscal_year"]) != fy:
        raise _err(
            422,
            "OPTIMIZATION_PERIOD_MISMATCH",
            f"The option is for FY{row['fiscal_year']}, not FY{fy}.",
        )
    return {
        "kind": "optimization_candidate",
        "candidate_id": cid,
        "run_id": ev["run"]["id"],
        "candidate_hash": c["candidate_hash"],
        "receipt_hash": c["receipt_hash"],
        "verdict": c.get("verdict"),
        "label": c.get("label"),
        "is_official": False,
        "executes_nothing": True,
    }


def attach_optimization(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    cid = str(body.get("candidate_id") or "")

    def change(c: dict[str, Any], _p: dict[str, Any]) -> dict[str, Any]:
        ref = _optimization_ref(tenant_id, user_id, c["fiscal_year"], cid)
        c["optimization_refs"] = [
            x for x in c.get("optimization_refs") or [] if x["candidate_id"] != cid
        ] + [ref]
        return c

    return _save(tenant_id, user_id, package_id, body, "optimization", change)


def rebase(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """A newer accepted baseline: a new revision pinned to it (§6.6 rebase); the targets stay, share-based
    allocations are dropped (their reference changed) and every check runs again."""
    from auto_ontology.server.baseline import service as bsv  # noqa: PLC0415

    def change(c: dict[str, Any], pkg: dict[str, Any]) -> dict[str, Any]:
        bref = bsv.require_accepted(tenant_id, pkg["project_id"])
        return _new_content(
            tenant_id,
            pkg,
            _proc_row(tenant_id, pkg["process_id"]),
            bref,
            c["revision_no"],
            c,
        )

    out = _save(tenant_id, user_id, package_id, body, "rebase", change)
    clear_memo()
    return out


# ----------------------------------------------------------------------------------------------- calculation


def financial_evaluation(tenant_id: str, content: dict[str, Any]) -> dict[str, Any]:
    """What the three-statement engine can say about the fiscal year (TP-H10, §6.5–6.6). FINANCIALLY_VERIFIED only on
    an attached, current scenario run covering all twelve months with valid engine checks; otherwise said plainly."""
    fy = content["fiscal_year"]
    runs = [
        r for r in content.get("scenario_refs") or [] if r.get("kind") == "scenario_run"
    ]
    for r in runs:
        if r.get("coverage") == "COMPLETE" and r.get("status") == "VALIDATED":
            return {
                "status": "FINANCIALLY_VERIFIED",
                "label": FIN_LABELS["FINANCIALLY_VERIFIED"],
                "reason": f"Scenario run {r['run_id']} covers all twelve months of FY{fy} with valid engine checks.",
                "run_ref": r["run_id"],
            }
    try:
        from auto_ontology.server.simulation import baseline as SB  # noqa: PLC0415

        rows = [r for r in SB.recent(tenant_id) if int(r.get("fiscal_year") or 0) == fy]
    except Exception:  # noqa: BLE001 — the simulation store unreadable: not evaluated, said so
        rows = []
    if not rows and not runs:
        return {
            "status": "SIMULATION_UNAVAILABLE",
            "label": FIN_LABELS["SIMULATION_UNAVAILABLE"],
            "reason": f"No simulation baseline is frozen for FY{fy}: the targets are not financially evaluated "
            "(allowed by policy as quick target planning).",
        }
    row = rows[0] if rows else {}
    covered = list(
        row.get("periods_reported_covered")
        or (runs[0].get("periods_covered") if runs else [])
        or []
    )
    n = len(covered)
    window = (
        (calc.month_label(covered[0]) + " – " + calc.month_label(covered[-1]))
        if covered
        else "no month"
    )
    return {
        "status": "NOT_FULLY_MODELLED",
        "label": FIN_LABELS["NOT_FULLY_MODELLED"],
        "reason": f"The FY{fy} simulation covers {window} ({n} of 12 months): the full year and the Dec {fy} "
        "position are not modelled, so the targets are not financially validated.",
        "months_covered": n,
        "simulation_baseline": row.get("id"),
    }


def _reference_problems(
    tenant_id: str, user_id: str, content: dict[str, Any]
) -> list[str]:
    out = []
    for r in content.get("scenario_refs") or []:
        try:
            now = _scenario_ref(tenant_id, user_id, content["fiscal_year"], r["run_id"])
            if now["result_hash"] != r["result_hash"]:
                out.append(f"Scenario run {r['run_id']} changed since it was attached.")
        except HTTPException as exc:
            d = exc.detail if isinstance(exc.detail, dict) else {}
            out.append(
                f"Scenario run {r['run_id']}: {d.get('message') or 'no longer usable'}"
            )
    for r in content.get("optimization_refs") or []:
        try:
            now = _optimization_ref(
                tenant_id, user_id, content["fiscal_year"], r["candidate_id"]
            )
            if now["receipt_hash"] != r["receipt_hash"]:
                out.append(
                    f"Optimization option {r['candidate_id']} changed since it was attached."
                )
        except HTTPException as exc:
            d = exc.detail if isinstance(exc.detail, dict) else {}
            out.append(
                f"Optimization option {r['candidate_id']}: {d.get('message') or 'no longer usable'}"
            )
    return out


def evaluate(tenant_id: str, user_id: str, rev: dict[str, Any]) -> dict[str, Any]:
    """The controls and figures of one revision against the sources as they are now (nothing stored)."""
    c = rev["content"]
    ok, why, _ = baseline_now(tenant_id, c)
    closed = {
        p["period"] for p in data.periods(tenant_id) if p.get("status") == "closed"
    }
    cut = c["calendar"]["actuals_cutoff"]
    cmp_ = comparisons(tenant_id, c)
    fin = financial_evaluation(tenant_id, c)
    ctx = {
        "baseline_current": ok,
        "baseline_detail": why,
        "cutoff_closed": cut in closed
        and not any(p >= f"{c['fiscal_year']}-01" for p in closed),
        "cutoff_detail": f"Actuals closed to {calc.month_label(cut)}; FY{c['fiscal_year']} has no closed month."
        if cut in closed
        else f"{calc.month_label(cut)} is not a closed month.",
        "eligible_bus": [
            e["bu_id"] for e in _eligible(tenant_id, c["scope"]["entity_ids"])
        ],
        "currency": sc.tenant_of(tenant_id).reporting_currency or c["currency"],
        "financial": fin,
        "comparisons": cmp_,
        "reference_problems": _reference_problems(tenant_id, user_id, c),
        "stored_hash": rev["content_hash"],
        "computed_hash": _hash_content(c),
    }
    checks = calc.controls(c, ctx)
    return {
        "checks": checks,
        "summary": calc.summary(checks),
        "comparisons": cmp_,
        "financial": fin,
        "source_current": ok,
        "derived": {
            "ebitda_margin_pct": calc.margin(
                calc.group_value(c, "EBITDA_FY"), calc.group_value(c, "REV_FY")
            )
        },
    }


def calculate(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Run the calculation and controls on the latest revision and store the run (TP-06): never a new revision."""
    _s, pkg, latest = _writer(tenant_id, user_id, package_id)
    body = body or {}
    if (
        body.get("expected_revision") is not None
        and int(body["expected_revision"]) != latest["revision_no"]
    ):
        raise _err(
            409,
            "STALE_REVISION",
            "The package changed: reload it first.",
            current=latest["revision_no"],
        )
    return _store_run(tenant_id, user_id, pkg, latest)


def _store_run(
    tenant_id: str, user_id: str, pkg: dict[str, Any], rev: dict[str, Any]
) -> dict[str, Any]:
    ev = evaluate(tenant_id, user_id, rev)
    inp = calc.chash(
        {
            "revision": rev["content_hash"],
            "baseline": rev["content"]["baseline_ref"]["hash"],
            "policy": rev["content"]["policy"]["hash"],
            "engine": calc.ENGINE,
        }
    )
    res = calc.chash(
        {k: ev[k] for k in ("checks", "comparisons", "financial", "derived")}
    )
    hard = ev["summary"]["hard_failures"]
    with store.tx() as cur:
        cur.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (f"fpa_target_run:{tenant_id}:{rev['id']}",),
        )
        n = (
            cur.execute(
                "SELECT count(*) AS n FROM fpa_target_calc_run WHERE tenant_id=%s AND revision_id=%s",
                (tenant_id, rev["id"]),
            ).fetchone()["n"]
            + 1
        )
        rid = store.next_id(cur, tenant_id, "fpa_target_calc_run", "tcr")
        cur.execute(
            "INSERT INTO fpa_target_calc_run (tenant_id, id, revision_id, run_no, input_hash, result_hash, "
            "engine_versions, checks, hard_failures, output, source_current, created_by) VALUES "
            "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                tenant_id,
                rid,
                rev["id"],
                n,
                inp,
                res,
                store.j(
                    {
                        "targets": calc.ENGINE,
                        "allocation": "engine.budget.spread",
                        "statements": "engine.statements (via simulation)",
                    }
                ),
                store.j(ev["checks"]),
                store.j(hard),
                store.j(
                    {
                        "comparisons": ev["comparisons"],
                        "financial": ev["financial"],
                        "derived": ev["derived"],
                    }
                ),
                ev["source_current"],
                user_id,
            ),
        )
        store.event(
            cur,
            tenant_id,
            "finance.target.calculation_completed",
            actor_type="human",
            actor_id=user_id,
            correlation_id=f"targets:{pkg['id']}",
            origin_service=ORIGIN,
            after_state="READY_FOR_REVIEW" if not hard else "CALCULATED",
            payload={
                "package": pkg["id"],
                "revision": rev["revision_no"],
                "run": rid,
                "result_hash": res,
                "hard_failures": hard,
                "financial": ev["financial"]["status"],
                "project": pkg["project_id"],
            },
        )
    return {
        "package_id": pkg["id"],
        "revision": rev["revision_no"],
        "run_id": rid,
        "run_no": n,
        "result_hash": res,
        "status": "READY_FOR_REVIEW"
        if not hard and ev["source_current"]
        else "CALCULATED",
        **ev,
    }


def validation(tenant_id: str, user_id: str, package_id: str) -> dict[str, Any]:
    _s, pkg = _readable(tenant_id, user_id, package_id)
    latest = _latest(tenant_id, package_id)
    run = _last_run(tenant_id, latest["id"])
    if not run:
        return {
            "package_id": package_id,
            "revision": latest["revision_no"],
            "run": None,
            "note": "Not calculated yet: calculate the package to see its controls.",
        }
    return {
        "package_id": package_id,
        "revision": latest["revision_no"],
        "run": {
            "run_id": run["id"],
            "run_no": run["run_no"],
            "at": run["created_at"],
            "checks": run["checks"],
            "summary": calc.summary(run["checks"]),
            "financial": run["output"].get("financial"),
            "result_hash": run["result_hash"],
            "input_hash": run["input_hash"],
            "source_current": run["source_current"],
        },
    }


# ----------------------------------------------------------------------------------------------- submit to G1


def submit(
    tenant_id: str, user_id: str, package_id: str, body: dict[str, Any]
) -> dict[str, Any]:
    """Freeze the exact revision as the G1 candidate and submit "Define financial targets" in Work (TP-13). The
    controls run again on the current sources first (the run is stored either way); a hard failure refuses it."""
    _s, pkg, latest = _writer(tenant_id, user_id, package_id)
    key = str(body.get("idempotency_key") or "")
    note = str(body.get("note") or "").strip()
    req = store.sha256(
        {
            "pkg": package_id,
            "rev": body.get("expected_revision"),
            "hash": body.get("expected_content_hash"),
            "note": note,
        }
    )
    hit = _replay(tenant_id, key, f"submit:{package_id}", req)
    if hit:
        return hit
    _guard_writable(tenant_id, pkg, latest, body.get("expected_revision"))
    if body.get("expected_content_hash") != latest["content_hash"]:
        raise _err(
            409,
            "STALE_REVISION",
            "The revision you reviewed is not this content: reload it.",
            expected=body.get("expected_content_hash"),
            current=latest["content_hash"],
        )
    proc = _proc_row(tenant_id, pkg["process_id"])
    if proc.get("status") != "running":
        raise _err(
            409,
            "WORK_ROUTE_CONFLICT",
            f"The target-setting process is {proc.get('status') or 'missing'}.",
        )
    item = _define_item(tenant_id, pkg["process_id"])
    if not item:
        raise _err(
            409,
            "WORK_ROUTE_CONFLICT",
            "The process is not at 'Define financial targets': the targets are "
            "submitted from that step.",
        )
    if item["human_owner_id"] != user_id:
        raise _err(
            403,
            "ACCESS_DENIED",
            "Only the owner of the 'Define financial targets' task submits to G1.",
        )
    run = _store_run(tenant_id, user_id, pkg, latest)
    if run["summary"]["hard_failures"] or not run["source_current"]:
        raise _err(
            424,
            "FINANCE_CONTROL_FAILED",
            "Hard controls fail: "
            + ", ".join(run["summary"]["hard_failures"])
            + ". Nothing was submitted.",
            hard_failures=run["summary"]["hard_failures"],
            run_id=run["run_id"],
        )

    def go() -> dict[str, Any]:
        with store.tx() as cur:
            did = store.next_id(cur, tenant_id, "fpa_target_decision", "tdc")
            ev = store.event(
                cur,
                tenant_id,
                "finance.target.submitted_to_g1",
                actor_type="human",
                actor_id=user_id,
                correlation_id=f"targets:{package_id}",
                origin_service=ORIGIN,
                reason=note[:300] or None,
                process_id=pkg["process_id"],
                work_item_id=item["id"],
                before_state="READY_FOR_REVIEW",
                after_state="SUBMITTED_TO_G1",
                payload={
                    "package": package_id,
                    "revision": latest["revision_no"],
                    "revision_id": latest["id"],
                    "content_hash": latest["content_hash"],
                    "calc_run": run["run_id"],
                    "baseline": latest["content"]["baseline_ref"]["id"],
                    "project": pkg["project_id"],
                    "is_official_target": False,
                    "is_approved_budget": False,
                },
                idempotency_key=f"target_submitted:{latest['id']}",
            )
            cur.execute(
                "INSERT INTO fpa_target_decision (tenant_id, id, revision_id, kind, actor, actor_role, reason, "
                "content_hash, calc_run_id, process_id, event_id) VALUES (%s,%s,%s,'SUBMITTED_TO_G1',%s,'preparer',"
                "%s,%s,%s,%s,%s)",
                (
                    tenant_id,
                    did,
                    latest["id"],
                    user_id,
                    note or "Submitted to G1.",
                    latest["content_hash"],
                    run["run_id"],
                    pkg["process_id"],
                    ev["id"],
                ),
            )
            resp = {
                "package_id": package_id,
                "revision": latest["revision_no"],
                "revision_id": latest["id"],
                "content_hash": latest["content_hash"],
                "status": "SUBMITTED_TO_G1",
                "decision_id": did,
                "calc_run": run["run_id"],
                "event_id": ev["id"],
            }
            _remember(cur, tenant_id, key, f"submit:{package_id}", req, user_id, resp)
        return resp

    resp = _once(tenant_id, key, f"submit:{package_id}", req, go)
    from auto_ontology.server.work import runtime  # noqa: PLC0415

    work: dict[str, Any]
    try:
        runtime.submit(
            tenant_id,
            user_id,
            pkg["process_id"],
            item["step_instance_id"],
            {"submitted": True, **({"note": note[:2000]} if note else {})},
            item["version"],
        )
        work = {
            "submitted": True,
            "next": "The system re-checks the package, then G1 goes to the Head of FP&A.",
        }
    except (
        HTTPException
    ) as exc:  # the freeze stands; the Work step is submitted by its owner in Work
        d = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        work = {
            "submitted": False,
            "reason": d.get("message"),
            "next": "Submit 'Define financial targets' in Work: the frozen revision is its evidence.",
        }
    return {
        **resp,
        "work_step": work,
        "is_official_target": False,
        "is_approved_budget": False,
    }


# ----------------------------------------------------------------------------------------------- G1 (Work)


def _facts(rev: dict[str, Any]) -> list[dict[str, Any]]:
    c = rev["content"]
    out = [
        {
            "id": "revision",
            "label": "Target revision",
            "value": f"{rev['package_id']} r{rev['revision_no']}",
        },
        {
            "id": "baseline",
            "label": "Baseline",
            "value": f"{c['baseline_ref']['id']} ({c['baseline_ref']['use_class']})",
        },
        {"id": "calendar", "label": "Target months", "value": c["calendar"]["label"]},
    ]
    for t in c["targets"]:
        out.append(
            {
                "id": f"target.{t['metric_id']}",
                "label": defs.label(t["metric_id"], c["fiscal_year"]),
                "value": t.get("value") if t.get("value") is not None else "missing",
            }
        )
    for i, cond in enumerate(c.get("conditions") or []):
        out.append({"id": f"condition.{i + 1}", "label": "Condition", "value": cond})
    return out


def acknowledgements_required(
    rev: dict[str, Any], run: dict[str, Any] | None
) -> list[str]:
    c = rev["content"]
    out = []
    if c["baseline_ref"].get("use_class") == "YTD_ONLY":
        out.append("ytd_only_baseline")
    fin = ((run or {}).get("output") or {}).get("financial") or {}
    if fin.get("status") != "FINANCIALLY_VERIFIED":
        out.append("not_financially_validated")
    out.append("group_is_sum_of_entities")
    return out


def candidate(tenant_id: str, proc: dict[str, Any]) -> dict[str, Any]:
    """The G1 candidate (§12.2): the exact submitted revision and its content hash; empty hash when nothing is
    submitted (the gate's own controls then fail closed)."""
    pkg = store.q(
        "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND process_id=%s ORDER BY created_at DESC "
        "LIMIT 1",
        (tenant_id, proc["id"]),
        one=True,
    )
    if not pkg:
        return {
            "kind": "target_package",
            "ref": None,
            "hash": "",
            "totals": {},
            "facts": [
                {
                    "id": "none",
                    "label": "Target package",
                    "value": "No target package yet",
                }
            ],
        }
    sub = _pending_submission(tenant_id, pkg) or (
        (lambda a: (a, {"calc_run_id": None}) if a else None)(_approved(tenant_id, pkg))
    )
    if not sub:
        return {
            "kind": "target_package",
            "ref": pkg["id"],
            "hash": "",
            "totals": {},
            "facts": [
                {
                    "id": "none",
                    "label": "Target package",
                    "value": "No revision submitted to G1",
                }
            ],
        }
    rev, d = sub
    run = (
        store.q(
            "SELECT * FROM fpa_target_calc_run WHERE tenant_id=%s AND id=%s",
            (tenant_id, d.get("calc_run_id")),
            one=True,
        )
        if d.get("calc_run_id")
        else _last_run(tenant_id, rev["id"])
    )
    c = rev["content"]
    return {
        "kind": "target_package",
        "ref": f"{pkg['id']}:r{rev['revision_no']}",
        "revision_id": rev["id"],
        "hash": rev["content_hash"],
        "baseline_ref": c["baseline_ref"]["id"],
        "baseline_hash": c["baseline_ref"]["hash"],
        "fiscal_year": c["fiscal_year"],
        "currency": c["currency"],
        "metrics": list(defs.HEADLINE),
        "control_manifest_ref": (run or {}).get("id"),
        "evidence_manifest_ref": (run or {}).get("result_hash"),
        "simulation_run_refs": [r["run_id"] for r in c.get("scenario_refs") or []],
        "optimization_run_refs": [
            r["candidate_id"] for r in c.get("optimization_refs") or []
        ],
        "qualified_assumptions": c.get("conditions") or [],
        "acknowledgements_required": acknowledgements_required(rev, run),
        "totals": {t["metric_id"]: t.get("value") for t in c["targets"]},
        "version": rev["revision_no"],
        "facts": _facts(rev),
    }


def authors(tenant_id: str, package_id: str) -> set[str]:
    """Everyone who wrote a revision of the package or submitted one: never its G1 approver (TP-H12)."""
    rows = store.q(
        "SELECT created_by FROM fpa_target_revision WHERE tenant_id=%s AND package_id=%s",
        (tenant_id, package_id),
    )
    subs = store.q(
        "SELECT d.actor FROM fpa_target_decision d JOIN fpa_target_revision r ON r.tenant_id=d.tenant_id "
        "AND r.id=d.revision_id WHERE d.tenant_id=%s AND r.package_id=%s AND d.kind='SUBMITTED_TO_G1'",
        (tenant_id, package_id),
    )
    return {r["created_by"] for r in rows} | {r["actor"] for r in subs}


def decision_guard(
    tenant_id: str,
    user_id: str,
    proc: dict[str, Any],
    step: dict[str, Any],
    route: str,
    extras: dict[str, Any],
) -> None:
    """Work calls this before confirming a decision on a Budgeting & FP&A gate. For the target G1's approving route:
    the exact hash, independence from the preparers, and the qualifications acknowledged (§11.4 confirm dialog)."""
    g = step.get("gate") if isinstance(step.get("gate"), dict) else None
    if not g or g.get("id") != "G1" or not _ws_of_process(tenant_id, proc["id"]):
        return
    if not flags.enabled():
        raise _err(503, "NOT_ENABLED", "Target setting is switched off: G1 waits.")
    r = next((x for x in step.get("routes") or [] if x.get("key") == route), {})
    if r.get("rework"):
        return  # sending back is always possible
    cand = candidate(tenant_id, proc)
    if not cand.get("hash"):
        raise _err(
            409, "NO_SUBMITTED_REVISION", "No target revision is submitted to G1."
        )
    exp = extras.get("expected_candidate_hash")
    if not exp:
        raise _err(
            428,
            "CANDIDATE_HASH_REQUIRED",
            "Approve the exact target revision: confirm its content hash.",
        )
    if exp != cand["hash"]:
        raise _err(
            409,
            "STALE_CANDIDATE",
            "The target revision changed since you opened it: review the new one.",
            expected=exp,
            current=cand["hash"],
        )
    pkg_id = str(cand["ref"]).split(":")[0]
    if user_id in authors(tenant_id, pkg_id):
        raise _err(
            403,
            "SEGREGATION_OF_DUTIES",
            "You prepared or submitted this target package: someone else approves it.",
        )
    acks = set(extras.get("acknowledgements") or [])
    missing = [a for a in cand.get("acknowledgements_required") or [] if a not in acks]
    if missing:
        raise _err(
            422,
            "QUALIFICATIONS_NOT_ACKNOWLEDGED",
            "Acknowledge the package's qualifications before approving.",
            missing=missing,
            labels={m: ACKS.get(m, m) for m in missing},
        )


def on_g1_passed(
    cur: Any, tenant_id: str, proc: dict[str, Any], review_id: str | None, decider: str
) -> None:
    """G1 passed its post-gate review: mark exactly the decided revision APPROVED_FOR_BUDGET_SUBMISSIONS, in the
    review's transaction (TP-13…16 one governed transition; idempotent)."""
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
            "G1 passed without a review record: the target set is not approved."
        )
    rev = cur.execute(
        "SELECT r.* FROM fpa_target_revision r JOIN fpa_target_package p ON p.tenant_id=r.tenant_id AND "
        "p.id=r.package_id WHERE r.tenant_id=%s AND p.process_id=%s AND r.content_hash=%s ORDER BY r.revision_no DESC "
        "LIMIT 1",
        (tenant_id, proc["id"], rv["candidate_hash"]),
    ).fetchone()
    if not rev:
        raise RuntimeError(
            "The decided target revision was not found: the target set is not approved."
        )
    rev = store.row(rev)
    if cur.execute(
        "SELECT 1 FROM fpa_target_decision WHERE tenant_id=%s AND revision_id=%s AND "
        "kind='APPROVED_FOR_BUDGET_SUBMISSIONS'",
        (tenant_id, rev["id"]),
    ).fetchone():
        return
    man = cur.execute(
        "SELECT manifest_hash FROM decision_evidence_manifest WHERE tenant_id=%s AND "
        "decision_record_id=%s",
        (tenant_id, rv["decision_id"]),
    ).fetchone()
    pkg = cur.execute(
        "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND id=%s",
        (tenant_id, rev["package_id"]),
    ).fetchone()
    did = store.next_id(cur, tenant_id, "fpa_target_decision", "tdc")
    ev = store.event(
        cur,
        tenant_id,
        "finance.target.approved_for_budget_submissions",
        actor_type="system",
        actor_id=ORIGIN,
        correlation_id=f"targets:{rev['package_id']}",
        origin_service=ORIGIN,
        process_id=proc["id"],
        decision_id=rv["decision_id"],
        before_state="SUBMITTED_TO_G1",
        after_state="APPROVED_FOR_BUDGET_SUBMISSIONS",
        payload={
            "package": rev["package_id"],
            "revision": rev["revision_no"],
            "revision_id": rev["id"],
            "content_hash": rev["content_hash"],
            "decided_by": decider,
            "gate_review": review_id,
            "decision_manifest_hash": (man or {}).get("manifest_hash"),
            "project": pkg["project_id"],
            "is_official_target": True,
            "is_approved_budget": False,
        },
        idempotency_key=f"target_approved:{rev['id']}",
    )
    cur.execute(
        "INSERT INTO fpa_target_decision (tenant_id, id, revision_id, kind, actor, actor_role, reason, content_hash, "
        "process_id, work_decision_id, event_id) VALUES (%s,%s,%s,'APPROVED_FOR_BUDGET_SUBMISSIONS',%s,'head_fpa',%s,"
        "%s,%s,%s,%s)",
        (
            tenant_id,
            did,
            rev["id"],
            decider,
            "G1 approved and its post-gate review passed.",
            rev["content_hash"],
            proc["id"],
            rv["decision_id"],
            ev["id"],
        ),
    )
    cur.execute(
        "INSERT INTO fpa_target_approval_link (tenant_id, revision_id, work_decision_id, gate_id, gate_review_id, "
        "decision_manifest_hash, content_hash, decider) VALUES (%s,%s,%s,'G1',%s,%s,%s,%s)",
        (
            tenant_id,
            rev["id"],
            rv["decision_id"],
            review_id,
            (man or {}).get("manifest_hash"),
            rev["content_hash"],
            decider,
        ),
    )


def approved_for_process(
    tenant_id: str, user_id: str, process_id: str
) -> dict[str, Any]:
    """The official G1-approved target set of a process (§8.3 ``/approved/{process_id}``): only after a passed G1."""
    scope(tenant_id, user_id)
    pkg = store.q(
        "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND process_id=%s",
        (tenant_id, process_id),
        one=True,
    )
    if not pkg:
        raise _err(404, "NOT_FOUND", "No target package for this process.")
    _s, pkg = _readable(tenant_id, user_id, pkg["id"])
    a = _approved(tenant_id, pkg)
    if not a:
        raise _err(
            409, "NOT_APPROVED", "No target set of this process is approved at G1."
        )
    link = store.q(
        "SELECT * FROM fpa_target_approval_link WHERE tenant_id=%s AND revision_id=%s",
        (tenant_id, a["id"]),
        one=True,
    )
    return {
        "process_id": process_id,
        "approved_target_set": _public(
            tenant_id, pkg, a, user_id=user_id, with_comparisons=False
        ),
        "approval": link,
        "is_approved_budget": False,
        "next": "Budget submissions follow in their own process (Steps 07+); no budget is approved here.",
    }


def project_status(tenant_id: str, project_id: str) -> str | None:
    """For the project's lifecycle (closure policy): the package's state in a word, or None without a package."""
    try:
        store.ensure()
        pkg = _package_for_project(tenant_id, project_id)
    except Exception:  # noqa: BLE001 — a missing store is an absent artifact, never an error page
        return None
    if not pkg:
        return None
    if _approved(tenant_id, pkg):
        return "approved_for_budget_submissions"
    if _pending_submission(tenant_id, pkg):
        return "submitted_to_g1"
    return "draft"


def approved_hash(tenant_id: str, project_id: str) -> str | None:
    pkg = _package_for_project(tenant_id, project_id)
    a = _approved(tenant_id, pkg) if pkg else None
    return a["content_hash"] if a else None


def project_references(tenant_id: str, project_id: str) -> list[dict[str, Any]]:
    """Project Space → Artifacts & evidence: the package and its revisions as references (no figures)."""
    try:
        store.ensure()
        pkg = _package_for_project(tenant_id, project_id)
    except Exception:  # noqa: BLE001
        log.warning("target references unreadable for %s", tenant_id, exc_info=True)
        return []
    if not pkg:
        return []
    names = _names(tenant_id)
    rows = store.q(
        "SELECT * FROM fpa_target_revision WHERE tenant_id=%s AND package_id=%s ORDER BY revision_no DESC",
        (tenant_id, pkg["id"]),
    )
    decs = _decisions(tenant_id, [r["id"] for r in rows])
    latest = rows[0]["revision_no"] if rows else 0
    out = []
    for r in rows[:10]:
        st = status_of(tenant_id, pkg, r, latest, decs, check_baseline=False)
        out.append(
            {
                "type": "target_package",
                "ref": f"{pkg['id']}:r{r['revision_no']}",
                "title": f"FY{pkg['fiscal_year']} target package · revision {r['revision_no']}",
                "status": STATUS_LABELS.get(st, st),
                "hash": r["content_hash"],
                "version": f"{pkg['id']} r{r['revision_no']} · baseline {r['baseline_id']}",
                "owner": names.get(r["created_by"], "a member"),
                "at": r["created_at"],
                "note": "Targets, not a budget: an approved target set feeds budget submissions.",
            }
        )
    return out


# ----------------------------------------------------------------------------------------------- brief, audit, cockpit


def decision_brief(tenant_id: str, user_id: str, package_id: str) -> dict[str, Any]:
    """The deterministic G1 brief (§10.2 steps 5–8): the headline targets with their basis, findings, blockers, the
    routes Work allows and the widgets to open — every figure a field of the revision or its calculation run."""
    _s, pkg = _readable(tenant_id, user_id, package_id)
    sub = _pending_submission(tenant_id, pkg)
    rev = (
        sub[0] if sub else (_approved(tenant_id, pkg) or _latest(tenant_id, package_id))
    )
    view = _public(tenant_id, pkg, rev, user_id=user_id)
    run = view.get("calculation") or {}
    head = []
    for t in view["targets"]:
        if not t["headline"]:
            continue
        rows = next(
            (
                c["rows"]
                for c in view.get("comparisons") or []
                if c["metric_id"] == t["metric_id"]
            ),
            [],
        )
        basis = next(
            (
                r
                for r in rows
                if r["status"] == "AVAILABLE" and r["comparable_as_annual"]
            ),
            None,
        )
        head.append(
            {
                "metric_id": t["metric_id"],
                "label": t["label"],
                "value": t.get("value"),
                "basis": basis,
                "value_class": view["value_class"],
            }
        )
    checks = run.get("checks") or []
    findings = [
        {"id": c["id"], "title": c["title"], "detail": c["detail"]}
        for c in checks
        if c["severity"] == "ADVISORY" and c["outcome"] == "FAIL"
    ]
    blockers = [
        {"id": c["id"], "title": c["title"], "detail": c["detail"]}
        for c in checks
        if c["severity"] == "HARD" and c["outcome"] == "FAIL"
    ]
    proc = _proc_row(tenant_id, pkg["process_id"])
    from auto_ontology.server.work import runtime  # noqa: PLC0415

    routes = []
    try:
        d = runtime.version(tenant_id, proc["template_version_id"])["definition"]
        st = next((s for s in d["steps"] if s.get("key") == "approve"), {})
        routes = [
            {"key": r["key"], "title": r["title"]} for r in st.get("routes") or []
        ]
    except Exception:  # noqa: BLE001
        routes = []
    return {
        "package_id": package_id,
        "revision": rev["revision_no"],
        "content_hash": rev["content_hash"],
        "decision_question": f"Approve the FY{pkg['fiscal_year']} target set for budget submissions?",
        "summary": f"{len(head)} headline targets on the "
        f"{view['baseline']['use_class'].replace('_', ' ').lower().replace('ytd', 'YTD')} baseline; "
        f"{_count(len(blockers), 'hard blocker')}, {_count(len(findings), 'finding')} to weigh.",
        "headline": head,
        "findings": findings,
        "hard_blockers": blockers,
        "conditions": view["conditions"],
        "allowed_options": routes,
        "recommendation": None,
        "recommendation_note": "No recommendation: the deterministic brief states facts; the Head of FP&A decides.",
        "widget_refs": ["PLAN-01", "PLAN-04"],
        "evidence_refs": [
            f"fpa_target_revision:{rev['id']}",
            f"fpa_baseline:{view['baseline']['id']}",
        ]
        + ([f"fpa_target_calc_run:{run['run_id']}"] if run else []),
        "next_if_approved": "The target set is approved for budget submissions. Budget submissions, consolidation, "
        "approval and publication follow in their own process; no budget is approved at G1.",
        "is_approved_budget": False,
    }


def audit(tenant_id: str, user_id: str, package_id: str) -> dict[str, Any]:
    _s, pkg = _readable(tenant_id, user_id, package_id)
    ev = store.q(
        "SELECT id, event_type, actor_type, actor_id, occurred_at, reason, payload, hash FROM work_event WHERE "
        "tenant_id=%s AND origin_service=%s AND payload->>'package'=%s ORDER BY id",
        (tenant_id, ORIGIN, package_id),
    )
    names = _names(tenant_id)
    for e in ev:
        e["actor_name"] = names.get(
            e["actor_id"], "the system" if e["actor_type"] == "system" else "a member"
        )
    return {"package_id": package_id, "events": ev}


def approval_view(tenant_id: str, user_id: str, item_id: str) -> dict[str, Any]:
    """The Task Cockpit G1 card: the exact candidate, its hash, the routes, what must be acknowledged — or
    ``applies: false`` for any other item (calm, no existence disclosure)."""
    from auto_ontology.server.work import items, permissions, runtime  # noqa: PLC0415

    require_enabled()
    it = items.get(tenant_id, user_id, item_id)
    if (
        it.get("type") != "approval"
        or not it.get("process_id")
        or not _ws_of_process(tenant_id, it["process_id"])
    ):
        return {"applies": False}
    proc = runtime.get_process(tenant_id, user_id, it["process_id"])
    cand = candidate(tenant_id, proc)
    pkg = store.q(
        "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND process_id=%s",
        (tenant_id, proc["id"]),
        one=True,
    )
    out: dict[str, Any] = {
        "applies": True,
        "item_id": item_id,
        "process_id": proc["id"],
        "expected_candidate_hash": cand.get("hash") or None,
        "acknowledgements": [
            {"key": k, "label": ACKS[k]}
            for k in cand.get("acknowledgements_required") or []
        ],
    }
    if not pkg or not cand.get("hash"):
        out["note"] = "No target revision is submitted to G1 yet."
        return out
    try:
        out["brief"] = decision_brief(tenant_id, user_id, pkg["id"])
        rev = _revision(tenant_id, pkg["id"], int(cand["version"]))
        out["package"] = _public(tenant_id, pkg, rev, user_id=user_id)
    except HTTPException as exc:
        d = exc.detail if isinstance(exc.detail, dict) else {}
        out["note"] = d.get("message") or "The target package is not available to you."
        return out
    sod = user_id in authors(tenant_id, pkg["id"])
    perms = permissions.permissions_of(tenant_id, user_id)
    allowed = items.allowed_actions(
        it, user_id, perms, permissions.roles_of(tenant_id, user_id)
    )
    out["can_decide"] = (
        "decide" in allowed and not sod and it.get("state") == "AWAITING_APPROVAL"
    )
    out["why_not"] = (
        "You prepared or submitted this package: someone else approves it."
        if sod
        else None
        if out["can_decide"]
        else "Only the Head of FP&A who owns this approval decides it."
    )
    out["work_item_version"] = it.get("version")
    return out


def latest_for_reader(tenant_id: str, user_id: str) -> dict[str, Any]:
    """The organisation's most relevant package for the widgets: the newest approved, else the newest one the
    reader may see (no existence disclosure otherwise)."""
    s = scope(tenant_id, user_id)
    pkg = latest_package(tenant_id)
    if not pkg:
        return {"package_id": None}
    ents = set(
        (_latest(tenant_id, pkg["id"])["content"].get("scope") or {}).get("entity_ids")
        or []
    )
    if not ents <= _visible_entities(tenant_id, s):
        return {"package_id": None}
    return {"package_id": pkg["id"], "project_id": pkg["project_id"]}


def latest_package(tenant_id: str) -> dict[str, Any] | None:
    r = store.q(
        "SELECT p.* FROM fpa_target_package p JOIN fpa_target_revision r ON r.tenant_id=p.tenant_id AND "
        "r.package_id=p.id JOIN fpa_target_decision d ON d.tenant_id=r.tenant_id AND d.revision_id=r.id AND "
        "d.kind='APPROVED_FOR_BUDGET_SUBMISSIONS' WHERE p.tenant_id=%s ORDER BY d.created_at DESC LIMIT 1",
        (tenant_id,),
        one=True,
    )
    return r or store.q(
        "SELECT * FROM fpa_target_package WHERE tenant_id=%s ORDER BY created_at DESC LIMIT 1",
        (tenant_id,),
        one=True,
    )


def project_activity(tenant_id: str, user_id: str, project_id: str) -> dict[str, Any]:
    scope(tenant_id, user_id)
    from auto_ontology.server.projects import service as ps  # noqa: PLC0415

    ps._visible(tenant_id, user_id, project_id)  # noqa: SLF001
    ev = store.q(
        "SELECT id, event_type, actor_type, actor_id, occurred_at, reason, payload, hash FROM work_event "
        "WHERE tenant_id=%s AND origin_service=%s AND payload->>'project'=%s ORDER BY id DESC LIMIT 200",
        (tenant_id, ORIGIN, project_id),
    )
    return {"project_id": project_id, "events": ev}
