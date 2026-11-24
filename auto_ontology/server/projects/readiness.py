"""Two readiness policies, never one (Step 04 §3 P4-03; S04-R4-02, R4-15).

1. **Project-start readiness** — may a W01 project be *initiated*? Needs: the template's data entities readable with
   rows (live, through the module's binding), a closed actuals cutoff, and no failed hard data-quality check other than
   provenance. A data need that is present but not certified is ``NOT_VERIFIED`` — shown as such, never as ready — and,
   under the explicit start policy below, allows a project marked **Data review required**.
2. **Financial certification** — may an *official* baseline be signed off or targets be approved? Since Step 05 this
   is the Financial Baseline Package's own state (``baseline/service.py``): sign-off only on a package whose hard
   controls pass on the current source, target approval only on an accepted current package. Without a package it is
   ``BLOCKED`` and :func:`require_certified` refuses.

The statuses come from rows and from the Step 01 quality report (``docs/data/evidence/step01_readiness_<tenant>.json``,
the checker's own output) — a server-side policy, never a model's judgement. ``VERIFIED_READY`` is only ever returned
for a certified product; nothing here turns an absent proof into a green state.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from auto_ontology.server.fpa import data

EVIDENCE = Path(__file__).resolve().parents[3] / "docs" / "data" / "evidence"
STATES = ("VERIFIED_READY", "PARTIAL", "MISSING", "STALE", "NOT_VERIFIED", "BLOCKED")
#: the explicit start policy (§3 P4-03): NOT_VERIFIED data may start a project marked "Data review required"; set
#: FF_PROJECT_START_REQUIRE_VERIFIED=1 (a production path) to require VERIFIED_READY for initiation as well
START_POLICY_FLAG = "FF_PROJECT_START_REQUIRE_VERIFIED"
MASTER_CHECKS = {
    "legal_entity": ("DQ-01", "DQ-02", "DQ-03"),
    "business_unit": ("DQ-01", "DQ-02", "DQ-03"),
    "cost_center": ("DQ-01", "DQ-02", "DQ-03"),
    "gl_account": ("DQ-01", "DQ-02", "DQ-07"),
    "fiscal_period": ("DQ-01", "DQ-04"),
}
#: what an official W01 baseline/target approval needs certified (Step 05/06 input contract)
CERTIFIED_PRODUCTS = ("finance.actuals", "finance.balance_snapshot")
BLOCKED_ACTIONS = ("baseline_signoff", "target_approval")


def start_policy() -> dict[str, Any]:
    strict = os.environ.get(START_POLICY_FLAG, "0").strip().lower() in (
        "1",
        "true",
        "on",
        "yes",
    )
    return {
        "id": "verified_only" if strict else "initiate_with_data_review",
        "allows_not_verified": not strict,
        "text": (
            "Projects start only on verified data."
            if strict
            else "A project may start on data that is present but not yet certified; it is marked Data review "
            "required, and official baseline sign-off and target approval stay blocked until certified."
        ),
        "flag": START_POLICY_FLAG,
    }


@lru_cache(maxsize=16)
def _evidence_file(tenant_id: str, mtime: float) -> dict[str, Any] | None:
    try:
        return json.loads((EVIDENCE / f"step01_readiness_{tenant_id}.json").read_text())
    except (OSError, ValueError):
        return None


def evidence(tenant_id: str) -> dict[str, Any] | None:
    """The organisation's latest Step 01 quality report, or None (then nothing is verified)."""
    f = EVIDENCE / f"step01_readiness_{tenant_id}.json"
    try:
        m = f.stat().st_mtime
    except OSError:
        return None
    return _evidence_file(tenant_id, m)


def _report_ref(ev: dict[str, Any] | None, tenant_id: str) -> dict[str, Any] | None:
    if not ev:
        return None
    return {
        "kind": "quality_report",
        "ref": f"docs/data/evidence/step01_readiness_{tenant_id}.json",
        "checker": ev.get("checker_version"),
        "generated_at": ev.get("generated_at"),
        "git_commit": (ev.get("git_commit") or "")[:12],
        "cutoff": ev.get("cutoff"),
    }


def assess(tenant_id: str, needs: list[str], live_cutoff: str | None) -> dict[str, Any]:
    """Per data need: rows now, the quality report's verdict and the honest state; then the two policies."""
    ev = evidence(tenant_id)
    checks = {c["id"]: c for c in (ev or {}).get("checks") or []}
    products = (ev or {}).get("data_products") or []
    by_entity = {e: p for p in products for e in p.get("contract_entities") or []}
    hard_failed = [
        c
        for c in checks.values()
        if c.get("severity") == "hard"
        and c.get("outcome") == "FAILED"
        and c["id"] != "DQ-18"
    ]
    provenance = (checks.get("DQ-18") or {}).get("outcome")
    items: list[dict[str, Any]] = []
    for e in needs:
        try:
            rows = len(data.read(tenant_id, e, _allow_restricted=True))
            detail = None
        except data.NeedsSetup as exc:
            rows, detail = 0, str(exc)
        it: dict[str, Any] = {
            "data_need": e,
            "rows": rows,
            "source": "warehouse via the module's contract binding",
        }
        prod = by_entity.get(e)
        if prod:
            it.update(
                {
                    "product": prod.get("product_id"),
                    "content_hash": (prod.get("content_hash") or {}).get(e),
                    "provenance": prod.get("provenance_tier"),
                    "certification": (prod.get("certification") or {}).get("state"),
                    "lifecycle": prod.get("lifecycle"),
                    "period_range": prod.get("period_range"),
                }
            )
        if rows == 0:
            it.update(
                state="MISSING",
                reason=detail or "No rows in the warehouse for this entity.",
            )
        elif ev is None:
            it.update(
                state="NOT_VERIFIED",
                reason="Rows are present, but no quality report exists for this organisation.",
            )
        elif ev.get("cutoff") and live_cutoff and ev["cutoff"] != live_cutoff:
            it.update(
                state="STALE",
                reason=f"The quality report checked cutoff {ev['cutoff']}; the books are now "
                f"closed through {live_cutoff}. Re-run the data checks.",
            )
        elif hard_failed:
            it.update(
                state="BLOCKED",
                reason="Hard data-quality check(s) failed: "
                + ", ".join(
                    f"{c['id']} {c.get('title', '')}".strip() for c in hard_failed
                ),
            )
        elif (
            prod
            and (prod.get("certification") or {}).get("state") == "certified"
            and provenance == "PASS"
            and (prod.get("certification") or {}).get("approvals")
        ):
            it.update(
                state="VERIFIED_READY",
                reason="Certified data product with named approvals.",
            )
        else:
            basis = (
                ", ".join(MASTER_CHECKS.get(e, ()))
                if not prod
                else ", ".join(
                    k for k, v in (prod.get("quality") or {}).items() if v == "PASS"
                )
            )
            it.update(
                state="NOT_VERIFIED",
                reason=(
                    "Quality checks pass"
                    + (f" ({basis})" if basis else "")
                    + ", but the data is not "
                    "certified: provenance is "
                    + (prod or {}).get("provenance_tier", "warehouse-seeded")
                    + " (no source-to-ETL run, DQ-18)"
                    + (", certification candidate with no approvals" if prod else "")
                    + "."
                ),
            )
        items.append(it)
    pol = start_policy()
    blocking = [i for i in items if i["state"] in ("MISSING", "BLOCKED", "STALE")] + (
        [i for i in items if i["state"] == "NOT_VERIFIED"]
        if not pol["allows_not_verified"]
        else []
    )
    review = any(i["state"] != "VERIFIED_READY" for i in items)
    start = {
        "allowed": not blocking,
        "data_review_required": bool(review and not blocking),
        "blockers": [
            f"{i['data_need']}: {i['state'].replace('_', ' ').lower()} — {i['reason']}"
            for i in blocking
        ],
        "policy": pol,
    }
    badges = []
    if provenance == "FAILED" or any(
        i.get("provenance") == "warehouse-seeded" for i in items
    ):
        badges.append(
            {
                "id": "warehouse_seeded",
                "label": "Warehouse-seeded",
                "detail": "No pipeline run produced these rows (DQ-18): they are not ETL-proven.",
            }
        )
    outlook = ((ev or {}).get("period_classes") or {}).get(
        "FY2026_full_year_outlook"
    ) or {}
    if outlook.get("status") == "BLOCKED":
        badges.append(
            {
                "id": "outlook_missing",
                "label": "FY2026 outlook missing",
                "detail": outlook.get("reason") or "No released full-year outlook.",
            }
        )
    return {
        "items": items,
        "start": start,
        "certification": certification(tenant_id, ev),
        "badges": badges,
        "report": _report_ref(ev, tenant_id),
    }


def certification(
    tenant_id: str,
    ev: dict[str, Any] | None = None,
    *,
    project_id: str | None = None,
    baseline_id: str | None = None,
) -> dict[str, Any]:
    """Whether official financial actions may rely on the data — separately from whether a project may start.

    Step 05 wired the real check (R4-15): **baseline sign-off** (the Financial Controller's certification) is allowed
    only on a Financial Baseline Package whose hard controls DQ-B01…B15 and MET-01 pass on the source as it is now;
    **target approval** only on an accepted, current package (a ``YTD_ONLY`` one is a qualified reference). Fails
    closed: no package, no sign-off. The Step 01 report's verdicts (provenance warehouse-seeded, no released outlook)
    travel as qualifications, not as a second gate: the package's own controls are the evidence."""
    ev = ev if ev is not None else evidence(tenant_id)
    try:
        from auto_ontology.server.baseline import service as baseline  # noqa: PLC0415

        st = baseline.certification_state(
            tenant_id, project_id=project_id, baseline_id=baseline_id
        )
    except Exception as exc:  # noqa: BLE001 — an unreadable baseline store blocks, never allows
        st = {
            a: {
                "allowed": False,
                "reasons": [
                    f"The baseline state is unreadable ({type(exc).__name__})."
                ],
            }
            for a in BLOCKED_ACTIONS
        }
    blocks = [a for a in BLOCKED_ACTIONS if not st[a]["allowed"]]
    reasons: list[str] = []
    for a in BLOCKED_ACTIONS:
        for r in st[a]["reasons"]:
            if r not in reasons:
                reasons.append(r)
    qualifications: list[str] = []
    if ev:
        dq18 = next((c for c in ev.get("checks") or [] if c["id"] == "DQ-18"), None)
        if not dq18 or dq18.get("outcome") != "PASS":
            qualifications.append(
                "Synthetic demo data loaded into the warehouse (DQ-18): never a live source."
            )
        outlook = (ev.get("period_classes") or {}).get("FY2026_full_year_outlook") or {}
        if outlook.get("status") != "READY":
            qualifications.append(
                "No released FY2026 full-year outlook: a baseline is a qualified YTD-only reference."
            )
    return {
        "state": "BLOCKED" if blocks else "CERTIFIED",
        "blocks": blocks,
        "reasons": reasons,
        "actions": st,
        "qualifications": qualifications,
        "note": "Baseline sign-off needs a financial baseline whose hard controls pass; target approval at G1 needs "
        "an accepted one. G1 approves targets for budget submissions, never an approved budget.",
    }


def require_certified(
    tenant_id: str,
    action: str,
    *,
    project_id: str | None = None,
    baseline_id: str | None = None,
) -> None:
    """The blocking contract for official financial actions (S04-R4-03 / R4-15), called by the baseline
    certification (``baseline_signoff``) and for Step 06 target approval (``target_approval``). Raises 422
    NOT_CERTIFIED while the action is blocked."""
    if action not in BLOCKED_ACTIONS:
        raise ValueError(f"unknown financial action {action}")
    c = certification(tenant_id, project_id=project_id, baseline_id=baseline_id)
    if action in c["blocks"]:
        raise HTTPException(
            422,
            {
                "code": "NOT_CERTIFIED",
                "action": action,
                "message": f"{action.replace('_', ' ').capitalize()} is blocked until the data is "
                "certified.",
                "errors": c["actions"][action]["reasons"],
            },
        )
