"""The governed target path on Qarnet (Step 06 §3, §7, §9, §12): a "Set financial targets" project from the wizard →
accepted baseline → target package (targets, allocation, calculation, controls) → the exact revision submitted to G1 →
the Head of FP&A approves exactly that hash → post-gate review → APPROVED_FOR_BUDGET_SUBMISSIONS; with send-back,
staleness, idempotency, segregation of duties and hard controls nobody overrides. Test names carry the spec's ids."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import plans
from auto_ontology.server.targets import service as T
from auto_ontology.server.targets import store
from auto_ontology.server.work import decisions, gate_review, runtime
from auto_ontology.server.work.tests.conftest import run_worker

from .conftest import item_at, k

TARGETS = [
    {
        "metric_id": "REV_FY",
        "value": "110000000000.00",
        "rationale": "Volume growth in Upstream and Marketing.",
    },
    {
        "metric_id": "EBITDA_FY",
        "value": "37500000000.00",
        "rationale": "Margin held; corporate cost flat.",
    },
    {
        "metric_id": "CASH_YE",
        "value": "12000000000.00",
        "rationale": "Above the treasury floor.",
    },
    {
        "metric_id": "CAPEX_FY",
        "value": "9000000000.00",
        "rationale": "Approved project pipeline.",
    },
]
EBITDA_SPLIT = {
    "ob-ups": "30000000000.00",
    "ob-mid": "3200000000.00",
    "ob-dwn": "2900000000.00",
    "ob-mkt": "2400000000.00",
    "ob-cor": "-1000000000.00",
}


def code(e: pytest.ExceptionInfo) -> tuple[int, str | None]:
    d = e.value.detail
    return e.value.status_code, (d.get("code") if isinstance(d, dict) else None)


def open_pkg(tp: dict) -> dict:
    return T.create(
        tp["tenant"],
        tp["analyst"],
        {"project_id": tp["project"], "idempotency_key": k()},
    )


def ready(tp: dict, pkg_id: str) -> dict:
    """Targets, the three additive allocations, a calculation: a package ready for G1."""
    t, a = tp["tenant"], tp["analyst"]
    r = T.save_targets(
        t,
        a,
        pkg_id,
        {
            "expected_revision": 1,
            "targets": TARGETS,
            "reason": "FY2027 ambition set.",
            "idempotency_key": k(),
        },
    )
    n = r["revision"]
    for mid in ("REV_FY", "CAPEX_FY"):
        r = T.save_allocation(
            t,
            a,
            pkg_id,
            {
                "expected_revision": n,
                "metric_id": mid,
                "method": "PRIOR_YTD_SHARE" if mid == "REV_FY" else "EQUAL",
                "rationale": "No project split yet; equal as a management choice.",
                "reason": f"Allocate {mid}.",
                "idempotency_key": k(),
            },
        )
        n = r["revision"]
    r = T.save_allocation(
        t,
        a,
        pkg_id,
        {
            "expected_revision": n,
            "metric_id": "EBITDA_FY",
            "method": "MANUAL_AMOUNTS",
            "amounts": EBITDA_SPLIT,
            "rationale": "Corporate carries its cost (negative).",
            "reason": "Allocate EBITDA by unit.",
            "idempotency_key": k(),
        },
    )
    T.calculate(tp["tenant"], a, pkg_id, {"expected_revision": r["revision"]})
    return T.get(t, a, pkg_id)


def submit(tp: dict, pkg: dict) -> dict:
    out = T.submit(
        tp["tenant"],
        tp["analyst"],
        pkg["package_id"],
        {
            "expected_revision": pkg["revision"],
            "expected_content_hash": pkg["content_hash"],
            "note": "FY2027 targets for G1.",
            "idempotency_key": k(),
        },
    )
    run_worker()
    return out


def approve(tp: dict, item: dict, cand_hash: str | None, **kw) -> dict:
    return decisions.decide(
        tp["tenant"],
        kw.pop("who", tp["head"]),
        item["id"],
        option_id=None,
        option_key=kw.pop("route", "approve"),
        rationale=kw.pop("why", "Targets are ambitious and evidenced."),
        expected_version=item["version"],
        idempotency_key=kw.pop("key", k()),
        expected_candidate_hash=cand_hash,
        acknowledgements=kw.pop(
            "acks",
            [
                "ytd_only_baseline",
                "not_financially_validated",
                "group_is_sum_of_entities",
            ],
        ),
    )


# ----------------------------------------------------------------------------------------------- the happy path


def test_tp_happy_path_three_steps_exact_revision_g1_postgate_approved(tp):
    t = tp["tenant"]
    pv = runtime.view(t, tp["head"], tp["process"])
    assert (
        runtime.version(t, pv["process"]["template_version_id"])["definition"]["id"]
        == "pp_targets_fy"
    )
    assert [s["stage"] for s in pv["stages"]] == [
        "Analyze performance & baseline",
        "Define financial targets",
        "Review & approve targets",
    ]
    assert item_at(t, tp["process"], "define")["human_owner_id"] == tp["analyst"]

    pkg = open_pkg(tp)
    assert pkg["status"] == "DRAFT" and pkg["revision"] == 1 and not pkg["existing"]
    assert (
        pkg["baseline"]["id"] == tp["baseline"]
        and pkg["baseline"]["use_class"] == "YTD_ONLY"
    )
    assert pkg["calendar"]["reported_target_periods"][0] == "2027-01"
    assert pkg["calendar"]["reported_target_periods"][-1] == "2027-12"
    assert pkg["calendar"]["bridge_periods"] == [
        "2026-11",
        "2026-12",
    ]  # listed, never filled
    assert all(
        t_["value"] is None and t_["value_status"] == "MISSING" for t_ in pkg["targets"]
    )  # TP-011
    again = open_pkg(tp)
    assert again["package_id"] == pkg["package_id"] and again["existing"]

    p = ready(tp, pkg["package_id"])
    assert p["status"] == "READY_FOR_REVIEW", p["calculation"]["summary"]
    assert p["calculation"]["summary"]["hard_failures"] == []
    fin = p["calculation"]["financial"]
    assert fin["status"] in (
        "SIMULATION_UNAVAILABLE",
        "NOT_FULLY_MODELLED",
    )  # never verified on Qarnet
    by = {c["metric_id"]: c for c in p["comparisons"]}
    rows = {r["basis"]: r for r in by["REV_FY"]["rows"]}
    assert rows["PRIOR_APPROVED_BUDGET"]["growth_pct"] is not None
    assert (
        rows["CURRENT_YTD_ACTUAL"]["growth_pct"] is None
        and not rows["CURRENT_YTD_ACTUAL"]["comparable_as_annual"]
    )
    assert rows["CURRENT_FULL_YEAR"]["status"] == "DATA_MISSING"  # TP-007/008
    assert {r["basis"]: r for r in by["EBITDA_FY"]["rows"]}["LEGACY_DRAFT_TARGETS"][
        "status"
    ] == "REFERENCE"
    cash = {r["basis"]: r for r in by["CASH_YE"]["rows"]}["POSITION_AT_CUTOFF"]
    assert (
        cash["growth_pct"] is None and cash["value"]
    )  # TP-016: a stock compared as a difference
    assert p["derived"]["ebitda_margin_pct"] == pytest.approx(
        34.09, abs=0.01
    )  # 37.5 / 110 from the totals (TP-015)
    eb = next(x for x in p["targets"] if x["metric_id"] == "EBITDA_FY")["allocation"]
    assert sum(float(c["value"]) for c in eb["children"]) == pytest.approx(
        37500000000.0
    )
    assert {c["bu_id"]: c["value"] for c in eb["children"]}[
        "ob-cor"
    ] == "-1000000000.00"  # TP-025

    s = submit(tp, p)
    assert s["status"] == "SUBMITTED_TO_G1" and s["work_step"]["submitted"], s
    assert T.get(t, tp["analyst"], pkg["package_id"])["status"] == "SUBMITTED_TO_G1"
    g1 = item_at(t, tp["process"], "approve")
    assert (
        g1 and g1["state"] == "AWAITING_APPROVAL" and g1["human_owner_id"] == tp["head"]
    )
    view = T.approval_view(t, tp["head"], g1["id"])
    assert (
        view["applies"]
        and view["expected_candidate_hash"] == p["content_hash"]
        and view["can_decide"]
    )
    assert {a["key"] for a in view["acknowledgements"]} == {
        "ytd_only_baseline",
        "not_financially_validated",
        "group_is_sum_of_entities",
    }
    assert (
        view["brief"]["recommendation"] is None
        and view["brief"]["allowed_options"][0]["key"] == "approve"
    )

    plan_before = plans.budget_for_year(
        t, 2027, ("draft", "submitted", "approved", "published")
    )
    d = approve(tp, g1, p["content_hash"])
    assert (
        d["review_request"] and d["next_step"] is None
    )  # waits for the post-gate review
    run_worker()
    done = T.get(t, tp["head"], pkg["package_id"])
    assert (
        done["status"] == "APPROVED_FOR_BUDGET_SUBMISSIONS"
        and done["is_official_target"]
    )
    assert done["is_approved_budget"] is False
    link = store.q(
        "SELECT * FROM fpa_target_approval_link WHERE tenant_id=%s AND revision_id=%s",
        (t, done["revision_id"]),
        one=True,
    )
    assert (
        link["work_decision_id"] == d["decision"]["id"]
        and link["content_hash"] == p["content_hash"]
    )
    assert link["decider"] == tp["head"] and link["gate_review_id"]
    assert runtime.get_process(t, tp["head"], tp["process"])["status"] == "completed"
    # TP-053: G1 approves targets, never a budget
    plan_after = plans.budget_for_year(
        t, 2027, ("draft", "submitted", "approved", "published")
    )
    assert (
        (plan_before or {}).get("status")
        == (plan_after or {}).get("status")
        != "approved"
    )
    man = store.q(
        "SELECT manifest FROM decision_evidence_manifest WHERE tenant_id=%s AND decision_record_id=%s",
        (t, d["decision"]["id"]),
        one=True,
    )["manifest"]
    assert (
        man["candidate_hash_confirmed"] == p["content_hash"]
        and "ytd_only_baseline" in man["acknowledgements"]
    )
    ok = T.approved_for_process(t, tp["head"], tp["process"])
    assert ok["approved_target_set"]["content_hash"] == p["content_hash"]
    ev = [
        e["event_type"] for e in T.audit(t, tp["head"], pkg["package_id"])["events"]
    ]  # TP-058
    for e in (
        "finance.target.proposal_created",
        "finance.target.revision_created",
        "finance.target.allocation_updated",
        "finance.target.calculation_completed",
        "finance.target.submitted_to_g1",
        "finance.target.approved_for_budget_submissions",
    ):
        assert e in ev, e
    with pytest.raises(HTTPException) as e:  # an approved set is never edited
        T.save_targets(
            t,
            tp["analyst"],
            pkg["package_id"],
            {
                "expected_revision": done["revision"],
                "targets": TARGETS[:1],
                "reason": "Change after G1.",
                "idempotency_key": k(),
            },
        )
    assert code(e) == (409, "APPROVED_IMMUTABLE")


# ----------------------------------------------------------------------------------------------- send back & rework


def test_tp059_send_back_returns_the_revision_and_a_new_one_goes_to_g1(tp):
    t = tp["tenant"]
    pkg = open_pkg(tp)
    p = ready(tp, pkg["package_id"])
    submit(tp, p)
    g1 = item_at(t, tp["process"], "approve")
    decisions.decide(
        t,
        tp["head"],
        g1["id"],
        option_id=None,
        option_key="send_back",
        rationale="CAPEX phasing unclear: rework.",
        expected_version=g1["version"],
        idempotency_key=k(),
    )
    run_worker()
    assert T.get(t, tp["analyst"], pkg["package_id"])["status"] == "RETURNED_FOR_REWORK"
    again = item_at(t, tp["process"], "define")
    assert (
        again["state"] not in ("COMPLETED", "CANCELED")
        and again["human_owner_id"] == tp["analyst"]
    )
    r = T.save_targets(
        t,
        tp["analyst"],
        pkg["package_id"],
        {
            "expected_revision": p["revision"],
            "targets": [{"metric_id": "CAPEX_FY", "value": "8000000000.00"}],
            "reason": "CAPEX rephased after G1 feedback.",
            "idempotency_key": k(),
        },
    )
    # the CAPEX allocation was made for 9bn: it no longer ties (TP-H08) until it is allocated again
    calc_ = T.calculate(
        t, tp["analyst"], pkg["package_id"], {"expected_revision": r["revision"]}
    )
    assert "TP-H08" in calc_["summary"]["hard_failures"]
    r = T.save_allocation(
        t,
        tp["analyst"],
        pkg["package_id"],
        {
            "expected_revision": r["revision"],
            "metric_id": "CAPEX_FY",
            "method": "EQUAL",
            "rationale": "Equal split pending project phasing.",
            "reason": "Re-allocate CAPEX.",
            "idempotency_key": k(),
        },
    )
    T.calculate(
        t, tp["analyst"], pkg["package_id"], {"expected_revision": r["revision"]}
    )
    p2 = T.get(t, tp["analyst"], pkg["package_id"])
    assert (
        p2["status"] == "READY_FOR_REVIEW" and p2["content_hash"] != p["content_hash"]
    )
    submit(tp, p2)
    g1b = item_at(t, tp["process"], "approve")
    assert g1b["id"] != g1["id"]
    with pytest.raises(
        HTTPException
    ) as e:  # the old hash is not the candidate any more
        approve(tp, g1b, p["content_hash"])
    assert code(e) == (409, "STALE_CANDIDATE")
    approve(tp, g1b, p2["content_hash"])
    run_worker()
    revs = {
        r_["revision"]: r_["status"]
        for r_ in T.revisions(t, tp["head"], pkg["package_id"])["revisions"]
    }
    assert (
        revs[p["revision"]] == "RETURNED_FOR_REWORK"
        and revs[p2["revision"]] == "APPROVED_FOR_BUDGET_SUBMISSIONS"
    )


# ----------------------------------------------------------------------------------------------- G1 binding


def test_tp051_tp052_g1_binds_the_exact_hash_and_a_checkbox_alone_cannot_pass(tp):
    t = tp["tenant"]
    it = item_at(t, tp["process"], "define")
    with pytest.raises(
        HTTPException
    ) as e:  # the Work form without a submitted revision: refused by its gate
        runtime.submit(
            t,
            tp["analyst"],
            tp["process"],
            it["step_instance_id"],
            {"submitted": True},
            it["version"],
        )
    assert e.value.status_code == 422
    pkg = open_pkg(tp)
    p = ready(tp, pkg["package_id"])
    submit(tp, p)
    g1 = item_at(t, tp["process"], "approve")
    with pytest.raises(HTTPException) as e:
        approve(tp, g1, None)
    assert code(e) == (428, "CANDIDATE_HASH_REQUIRED")
    with pytest.raises(HTTPException) as e:
        approve(tp, g1, "sha256:" + "0" * 64)
    assert code(e) == (409, "STALE_CANDIDATE")
    with pytest.raises(HTTPException) as e:
        approve(tp, g1, p["content_hash"], acks=["ytd_only_baseline"])
    assert code(e) == (422, "QUALIFICATIONS_NOT_ACKNOWLEDGED")
    assert set(e.value.detail["missing"]) == {
        "not_financially_validated",
        "group_is_sum_of_entities",
    }
    with pytest.raises(HTTPException) as e:  # the package is locked while it is with G1
        T.save_targets(
            t,
            tp["analyst"],
            pkg["package_id"],
            {
                "expected_revision": p["revision"],
                "targets": TARGETS[:1],
                "reason": "Late change attempt.",
                "idempotency_key": k(),
            },
        )
    assert code(e) == (409, "SUBMITTED_LOCKED")
    key = k()
    d1 = approve(tp, g1, p["content_hash"], key=key)
    d2 = approve(
        tp, g1, p["content_hash"], key=key
    )  # TP-060: a retry is the same decision
    assert d2["replayed"] and d2["decision"]["id"] == d1["decision"]["id"]
    run_worker()
    n = store.q(
        "SELECT count(*) AS n FROM fpa_target_decision WHERE tenant_id=%s AND revision_id=%s AND "
        "kind='APPROVED_FOR_BUDGET_SUBMISSIONS'",
        (t, p["revision_id"]),
        one=True,
    )["n"]
    assert n == 1


def test_tp057_postgate_review_detects_a_changed_candidate(tp, monkeypatch):
    """Between the decision and the post-gate review the candidate's hash changes: STALE, nothing approved."""
    t = tp["tenant"]
    pkg = open_pkg(tp)
    p = ready(tp, pkg["package_id"])
    submit(tp, p)
    g1 = item_at(t, tp["process"], "approve")
    approve(tp, g1, p["content_hash"])
    real = T.candidate
    monkeypatch.setattr(
        T, "candidate", lambda tid, proc: {**real(tid, proc), "hash": "sha256:changed"}
    )
    run_worker()
    rv = gate_review.for_process(t, tp["process"])
    assert any(
        (r.get("review") or {}).get("status") == "STALE" or r["status"] == "stale"
        for r in rv
    ), rv
    monkeypatch.setattr(T, "candidate", real)
    assert (
        T.get(t, tp["head"], pkg["package_id"])["status"]
        != "APPROVED_FOR_BUDGET_SUBMISSIONS"
    )


def test_tp055_tp_h12_the_preparer_never_approves(tp):
    """The Head of FP&A edits a revision: Work's exclusion would not see it, the target guard does (403), and the
    post-gate hard control would too."""
    t = tp["tenant"]
    pkg = open_pkg(tp)
    p = ready(tp, pkg["package_id"])
    r = T.save_targets(
        t,
        tp["head"],
        pkg["package_id"],
        {
            "expected_revision": p["revision"],
            "targets": [TARGETS[0]],
            "reason": "Head adjusts the revenue rationale.",
            "idempotency_key": k(),
        },
    )
    T.calculate(
        t, tp["analyst"], pkg["package_id"], {"expected_revision": r["revision"]}
    )
    p2 = T.get(t, tp["analyst"], pkg["package_id"])
    submit(tp, p2)
    g1 = item_at(t, tp["process"], "approve")
    with pytest.raises(HTTPException) as e:
        approve(tp, g1, p2["content_hash"])
    assert code(e) == (403, "SEGREGATION_OF_DUTIES")
    assert T.approval_view(t, tp["head"], g1["id"])["can_decide"] is False


# ----------------------------------------------------------------------------------------------- controls & state


def test_tp_h07_missing_target_blocks_submission_with_evidence_kept(tp):
    t = tp["tenant"]
    pkg = open_pkg(tp)
    r = T.save_targets(
        t,
        tp["analyst"],
        pkg["package_id"],
        {
            "expected_revision": 1,
            "targets": TARGETS[:2],
            "reason": "Revenue and EBITDA only.",
            "idempotency_key": k(),
        },
    )
    p = T.get(t, tp["analyst"], pkg["package_id"])
    with pytest.raises(HTTPException) as e:
        T.submit(
            t,
            tp["analyst"],
            pkg["package_id"],
            {
                "expected_revision": r["revision"],
                "expected_content_hash": p["content_hash"],
                "idempotency_key": k(),
            },
        )
    assert code(e) == (424, "FINANCE_CONTROL_FAILED")
    assert {"TP-H07", "TP-H08"} <= set(e.value.detail["hard_failures"])
    assert T.validation(t, tp["analyst"], pkg["package_id"])["run"]["summary"][
        "hard_failures"
    ]  # stored anyway
    assert item_at(t, tp["process"], "approve") is None


def test_tp049_tp050_stale_revision_and_idempotent_save(tp):
    t = tp["tenant"]
    pkg = open_pkg(tp)
    key = k()
    body = {
        "expected_revision": 1,
        "targets": TARGETS[:1],
        "reason": "Revenue ambition.",
        "idempotency_key": key,
    }
    a = T.save_targets(t, tp["analyst"], pkg["package_id"], body)
    b = T.save_targets(t, tp["analyst"], pkg["package_id"], body)
    assert b["replayed"] and a["revision"] == b["revision"] == 2
    assert (
        store.q(
            "SELECT count(*) AS n FROM fpa_target_revision WHERE tenant_id=%s AND package_id=%s",
            (t, pkg["package_id"]),
            one=True,
        )["n"]
        == 2
    )
    with pytest.raises(HTTPException) as e:
        T.save_targets(
            t,
            tp["analyst"],
            pkg["package_id"],
            {**body, "reason": "Another body, same key."},
        )
    assert code(e) == (409, "IDEMPOTENCY_KEY_REUSED")
    with pytest.raises(HTTPException) as e:  # someone else saved revision 2 meanwhile
        T.save_targets(
            t, tp["analyst"], pkg["package_id"], {**body, "idempotency_key": k()}
        )
    assert code(e) == (409, "STALE_REVISION")
    import psycopg

    with pytest.raises(
        psycopg.errors.RaiseException
    ):  # append-only: a revision is never edited
        store.q(
            "UPDATE fpa_target_revision SET reason='x' WHERE tenant_id=%s AND package_id=%s",
            (t, pkg["package_id"]),
        )


def test_tp011_zero_needs_a_reason_and_derived_or_unknown_metrics_are_refused(tp):
    t = tp["tenant"]
    pkg = open_pkg(tp)
    for item, want in (
        ({"metric_id": "CAPEX_FY", "value": "0"}, "ZERO_NOT_ATTESTED"),
        ({"metric_id": "EBITDA_MARGIN", "value": "30"}, "DERIVED_METRIC"),
        ({"metric_id": "NET_SALES", "value": "1"}, "UNKNOWN_METRIC"),
        ({"metric_id": "REV_FY", "value": "-5"}, "INVALID_AMOUNT"),
        ({"metric_id": "REV_FY", "value": "1.005"}, "INVALID_AMOUNT"),
    ):
        with pytest.raises(HTTPException) as e:
            T.save_targets(
                t,
                tp["analyst"],
                pkg["package_id"],
                {
                    "expected_revision": 1,
                    "targets": [item],
                    "reason": "Edge case check.",
                    "idempotency_key": k(),
                },
            )
        assert code(e) == (422, want), item
    r = T.save_targets(
        t,
        tp["analyst"],
        pkg["package_id"],
        {
            "expected_revision": 1,
            "targets": [
                {
                    "metric_id": "CAPEX_FY",
                    "value": "0",
                    "zero_reason": "No capital "
                    "projects approved for FY2027 by the board.",
                }
            ],
            "reason": "Zero CAPEX attested.",
            "idempotency_key": k(),
        },
    )
    c = T._latest(t, pkg["package_id"])["content"]  # noqa: SLF001
    assert (
        next(x for x in c["targets"] if x["metric_id"] == "CAPEX_FY")["zero_attested"]
        and r["revision"] == 2
    )


def test_tp024_tp025_allocation_rules_on_qarnet(tp):
    t = tp["tenant"]
    pkg = open_pkg(tp)
    r = T.save_targets(
        t,
        tp["analyst"],
        pkg["package_id"],
        {
            "expected_revision": 1,
            "targets": TARGETS,
            "reason": "FY2027 ambition.",
            "idempotency_key": k(),
        },
    )
    n = r["revision"]
    for body, want in (
        (
            {
                "metric_id": "CASH_YE",
                "method": "EQUAL",
                "rationale": "Split the cash target.",
            },
            "NON_ADDITIVE_ALLOCATION",
        ),
        (
            {"metric_id": "EBITDA_FY", "method": "PRIOR_YTD_SHARE"},
            "MIXED_SIGN_REFERENCE",
        ),  # corporate makes a loss
        (
            {
                "metric_id": "REV_FY",
                "method": "MANUAL_WEIGHTS",
                "weights": {"ob-ups": "0.5", "ob-dwn": "0.5", "ob-xxx": "0"},
                "rationale": "Half and half.",
            },
            "UNKNOWN_SCOPE",
        ),
        (
            {
                "metric_id": "EBITDA_FY",
                "method": "MANUAL_AMOUNTS",
                "amounts": {**EBITDA_SPLIT, "ob-cor": "0.00"},
                "rationale": "Forgot the corporate cost.",
            },
            "ALLOCATION_DOES_NOT_TIE",
        ),
    ):
        with pytest.raises(HTTPException) as e:
            T.preview_allocation(
                t, tp["analyst"], pkg["package_id"], {"expected_revision": n, **body}
            )
        assert code(e) == (422, want), body
    prev = T.preview_allocation(
        t,
        tp["analyst"],
        pkg["package_id"],
        {"expected_revision": n, "metric_id": "REV_FY", "method": "PRIOR_YTD_SHARE"},
    )["allocation"]
    assert prev["residual"] == "0.00" and sum(
        float(c["value"]) for c in prev["children"]
    ) == pytest.approx(110e9)
    assert {c["bu_id"]: c["value"] for c in prev["children"]}[
        "ob-cor"
    ] == "0.00"  # no revenue in the closed ledger
    assert (
        store.q(
            "SELECT count(*) AS n FROM fpa_target_revision WHERE tenant_id=%s AND package_id=%s",
            (t, pkg["package_id"]),
            one=True,
        )["n"]
        == n
    )  # previews write nothing


def test_tp001_no_accepted_baseline_no_package(tq, monkeypatch):
    from .conftest import new_project, stub_review

    stub_review(monkeypatch)
    out = new_project(tq)
    with pytest.raises(HTTPException) as e:
        T.create(
            tq["tenant"],
            tq["analyst"],
            {"project_id": out["project_id"], "idempotency_key": k()},
        )
    assert code(e) == (422, "NO_ACCEPTED_BASELINE")
    it = item_at(tq["tenant"], out["process_id"], "baseline")
    with pytest.raises(
        HTTPException
    ) as e:  # the analyst's form is refused until the baseline is accepted
        runtime.submit(
            tq["tenant"],
            tq["analyst"],
            out["process_id"],
            it["step_instance_id"],
            {"baseline_reviewed": True, "observations": "Looks fine to me."},
            it["version"],
        )
    assert e.value.status_code == 422


def test_tp_h10_policy_requiring_financial_validation_blocks_qarnet(tp, monkeypatch):
    monkeypatch.setenv("FF_TARGETS_REQUIRE_FINANCIAL_VALIDATION", "1")
    pkg = open_pkg(tp)
    p = ready(tp, pkg["package_id"])
    assert "TP-H10" in p["calculation"]["summary"]["hard_failures"]
    assert p["status"] == "CALCULATED"
