"""Budgeting & FP&A end to end on PostgreSQL with the Cedarline demo warehouse (spec v2.0 P4 acceptance tests).

Each test names the acceptance IDs it proves. The final agent review is a stand-in (the policy, controls and store are
real); the engine, the warehouse reads through the binding, the FP&A store and the Work runtime are the real ones.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.fpa import (admin, control, data, model, overview, peers, plans, scenarios, scope as sc,
                                      settings, store, variance, workforce, workspaces)
from auto_ontology.server.work import gate_review, gates, runtime
from auto_ontology.server.work.tests.conftest import run_worker



def _key() -> str:
    return f"t-{uuid.uuid4().hex[:12]}"


# ----------------------------------------------------------------------------------------------- module and access


def test_module_contract_and_templates():  # P3.1 contract tests; WS-02 step counts
    from modules._platform import registry
    from modules._platform.contract import validate

    m = registry.get("budgeting_fpa")
    validate(m)
    # the FP&A cockpit's eight dashboards are part of the module since it became one package (ca75dd17); Peer
    # Comparison (fpa-statements) follows Performance & Variance (owner, 20 Nov 2026)
    assert m.manifest["dashboards"] == ["planning", "budget_control", "actuals_variance", "peer_benchmarking",
                                        "fpa-executive", "fpa-performance", "fpa-statements", "fpa-forecast",
                                        "fpa-scenarios", "fpa-budget-control", "fpa-cycle", "fpa-data"]
    from auto_ontology.server.work import templates

    stages = {}
    for d in m.processes().values():
        rep = templates.validate(templates._resolve_forms(d, m.path))
        assert rep["ok"], rep["errors"]
        seen = []
        for s in d["steps"]:
            if s.get("stage") and s["stage"] not in seen:
                seen.append(s["stage"])
            if s["type"] in ("HUMAN_DECISION", "HUMAN_APPROVAL"):
                assert s["gate"]["postgate_review"] == "required"  # D10: after every gate
        stages[d["template_key"]] = len(seen)
    # spec R: 6/5/4/5/5/4/4; W01S is Step 07's budget submissions process (open, collect, G2, calculate, G3)
    # WS1–WS9: the nine Budgeting & FP&A workspaces of the V3 requirements §11, one stage per screen
    assert stages == {"W01": 6, "W01S": 5, "W02": 5, "W03": 4, "W04": 5, "W05": 5, "W06": 4, "W07": 4,
                      "WS1": 4, "WS2": 7, "WS3": 5, "WS4": 5, "WS5": 6, "WS6": 4, "WS7": 5, "WS8": 4, "WS9": 3}
    assert all(t["authority"] in ("read", "propose") for a in m.agents().values() for t in a.get("tools", []))


def test_ui05_ov02_dashboards_follow_roles_and_settings(fpa):
    t = fpa["tenant"]
    assert overview.allowed(t, sc.of(t, fpa["head"])) == ["planning", "budget_control", "actuals_variance",
                                                          "peer_benchmarking"]
    owner = overview.allowed(t, sc.of(t, fpa["owner_dist"]))
    assert "peer_benchmarking" not in owner and "planning" in owner
    assert overview.allowed(t, sc.of(t, "outsider")) == []  # no role, no scope: nothing (no privilege fallback)
    cfg = settings.current(t)
    s2 = cfg["settings"]
    s2["general"]["dashboard_order"] = ["budget_control", "planning", "actuals_variance", "peer_benchmarking"]
    s2["peer_benchmarking"]["enabled"] = False
    settings.save(t, "admin_c", s2, "Reorder and switch peers off for the test.", cfg["version"])
    assert overview.allowed(t, sc.of(t, fpa["head"])) == ["budget_control", "planning", "actuals_variance"]  # UI-OV-05


def test_sec02_module_off_for_one_organisation_only(fpa, monkeypatch):
    t = fpa["tenant"]
    sc.require(t, fpa["head"])
    off = {**fpa["tenants"], t: __import__("dataclasses").replace(fpa["tenants"][t], modules=())}
    monkeypatch.setattr(tenancy, "all_tenants", lambda: list(off.values()))
    with pytest.raises(HTTPException) as e:
        sc.require(t, fpa["head"])
    assert e.value.status_code == 403


def test_sec01_an_owner_sees_and_edits_only_their_scope(fpa):
    t = fpa["tenant"]
    s = sc.of(t, "u-jonas-peeters")  # budget owner of Retail (scope: that business unit only)
    bv = plans.budget_view(t, s)
    assert bv["lines"] and {ln["bu_id"] for ln in bv["lines"]} == {"u-ret"}
    pos = control.position(t, s)
    h = data.hierarchy(t)
    assert pos["rows"] and all((h["cost_centers"].get(r["cost_center_id"]) or {}).get("bu_id") == "u-ret"
                               for r in pos["rows"])
    other = next(ln for ln in plans.lines(t, bv["plan"]["id"]) if ln["bu_id"] != "u-ret")
    with pytest.raises(HTTPException) as e:
        plans.edit_lines(t, s, bv["plan"]["id"], [{**{k: other[k] for k in ("entity_id", "bu_id", "cost_center_id",
                                                                                 "account_id", "period")}, "amount": 1}],
                         "outside my scope")
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # a closed month is never edited (FIN-01)
        plans.edit_lines(t, sc.of(t, fpa["head"]), bv["plan"]["id"], [{**{k: other[k] for k in (
            "entity_id", "bu_id", "cost_center_id", "account_id")}, "period": data.cutoff(t), "amount": 1}], "closed")
    assert e.value.detail["code"] == "HARD_CONTROL_FAILED"


def test_settings_are_typed_versioned_and_policy_fixed(fpa):
    t = fpa["tenant"]
    cur = settings.current(t)
    with pytest.raises(HTTPException) as e:
        settings.save(t, "admin_c", {**cur["settings"], "workflow": {**cur["settings"]["workflow"],
                                                                        "require_postgate_agent_review": False}},
                      "Try to switch the review off.", cur["version"])
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        settings.save(t, "admin_c", cur["settings"], "Saved by someone who opened an old version.", cur["version"] - 1)
    assert e.value.detail["code"] == "STALE_VERSION"


# ----------------------------------------------------------------------------------------------- the engine on real data


def test_fin03_fin05_the_working_forecast_ties_out(fpa):
    t = fpa["tenant"]
    inp, res = model.run(t, model.working_plan_id(t))
    assert {c["control_id"]: c["status"] for c in res.checks} == {
        "bs_balances": "PASS", "cash_ties": "PASS", "fte_rollforward": "PASS", "no_closed_period_change": "PASS"}
    assert inp.policies.cash_pool_entity_id == "cdl-hq" and inp.pool_opening  # the group cash pool
    k = model.kpis(res)
    assert k["min_closing_cash"] >= inp.policies.cash_floor - 0.01  # the base plan stays above the minimum cash
    wf = workforce.view(t, sc.of(t, fpa["head"]))
    assert wf["check"]["status"] == "PASS" and wf["tiles"][0]["value"] > 0


def test_fin01_fin02_downside_breaches_the_floor_and_never_touches_closed_months(fpa):
    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    down = next(x for x in scenarios.scenarios_view(t, s)["scenarios"] if x["name"] == "Downside")
    assert down["summary"]["feasible"] is False
    assert down["summary"]["constraints"]["cash_floor"]["status"] == "BREACH"  # spec M6 test case
    pv = scenarios.preview(t, s, [{"driver_id": "dso_days", "period_from": model.build_input(t, model.working_plan_id(t))
                                   .periods[0], "abs_change": 5}])
    closed = next(c for c in pv["checks"] if c["control_id"] == "no_closed_period_change")
    assert closed["status"] == "PASS" and pv["is_official"] is False
    first = pv["periods"][0]
    assert pv["adjusted"]["group"]["ar"][first] > pv["baseline"]["group"]["ar"][first]  # DSO up → AR up
    with pytest.raises(HTTPException):  # a delta from a closed month is refused
        scenarios.preview(t, s, [{"driver_id": "dso_days", "period_from": data.cutoff(t), "abs_change": 5}])


def test_fin04_commitments_are_never_counted_twice(fpa):
    t = fpa["tenant"]
    pos = control.position(t, sc.of(t, fpa["head"]))
    for po in pos["commitments"]["po_lines"]:
        assert po["open_commitment"] + min(po["invoiced"], po["po_amount"]) <= po["po_amount"] + 0.005
    kinds = {e["kind"] for e in pos["commitment_exceptions"]}
    assert {"duplicate_invoice", "unmatched_invoice", "over_invoiced"} & kinds
    assert any(r["status"] == "overspent" for r in pos["rows"])


def test_b1_demo_invoices_match_their_po_lines(fpa):
    # The demo warehouse hands the invoice's PO line over as a float (1.0); it must still meet PO line 1.
    t = fpa["tenant"]
    pos = control.position(t, sc.of(t, fpa["head"]))
    tot = pos["commitments"]["totals"]
    assert tot["invoiced"] > 0
    assert tot["invoiced"] > tot["unmatched_invoiced"]
    known = {(str(r["po_id"]), str(r["po_line_no"])) for r in data.read(t, "po_line")}
    for e in pos["commitment_exceptions"]:
        if e["kind"] == "unmatched_invoice" and e["po_id"]:
            assert (e["po_id"], e["po_line_no"]) not in known, e
            assert not str(e["po_line_no"]).endswith(".0"), e
    assert any(po["invoiced"] > 0 for po in pos["commitments"]["po_lines"])


def test_variances_are_cases_with_owners_and_the_bridge_adds_up(fpa):
    t = fpa["tenant"]
    v = variance.view(t, sc.of(t, fpa["head"]))
    total = v["bridge"][-1]["amount"] - v["bridge"][0]["amount"]
    assert abs(sum(b["amount"] for b in v["bridge"][1:-1]) - total) < 0.05
    assert all(c["material"] and c["owner_email"] for c in v["cases"])


# ----------------------------------------------------------------------------------------------- workspaces


def _plan_body(fy: int = 2027, key: str = "W01", **kw):
    return {"template_key": key, "name": f"FY{fy} budget test", "fiscal_year": fy,
            "entity_scope": ["cdl-hq", "cdl-dis", "cdl-ret", "cdl-svc"], "actuals_cutoff": "2026-10", **kw}


def test_ws02_ws03_ws04_the_wizard_plans_from_real_people(fpa):
    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    keys = [x["key"] for x in workspaces.catalog(t)]
    assert keys == ["W01", "W02", "W03", "W04", "W05", "W06", "W07"]
    p = workspaces.plan(t, s, _plan_body())
    assert p["ready_to_create"], p["blockers"]
    members = tenancy.people_of(t)
    for g in p["stages"]:
        for st in g["steps"]:
            assert st["owner"] in members and all(c["user_id"] in members for c in st["candidates"])
            assert st["why_suggested"] and st["evidence"]
    bad = workspaces.plan(t, s, _plan_body(actuals_cutoff="2026-11"))
    assert not bad["ready_to_create"]  # an open month is no cutoff (WS-03)
    assert not workspaces.plan(t, s, _plan_body(key="W02", actuals_cutoff="2026-11"))["ready_to_create"]


def test_ws05_a_deadline_before_its_dependency_is_a_conflict(fpa):
    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    p = workspaces.plan(t, s, _plan_body())
    first = p["stages"][1]["steps"][0]["key"]
    q = workspaces.plan(t, s, _plan_body(due={first: "2026-01-01"}))
    assert not q["ready_to_create"] and any("before the step it depends on" in b for b in q["blockers"])


def test_ws06_ws07_create_once_and_reference_the_plan(fpa):
    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    key = _key()
    a = workspaces.create(t, s, {**_plan_body(), "idempotency_key": key})
    b = workspaces.create(t, s, {**_plan_body(), "idempotency_key": key})
    assert b["replayed"] and b["workspace"]["id"] == a["workspace"]["id"]
    assert store.q("SELECT count(*) AS n FROM fpa_workspace WHERE tenant_id=%s", (t,), one=True)["n"] == 1
    art = a["workspace"]["artifact"]
    assert art["kind"] == "budget_plan" and plans.get_plan(t, art["ref"])["fiscal_year"] == 2027
    assert not store.q("SELECT 1 FROM information_schema.columns WHERE table_name='fpa_workspace' AND column_name LIKE "
                       "'%%amount%%'")  # a workspace holds references, never figures
    with pytest.raises(HTTPException):  # a generic start of an FP&A template is refused: the wizard makes them
        runtime.start(t, fpa["head"], workspaces.published(t)["W01"]["template_id"], "Bypass", {})


def test_gate09_publish_verification_compares_hashes(fpa, monkeypatch):
    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    out = workspaces.create(t, s, {**_plan_body(), "idempotency_key": _key()})
    pid = out["workspace"]["artifact"]["ref"]
    proc = store.q("SELECT * FROM process_instance WHERE tenant_id=%s AND id=%s", (t, out["process_id"]), one=True)
    ctx = gates.Ctx(t, proc)
    res = gates.REGISTRY["fpa_publish_hash_matches"].run(ctx, {})
    assert not res.ok and res.code == "not_approved"
    with store.tx() as cur:
        plans.freeze(cur, t, pid, fpa["head"], "approved", None)
    assert gates.REGISTRY["fpa_publish_hash_matches"].run(ctx, {}).ok
    line = plans.lines(t, pid)[0]
    store.q("UPDATE fpa_plan SET status='draft' WHERE tenant_id=%s AND id=%s", (t, pid))
    plans.edit_lines(t, s, pid, [{**{k: line[k] for k in ("entity_id", "bu_id", "cost_center_id", "account_id", "period")},
                                  "amount": float(line["amount"]) + 1}], "changed after approval")
    store.q("UPDATE fpa_plan SET status='approved' WHERE tenant_id=%s AND id=%s", (t, pid))
    r = gates.REGISTRY["fpa_publish_hash_matches"].run(ctx, {})
    assert not r.ok and r.code == "hash_mismatch"


def test_the_head_moves_a_real_budget_gate_through_its_final_review(fpa, monkeypatch):  # GATE-01/02, H2
    t = fpa["tenant"]
    out = workspaces.create(t, sc.of(t, fpa["head"]), {**_plan_body(), "idempotency_key": _key()})
    pid = out["process_id"]
    monkeypatch.setattr(gate_review, "AGENT", lambda a, sy, u: (gate_review.ReviewOut(summary="ok"), {"model": "stub"}))
    st = store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key='scope'",
                 (t, pid), one=True)
    it = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND step_instance_id=%s", (t, st["id"]), one=True)
    runtime.submit(t, it["human_owner_id"], pid, st["id"], {"targets_confirmed": True, "owners_confirmed": True,
                                                            "definitions": "FY2027 targets per unit."}, it["version"])
    g = store.q("""SELECT w.* FROM work_item w JOIN process_step_instance s ON s.id=w.step_instance_id
                    WHERE w.tenant_id=%s AND w.process_id=%s AND s.step_key='scope_gate'""", (t, pid), one=True)
    from auto_ontology.server.work import decisions

    decisions.decide(t, fpa["head"], g["id"], option_id=None, option_key="approve", rationale="Scope and targets set.",
                     expected_version=g["version"], idempotency_key=_key())
    run_worker()
    rv = store.q("SELECT * FROM gate_review WHERE tenant_id=%s AND process_id=%s", (t, pid), one=True)
    assert rv["status"] == "PASS"
    assert {c["control_id"] for c in rv["controls"]} == {"fpa_cutoff_closed", "fpa_scope_complete"}
    assert store.q("SELECT 1 FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key='collect' "
                   "AND status='waiting'", (t, pid))
    q = overview.head_queue(t, sc.of(t, fpa["head"]))
    assert "counts" in q
    with pytest.raises(HTTPException):  # an administrator without the Head grant decides nothing (SEC-03)
        g2 = store.q("""SELECT w.* FROM work_item w JOIN process_step_instance s ON s.id=w.step_instance_id
                        WHERE w.tenant_id=%s AND w.process_id=%s AND s.step_key='collect'""", (t, pid), one=True)
        decisions.decide(t, "admin_c", g2["id"], option_id=None, option_key="approve", rationale="Admin approving.",
                         expected_version=g2["version"], idempotency_key=_key())


# ----------------------------------------------------------------------------------------------- peers


def test_peer01_peer04_real_facts_carry_their_filing_and_small_samples_have_no_percentiles(fpa):
    t = fpa["tenant"]
    b = next(x for x in peers.overview(t)["baskets"] if not x["synthetic"])
    res = peers.benchmark(t, b["id"])
    assert res["basis"] == "unreviewed preview" and not res["synthetic"]
    some = [k for k in res["kpis"] if k["included"]]
    assert some and all(x["filing_ids"] and x["tags"] for k in some for x in k["included"])
    official = peers.benchmark(t, b["id"], reviewed_only=True)
    assert all(k["statistics"].get("status") == "insufficient_peers" for k in official["kpis"])  # nothing reviewed yet
    for k in official["kpis"]:
        assert "median" not in k["statistics"]


def test_peer05_peer06_review_publish_and_a_changed_fact_makes_the_snapshot_stale(fpa):
    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    b = next(x for x in peers.overview(t)["baskets"] if not x["synthetic"])
    syn = next(x for x in peers.overview(t)["baskets"] if x["synthetic"])
    with pytest.raises(HTTPException):  # a synthetic company is never reviewed into a benchmark
        peers.review_company(t, s, syn["members"][0]["company_id"], "confirmed", "Looks fine to me, confirm it.")
    for m in b["members"]:
        peers.review_company(t, s, m["company_id"], "confirmed", "Checked against the filing on EDGAR.")
    with store.tx() as cur:
        out = peers.publish_snapshot(cur, t, b["id"], fpa["head"], None)
    snap = store.q("SELECT * FROM fpa_peer_snapshot WHERE tenant_id=%s AND id=%s", (t, out["snapshot"]), one=True)
    assert peers.snapshot_state(t, snap) == "current"
    fid = snap["content"]["facts"][0][0]
    store.q("UPDATE fpa_peer_fact SET value = value + 1, vintage = vintage + 1 WHERE tenant_id=%s AND id=%s", (t, fid))
    assert peers.snapshot_state(t, snap) == "stale"  # an amended filing: the old snapshot is kept, flagged stale
    ev = peers.fact_evidence(t, fid)
    assert "link only" in ev["export_policy"].lower() or "not redistributed" in ev["export_policy"]


def test_real_peers_leave_the_service_under_a_letter_only(fpa):
    """Owner decision 12 Nov 2026: no response names a real peer, also for rows seeded before the letters."""
    import json

    from modules.budgeting_fpa.peers.tests.test_anonymise import leaks

    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    b = next(x for x in peers.overview(t)["baskets"] if not x["synthetic"])
    gxo, ryder = "sec-cik-0001852244", "sec-cik-0000085961"
    # a store seeded before the letters: real name, ticker, CIK, companyfacts URL and a note naming the company
    store.q("UPDATE fpa_peer_company SET name='GXO Logistics, Inc.', ticker='GXO', cik='0001852244', "
            "source = source || '{\"document_url\": \"https://data.sec.gov/api/xbrl/companyfacts/CIK0001852244.json\"}' "
            "WHERE tenant_id=%s AND id=%s", (t, gxo))
    store.q("UPDATE fpa_peer_fact SET source_url='https://data.sec.gov/api/xbrl/companyfacts/CIK0001852244.json' "
            "WHERE tenant_id=%s AND company_id=%s", (t, gxo))
    members = [{**m, "note": "Ryder is asset-heavy."} if m["company_id"] == ryder else m for m in b["members"]]
    store.q("UPDATE fpa_peer_basket SET members=%s WHERE tenant_id=%s AND id=%s", (store.j(members), t, b["id"]))
    peers.review_company(t, s, gxo, "needs_correction", "GXO Logistics restated its 2023 receivables.")
    fid = store.q("SELECT id FROM fpa_peer_fact WHERE tenant_id=%s AND company_id=%s LIMIT 1", (t, gxo), one=True)["id"]

    def out() -> str:
        return json.dumps([peers.overview(t), peers.benchmark(t, b["id"]), peers.fact_evidence(t, fid)], default=str)

    assert not leaks(out()) and "data.sec.gov" not in out() and '"cik": "0001852244"' not in out()
    assert "Peer A" in out() and "Peer D is asset-heavy." in out()
    peers.seed(t, "seed")  # seeding again puts the letters into the store itself
    row = store.q("SELECT name, ticker, cik, source FROM fpa_peer_company WHERE tenant_id=%s AND id=%s", (t, gxo), one=True)
    assert (row["name"], row["ticker"], row["cik"]) == ("Peer A", None, None) and "document_url" not in row["source"]
    stored = store.q("SELECT members FROM fpa_peer_basket WHERE tenant_id=%s AND id=%s", (t, b["id"]), one=True)
    assert not leaks(json.dumps(stored["members"]))
    assert not store.q("SELECT 1 FROM fpa_peer_fact WHERE tenant_id=%s AND company_id=%s AND source_url IS NOT NULL",
                       (t, gxo))


def test_pb3_synthetic_fixture_baskets_are_hidden_from_business_seats(fpa):
    t = fpa["tenant"]
    head, admin_seat = sc.of(t, fpa["head"]), sc.of(t, "admin_c")
    assert not head.can("fpa:configure") and admin_seat.can("fpa:configure")
    assert not any(b["synthetic"] for b in peers.overview(t, head)["baskets"])
    assert any(b["synthetic"] for b in peers.overview(t, admin_seat)["baskets"])
    syn = next(b for b in peers.overview(t)["baskets"] if b["synthetic"])
    with pytest.raises(HTTPException):
        peers.benchmark(t, syn["id"], viewer=head)
    assert peers.benchmark(t, syn["id"], viewer=admin_seat)["synthetic"]


def test_admin_checks_pass_on_the_demo_and_needs_setup_elsewhere(fpa):
    res = {c["id"]: c for c in admin.checks(fpa["tenant"])}
    assert res["binding"]["ok"] and res["opening_bs"]["ok"] and res["policies"]["ok"] and res["engine_smoke"]["ok"]
    assert res["isolation"]["ok"]


def test_peer_analyst_proposes_cited_notes_and_decides_nothing(fpa, monkeypatch):
    t = fpa["tenant"]
    s = sc.of(t, fpa["head"])
    b = next(x for x in peers.overview(t)["baskets"] if not x["synthetic"])
    before = peers.benchmark(t, b["id"])
    company = before["companies"][0]["company_id"]
    seen = {}

    def fake(agent, system, user):
        seen["agent"], seen["user"] = agent["_id"], user
        return peers.PeerNotesOut(summary="Two notes.", notes=[
            peers.PeerNote(kind="comparability", company_id=company, note="Check the fiscal year end.", refs=["F1"]),
            peers.PeerNote(kind="exclusion", company_id="nobody", note="Exclude it: margin 99.9%.", refs=["F999"])])

    monkeypatch.setattr(peers, "CALL", fake)
    p = peers.propose_notes(t, s, b["id"])
    assert seen["agent"] == "budgeting_fpa.peer_analyst" and "F1:" in seen["user"]
    assert p["status"] == "proposed" and p["table"] == "fpa_peer_proposal" and p["agent_name"]
    good, bad = p["notes"]
    assert good["grounded"] and good["evidence"] and good["company_id"] == company
    assert not bad["grounded"] and bad["company_id"] is None and "99.9%" in bad["ungrounded"][0]
    assert peers.latest_notes(t, s, b["id"])["proposal"]["id"] == p["id"]
    after = peers.benchmark(t, b["id"])  # a proposal changes no review status and no membership
    assert [c["review_status"] for c in after["companies"]] == [c["review_status"] for c in before["companies"]]
