"""The deterministic controls on the real Qarnet warehouse and on injected faults (Step 05 §4.4–4.5, §16.1–16.2).

The warehouse is read once through the binding (read-only); faults are injected into copies of the rows in memory —
the warehouse and the live stores are never written."""

from __future__ import annotations

import copy
import dataclasses

import pytest

from auto_ontology.server.baseline import calc, controls, snapshot
from auto_ontology.server.fpa import data

ENTS = {"oe-cor", "oe-ups", "oe-mid", "oe-dwn", "oe-mkt"}


@pytest.fixture
def src(bl):
    return snapshot.read(bl["tenant"])


def _run(
    t: str,
    s: snapshot.Sources,
    *,
    budget="real",
    outlook=None,
    defs=None,
    allowed=None,
    rehash=None,
    pipe=None,
) -> dict[str, dict]:
    co = s.company
    p = calc.fiscal_periods(
        s.calendar, "2026-10", int(co["fiscal_year_start_month"]), 2027
    )
    used = set(p["current_ytd"]) | set(p["prior_ytd"]) | set(p["prior_fy"])
    h = snapshot.hashes(s, ENTS, used)
    b = snapshot.approved_budget(t, 2026) if budget == "real" else budget
    mv, mdefs = snapshot.metric_versions(t)
    out = controls.run(
        s,
        entities=ENTS,
        periods=p,
        budget=b,
        outlook=outlook or snapshot.outlook(t, p["missing_outlook"]),
        metric_defs=defs if defs is not None else mdefs,
        metric_versions=mv,
        pipeline=pipe or {"status": "NO_RUN", "detail": "none"},
        hashes=h,
        rehash=rehash if rehash is not None else h,
        allowed_entities=allowed,
        currency="AED",
    )
    return {c["id"]: c for c in out}


def test_bl001_bl002_bl003_bl004_qarnet_warehouse_passes_every_hard_control(bl, src):
    t = bl["tenant"]
    assert set(data.ENTITIES) == {
        "company",
        "legal_entity",
        "business_unit",
        "cost_center",
        "gl_account",
        "fiscal_period",
        "pl_actual",
        "bs_balance",
        "driver_actual",
        "budget_code",
        "pr_line",
        "po_line",
        "goods_receipt",
        "ap_invoice",
        "headcount_monthly",
        "position",
        "debt_facility",
        "fx_rate",
        "external_series",
    }  # BL-001: 19 entities
    c = _run(t, src)
    hard = [x for x in c.values() if x["severity"] == "HARD"]
    assert all(x["outcome"] in ("PASS", "NOT_APPLICABLE") for x in hard), [
        x for x in hard if x["outcome"] != "PASS"
    ]
    assert controls.verdict(list(c.values())) == ("CANDIDATE_VALIDATED", [])
    assert (
        "1298 journal lines" in c["DQ-B04"]["detail"]
    )  # BL-002: true row coverage, read, not inferred
    assert (
        c["DQ-B15"]["evidence"]["aggregation_method"] == "sum_of_legal_entities"
    )  # BL-038


def test_bl003_profit_effect_sign_from_the_binding(bl, src):
    rev = [r for r in src.pl if r["line"] == "revenue"]
    cost = [r for r in src.pl if r["line"] in ("cogs", "personnel", "other_opex")]
    assert rev and all(calc.dec(r["amount"]) > 0 for r in rev)
    assert cost and all(calc.dec(r["amount"]) <= 0 for r in cost)


def test_bl004_normal_side_balances(bl, src):
    pos = calc.bs_positions(src.bs, "2026-10", ENTS)
    assert (
        pos["cash"] > 0 and pos["debt"] >= 0 and pos["equity"] > 0
    )  # liabilities not inverted twice
    res = calc.bs_residuals(src.bs, ["2026-10"], ENTS)
    assert all(r["status"] == "BALANCED" for r in res)


def test_bl005_duplicate_journal_line_blocks(bl, src):
    s = dataclasses.replace(src, pl=src.pl + [copy.deepcopy(src.pl[0])])
    c = _run(bl["tenant"], s)
    assert c["DQ-B04"]["outcome"] == "FAILED" and c["DQ-B12"]["outcome"] == "FAILED"
    assert src.pl[0]["source_record_id"] in c["DQ-B04"]["affected"]
    assert controls.verdict(list(c.values()))[0] == "BLOCKED_HARD"


def test_bl006_duplicate_balance_key_blocks(bl, src):
    dup = {**src.bs[0], "source_record_id": "BS-DUP"}
    c = _run(bl["tenant"], dataclasses.replace(src, bs=src.bs + [dup]))
    assert (
        c["DQ-B04"]["outcome"] == "FAILED"
        and c["DQ-B04"]["evidence"]["duplicate_balance_keys"] == 1
    )


def test_bl007_orphan_cost_centre_and_bu_of_another_entity(bl, src):
    pl = copy.deepcopy(src.pl)
    pl[0]["cost_center_id"] = "occ-unknown"
    pl[1]["bu_id"] = "ob-ups" if pl[1]["entity_id"] != "oe-ups" else "ob-mid"
    c = _run(bl["tenant"], dataclasses.replace(src, pl=pl))
    assert c["DQ-B05"]["outcome"] == "FAILED" and len(c["DQ-B05"]["affected"]) == 2


def test_bl008_wrong_line_never_folded_into_other_opex(bl, src):
    pl = copy.deepcopy(src.pl)
    i = next(i for i, r in enumerate(pl) if r["line"] == "personnel")
    pl[i]["line"] = "other_opex"  # the account says personnel
    pl.append({**pl[0], "line": "mystery", "source_record_id": "JE-X/1"})
    c = _run(bl["tenant"], dataclasses.replace(src, pl=pl))
    assert c["DQ-B06"]["outcome"] == "FAILED" and len(c["DQ-B06"]["affected"]) == 2


def test_bl031_offsetting_entity_mismatch_is_not_netted(bl, src):
    bs = copy.deepcopy(src.bs)
    a = next(
        r
        for r in bs
        if r["entity_id"] == "oe-ups"
        and r["period"] == "2026-10"
        and r["line"] == "cash"
    )
    b = next(
        r
        for r in bs
        if r["entity_id"] == "oe-mid"
        and r["period"] == "2026-10"
        and r["line"] == "cash"
    )
    a["balance"] = float(calc.dec(a["balance"]) + 1000)
    b["balance"] = float(calc.dec(b["balance"]) - 1000)
    c = _run(bl["tenant"], dataclasses.replace(src, bs=bs))
    assert c["DQ-B07"]["outcome"] == "FAILED"
    assert {x.split(" · ")[0] for x in c["DQ-B07"]["affected"]} == {
        "Qarnet Upstream",
        "Qarnet Midstream & Gas",
    }


def test_bl037_currency_mix_blocks_group(bl, src):
    pl = copy.deepcopy(src.pl)
    pl[0]["currency"] = "USD"
    c = _run(bl["tenant"], dataclasses.replace(src, pl=pl))
    assert c["DQ-B08"]["outcome"] == "FAILED"


def test_bl013_non_finite_amount_blocks(bl, src):
    pl = copy.deepcopy(src.pl)
    pl[0]["amount"] = float("nan")
    c = _run(bl["tenant"], dataclasses.replace(src, pl=pl))
    assert c["DQ-B13"]["outcome"] == "FAILED"


def test_bl009_bl010_bl012_source_revision_changes_the_hash_rerun_does_not(bl, src):
    used = {f"2026-{m:02d}" for m in range(1, 11)}
    h1 = snapshot.hashes(src, ENTS, used)
    assert (
        snapshot.hashes(snapshot.read(bl["tenant"], fresh=True), ENTS, used) == h1
    )  # BL-010: re-read, same
    pl = copy.deepcopy(src.pl)
    i = next(i for i, r in enumerate(pl) if r["period"] == "2026-03")
    pl[i]["amount"] = float(
        calc.dec(pl[i]["amount"]) + calc.dec("0.01")
    )  # a late one-cent adjustment
    h2 = snapshot.hashes(dataclasses.replace(src, pl=pl), ENTS, used)
    assert (
        h2["pl_actual"] != h1["pl_actual"] and h2["bs_balance"] == h1["bs_balance"]
    )  # BL-009
    c = _run(bl["tenant"], src, rehash=h2)
    assert c["DQ-B12"]["outcome"] == "FAILED" and c["DQ-B14"]["outcome"] == "FAILED"


def test_bl011_bl012_fixture_is_synthetic_never_live_even_with_a_pipeline_run(bl, src):
    p = snapshot.provenance_of(
        bl["tenant"], {"status": "EQUIVALENT", "run_id": "run-x"}
    )
    assert p["tier"] == "SYNTHETIC_DEMO" and p["label"] == "Synthetic demo dataset"
    assert p["live_source_verified"] is False
    assert (
        snapshot.provenance_of("unknown_org", {"status": "NO_RUN"})["tier"] == "UNKNOWN"
    )


def test_prov01_pipeline_equivalence_from_a_recorded_run(bl, src):
    from auto_ontology.data_ops import etl
    from auto_ontology.server.baseline import store

    t = bl["tenant"]
    assert snapshot.pipeline_evidence(t, src)["status"] == "NO_RUN"
    h = snapshot.warehouse_pl_hash(src)
    with store.tx() as cur:
        cur.execute(etl.RUN_DDL)
        cur.execute(
            "INSERT INTO data_pipeline_run (tenant_id, run_id, pipeline, pipeline_version, batch_id, status, "
            "counts, checks, candidate_hash, warehouse_hash, provenance_tier, started_at) VALUES "
            "(%s,'run-test','qarnet.sap_gl_to_pl_actual','1','batch-x','SUCCEEDED','{}','{}',%s,%s,"
            "'DERIVED_VALIDATED', now())",
            (t, h, h),
        )
    ev = snapshot.pipeline_evidence(t, src)
    assert ev["status"] == "EQUIVALENT" and ev["run_id"] == "run-test"
    c = _run(t, src, pipe=ev)
    assert c["PROV-01"]["outcome"] == "PASS"
    assert (
        snapshot.provenance_of(t, ev)["tier"] == "SYNTHETIC_DEMO"
    )  # evidence, never a tier upgrade


def test_bl019_bl020_budget_absent_or_incomplete(bl, src):
    t = bl["tenant"]
    c = _run(t, src, budget=None)
    assert c["DQ-B16"]["outcome"] == "NOT_AVAILABLE"
    assert (
        controls.verdict(list(c.values()))[0] == "CANDIDATE_VALIDATED"
    )  # actuals still reviewable
    b = snapshot.approved_budget(t, 2026)
    b = {
        **b,
        "lines": [
            r
            for r in b["lines"]
            if not (r["entity_id"] == "oe-mkt" and r["period"] == "2026-05")
        ],
    }
    c = _run(t, src, budget=b)
    assert c["DQ-B16"]["outcome"] == "FAILED" and c["DQ-B16"]["affected"] == [
        "Qarnet Marketing & Trading · May 2026"
    ]
    assert controls.verdict(list(c.values()))[0] == "NEEDS_REVIEW"


def test_bl021_only_the_approved_budget_is_selected(bl):
    t = bl["tenant"]
    b = snapshot.approved_budget(t, 2026)
    assert b["status"] in ("approved", "published") and b["intact"] and b["frozen_hash"]
    from auto_ontology.server.fpa import store as fstore

    with fstore.tx() as cur:  # a newer draft FY2026 budget in the throw-away store
        cur.execute(
            "INSERT INTO fpa_plan (tenant_id, id, kind, fiscal_year, name, status, created_by) VALUES "
            "(%s,'plan-fy2026-redraft','budget',2026,'FY2026 re-draft','draft','test')",
            (t,),
        )
    assert snapshot.approved_budget(t, 2026)["plan_id"] == b["plan_id"]
    assert "plan-fy2026-redraft" in snapshot.draft_budgets(t, 2026)


def test_bl022_bl023_bl024_outlook_states_never_conflated(bl, src):
    t = bl["tenant"]
    o = snapshot.outlook(t, ["2026-11", "2026-12"])
    assert o["status"] == "NOT_AVAILABLE" and o["forecast_readiness"] == "NO_MODEL"
    assert (
        o["missing_periods"] == ["2026-11", "2026-12"]
        and o["label"] == "No approved year-end outlook"
    )
    c = _run(t, src, outlook=o)
    assert (
        c["DQ-B19"]["outcome"] == "NOT_AVAILABLE"
        and "FY_OUTLOOK_INCOMPLETE" in c["DQ-B19"]["detail"]
    )
    # an official run that is not a released business outlook stays not available
    from auto_ontology.server.fpa import forecast

    assert (
        forecast.classify_readiness([{"id": 1}], 1, 1, [])
        == "OFFICIAL_RUN_NOT_RELEASED"
    )


def test_met01_definition_conflict_blocks(bl, src):
    c = _run(
        bl["tenant"], src, defs={"ebitda": {"where": "line IN ('revenue', 'cogs')"}}
    )
    assert (
        c["MET-01"]["outcome"] == "FAILED"
        and controls.verdict(list(c.values()))[0] == "BLOCKED_HARD"
    )


def test_bl040_bl041_cashflow_and_capex_not_certifiable(bl, src):
    c = _run(bl["tenant"], src)
    assert "HISTORICAL_CASHFLOW_NOT_CERTIFIABLE" in c["DQ-B22"]["detail"]
    assert "CAPEX_ACTUAL_NOT_CERTIFIABLE" in c["DQ-B23"]["detail"]
    assert c["DQ-B20"]["outcome"] == "NOT_AVAILABLE"  # freshness never green by default


def test_dq_b10_scope_not_covering_scope_fails(bl, src):
    c = _run(bl["tenant"], src, allowed={"oe-ups"})
    assert (
        c["DQ-B10"]["outcome"] == "FAILED"
        and "Qarnet Corporate" in c["DQ-B10"]["affected"]
    )
