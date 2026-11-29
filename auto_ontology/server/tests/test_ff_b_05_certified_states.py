"""M7 B-05: one certified figure on every surface. WS4, WS5, the Performance dashboard and the Chief of Staff ask the
same question of the Company Brain — is this value, at this version, the certified fact? — and get the same answer:
CERTIFIED with the value, or an honest state without one (STALE, PROJECTION_PENDING, CONFLICT, NOT_APPROVED,
UNAVAILABLE). No database: the source records and Brain rows are stubbed in the shapes the store returns."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.harness.sidekick import capabilities
from auto_ontology.server.brain import consistency, facts
from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.packs import dashboards

CASE = {"id": "vc-2026-10-up-operating-cost", "period": "2026-10", "entity_id": "up", "line": "Operating cost",
        "state": "closed", "revision": 1, "variance": -53.21, "source_hash": "76733ab1680734c9", "stale": False,
        "review": {"accepted_by": "u-head", "accepted_revision": 1, "commentary": "Turnaround brought forward."}}
FACT = {"business_object_id": f"variance:{CASE['id']}", "kind": "variance_case", "owner_module": "budgeting_fpa",
        "metric_id": "variance_vs_budget:Operating cost", "entity_id": "up", "period": "2026-10", "unit": "USD m",
        "certified_value": -53.21, "source_version": "76733ab1680734c9", "approved_by": "u-head",
        "source_ref": f"fpa_variance_case:{CASE['id']}@r1", "projected_at": "2026-11-26 10:00:00+00",
        "content": {"entity_name": "Upstream", "line": "Operating cost", "actual": -507.1, "budget": -453.9,
                    "comparison_name": "Budget FY26", "commentary": "Turnaround brought forward.", "reasons": [],
                    "revision": 1}}
PIN = "1107a38a4bc78f5834d5e4840b2415f1"


@pytest.fixture(autouse=True)
def brain(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A Brain with one accepted WS4 case and its fact; a released outlook (plan-3) with two months of group EBITDA."""
    world: dict[str, Any] = {"cases": [dict(CASE)], "facts": [dict(FACT)], "plan": {"id": "plan-3", "name": "LE Nov"},
                             "pin": PIN, "outlook": [
                                 {**FACT, "business_object_id": f"outlook:plan-3:group:ebitda:{m}", "kind": "released_outlook",
                                  "metric_id": "pl:ebitda", "entity_id": "group", "period": m, "unit": "USD",
                                  "certified_value": v, "source_version": PIN, "source_ref": "fpa_plan_snapshot:plan-3",
                                  "content": {"plan": "plan-3", "plan_name": "LE Nov", "section": "pl", "line": "ebitda",
                                              "cutoff": "2026-10", "released": "WS5 G1", "published_at": "2026-11-25"}}
                                 for m, v in (("2026-11", 1500.25), ("2026-12", 1600.5))]}

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        if "FROM fpa_variance_case" in sql:
            rows = world["cases"]
        elif "kind='variance_case'" in sql:
            rows = world["facts"]
        elif "FROM fpa_plan WHERE" in sql:
            rows = [world["plan"]] if world["plan"] else []
        elif "FROM fpa_plan_snapshot" in sql:
            rows = [{"input_hash": world["pin"]}]
        elif "kind='released_outlook'" in sql:
            rows = [r for r in world["outlook"] if len(args) < 3 or r["period"] == args[2]]
        else:
            raise AssertionError(sql)
        return (rows[0] if rows else None) if one else rows

    monkeypatch.setattr(facts.store, "q", q)
    monkeypatch.setattr(facts, "_ensure", lambda: None)
    monkeypatch.setattr(facts, "_may_read", lambda t, uid, module=facts.MODULE: uid != "outsider")
    monkeypatch.setattr(facts.outbox, "catch_up", lambda t: None)
    monkeypatch.setattr(sc, "of", lambda t, uid: SimpleNamespace(empty=False, all=True, allows=lambda e, h=None: True))
    monkeypatch.setattr("auto_ontology.server.fpa.data.hierarchy", lambda t: {})
    monkeypatch.setattr(consistency, "_name", lambda uid: {"u-head": "Noor Haldane"}.get(uid or "", uid))
    return world


def _fact(**change: Any) -> facts.Fact:
    return facts.variance_facts("t", "cfo")[0] if not change else facts.Fact(**{
        **facts.variance_facts("t", "cfo")[0].model_dump(), **change})


# ------------------------------------------------------------------------------------------------- the one judgement


def test_only_a_certified_figure_carries_a_certified_value() -> None:
    f = _fact()
    ok = consistency.judge(f, -53.21, CASE["source_hash"])
    assert ok.state == "CERTIFIED" and ok.certified_value == -53.21 and ok.approved_by_name == "Noor Haldane"
    moved = consistency.judge(f, -60.0, "a-newer-source-hash")
    assert moved.state == "STALE" and moved.certified_value is None and moved.last_certified_value == -53.21
    clash = consistency.judge(f, -50.0, CASE["source_hash"])
    assert clash.state == "CONFLICT" and clash.certified_value is None
    assert consistency.judge(None, -53.21, approved=True).state == "PROJECTION_PENDING"
    assert consistency.judge(None, -53.21, approved=False).state == "NOT_APPROVED"
    assert consistency.judge(f, -53.21, readable=False).state == "UNAVAILABLE"
    assert all(consistency.judge(None, 1.0, approved=a).certified_value is None for a in (True, False))


# ------------------------------------------------------------------------------------------------- the Brain's reads


def test_a_stored_value_that_differs_from_its_source_at_the_same_version_is_a_conflict(brain: dict) -> None:
    brain["facts"][0]["certified_value"] = -50.0  # the materialised value drifted (BRAIN-12)
    f = facts.variance_facts("t", "cfo")[0]
    assert f.certification == "CONFLICT" and f.content["current_value"] == -53.21


def test_a_case_revised_after_acceptance_is_stale_with_both_versions(brain: dict) -> None:
    brain["cases"][0].update(source_hash="b2b2b2b2b2b2b2b2", revision=2, variance=-60.0, state="open")
    f = facts.variance_facts("t", "cfo")[0]
    assert f.certification == "STALE" and f.content["current_source_version"] == "b2b2b2b2b2b2b2b2"


def test_a_released_outlook_not_yet_projected_says_so_without_a_value(brain: dict) -> None:
    brain["outlook"] = []
    got = facts.outlook_facts("t", "cfo")
    assert [(f.certification, f.certified_value, f.business_object_id) for f in got] == [
        ("PROJECTION_PENDING", None, "outlook:plan-3")]


def test_a_re_pinned_outlook_serves_only_its_own_pin_and_the_old_one_as_stale(brain: dict) -> None:
    old = [{**r, "source_version": "0" * 32, "certified_value": 1.0, "projected_at": "2026-11-20"}
           for r in brain["outlook"]]
    brain["outlook"] = brain["outlook"] + old
    assert {f.certification for f in facts.outlook_facts("t", "cfo")} == {"CERTIFIED"}
    assert len(facts.outlook_facts("t", "cfo")) == 2
    brain["outlook"] = old  # the new pin not projected yet
    assert {f.certification for f in facts.outlook_facts("t", "cfo")} == {"STALE"}


# ------------------------------------------------------------------------------------------------- the surfaces


def test_ws4_marks_each_case_by_its_certified_state(brain: dict) -> None:
    open_case = {**CASE, "id": "vc-2026-10-dn-operating-cost", "state": "open", "review": {}}
    got = consistency.variance_cases("t", "cfo", [CASE, open_case])
    assert got[CASE["id"]].state == "CERTIFIED" and got[CASE["id"]].certified_value == -53.21
    assert got[open_case["id"]].state == "NOT_APPROVED"
    assert consistency.variance_cases("t", "outsider", [CASE])[CASE["id"]].state == "UNAVAILABLE"


def test_ws5_names_the_released_outlook_certified_and_a_working_version_not_approved(brain: dict) -> None:
    months = ["2026-11", "2026-12"]
    ok = consistency.released_outlook("t", "cfo", "plan-3", PIN, 3100.75, months)
    assert ok.state == "CERTIFIED" and ok.certified_value == pytest.approx(3100.75)
    assert consistency.released_outlook("t", "cfo", "plan-3", PIN, 3200.0, months).state == "CONFLICT"
    assert consistency.released_outlook("t", "cfo", "plan-3", "f" * 32, 3100.75, months).state == "STALE"
    assert consistency.released_outlook("t", "cfo", "plan-9", PIN, 3100.75, months).state == "NOT_APPROVED"
    assert consistency.released_outlook("t", "cfo", "plan-3", PIN, 3100.75, [*months, "2027-01"]).state == \
        "PROJECTION_PENDING"  # a forward month without its certified figure


def test_the_dashboard_lists_the_certified_variance_first_and_no_value_for_a_conflict(brain: dict) -> None:
    dash = {"tiles": [{"id": "commentary", "certified": "variance_case"}, {"id": "kpis"}]}
    out = {"windows": {"cur_end": "2026-10-31"}, "filters": {"entity": "all"},
           "tiles": [{"id": "commentary", "rows": [{"line": "Driver", "amount": 1.0, "status": "Accepted"}]},
                     {"id": "kpis", "rows": []}]}
    rows = dashboards._with_certified(SimpleNamespace(tenant_id="t"), dash, out, "cfo")["tiles"][0]["rows"]
    assert rows[0]["status"] == "Certified" and rows[0]["amount"] == -53.21 and "Noor Haldane" in rows[0]["text"]
    assert rows[1]["line"] == "Driver"
    brain["facts"][0]["certified_value"] = -50.0
    rows = dashboards._with_certified(SimpleNamespace(tenant_id="t"), dash, out, "cfo")["tiles"][0]["rows"]
    assert rows[0]["status"] == "Conflict" and rows[0]["amount"] is None


def test_the_chief_of_staff_gets_no_value_for_a_fact_that_is_not_certified(brain: dict) -> None:
    assert capabilities._brain_fact(facts.variance_facts("t", "cfo")[0])["certified_value"] == -53.21
    brain["cases"][0].update(source_hash="b2b2b2b2b2b2b2b2", revision=2, variance=-60.0, state="open")
    d = capabilities._brain_fact(facts.variance_facts("t", "cfo")[0])
    assert d["certified_value"] is None and d["last_certified_value"] == -53.21 and d["object"] is None
    assert d["certification"] == "STALE" and "changed after approval" in d["state_message"]


def test_brain_01_the_same_value_and_version_on_ws4_dashboard_and_chief_of_staff(brain: dict) -> None:
    ws4 = consistency.variance_cases("t", "cfo", [CASE])[CASE["id"]]
    dash = dashboards._with_certified(
        SimpleNamespace(tenant_id="t"), {"tiles": [{"id": "c", "certified": "variance_case"}]},
        {"windows": {"cur_end": "2026-10-31"}, "filters": {}, "tiles": [{"id": "c", "rows": []}]}, "cfo")
    row = dash["tiles"][0]["rows"][0]
    cos = capabilities._brain_fact(facts.variance_facts("t", "cfo")[0])
    assert ws4.certified_value == row["amount"] == cos["certified_value"] == -53.21
    assert ws4.source_version == row["certified"]["source_version"] == cos["source_version"] == CASE["source_hash"]
