"""The governed budget path on Qarnet (Step 07 §3, §6–§8): an approved FY2027 target set → a "Budget submissions"
project from the wizard → the cycle opened on exactly that target set with one owner task per business unit → owners
prepare and submit exact revisions → independent FP&A review → a per-unit exception decided by the Head of FP&A → the
frozen completion manifest → G2 on exactly its hash → post-gate → the calculation on exactly the G2-accepted candidate
→ G3 by the financial controller → post-gate → RECONCILED_DRAFT, never an approved budget. Test names carry the spec's
ids (BD-0xx)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi import HTTPException

from auto_ontology.server.budget import service as B
from auto_ontology.server.budget import store
from auto_ontology.server.fpa import plans
from auto_ontology.server.work import decisions, runtime
from auto_ontology.server.work.tests.conftest import run_worker

from .conftest import item_at, k


def code(e: pytest.ExceptionInfo) -> tuple[int, str | None]:
    d = e.value.detail
    return e.value.status_code, (d.get("code") if isinstance(d, dict) else None)


def open_cycle(bp: dict) -> dict:
    return B.open_cycle(
        bp["tenant"],
        bp["analyst"],
        {"project_id": bp["project"], "idempotency_key": k()},
    )


def subs(bp: dict, c: dict) -> dict[str, dict]:
    return {u["bu_id"]: u for u in c["units"]}


def fill(bp: dict, sid: str, owner: str, items: list[tuple[str, str]]) -> dict:
    """The owner spreads each (account, annual amount) evenly over the twelve months on the unit's first cost centre."""
    t = bp["tenant"]
    v = B.submission_view(t, owner, sid)
    cc = v["cost_centers"][0]["cost_center_id"]
    for acct, amt in items:
        v = B.submission_view(t, owner, sid)
        B.spread_apply(
            t,
            owner,
            sid,
            {
                "cost_center_id": cc,
                "account_id": acct,
                "annual_amount": amt,
                "method": "even",
                "expected_revision": v["latest_revision"],
                "reason": "Annual budget spread evenly.",
                "idempotency_key": k(),
            },
        )
    return B.submission_view(t, owner, sid)


def on_target_items(c: dict, bu: str) -> list[tuple[str, str]]:
    """Revenue = the unit's approved revenue target; cost of sales so EBITDA lands on the approved EBITDA target."""
    tg = c["units"][[u["bu_id"] for u in c["units"]].index(bu)]["targets"]
    rev = Decimal(tg["REV_FY"] or "0")
    eb = Decimal(tg["EBITDA_FY"] or "0")
    out = []
    if rev > 0:
        out.append(("gl-400000", f"{rev:.2f}"))
    cost = eb - rev
    out.append(("gl-500000" if rev > 0 else "gl-620000", f"{cost:.2f}"))
    return out


def submit_unit(bp: dict, sid: str, owner: str) -> dict:
    v = B.submission_view(bp["tenant"], owner, sid)
    return B.submit(
        bp["tenant"],
        owner,
        sid,
        {
            "expected_revision": v["revision"],
            "expected_content_hash": v["content_hash"],
            "rationale": "Plan built on the approved volume assumptions.",
            "idempotency_key": k(),
        },
    )


def review_unit(
    bp: dict, sid: str, decision: str = "accept", who: str | None = None
) -> dict:
    v = B.submission_view(bp["tenant"], bp["analyst"], sid)
    return B.review(
        bp["tenant"],
        who or bp["analyst"],
        sid,
        {
            "decision": decision,
            "expected_content_hash": v["content_hash"],
            "reason": "Checked against targets and evidence.",
            "idempotency_key": k(),
        },
    )


def decide(
    bp: dict, item: dict, who: str, route: str, cand: str | None, acks: list[str]
) -> dict:
    return decisions.decide(
        bp["tenant"],
        who,
        item["id"],
        option_id=None,
        option_key=route,
        rationale="Reviewed the exact candidate and its controls.",
        expected_version=item["version"],
        idempotency_key=k(),
        expected_candidate_hash=cand,
        acknowledgements=acks,
    )


def all_but(bp: dict, c: dict, skip: set[str]) -> None:
    for bu, u in subs(bp, c).items():
        if bu in skip:
            continue
        fill(bp, u["submission_id"], bp["owners"][bu], on_target_items(c, bu))
        submit_unit(bp, u["submission_id"], bp["owners"][bu])
        review_unit(bp, u["submission_id"])


# ----------------------------------------------------------------------------------------------- the happy path


def test_bd_happy_path_targets_to_reconciled_draft(bp):
    t = bp["tenant"]
    pv = runtime.view(t, bp["head"], bp["process"])
    assert (
        runtime.version(t, pv["process"]["template_version_id"])["definition"]["id"]
        == "pp_budget_submissions_fy"
    )
    assert [s["stage"] for s in pv["stages"]] == [
        "Open the budget cycle",
        "Collect & review submissions",
        "G2 · Accept submissions",
        "Calculate & reconcile",
        "G3 · Financial consistency",
    ]
    plan_before = plans.budget_for_year(
        t, 2027, ("draft", "submitted", "approved", "published")
    )

    # BD-001…004: opened on exactly the approved target set; one task per unit to the ERP owner; replay is idempotent
    c = open_cycle(bp)
    assert (
        c["target_ref"]["content_hash"] == bp["targets"]["content_hash"]
        and c["status"] == "SUBMISSIONS_COLLECTING"
    )
    assert (
        c["calendar"]["budget_periods"][0] == "2027-01"
        and c["calendar"]["budget_periods"][-1] == "2027-12"
    )
    assert c["calendar"]["bridge_periods"] == ["2026-11", "2026-12"]
    assert c["work_step"]["submitted"], c["work_step"]
    u = subs(bp, c)
    assert set(u) == {"ob-ups", "ob-mid", "ob-dwn", "ob-mkt", "ob-cor"}
    assert {b: x["owner_id"] for b, x in u.items()} == bp["owners"]
    assert all(x["status"] == "NOT_STARTED" for x in u.values())
    again = open_cycle(bp)
    assert again["cycle_id"] == c["cycle_id"] and again["existing"]
    tasks = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND source_id LIKE %s",
        (t, f"budget:{c['cycle_id']}:%"),
    )
    assert len(tasks) == 5 and {x["human_owner_id"] for x in tasks} == set(
        bp["owners"].values()
    )
    run_worker()
    assert item_at(t, bp["process"], "collect")["human_owner_id"] == bp["analyst"]

    # owners prepare, submit; FP&A accepts (Midstream does not submit: an authorised per-unit exception)
    all_but(bp, c, {"ob-mid"})
    ups = B.submission_view(t, bp["owners"]["ob-ups"], u["ob-ups"]["submission_id"])
    assert (
        ups["status"] == "ACCEPTED"
        and ups["summary"]["ready"]
        and len(ups["grid"]) == 2
    )
    assert all(r["complete"] and len(r["months"]) == 12 for r in ups["grid"])
    assert {g["metric_id"]: g["status"] for g in ups["gaps"]} == {
        "REV_FY": "ON_TARGET",
        "EBITDA_FY": "ON_TARGET",
    }
    with pytest.raises(
        HTTPException
    ) as e:  # the manifest is incomplete while one unit is unresolved
        B.prepare_g2(t, bp["analyst"], c["cycle_id"], {"idempotency_key": k()})
    assert code(e) == (409, "BLOCKED_INCOMPLETE")
    ex = B.propose_exception(
        t,
        bp["analyst"],
        c["cycle_id"],
        {
            "bu_id": "ob-mid",
            "reason_code": "NO_SUBMISSION",
            "detail": "Owner on leave; the unit's plan follows in G4.",
            "idempotency_key": k(),
        },
    )
    B.decide_exception(
        t,
        bp["head"],
        c["cycle_id"],
        ex["exception_id"],
        {
            "decision": "approve",
            "reason": "Waived for this round; targets stay visible.",
            "idempotency_key": k(),
        },
    )
    cv = B.cycle_view(t, bp["analyst"], c["cycle_id"])
    assert {x["bu_id"]: x["status"] for x in cv["units"]}[
        "ob-mid"
    ] == "WAIVED_WITH_AUTHORIZED_EXCEPTION"
    assert cv["manifest"]["current"]["status"] == "READY_FOR_G2"

    # BD-013…015: frozen manifest → G2 on exactly its hash → post-gate → G2_ACCEPTED
    g = B.prepare_g2(
        t,
        bp["analyst"],
        c["cycle_id"],
        {"note": "All units accepted or waived.", "idempotency_key": k()},
    )
    assert g["work_step"]["submitted"], g
    run_worker()
    g2 = item_at(t, bp["process"], "g2")
    assert (
        g2 and g2["state"] == "AWAITING_APPROVAL" and g2["human_owner_id"] == bp["head"]
    )
    av = B.approval_view(t, bp["head"], g2["id"])
    assert (
        av["applies"]
        and av["gate"] == "G2"
        and av["expected_candidate_hash"] == g["candidate_hash"]
        and av["can_decide"]
    )
    assert {a["key"] for a in av["acknowledgements"]} == {"waived_units"}
    assert [o["key"] for o in av["allowed_options"]] == [
        "approve_submissions",
        "send_back",
    ]
    assert not av["hard_blockers"], av["hard_blockers"]
    with pytest.raises(HTTPException) as e:
        decide(bp, g2, bp["head"], "approve_submissions", None, ["waived_units"])
    assert code(e) == (428, "CANDIDATE_HASH_REQUIRED")
    with pytest.raises(HTTPException) as e:
        decide(bp, g2, bp["head"], "approve_submissions", g["candidate_hash"], [])
    assert code(e) == (422, "QUALIFICATIONS_NOT_ACKNOWLEDGED")
    d2 = decide(
        bp, g2, bp["head"], "approve_submissions", g["candidate_hash"], ["waived_units"]
    )
    assert d2["review_request"]
    run_worker()
    assert B.cycle_view(t, bp["head"], c["cycle_id"])["status"] == "G2_ACCEPTED"
    with pytest.raises(
        HTTPException
    ) as e:  # accepted submissions are frozen for the calculation
        review_unit(bp, u["ob-ups"]["submission_id"], "return")
    assert code(e) == (409, "G2_ACCEPTED_LOCKED")

    # BD-016…018: the calculation on exactly the G2-accepted candidate; never a forecast; statements UNVERIFIABLE
    r = B.calculate(t, bp["analyst"], c["cycle_id"], {"idempotency_key": k()})
    assert (
        r["status"] == "CALCULATED_WITH_LIMITATIONS"
        and not r["hard_failures"]
        and r["work_step"]["submitted"]
    ), r
    run_worker()
    run = store.q(
        "SELECT * FROM finance_budget_run WHERE tenant_id=%s AND id=%s",
        (t, r["run_id"]),
        one=True,
    )
    o = run["output"]
    assert (
        o["g2_completion_hash"] == g["candidate_hash"]
        and o["three_statements"]["status"] == "UNVERIFIABLE"
    )
    assert o["three_statements"]["finance_model_input_hash"] is None
    assert o["periods_budget"][-1] == "2027-12" and o["periods_bridge"] == [
        "2026-11",
        "2026-12",
    ]
    rec = {(x["bu_id"], x["metric_id"]): x for x in o["reconciliation"]}
    assert (
        rec[("ob-mid", "EBITDA_FY")]["bottom_up"] is None
        and rec[("ob-mid", "EBITDA_FY")]["gap"] is None
    )  # BD-048
    assert rec[("ob-ups", "EBITDA_FY")]["status"] == "ON_TARGET"
    cmp_ = o["comparison"]["EBITDA_FY"]
    assert (
        cmp_["submitted_scope_gap"] == "0.00"
        and cmp_["target_without_submission"] is not None
    )  # BD-049
    total = sum(Decimal(v) for v in o["tieouts"]["by_entity"].values())
    assert f"{total:.2f}" == o["tieouts"]["group_total"]
    by_check = {x["id"]: x["outcome"] for x in run["checks"]}
    assert (
        by_check["budget_g3_finance_input_binding"] == "NOT_APPLICABLE"
    )  # never PASS without statements
    assert (
        by_check["budget_g3_line_arithmetic_tie"] == "PASS"
        and by_check["budget_g3_reconciliation_engine_parity"] == "PASS"
    )

    # BD-019/020: G3 by the controller on exactly the run's hash; Omar owns Corporate → acknowledged qualification
    g3 = item_at(t, bp["process"], "g3")
    assert g3 and g3["human_owner_id"] == bp["controller"]
    v3 = B.approval_view(t, bp["controller"], g3["id"])
    assert v3["expected_candidate_hash"] == run["candidate_hash"] and v3["can_decide"]
    assert {a["key"] for a in v3["acknowledgements"]} == {
        "three_statements_not_verified",
        "controller_prepared_unit",
        "draft_not_approved_budget",
    }
    with pytest.raises(HTTPException) as e:
        decide(bp, g3, bp["controller"], "confirm", "sha256:other", [])
    assert code(e) == (409, "STALE_CANDIDATE")
    decide(
        bp,
        g3,
        bp["controller"],
        "confirm",
        run["candidate_hash"],
        [
            "three_statements_not_verified",
            "controller_prepared_unit",
            "draft_not_approved_budget",
        ],
    )
    run_worker()
    done = B.cycle_view(t, bp["head"], c["cycle_id"])
    assert (
        done["status"] == "RECONCILED_DRAFT"
        and done["value_class"] == "RECONCILED_BUDGET_DRAFT"
    )
    assert done["is_approved_budget"] is False and done["is_published_budget"] is False
    assert runtime.get_process(t, bp["head"], bp["process"])["status"] == "completed"
    gate = store.q(
        "SELECT * FROM finance_budget_gate WHERE tenant_id=%s AND cycle_id=%s AND gate_id='G3'",
        (t, c["cycle_id"]),
        one=True,
    )
    assert (
        gate["candidate_hash"] == run["candidate_hash"]
        and gate["ref_id"] == run["id"]
        and gate["gate_review_id"]
    )
    man = store.q(
        "SELECT manifest FROM decision_evidence_manifest WHERE tenant_id=%s AND decision_record_id=%s",
        (t, gate["work_decision_id"]),
        one=True,
    )["manifest"]
    assert man["candidate_hash_confirmed"] == run["candidate_hash"]
    # no approved budget is invented: the legacy plan is untouched
    plan_after = plans.budget_for_year(
        t, 2027, ("draft", "submitted", "approved", "published")
    )
    assert (
        (plan_before or {}).get("status")
        == (plan_after or {}).get("status")
        != "approved"
    )
    ev = [x["event_type"] for x in B.audit(t, bp["head"], c["cycle_id"])["events"]]
    for name in (
        "finance.budget.cycle_opened",
        "finance.budget.revision_created",
        "finance.budget.submission_submitted",
        "finance.budget.submission_accepted",
        "finance.budget.exception_approved",
        "finance.budget.g2_manifest_frozen",
        "finance.budget.g2_accepted",
        "finance.budget.calculation_completed",
        "finance.budget.reconciled_draft",
    ):
        assert name in ev, name
    refs = [x for x in done["units"] if x["bu_id"] == "ob-mid"][0]
    assert (
        refs["status"] == "WAIVED_WITH_AUTHORIZED_EXCEPTION"
        and refs["pl"]["revenue"] is None
    )  # waived ≠ zero
    # BD-092/093: the widgets show the same run's figures; unverified statements are never "passed"
    from auto_ontology.server.widgets import execute, registry

    execute.invalidate()

    def ev(lid: str, cfg: dict | None = None) -> dict:
        _st, rv = registry.readable(t, bp["head"], lid)
        return execute.evaluate(
            bp["tenants"][t], bp["head"], lid, rv, cfg or {}, use_cache=True
        ).model_dump()

    vt = {x["metric_id"]: x for x in ev("PLAN-08")["rows"]}
    assert vt["EBITDA_FY"]["value"] == float(cmp_["submitted_scope_bottom_up"])
    assert vt["EBITDA_FY"]["prev"] == float(cmp_["submitted_scope_target"])
    ph = ev("PLAN-09")
    assert len(ph["rows"]) == 12 and round(
        sum(x["value"] for x in ph["rows"]), 2
    ) == float(o["pl"]["ebitda"])
    val = {x["control"]: x["outcome"] for x in ev("CTRL-04")["rows"]}
    assert val["Financial statements from exactly this budget"] == "Not verified"
    gap = {x["label"]: x for x in ev("PLAN-05")["rows"]}
    assert gap["Midstream & Gas"]["value"] is None and gap["Upstream"]["gap"] == 0.0


def test_bd070_bd079_statements_required_blocks_g3_and_no_forecast_is_read(
    bp, monkeypatch
):
    """With the policy requiring budget-bound statements, G3 fails closed (no BudgetDriverMapping); the calculation
    never touches the working forecast (the legacy G3 fallback, BD-P09)."""
    from auto_ontology.server.fpa import model

    t = bp["tenant"]
    monkeypatch.setenv("FF_BUDGET_REQUIRE_THREE_STATEMENTS", "1")
    c = open_cycle(bp)
    assert c["policy"]["require_three_statements"] is True  # pinned into the cycle
    run_worker()
    all_but(bp, c, set())
    g = B.prepare_g2(t, bp["analyst"], c["cycle_id"], {"idempotency_key": k()})
    run_worker()
    g2 = item_at(t, bp["process"], "g2")
    assert {
        a["key"] for a in B.approval_view(t, bp["head"], g2["id"])["acknowledgements"]
    } == set()
    decide(bp, g2, bp["head"], "approve_submissions", g["candidate_hash"], [])
    run_worker()

    def boom(*a, **kw):  # noqa: ANN002,ANN003,ANN202
        raise AssertionError("the G3 calculation read the working forecast")

    monkeypatch.setattr(model, "working_plan_id", boom)
    monkeypatch.setattr(model, "run", boom)
    with pytest.raises(HTTPException) as e:
        B.calculate(t, bp["analyst"], c["cycle_id"], {"idempotency_key": k()})
    assert code(e) == (424, "HARD_CONTROL_FAILED")
    assert e.value.detail["hard_failures"] == ["budget_g3_finance_input_binding"]
    runs = store.q(
        "SELECT * FROM finance_budget_run WHERE tenant_id=%s AND cycle_id=%s",
        (t, c["cycle_id"]),
    )
    assert (
        len(runs) == 1
        and runs[0]["status"] == "FAILED"
        and runs[0]["submitted"] is False
    )  # evidence kept
    assert item_at(t, bp["process"], "calculate")["state"] not in ("COMPLETED",)
    assert (
        B.cycle_view(t, bp["head"], c["cycle_id"])["status"] == "G2_ACCEPTED"
    )  # never a reconciled draft


# ----------------------------------------------------------------------------------------------- G2 controls


def test_bd056_bd067_g2_blocks_stale_candidates_unwaivable_exceptions_and_self_decisions(
    bp,
):
    t = bp["tenant"]
    c = open_cycle(bp)
    run_worker()
    u = subs(bp, c)
    # BD-061: a hard data/control failure is never waived; BD-058: one exception is one unit
    ex = B.propose_exception(
        t,
        bp["analyst"],
        c["cycle_id"],
        {
            "bu_id": "ob-mid",
            "reason_code": "DATA_QUALITY_BLOCK",
            "detail": "Source mapping broken for the unit.",
            "idempotency_key": k(),
        },
    )
    with pytest.raises(HTTPException) as e:
        B.decide_exception(
            t,
            bp["head"],
            c["cycle_id"],
            ex["exception_id"],
            {
                "decision": "approve",
                "reason": "Please just let it through.",
                "idempotency_key": k(),
            },
        )
    assert code(e) == (422, "HARD_CONTROL_NOT_WAIVABLE")
    own = B.propose_exception(
        t,
        bp["head"],
        c["cycle_id"],
        {
            "bu_id": "ob-mid",
            "reason_code": "LATE_SUBMISSION",
            "detail": "Late; I waive it myself.",
            "idempotency_key": k(),
        },
    )
    with pytest.raises(HTTPException) as e:
        B.decide_exception(
            t,
            bp["head"],
            c["cycle_id"],
            own["exception_id"],
            {
                "decision": "approve",
                "reason": "My own exception.",
                "idempotency_key": k(),
            },
        )
    assert code(e) == (403, "SEGREGATION_OF_DUTIES")
    with pytest.raises(HTTPException) as e:  # no replacement amount, ever (BD-062)
        B.propose_exception(
            t,
            bp["analyst"],
            c["cycle_id"],
            {
                "bu_id": "ob-mid",
                "reason_code": "NO_SUBMISSION",
                "detail": "Use last year's figure.",
                "amount": "5",
                "idempotency_key": k(),
            },
        )
    assert code(e) == (422, "NO_REPLACEMENT_AMOUNT")
    with pytest.raises(
        HTTPException
    ) as e:  # zero accepted submissions never pass G2 (BD-056)
        B.prepare_g2(t, bp["analyst"], c["cycle_id"], {"idempotency_key": k()})
    assert code(e) == (409, "BLOCKED_INCOMPLETE")
    assert len(e.value.detail["manifest"]["unresolved_bu_ids"]) == 5

    all_but(bp, c, set())
    g = B.prepare_g2(t, bp["analyst"], c["cycle_id"], {"idempotency_key": k()})
    run_worker()
    g2 = item_at(t, bp["process"], "g2")
    # BD-067: a submission changes after the manifest was frozen → the decision is refused as stale
    review_unit(bp, u["ob-dwn"]["submission_id"], "return")
    with pytest.raises(HTTPException) as e:
        decide(bp, g2, bp["head"], "approve_submissions", g["candidate_hash"], [])
    assert code(e) == (409, "STALE_CANDIDATE")
    # sending back is always possible; a returned unit opens a new revision, the old one stays readable (BD-029)
    decide(bp, g2, bp["head"], "send_back", None, [])
    run_worker()
    dwn = B.submission_view(t, bp["owners"]["ob-dwn"], u["ob-dwn"]["submission_id"])
    assert (
        dwn["status"] == "RETURNED"
        and dwn["last_review"]["kind"] == "RETURNED"
        and dwn["actions"]["edit"]["allowed"]
    )
    old = dwn["revision"]
    fill(
        bp,
        u["ob-dwn"]["submission_id"],
        bp["owners"]["ob-dwn"],
        [("gl-620000", "-1200.00")],
    )
    again = B.submission_view(t, bp["owners"]["ob-dwn"], u["ob-dwn"]["submission_id"])
    assert again["revision"] == old + 1 and again["status"] == "READY_TO_SUBMIT"
    hist = B.submission_view(
        t, bp["owners"]["ob-dwn"], u["ob-dwn"]["submission_id"], old
    )
    assert hist["revision"] == old and hist["content_hash"] != again["content_hash"]
    assert {r["kind"] for h in again["history"] for r in h["reviews"]} >= {
        "SUBMITTED",
        "ACCEPTED",
        "RETURNED",
    }
