"""The target gate checks (Step 06 §9.1, §12.2) registered into Work, and the G1 decision guard.

Work loads this provider on first use (``work/gates.PROVIDERS``). Each check reads the target store and the baseline
service — never a model — and fails closed when Target Processing is switched off or a source cannot be read. They are
named in the ``pp_targets_fy`` template: on the analyst's forms (``gates``), in the system validations (``checks``) and
in G1's controls, which the post-gate review runs again on the exact decided candidate. All are hard: a Head of FP&A
business override never passes them (TP-H12, TP-055).
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException

from auto_ontology.server.work import gate_review, gates
from auto_ontology.server.work.gates import Check, Ctx, Result

from . import calc, flags, service, store

log = logging.getLogger(__name__)
MODULE = "budgeting_fpa"


def _off() -> Result | None:
    if not flags.enabled():
        return Result(
            False,
            "targets_off",
            "Target setting is switched off (FF_TARGETS_V1=0).",
            unavailable=True,
        )
    return None


def _pkg(ctx: Ctx) -> dict[str, Any] | None:
    pid = (ctx.process or {}).get("id")
    return (
        store.q(
            "SELECT * FROM fpa_target_package WHERE tenant_id=%s AND process_id=%s",
            (ctx.tenant_id, pid),
            one=True,
        )
        if pid
        else None
    )


def _submitted(
    ctx: Ctx,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Result | None]:
    off = _off()
    if off:
        return None, None, off
    pkg = _pkg(ctx)
    if not pkg:
        return (
            None,
            None,
            Result(
                False, "no_package", "No target package exists in this project yet."
            ),
        )
    sub = service._pending_submission(ctx.tenant_id, pkg)  # noqa: SLF001
    if not sub:
        return (
            pkg,
            None,
            Result(
                False,
                "not_submitted",
                "No target revision is submitted to G1 (a checkbox alone is "
                "not a target set).",
            ),
        )
    return pkg, sub[0], None


def _baseline_accepted(ctx: Ctx, p: dict[str, Any]) -> Result:
    off = _off()
    if off:
        return off
    proj = (ctx.process or {}).get("project_id")
    if not proj:
        return Result(False, "no_project", "The process belongs to no project.")
    from auto_ontology.server.baseline import service as bsv  # noqa: PLC0415

    try:
        ref = bsv.require_accepted(ctx.tenant_id, proj)
    except HTTPException as exc:
        d = exc.detail if isinstance(exc.detail, dict) else {"message": str(exc.detail)}
        return Result(
            False, str(d.get("code") or "not_accepted").lower(), str(d.get("message"))
        )
    pkg = _pkg(ctx)
    if (
        pkg
    ):  # a package pins its baseline: a newer accepted one makes it stale until rebased
        latest = service._latest(ctx.tenant_id, pkg["id"])  # noqa: SLF001
        b = latest["content"]["baseline_ref"]
        if b["id"] != ref["baseline_ref"] or b["hash"] != ref["baseline_content_hash"]:
            return Result(
                False,
                "baseline_superseded",
                f"The targets use baseline {b['id']}; {ref['baseline_ref']} is "
                "now accepted: rebase the targets.",
            )
    return Result(
        True,
        "baseline_accepted",
        f"Baseline {ref['baseline_ref']} is accepted for targets "
        f"({ref['allowed_use_class'].replace('_', ' ').lower()}) and its sources are unchanged.",
    )


def _package_submitted(ctx: Ctx, p: dict[str, Any]) -> Result:
    _pkg_, rev, no = _submitted(ctx)
    if no:
        return no
    assert rev is not None
    if service._hash_content(rev["content"]) != rev["content_hash"]:  # noqa: SLF001
        return Result(
            False,
            "hash_mismatch",
            "The submitted revision's content does not match its hash.",
        )
    return Result(
        True,
        "submitted",
        f"Revision {rev['revision_no']} ({rev['content_hash'][7:19]}) is submitted to G1.",
    )


def _candidate_exact(ctx: Ctx, p: dict[str, Any]) -> Result:
    pkg, rev, no = _submitted(ctx)
    if no:
        return no
    assert rev is not None and pkg is not None
    if service._hash_content(rev["content"]) != rev["content_hash"]:  # noqa: SLF001
        return Result(
            False,
            "hash_mismatch",
            "The submitted revision's content does not match its hash.",
        )
    ok, why, _ = service.baseline_now(ctx.tenant_id, rev["content"])
    if not ok:
        return Result(False, "baseline_changed", why)
    if ctx.candidate is not None and ctx.candidate.get("hash") != rev["content_hash"]:
        return Result(
            False,
            "candidate_changed",
            "The revision decided on is not the submitted one.",
        )
    latest = service._latest(ctx.tenant_id, pkg["id"])  # noqa: SLF001
    if latest["revision_no"] != rev["revision_no"]:
        return Result(
            False, "newer_revision", "A newer revision exists than the one submitted."
        )
    return Result(
        True,
        "candidate_exact",
        f"G1 decides on exactly revision {rev['revision_no']} "
        f"({rev['content_hash'][7:19]}).",
    )


def _control(cid: str):  # noqa: ANN202
    def run(ctx: Ctx, p: dict[str, Any]) -> Result:
        _pkg_, rev, no = _submitted(ctx)
        if no:
            return no
        assert rev is not None
        try:
            ev = service.evaluate(
                ctx.tenant_id, (ctx.process or {}).get("started_by") or "system", rev
            )
        except Exception as exc:  # noqa: BLE001 — a source unreadable: fail closed
            log.info("target control %s unavailable: %s", cid, exc)
            return Result(
                False,
                "source_unavailable",
                "The target controls could not be run.",
                unavailable=True,
            )
        c = next((x for x in ev["checks"] if x["id"] == cid), None)
        if c is None:
            return Result(False, "not_run", f"{cid} did not run.")
        if c["outcome"] == "NOT_APPLICABLE":
            return Result(True, cid.lower().replace("-", "_"), c["detail"])
        return Result(
            c["outcome"] == "PASS", cid.lower().replace("-", "_"), c["detail"]
        )

    return run


def _approver_independent(ctx: Ctx, p: dict[str, Any]) -> Result:
    off = _off()
    if off:
        return off
    pkg = _pkg(ctx)
    if not pkg:
        return Result(False, "no_package", "No target package.")
    who = (ctx.decision or {}).get("actor_id")
    if not who:
        return Result(False, "no_decision", "No G1 decision to check.")
    if who in service.authors(ctx.tenant_id, pkg["id"]):
        return Result(
            False,
            "segregation_of_duties",
            "The approver prepared or submitted the target package.",
        )
    return Result(
        True,
        "independent",
        "The approver neither prepared nor submitted the target package.",
    )


def _financial_policy(ctx: Ctx, p: dict[str, Any]) -> Result:
    _pkg_, rev, no = _submitted(ctx)
    if no:
        return no
    assert rev is not None
    fin = service.financial_evaluation(ctx.tenant_id, rev["content"])
    if not (rev["content"].get("policy") or {}).get("require_financial_validation"):
        return Result(
            True,
            "not_required",
            f"Financial validation is not required by policy; stated as a condition: "
            f"{fin['reason']}",
        )
    return Result(
        fin["status"] == "FINANCIALLY_VERIFIED", fin["status"].lower(), fin["reason"]
    )


CHECKS = (
    Check(
        "tp_baseline_accepted",
        "The financial baseline is accepted for targets and current",
        {},
        _baseline_accepted,
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_package_submitted",
        "An exact target revision is submitted to G1",
        {},
        _package_submitted,
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_candidate_exact",
        "G1 decides on exactly the submitted revision (hash, baseline)",
        {},
        _candidate_exact,
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_calendar_complete",
        "Fiscal year Jan–Dec complete; bridge months explicit",
        {},
        _control("TP-H04"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_metrics_complete",
        "Mandatory target metrics are set",
        {},
        _control("TP-H07"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_allocation_ties",
        "Allocations tie to the group targets to the cent",
        {},
        _control("TP-H08"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_no_missing_as_zero",
        "No missing target read as zero",
        {},
        _control("TP-H11"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_approver_independent",
        "The G1 approver did not prepare or submit the targets",
        {},
        _approver_independent,
        hard=True,
        module=MODULE,
    ),
    Check(
        "tp_financial_validation_policy",
        "Financial validation when the policy requires it",
        {},
        _financial_policy,
        hard=True,
        module=MODULE,
    ),
)
for _c in CHECKS:
    gates.register(_c)

gate_review.register_decision_guard(MODULE, service.decision_guard)
_ = calc  # the controls' arithmetic lives in calc; imported so the provider fails loudly if it cannot load
