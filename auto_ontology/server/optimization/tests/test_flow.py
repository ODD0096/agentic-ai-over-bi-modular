"""O2–O4: the governed problem, validation, solve, independent verification and alternatives on Qarnet's pinned
baseline (spec 02 §17: OPT-003…OPT-010, OPT-016…OPT-047)."""

from __future__ import annotations

import threading

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import store as fstore
from auto_ontology.server.optimization import eligibility as EL
from auto_ontology.server.optimization import service as SV
from auto_ontology.server.optimization import store
from auto_ontology.server.simulation import service as SIM

from .helpers import ENTS, FY, approve, baseline, body, key


def _code(exc: pytest.ExceptionInfo) -> str:
    return exc.value.detail["code"]


def _codes(items: list[dict]) -> set[str]:
    return {x["code"] for x in items}


@pytest.fixture
def base(qrn):
    return baseline(qrn)


def test_opt003_explicit_baseline_and_hash_are_mandatory(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, {**body(base), "baseline_id": ""})
    assert _code(e) == "BASELINE_REQUIRED"
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, {**body(base), "expected_base_hash": ""})
    assert _code(e) == "BASELINE_REQUIRED"
    v = SV.validate(t, u, body(base, expected_base_hash="0" * 64))
    assert v["status"] == "BLOCKED" and "STALE_SOURCE_VERSION" in _codes(
        v["hard_blockers"]
    )
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, {**body(base), "entity_scope": []})
    assert _code(e) == "SCOPE_REQUIRED"  # OPT-013: no all-entities default


def test_opt004_opt005_opt006_horizon_and_bridge_are_truthful(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    approve(qrn, "discretionary_opex_reduce", ["oe-ups"])
    v = SV.validate(t, u, body(base, accept_provisional_bridge=False))
    assert v["status"] == "BLOCKED" and "BLOCKED_MISSING_BRIDGE" in _codes(
        v["hard_blockers"]
    )
    assert "VERIFIED_BRIDGE_OR_POLICY_EXCEPTION" in v["missing"]
    v = SV.validate(t, u, body(base))
    assert v["status"] == "QUALIFIED" and v["ready_to_solve"]
    assert {
        "PROVISIONAL_BRIDGE_NOT_OFFICIAL",
        "FY_PARTIAL_COVERAGE",
        "GROUP_NOT_CERTIFIED",
    } <= _codes(v["warnings"])
    assert v["label"].startswith("Conditional")
    h = v["horizon"]
    assert (
        h["calculated"][0] == "2026-11"
        and h["calculated"][-1] == "2027-10"
        and len(h["calculated"]) == 12
    )
    assert h["reported_covered"] == FY and h["missing_reported"] == [
        "2027-11",
        "2027-12",
    ]
    assert "10 of 12 months" in h["window_label"]
    bad = body(
        base,
        levers=[
            {"kind": "discretionary_opex_reduce", "periods": ["2026-12", "2027-01"]}
        ],
    )
    v = SV.validate(t, u, bad)
    assert "OUT_OF_HORIZON" in _codes(
        v["hard_blockers"]
    )  # bridge months are not decided here


def test_opt016_opt017_opt018_only_approved_registered_levers(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    v = SV.validate(t, u, body(base))
    assert v["status"] == "BLOCKED" and "UNVERIFIED_LEVER_ELIGIBILITY" in _codes(
        v["hard_blockers"]
    )
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, body(base, levers=[{"kind": "capex_cancel"}]))
    assert _code(e) == "LEVER_NOT_ENABLED"
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, body(base, levers=[{"kind": "headcount_change"}]))
    assert _code(e) == "LEVER_NOT_ENABLED"
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, body(base, objective="max_happiness"))
    assert _code(e) == "OBJECTIVE_NOT_ENABLED"
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, body(base, constraints={"cash_floor": False}))
    assert _code(e) == "CONSTRAINT_RELAXATION_REFUSED"
    with pytest.raises(HTTPException) as e:
        SV.validate(t, u, body(base, constraints={"max_facility": 9e12}))
    assert _code(e) == "CONSTRAINT_RELAXATION_REFUSED"
    # eligibility: four-eyes, overlap, evidence
    r = EL.propose(
        t,
        qrn["analyst"],
        {
            "lever_kind": "discretionary_opex_reduce",
            "entity_id": "oe-mkt",
            "period_from": "2027-01",
            "period_to": "2027-06",
            "max_share_pct": 10,
            "label": "marketing events",
            "evidence_ref": "BUD-MKT-EVENTS",
            "reason": "uncommitted events budget for FY2027",
            "idempotency_key": key(),
        },
    )
    with pytest.raises(HTTPException) as e:
        EL.approve(t, qrn["analyst"], r["id"], "approving my own")
    assert e.value.status_code == 403  # the analyst holds no approval grant
    with pytest.raises(HTTPException) as e:
        EL.propose(
            t,
            qrn["analyst"],
            {
                "lever_kind": "discretionary_opex_reduce",
                "entity_id": "oe-mkt",
                "period_from": "2027-01",
                "period_to": "2027-02",
                "max_share_pct": 5,
                "label": "x",
                "evidence_ref": "",
                "reason": "short",
                "idempotency_key": key(),
            },
        )
    assert _code(e) == "GOV_EVIDENCE_COMPLETE"
    omar_own = EL.propose(
        t,
        qrn["controller"],
        {
            "lever_kind": "capex_defer",
            "entity_id": "oe-mkt",
            "period_from": "2027-01",
            "period_to": "2027-03",
            "max_share_pct": 50,
            "label": "mkt capex",
            "evidence_ref": "CTR-1",
            "reason": "deferrable per contract",
            "idempotency_key": key(),
        },
    )
    with pytest.raises(HTTPException) as e:
        EL.approve(t, qrn["controller"], omar_own["id"], "approving my own")
    assert _code(e) == "SEGREGATION_OF_DUTIES"
    EL.approve(t, qrn["controller"], r["id"], "checked the events budget")
    r2 = EL.propose(
        t,
        qrn["analyst"],
        {
            "lever_kind": "discretionary_opex_reduce",
            "entity_id": "oe-mkt",
            "period_from": "2027-05",
            "period_to": "2027-08",
            "max_share_pct": 5,
            "label": "overlap",
            "evidence_ref": "BUD-2",
            "reason": "overlapping months",
            "idempotency_key": key(),
        },
    )
    with pytest.raises(HTTPException) as e:
        EL.approve(t, qrn["controller"], r2["id"], "overlapping")
    assert _code(e) == "OVERLAP"
    v = SV.validate(t, u, body(base, levers=[{"kind": "discretionary_opex_reduce"}]))
    assert v["ready_to_solve"] and v["eligible_values"] == 6  # oe-mkt Jan–Jun only
    assert "UNVERIFIED_LEVER_ELIGIBILITY" in _codes(
        v["warnings"]
    )  # the rest stays unknown, not cut


def test_opt021_deferral_beyond_the_horizon_is_refused(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    approve(qrn, "capex_defer", ["oe-dwn"])
    v = SV.validate(
        t,
        u,
        body(
            base,
            levers=[
                {
                    "kind": "capex_defer",
                    "defer_months": 3,
                    "periods": ["2027-06", "2027-08"],
                }
            ],
        ),
    )
    assert "DEFERRED_OUTSIDE_HORIZON" in _codes(v["hard_blockers"])
    v = SV.validate(
        t, u, body(base, levers=[{"kind": "capex_defer", "defer_months": 3}])
    )
    assert v["ready_to_solve"] and "DEFERRAL_MONTHS_LIMITED" in _codes(v["warnings"])
    assert (
        v["definition"]["levers"][0]["periods"] == FY[:7]
    )  # Jan–Jul, landing by Oct 2027


def _plan_fingerprint(t: str) -> str:
    rows = fstore.q(
        "SELECT md5(string_agg(x, ',' ORDER BY x)) AS h FROM (SELECT concat_ws('|', plan_id, driver_id, entity_id, "
        "period, value) AS x FROM fpa_driver_value WHERE tenant_id=%s UNION ALL SELECT concat_ws('|', plan_id, "
        "entity_id, period, project, amount) FROM fpa_capex_plan WHERE tenant_id=%s) z",
        (t, t),
        one=True,
    )
    return rows["h"]


def test_opt034_opt047_no_action_required_gives_no_recommendation(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    approve(qrn, "discretionary_opex_reduce")
    approve(qrn, "capex_defer")
    p = SV.create_problem(t, u, body(base))
    run = SV.solve(t, u, p["problem_id"], 1, {"idempotency_key": key()})
    assert (
        run["outcome"] == "NO_ACTION_REQUIRED"
        and run["business_eligibility"] == "NOT_APPLICABLE"
    )
    assert run["optimality_claim"] == "NOT_APPLICABLE"
    na = next(c for c in run["candidates"] if c["candidate_key"] == "NO_ACTION")
    assert (
        na["status"] == "NO_ACTION_REQUIRED"
        and na["verified"]["lever_totals"]["total"] == 0
    )
    for c in run[
        "candidates"
    ]:  # alternatives stay visible, but nothing is proposed for approval
        with pytest.raises(HTTPException) as e:
            SV.submit(
                t,
                qrn["analyst"],
                c["candidate_id"],
                {"rationale": "no action needed here", "idempotency_key": key()},
            )
        assert _code(e) == "NO_ACTION_REQUIRED"


def test_max_net_cash_options_are_independently_verified(qrn, base):
    """OPT-008, OPT-019, OPT-023…OPT-032, OPT-037, OPT-039, OPT-045, OPT-046."""
    t, u = qrn["tenant"], qrn["head"]
    approve(qrn, "discretionary_opex_reduce", share=20.0)
    approve(qrn, "capex_defer", share=50.0)
    before = _plan_fingerprint(t)
    p = SV.create_problem(t, u, body(base, objective="max_net_cash_end"))
    assert p["validation"]["status"] == "QUALIFIED"
    run = SV.solve(t, u, p["problem_id"], 1, {"idempotency_key": key()})
    assert (
        _plan_fingerprint(t) == before
    )  # OPT-023: the plan and the ledger of drivers are untouched
    assert run["run_status"] == "COMPLETED" and run["outcome"] == "VERIFIED_CANDIDATES"
    assert (
        run["business_eligibility"] == "QUALIFIED"
    )  # provisional bridge, partial year, group not certified
    assert (
        run["optimality_claim"] == "SURROGATE_OPTIMUM_FINANCE_VERIFIED"
    )  # never "global"
    assert run["solver_build"]["scipy"] and run["is_official"] is False
    keys = {c["candidate_key"]: c for c in run["candidates"]}
    assert {"NO_ACTION", "MAX_NET_CASH"} <= set(keys)
    mx = keys["MAX_NET_CASH"]
    assert mx["status"] == "VERIFIED" and mx["primary"] and mx["verdict"] == "PASS"
    assert "FIN_GROUP_CONSOLIDATION" in mx["qualifications"]
    ev = SV.candidate_evidence(t, u, mx["candidate_id"])
    rc = ev["candidate"]["receipt"]
    ctl = {c["id"]: c for c in rc["controls"]}
    for cid in (
        "BASE_INPUT_HASH",
        "LEVER_BOUNDS",
        "GOV_EVIDENCE_COMPLETE",
        "FIN_CUTOFF_LOCK",
        "OPS_PROTECTED_SPEND",
        "PLAN_CAPEX_TIMING",
        "FIN_CASH_FLOOR",
        "FIN_FACILITY_LIMIT",
        "FIN_NO_UNFUNDED",
        "FIN_STATEMENT_TIES",
        "OBJECTIVE_PARITY",
        "KPI_PARITY",
        "SOURCE_CURRENT",
    ):
        assert ctl[cid]["status"] == "PASS", (cid, ctl[cid])
    assert ctl["FIN_COVENANT_LIMIT"]["status"] in ("PASS", "FAIL", "NOT_SET")
    assert (
        ctl["FIN_GROUP_CONSOLIDATION"]["status"] == "NOT_CERTIFIED"
    )  # OPT-009: not certified, not PASS
    # every value within its approved bound and in a reported month; deferrals land inside the horizon
    v = mx["verified"]
    assert v["levers"] and all(x["period"] in FY for x in v["levers"])
    assert all(
        x["target_period"] <= "2027-10"
        for x in v["levers"]
        if x["kind"] == "capex_defer"
    )
    assert all(x["evidence_ref"] for x in v["levers"])
    o = v["objectives"]["max_net_cash_end"]
    assert o["candidate"] > o["baseline"]
    # OPT-045: every option on the same frozen input
    assert len({c["receipt_hash"] for c in run["candidates"]}) == len(run["candidates"])
    for c in run["candidates"]:
        e = SV.candidate_evidence(t, u, c["candidate_id"])
        assert e["candidate"]["receipt"]["input_hash"] == rc["input_hash"]
    # OPT-046: distinct options or explicitly deduplicated / dominated
    hashes = [
        c["candidate_hash"] for c in run["candidates"] if c["status"] != "DUPLICATE"
    ]
    assert len(hashes) == len(set(hashes))
    cmp = SV.compare_candidate(t, u, mx["candidate_id"])
    assert cmp["same_source"] and any(r["selected"] for r in cmp["rows"])
    # OPT-010: tolerances in base currency units, never display millions
    assert rc["tolerances"]["currency_units"] == 0.01


def test_opt048_downside_scenario_and_alternatives(qrn, base):
    """A pinned downside scenario revision that breaches the cash floor: the options restore it, or the run says
    truthfully that the surrogate has none."""
    t, u = qrn["tenant"], qrn["head"]
    approve(qrn, "discretionary_opex_reduce", share=40.0)
    approve(qrn, "capex_defer", share=80.0)
    sc = SIM.create_scenario(
        t,
        u,
        {
            "baseline_id": base["id"],
            "display_name": "Oil price downside",
            "scenario_kind": "CONSERVATIVE",
            "assumptions": [
                {
                    "driver_ref": "price",
                    "entity_id": "oe-ups",
                    "period_from": "2027-01",
                    "method": "PCT_CHANGE",
                    "value": -25.0,
                    "reason": "test downside",
                }
            ],
            "rationale": "Illustrative downside for the optimization test",
            "expected_baseline_hash": base["base_hash"],
            "idempotency_key": key(),
        },
    )
    ref = {"scenario_id": sc["scenario_id"], "revision": 1}
    p = SV.create_problem(t, u, body(base, scenario_ref=ref))
    run = SV.solve(t, u, p["problem_id"], 1, {"idempotency_key": key()})
    na = next(c for c in run["candidates"] if c["candidate_key"] == "NO_ACTION")
    assert (
        run["result"]["definition"]["scenario_ref"]["scenario_id"] == sc["scenario_id"]
    )
    assert na["status"] == "BLOCKED" and "FIN_CASH_FLOOR" in na["hard_failures"]
    att = {a["objective"]: a for a in run["result"]["attempts"]}
    prim = att["min_intervention_amount"]
    assert prim["outcome"] == "VERIFIED_FEASIBLE"
    ver = [c for c in run["candidates"] if c["status"] == "VERIFIED"]
    assert ver and run["outcome"] == "VERIFIED_CANDIDATES"
    mi = next(c for c in ver if c["candidate_key"] == "MIN_INTERVENTION")
    assert mi["verified"]["lever_totals"]["total"] > 0
    for c in ver:
        assert all(
            e["candidate"]["status"] == "PASS"
            for e in c["verified"]["headroom"]["entities"]
        )
    assert {c["candidate_key"] for c in ver} == {
        "MIN_INTERVENTION",
        "PROTECT_OPERATING",
        "MAX_NET_CASH",
    }
    po = next(c for c in ver if c["candidate_key"] == "PROTECT_OPERATING")
    mc = next(c for c in ver if c["candidate_key"] == "MAX_NET_CASH")

    # OPT-046: options are compared on their individually reported KPI vector; an option another one beats on every
    # objective is marked dominated (a surrogate optimum is not proven best on the true model, so this is checked,
    # never assumed)
    def vec(c):
        o = c["verified"]["objectives"]
        return (
            -o["min_intervention_amount"]["candidate"],
            -o["min_ebitda_disruption"]["candidate"],
            o["max_net_cash_end"]["candidate"],
        )

    for c in ver:
        beaten = [
            d["candidate_key"]
            for d in ver
            if d is not c
            and all(a >= b - 1e-6 for a, b in zip(vec(d), vec(c)))
            and any(a > b + 1e-6 for a, b in zip(vec(d), vec(c)))
        ]
        assert (c["dominated_by"] is not None) == bool(beaten)
    assert mc["verified"]["objectives"]["max_net_cash_end"]["candidate"] == max(
        vec(c)[2] for c in ver
    )
    assert (
        po["verified"]["lever_totals"]["capex_defer"] > 0
    )  # protecting EBITDA leans on deferral


def test_opt044_idempotent_solve_one_logical_run(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    approve(qrn, "discretionary_opex_reduce", share=10.0)
    p = SV.create_problem(
        t,
        u,
        body(
            base,
            objective="max_net_cash_end",
            levers=[{"kind": "discretionary_opex_reduce"}],
        ),
    )
    k = key()
    out: list = []

    def go() -> None:
        try:
            out.append(SV.solve(t, u, p["problem_id"], 1, {"idempotency_key": k}))
        except (
            HTTPException
        ) as exc:  # the loser of the lock race may be told BUSY: never a second run
            out.append(exc)

    th = [threading.Thread(target=go) for _ in range(2)]
    for x in th:
        x.start()
    for x in th:
        x.join()
    runs = [o for o in out if isinstance(o, dict)]
    busy = [o for o in out if isinstance(o, HTTPException)]
    assert runs and all(b.detail["code"] == "BUSY" for b in busy)
    again = SV.solve(t, u, p["problem_id"], 1, {"idempotency_key": k})
    assert again["replayed"] and again["run_id"] == runs[0]["run_id"]
    n = store.q(
        "SELECT count(*) AS n FROM fpa_opt_run WHERE tenant_id=%s AND idempotency_key=%s",
        (t, k),
        one=True,
    )
    assert n["n"] == 1
    ev = store.q(
        "SELECT count(*) AS n FROM work_event WHERE tenant_id=%s AND event_type='optimization_run_completed' "
        "AND idempotency_key=%s",
        (t, k),
        one=True,
    )
    assert ev["n"] == 1
    with pytest.raises(HTTPException) as e:
        SV.solve(
            t, u, p["problem_id"], 1, {"idempotency_key": k, "alternatives": False}
        )
    assert _code(e) == "IDEMPOTENCY_CONFLICT"


def test_opt007_opt056_stale_sources_block_and_old_runs_stay(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    ids = approve(qrn, "discretionary_opex_reduce", ["oe-ups"], share=10.0)
    p = SV.create_problem(
        t,
        u,
        body(
            base,
            objective="max_net_cash_end",
            levers=[{"kind": "discretionary_opex_reduce"}],
        ),
    )
    run = SV.solve(t, u, p["problem_id"], 1, {"idempotency_key": key()})
    cand = next(c for c in run["candidates"] if c["status"] == "VERIFIED")
    EL.revoke(t, qrn["controller"], ids[0], "the events budget was committed")
    again = SV.get_run(t, u, run["run_id"])
    assert (
        again["outcome"] == "STALE_SOURCE_VERSION"
        and again["recorded_outcome"] == "VERIFIED_CANDIDATES"
    )
    with pytest.raises(HTTPException) as e:
        SV.solve(t, u, p["problem_id"], 1, {"idempotency_key": key()})
    assert _code(e) == "STALE_SOURCE_VERSION"
    with pytest.raises(HTTPException) as e:
        SV.submit(
            t,
            qrn["analyst"],
            cand["candidate_id"],
            {"rationale": "submit a stale option", "idempotency_key": key()},
        )
    assert _code(e) == "STALE_SOURCE_VERSION"
    with pytest.raises(Exception):  # append-only: the run row cannot be rewritten
        with store.tx() as cur:
            cur.execute(
                "UPDATE fpa_opt_run SET outcome='X' WHERE tenant_id=%s AND id=%s",
                (t, run["run_id"]),
            )


def test_revisions_are_immutable_and_conflicts_are_409(qrn, base):
    t, u = qrn["tenant"], qrn["head"]
    approve(qrn, "discretionary_opex_reduce", ["oe-ups"], share=10.0)
    b = body(
        base,
        objective="max_net_cash_end",
        levers=[{"kind": "discretionary_opex_reduce"}],
    )
    p = SV.create_problem(t, u, b)
    r2 = SV.create_revision(
        t,
        u,
        p["problem_id"],
        {
            **b,
            "objective": "min_ebitda_disruption",
            "expected_revision": 1,
            "idempotency_key": key(),
        },
    )
    assert (
        r2["revision"] == 2 and r2["definition"]["objective"] == "min_ebitda_disruption"
    )
    assert (
        SV.get_revision(t, u, p["problem_id"], 1)["definition"]["objective"]
        == "max_net_cash_end"
    )
    with pytest.raises(HTTPException) as e:
        SV.create_revision(
            t,
            u,
            p["problem_id"],
            {**b, "expected_revision": 1, "idempotency_key": key()},
        )
    assert _code(e) == "REVISION_CONFLICT"
    assert {x["id"] for x in SV.list_problems(t, u)["problems"]} >= {p["problem_id"]}
    assert ENTS == sorted(r2["definition"]["entity_scope"])
