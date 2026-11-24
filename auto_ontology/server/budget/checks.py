"""The budget gate checks (Step 07 §8.2, §8.4) registered into Work, and the G2/G3 decision guard.

Work loads this provider on first use (``work/gates.PROVIDERS``). Each check reads the budget store, the target store
and the master data — never a model, never the working forecast — and fails closed when Budget Submissions is switched
off or a source cannot be read. They are named in the ``pp_budget_submissions_fy`` template: on the analyst's forms
(``gates``), in the system validations (``checks``) and in the G2/G3 controls, which the post-gate review runs again on
the exact decided candidate (its hash, ``ctx.candidate``). All are hard: a Head of FP&A business override never passes
them (BD-061, BD-069).
"""

from __future__ import annotations

import logging
from typing import Any

from auto_ontology.server.work import gate_review, gates
from auto_ontology.server.work.gates import Check, Ctx, Result

from . import calc, flags, service, store

log = logging.getLogger(__name__)
MODULE = "budgeting_fpa"


def _off() -> Result | None:
    if not flags.enabled():
        return Result(
            False,
            "budget_off",
            "Budget submissions are switched off (FF_BUDGET_SUBMISSIONS_V1=0).",
            unavailable=True,
        )
    return None


def _cycle(ctx: Ctx) -> tuple[dict[str, Any] | None, Result | None]:
    off = _off()
    if off:
        return None, off
    pid = (ctx.process or {}).get("id")
    c = service.cycle_for_process(ctx.tenant_id, pid) if pid else None
    if not c:
        return None, Result(
            False,
            "no_cycle",
            "No budget cycle is open in this project yet (a checkbox is not a cycle).",
        )
    return c, None


def _safe(fn):  # noqa: ANN001,ANN202
    def run(ctx: Ctx, p: dict[str, Any]) -> Result:
        try:
            return fn(ctx, p)
        except Exception as exc:  # noqa: BLE001 — a source unreadable: fail closed
            log.info("budget check %s unavailable: %s", fn.__name__, exc)
            return Result(
                False,
                "source_unavailable",
                "The budget check could not be run.",
                unavailable=True,
            )

    run.__name__ = fn.__name__
    return run


@_safe
def _cycle_open(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    if calc.chash(c["content"]) != c["content_hash"]:
        return Result(
            False,
            "hash_mismatch",
            "The budget cycle's content does not match its hash.",
        )
    n = len(service._subs(ctx.tenant_id, c["id"]))  # noqa: SLF001
    return Result(
        True,
        "cycle_open",
        f"Cycle {c['id']} is open on the approved target set with {service._count(n, 'business unit task')}.",
    )  # noqa: SLF001


@_safe
def _targetset_approved(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    t = service.approved_target_set(ctx.tenant_id, c["fiscal_year"])
    if not t:
        return Result(
            False,
            "no_approved_target",
            "No target set is approved for budget submissions for this fiscal year.",
        )
    if t["content_hash"] != c["target_hash"] or t["id"] != c["target_revision_id"]:
        return Result(
            False,
            "target_changed",
            "A different target revision is approved now: the cycle's targets are stale.",
        )
    return Result(
        True,
        "target_pinned",
        f"The approved target set ({c['target_hash'][7:19]}) is the one the cycle was opened on.",
    )


@_safe
def _calendar(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    probs = calc.calendar_problems(c["content"]["calendar"])
    if probs:
        return Result(False, "calendar_incomplete", " ".join(probs))
    return Result(
        True,
        "calendar_complete",
        f"Budget months Jan–Dec {c['fiscal_year']}; bridge months listed apart.",
    )


@_safe
def _owner_coverage(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    subs = {s["bu_id"]: s for s in service._subs(ctx.tenant_id, c["id"])}  # noqa: SLF001
    missing = [b for b in c["content"]["scope"]["bu_ids"] if b not in subs]
    if missing or not subs:
        return Result(
            False,
            "unassigned_bu",
            f"{service._count(len(missing), 'business unit')} without an owner task.",
        )  # noqa: SLF001
    from auto_ontology.server.work import permissions  # noqa: PLC0415

    bad = [
        s["bu_id"]
        for s in subs.values()
        if "budget_owner" not in permissions.roles_of(ctx.tenant_id, s["owner_id"])
    ]
    if bad:
        return Result(
            False,
            "owner_not_authorised",
            f"{service._count(len(bad), 'unit owner')} no longer hold the budget owner role.",
        )  # noqa: SLF001
    return Result(
        True,
        "owners_assigned",
        f"Every one of the {len(subs)} business units has its accountable budget owner.",
    )


def _frozen(ctx: Ctx, c: dict[str, Any]) -> dict[str, Any] | None:
    return service.latest_manifest(ctx.tenant_id, c["id"])


@_safe
def _manifest_frozen(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    m = _frozen(ctx, c)
    if not m:
        return Result(
            False,
            "not_frozen",
            "No completion manifest is frozen (a checkbox alone is not a G2 candidate).",
        )
    now = service.current_manifest(ctx.tenant_id, c)
    if now["candidate_hash"] != m["content_hash"]:
        return Result(
            False,
            "manifest_stale",
            "Submissions, reviews or exceptions changed after the manifest was frozen.",
        )
    return Result(
        True,
        "manifest_frozen",
        f"Manifest no. {m['manifest_no']} ({m['content_hash'][7:19]}) is frozen and current.",
    )


@_safe
def _coverage(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    m = service.current_manifest(ctx.tenant_id, c)
    if m["status"] != "READY_FOR_G2":
        return Result(False, "incomplete", " ".join(m["problems"]))
    return Result(
        True,
        "covered",
        f"{len(m['accepted'])} accepted and {len(m['waived'])} waived of {len(m['expected_bu_ids'])} expected business units.",
    )


@_safe
def _hashes(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    m = _frozen(ctx, c) or {"content": service.current_manifest(ctx.tenant_id, c)}
    for a in m["content"]["accepted"]:
        rev = store.q(
            "SELECT * FROM finance_budget_revision WHERE tenant_id=%s AND id=%s",
            (ctx.tenant_id, a["submission_revision_id"]),
            one=True,
        )
        if (
            not rev
            or calc.chash(rev["content"]) != rev["content_hash"]
            or rev["content_hash"] != a["submission_hash"]
        ):
            return Result(
                False,
                "hash_mismatch",
                f"The accepted revision of {a['bu_id']} does not match its hash.",
            )
        if service._line_rows_hash(ctx.tenant_id, rev["id"]) != rev["line_set_hash"]:  # noqa: SLF001
            return Result(
                False,
                "lines_changed",
                f"The stored lines of {a['bu_id']} do not match the revision's line set.",
            )
    return Result(
        True,
        "hashes_resolve",
        f"{service._count(len(m['content']['accepted']), 'accepted revision')} resolve to immutable content and lines.",
    )  # noqa: SLF001


@_safe
def _review_independence(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    subs = {s["id"]: s for s in service._subs(ctx.tenant_id, c["id"])}  # noqa: SLF001
    m = _frozen(ctx, c) or {"content": service.current_manifest(ctx.tenant_id, c)}
    for a in m["content"]["accepted"]:
        authors = {
            r["created_by"]
            for r in store.q(
                "SELECT created_by FROM finance_budget_revision WHERE tenant_id=%s AND submission_id=%s",
                (ctx.tenant_id, a["submission_id"]),
            )
        }
        if a["reviewed_by"] in authors | {
            a["submitted_by"],
            subs[a["submission_id"]]["owner_id"],
        }:
            return Result(
                False,
                "self_review",
                f"The acceptance of {a['bu_id']} was by its owner or an author.",
            )
    return Result(
        True,
        "independent",
        "Every acceptance was by an FP&A reviewer independent of the unit's owner and authors.",
    )


@_safe
def _exception_policy(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    m = _frozen(ctx, c) or {"content": service.current_manifest(ctx.tenant_id, c)}
    pol = c["content"]["policy"]
    exc = {e["id"]: e for e in service._exceptions(ctx.tenant_id, c["id"])}  # noqa: SLF001
    for w in m["content"]["waived"]:
        e = exc.get(w["exception_id"])
        if not e or not service._valid_waiver(e, pol):  # noqa: SLF001
            return Result(
                False,
                "invalid_waiver",
                f"The waiver of {w['bu_id']} is not a valid, individually decided, unexpired exception.",
            )
    return Result(
        True,
        "exceptions_valid",
        f"{service._count(len(m['content']['waived']), 'waiver')} — each one unit, typed, decided by the Head of FP&A, unexpired.",
    )  # noqa: SLF001


@_safe
def _g2_candidate(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    m = _frozen(ctx, c)
    if not m:
        return Result(False, "not_frozen", "No completion manifest is frozen.")
    if ctx.candidate is not None and ctx.candidate.get("hash") != m["content_hash"]:
        return Result(
            False, "candidate_changed", "The manifest decided on is not the frozen one."
        )
    if (
        service.current_manifest(ctx.tenant_id, c)["candidate_hash"]
        != m["content_hash"]
    ):
        return Result(
            False,
            "manifest_stale",
            "The submissions changed after the manifest was frozen.",
        )
    return Result(
        True,
        "candidate_exact",
        f"G2 decides on exactly manifest no. {m['manifest_no']} ({m['content_hash'][7:19]}).",
    )


@_safe
def _g2_decider(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, no = _cycle(ctx)
    if no:
        return no
    assert c is not None
    who = (ctx.decision or {}).get("actor_id")
    if not who:
        return Result(False, "no_decision", "No G2 decision to check.")
    m = _frozen(ctx, c)
    if m and (
        who in service.g2_reviewers(m)
        or who in {s["owner_id"] for s in service._subs(ctx.tenant_id, c["id"])}
    ):  # noqa: SLF001
        return Result(
            False,
            "segregation_of_duties",
            "The G2 decider reviewed, submitted or owns a submission.",
        )
    return Result(
        True,
        "independent",
        "The G2 decider neither reviewed nor submitted any submission.",
    )


def _run(
    ctx: Ctx,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Result | None]:
    c, no = _cycle(ctx)
    if no:
        return None, None, no
    assert c is not None
    if not service.gate_row(ctx.tenant_id, c["id"], "G2"):
        return (
            c,
            None,
            Result(False, "g2_not_accepted", "G2 has not accepted the submissions."),
        )
    r = service.g3_run(ctx.tenant_id, c["id"])
    if not r:
        return (
            c,
            None,
            Result(
                False,
                "no_run",
                "No calculation run is submitted on the accepted manifest (a checkbox is not a run).",
            ),
        )
    return c, r, None


@_safe
def _run_current(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, r, no = _run(ctx)
    if no:
        return no
    assert c is not None and r is not None
    if r["hard_failures"]:
        return Result(
            False,
            "hard_failures",
            "Hard controls fail: " + ", ".join(r["hard_failures"]),
        )
    if ctx.candidate is not None and ctx.candidate.get("hash") != r["candidate_hash"]:
        return Result(
            False, "candidate_changed", "The run decided on is not the submitted one."
        )
    why = service.recheck_candidate(
        ctx.tenant_id, c, "G3", {"hash": r["candidate_hash"]}
    )
    if why:
        return Result(False, "stale", why)
    return Result(
        True,
        "run_current",
        f"Run {r['id']} ({r['candidate_hash'][7:19]}) is on exactly the G2-accepted candidate.",
    )


def _run_check(cid: str):  # noqa: ANN202
    @_safe
    def run(ctx: Ctx, p: dict[str, Any]) -> Result:
        _c, r, no = _run(ctx)
        if no:
            return no
        assert r is not None
        x = next((k for k in r["checks"] if k["id"] == cid), None)
        if x is None:
            return Result(False, "not_run", f"{cid} did not run.")
        if x["outcome"] == "NOT_APPLICABLE":
            return Result(True, "not_required", x["detail"])
        return Result(x["outcome"] == "PASS", cid, x["detail"])

    run.__name__ = cid
    return run


@_safe
def _controller(ctx: Ctx, p: dict[str, Any]) -> Result:
    c, r, no = _run(ctx)
    if no:
        return no
    assert c is not None and r is not None
    who = (ctx.decision or {}).get("actor_id")
    if not who:
        return Result(False, "no_decision", "No G3 decision to check.")
    man = service.accepted_manifest(ctx.tenant_id, c["id"])
    g2 = service.gate_row(ctx.tenant_id, c["id"], "G2")
    if who in {a["reviewed_by"] for a in man["content"]["accepted"]} or (
        g2 and g2["decider"] == who
    ):
        return Result(
            False,
            "segregation_of_duties",
            "The G3 controller reviewed submissions or decided G2.",
        )
    if who in service.g3_submitters(ctx.tenant_id, c, r):
        if c["content"]["policy"].get("g3_strict_independence"):
            return Result(
                False,
                "segregation_of_duties",
                "The G3 controller submitted a unit's budget (strict independence policy).",
            )
        return Result(
            True,
            "independent_qualified",
            "The controller submitted one unit's budget: acknowledged under the published policy.",
        )
    return Result(
        True,
        "independent",
        "The G3 controller neither reviewed, submitted nor decided G2.",
    )


CHECKS = (
    Check(
        "bs_cycle_open",
        "A budget cycle is open on the approved target set",
        {},
        _cycle_open,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_targetset_approved",
        "The approved target set is pinned and still approved",
        {},
        _targetset_approved,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_calendar_complete",
        "Fiscal year Jan–Dec complete; bridge months apart",
        {},
        _calendar,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_owner_coverage",
        "Every business unit has its accountable budget owner",
        {},
        _owner_coverage,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g2_manifest_frozen",
        "A completion manifest is frozen and current",
        {},
        _manifest_frozen,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_submission_coverage",
        "Every expected unit accepted or validly waived",
        {},
        _coverage,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_submission_hashes",
        "Accepted revisions resolve to immutable content",
        {},
        _hashes,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_review_independence",
        "No self-review or self-acceptance",
        {},
        _review_independence,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_exception_policy",
        "Waivers individually typed, decided and unexpired",
        {},
        _exception_policy,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g2_candidate_exact",
        "G2 decides on exactly the frozen manifest",
        {},
        _g2_candidate,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g2_decider_independent",
        "The G2 decider did not review or submit",
        {},
        _g2_decider,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_run_current",
        "A calculation run on exactly the G2-accepted candidate",
        {},
        _run_current,
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_full_calendar",
        "Budget Jan–Dec complete; bridge separate",
        {},
        _run_check("budget_g3_full_calendar"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_account_hierarchy",
        "Unique leaf grain on valid units and accounts",
        {},
        _run_check("budget_g3_account_hierarchy"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_line_arithmetic_tie",
        "Accounts → units → entities → group tie",
        {},
        _run_check("budget_g3_line_arithmetic_tie"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_consolidation",
        "No double count of parent and child",
        {},
        _run_check("budget_g3_consolidation"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_finance_input_binding",
        "Statements from exactly this budget when the policy requires them",
        {},
        _run_check("budget_g3_finance_input_binding"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_target_version_current",
        "Approved target set unchanged since G2",
        {},
        _run_check("budget_g3_target_version_current"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_no_unauthorized_waiver",
        "Waivers never bypass a financial control",
        {},
        _run_check("budget_g3_no_unauthorized_waiver"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_scope_coverage",
        "Every expected unit represented",
        {},
        _run_check("budget_g3_scope_coverage"),
        hard=True,
        module=MODULE,
    ),
    Check(
        "bs_g3_controller_independent",
        "The G3 controller is independent",
        {},
        _controller,
        hard=True,
        module=MODULE,
    ),
)
for _c in CHECKS:
    gates.register(_c)

gate_review.register_decision_guard(MODULE, service.decision_guard)
