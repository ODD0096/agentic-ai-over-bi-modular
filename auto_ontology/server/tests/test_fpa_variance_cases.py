"""FF-V-08a: the cockpit's variance cases (fpa/variance_cases.py) — materiality on both counts (VE-P1-03) and versioned
cases (VE-P1-05). The rules are pure; the store part runs on a throw-away platform database (``fpa_cases_test_<hex>``)
with the warehouse read stubbed, and is skipped without PostgreSQL."""

from __future__ import annotations

import os
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.fpa import variance_cases as vc

POL = {"abs_usd_m": 5.0, "pct": 5.0}


def test_material_needs_both_the_amount_and_the_share_of_budget() -> None:
    assert vc.materiality(-12.0, 100.0, POL)[0]  # USD 12 m and 12 %
    assert not vc.materiality(-12.0, 1000.0, POL)[0]  # USD 12 m but 1.2 % of a large line
    assert not vc.materiality(3.0, 10.0, POL)[0]  # 30 % but only USD 3 m
    ok, why = vc.materiality(-12.0, 100.0, POL)
    assert why == "USD 12.0 m > USD 5 m and 12.0% of budget > 5%"
    assert vc.materiality(-12.0, 1000.0, POL)[1].endswith("1.2% of budget ≤ 5%")


def test_a_case_is_revised_only_when_its_source_figures_change() -> None:
    fig = {"id": "c1", "actual": 90.0, "budget": 100.0, "variance": -10.0, "material": True,
           "source_hash": vc.source_hash(90.0, 100.0, "B26")}
    what, new = vc.revise(None, fig)
    assert what == "new" and new["revision"] == 1 and not new["stale"]
    assert vc.revise(new, fig)[0] == "same"
    late = {**fig, "actual": 85.0, "variance": -15.0, "source_hash": vc.source_hash(85.0, 100.0, "B26")}
    what, rev = vc.revise(new, late)
    assert what == "revised" and rev["revision"] == 2 and not rev["stale"]  # nobody had explained it yet
    explained = {**new, "state": "explained", "explanation": "Volume shortfall at Field B"}
    what, rev = vc.revise(explained, late)
    assert rev["revision"] == 2 and rev["stale"] and rev["explanation"] == "Volume shortfall at Field B"  # kept
    nb = {**fig, "source_hash": vc.source_hash(90.0, 100.0, "B27")}  # a new budget version is a source change too
    assert vc.revise(new, nb)[0] == "revised"


def test_the_policy_is_the_organisations_never_a_persons() -> None:
    pack = {"thresholds": {"materiality_abs_usd_m": 5, "materiality_pct": 5},
            "__org_thresholds": {"materiality_abs_usd_m": 8}}
    assert vc.policy(pack) == {"abs_usd_m": 8.0, "pct": 5.0}


# ----------------------------------------------------------------------------------------------- the store


@pytest.fixture
def platform(monkeypatch: pytest.MonkeyPatch):
    if not os.environ.get("POSTGRES_HOST"):
        pytest.skip("needs PostgreSQL")
    import psycopg

    from auto_ontology.server import tenancy
    from auto_ontology.server.fpa import store
    from auto_ontology.server.work import store as wstore

    name = f"fpa_cases_test_{uuid.uuid4().hex[:10]}"
    with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
        c.execute(f'CREATE DATABASE "{name}"')
    monkeypatch.setattr(tenancy, "DB", name)
    monkeypatch.setattr(store, "_ready", False)
    monkeypatch.setattr(wstore, "_ready", False, raising=False)
    try:
        yield store
    finally:
        with psycopg.connect(tenancy._dsn("postgres"), autocommit=True) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


def _read(monkeypatch: pytest.MonkeyPatch, rows: list[dict[str, Any]]) -> None:
    pack = {"thresholds": {"materiality_abs_usd_m": 5, "materiality_pct": 5}}
    monkeypatch.setattr(vc, "_access", lambda t, u: pack)
    monkeypatch.setattr(vc, "_lines", lambda t, u, p: (rows, {"cur_end": "2026-10-31"}))


def _line(entity: str, line: str, act: float | None, bud: float | None) -> dict[str, Any]:
    return {"entity_id": entity, "entity_name": entity, "pl_line": line, "actual": act, "budget": bud,
            "comparison": "BUD-26", "comparison_name": "Budget FY26 v4"}


def test_cases_open_for_material_lines_and_revise_when_the_source_changes(platform, monkeypatch) -> None:
    t = SimpleNamespace(tenant_id="org_cases")
    _read(monkeypatch, [_line("UP", "Revenue", 112.0, 100.0), _line("UP", "G&A", -10.5, -10.0),
                        _line("DN", "Revenue", 50.0, None)])
    w = vc.worklist(t, "u")
    assert w["refreshed"] == {"new": 1, "revised": 0, "same": 0}  # G&A is 5 % but USD 0.5 m; DN has no budget
    assert w["tested"] == 2  # the two lines with a budget
    c = w["cases"][0]
    assert (c["id"], c["variance"], c["material"], c["revision"]) == ("vc-2026-10-UP-revenue", 12.0, True, 1)
    assert c["table"] == "fpa_variance_case" and "12.0% of budget > 5%" in c["why_material"]
    assert vc.worklist(t, "u")["refreshed"] == {"new": 0, "revised": 0, "same": 1}  # read again: nothing written

    # someone explains it, then a late posting changes the actual: revision 2, the explanation kept and marked stale
    platform.q("UPDATE fpa_variance_case SET state='explained', explanation='Price above deck' "
               "WHERE tenant_id=%s AND id=%s RETURNING id", (t.tenant_id, c["id"]))
    _read(monkeypatch, [_line("UP", "Revenue", 115.0, 100.0)])
    w = vc.worklist(t, "u")
    c = w["cases"][0]
    assert w["refreshed"]["revised"] == 1 and c["revision"] == 2 and c["stale"] and c["variance"] == 15.0
    assert c["explanation"] == "Price above deck" and c["state"] == "explained"
    full = vc.case(t, "u", c["id"])
    assert [(r["revision"], r["variance"], r["reason"]) for r in full["revisions"]] == [
        (1, 12.0, "first read"), (2, 15.0, "the source figures changed")]

    # the revisions are append-only
    import psycopg

    with pytest.raises(psycopg.errors.RaiseException):
        platform.q("DELETE FROM fpa_variance_case_rev WHERE tenant_id=%s", (t.tenant_id,))


# ----------------------------------------------------------------------------------------------- the review (FF-V-08b)

ROLES = {"ana": {"fpa_analyst"}, "bo": {"budget_owner"}, "head": {"head_fpa"}, "eve": set()}
PERMS = {"fpa_analyst": {"fpa:variance:explain"}, "head_fpa": {"fpa:variance:explain"}, "budget_owner": {"fpa:variance:explain"}}


def _people(monkeypatch: pytest.MonkeyPatch) -> None:
    from auto_ontology.server.work import items, permissions

    monkeypatch.setattr(permissions, "roles_of", lambda t, u: ROLES.get(u, set()))
    monkeypatch.setattr(permissions, "permissions_of",
                        lambda t, u: set().union(*(PERMS.get(r, set()) for r in ROLES.get(u, set()))))
    monkeypatch.setattr(permissions, "people_with_role", lambda t, r: [u for u, rs in ROLES.items() if r in rs])
    monkeypatch.setattr(items, "people", lambda t: {u: {"name": u.title()} for u in ROLES})
    tree = [{"id": "Revenue|c:CC1", "parent": "Revenue|e:UP", "label": "Field A", "vs_budget": 9.0, "unit": "USD m"},
            {"id": "Revenue|c:CC2", "parent": "Revenue|e:UP", "label": "Field B", "vs_budget": 3.0, "unit": "USD m"}]
    monkeypatch.setattr(vc.D, "dashboard", lambda *a, **k: {"tiles": [{"id": "tree", "rows": tree}]})


def test_the_ws4_review_runs_from_reasons_to_acceptance_with_each_person_in_their_place(platform, monkeypatch) -> None:
    t = SimpleNamespace(tenant_id="org_review")
    _read(monkeypatch, [_line("UP", "Revenue", 112.0, 100.0)])
    _people(monkeypatch)
    cid = vc.worklist(t, "ana")["cases"][0]["id"]
    d = vc.detail(t, "ana", cid)
    assert [x["driver"] for x in d["drivers"]] == ["Field A", "Field B"]  # the tree's cost centres, largest first
    assert d["allowed"] == ["reasons", "commentary", "ask_owner"] and "there is no commentary" in d["blockers_to_accept"]
    assert vc.detail(t, "eve", cid)["allowed"] == []  # no FP&A role: read only

    def step(who: str, **b: Any) -> dict:
        return vc.act(t, who, cid, {"expected_version": vc.detail(t, who, cid)["version"], **b})

    from fastapi import HTTPException

    with pytest.raises(HTTPException) as e:
        step("ana", step="reasons", reasons=[{"driver": "Field A", "status": "maybe"}])
    assert e.value.status_code == 422
    step("ana", step="reasons", reasons=[{"driver": "Field A", "status": "supported"},
                                         {"driver": "Field B", "status": "unexplained"}])
    d = step("ana", step="commentary", text="Price above deck at Field A; Field B under review.",
             sources=["fpa-performance#tree:Revenue|c:CC1"])
    assert d["state"] == "explained" and "ask_owner" in d["allowed"]
    assert "an unexplained driver has no note" in d["blockers_to_accept"]
    with pytest.raises(HTTPException) as e:
        step("head", step="accept")
    assert e.value.status_code == 409  # Field B is unexplained without a note
    step("ana", step="reasons", reasons=[{"driver": "Field A", "status": "supported"},
                                         {"driver": "Field B", "status": "unexplained", "note": "Owner asked"}])
    step("ana", step="ask_owner", owner="bo", question="What drove Field B's revenue?")
    with pytest.raises(HTTPException) as e:
        step("head", step="owner_answer", text="Not mine to answer here")
    assert e.value.status_code == 403  # only the asked owner answers
    d = step("bo", step="owner_answer", text="A one-off lifting delay, recovered in November.")
    assert d["state"] == "reviewed" and d["blockers_to_accept"] == []

    # a stale version is refused
    with pytest.raises(HTTPException) as e:
        vc.act(t, "head", cid, {"expected_version": 1, "step": "accept"})
    assert e.value.status_code == 409

    d = step("head", step="accept")
    assert d["state"] == "closed" and d["review"]["accepted_by"] == "head" and d["allowed"] == []
    assert [h["step"] for h in d["review"]["history"]] == ["reasons", "commentary", "reasons", "ask_owner",
                                                          "owner_answer", "accept"]


def test_the_head_never_accepts_their_own_commentary_nor_one_of_earlier_figures(platform, monkeypatch) -> None:
    t = SimpleNamespace(tenant_id="org_sod")
    _read(monkeypatch, [_line("UP", "Revenue", 112.0, 100.0)])
    _people(monkeypatch)
    cid = vc.worklist(t, "head")["cases"][0]["id"]

    def step(who: str, **b: Any) -> dict:
        return vc.act(t, who, cid, {"expected_version": vc.detail(t, who, cid)["version"], **b})

    step("head", step="reasons", reasons=[{"driver": "Field A", "status": "supported"}])
    d = step("head", step="commentary", text="The Head of FP&A explains it alone here.", sources=["x"])
    assert "accept" not in d["allowed"] and "return" in d["allowed"]  # segregation of duties
    d = step("ana", step="commentary", text="Price above deck at Field A, written by the analyst.", sources=["x"])
    # a late posting: the case is revised, the commentary is now of earlier figures
    _read(monkeypatch, [_line("UP", "Revenue", 118.0, 100.0)])
    vc.worklist(t, "ana")
    d = vc.detail(t, "head", cid)
    assert d["stale"] and d["revision"] == 2
    assert any("earlier figures" in b for b in d["blockers_to_accept"])
    d = step("head", step="return", reason="Rewrite it for the late posting.")
    assert d["state"] == "open" and d["review"]["return_reason"] == "Rewrite it for the late posting."


# ----------------------------------------------------------------------------------------------- Company Brain (FF-V-09)


def _brain_scope(monkeypatch: pytest.MonkeyPatch, **kw: Any) -> None:
    """The reader's FP&A data scope as the Brain reads it (TS-P0-01: variance facts follow it)."""
    from auto_ontology.server.fpa import data, scope as fsc

    monkeypatch.setattr(fsc, "of", lambda t, u: fsc.Scope(t, u, {"fpa:read"}, set(), **kw))
    monkeypatch.setattr(data, "hierarchy", lambda t: {"entities": {}, "bus": {}, "cost_centers": {}})


def _accepted_case(t: Any, monkeypatch: pytest.MonkeyPatch) -> str:
    _read(monkeypatch, [_line("UP", "Revenue", 112.0, 100.0)])
    _people(monkeypatch)
    cid = vc.worklist(t, "ana")["cases"][0]["id"]

    def step(who: str, **b: Any) -> dict:
        return vc.act(t, who, cid, {"expected_version": vc.detail(t, who, cid)["version"], **b})

    step("ana", step="reasons", reasons=[{"driver": "Field A", "status": "supported"}])
    step("ana", step="commentary", text="Price above deck at Field A this month.", sources=["x"])
    step("head", step="accept")
    return cid


def test_an_accepted_case_is_a_certified_brain_fact_for_those_with_the_module(platform, monkeypatch) -> None:
    from auto_ontology.server.brain import facts
    from auto_ontology.server.packs import admin

    monkeypatch.setattr(facts, "_ready", False)
    monkeypatch.setattr(admin, "person_has_module", lambda t, u, m, functions=None: u != "outsider")
    t = SimpleNamespace(tenant_id="org_brain")
    cid = _accepted_case(t, monkeypatch)
    _brain_scope(monkeypatch, all=True)
    got = facts.variance_facts(t.tenant_id, "ana")
    assert len(got) == 1
    f = got[0]
    assert (f.business_object_id, f.certification, f.certified_value, f.unit) == (f"variance:{cid}", "CERTIFIED", 12.0, "USD m")
    assert f.metric_id == "variance_vs_budget:Revenue" and f.owner_module == "budgeting_fpa"
    assert f.evidence_refs == [f"fpa_variance_case:{cid}@r1"] and f.content["commentary"].startswith("Price above deck")
    assert not facts.project_variance_case(t.tenant_id, cid)  # idempotent: the same approved revision again writes nothing
    # no module, no fact: not the value, not a count, not the id
    assert facts.variance_facts(t.tenant_id, "outsider") == []
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as e:
        facts.fact(t.tenant_id, "outsider", f"variance:{cid}")
    assert e.value.status_code == 404

    # the source moves on (a late posting): the fact is read as STALE with the new version, never as current
    _read(monkeypatch, [_line("UP", "Revenue", 118.0, 100.0)])
    vc.worklist(t, "ana")
    f = facts.variance_facts(t.tenant_id, "ana")[0]
    assert f.certification == "STALE" and f.certified_value == 12.0 and f.content["current_revision"] == 2
    assert f.content["current_value"] == 18.0  # the current figure is always beside the accepted one


def test_a_failed_projection_reads_as_pending_and_is_written_on_the_next_read(platform, monkeypatch) -> None:
    from auto_ontology.server.brain import facts
    from auto_ontology.server.packs import admin

    monkeypatch.setattr(facts, "_ready", False)
    monkeypatch.setattr(admin, "person_has_module", lambda t, u, m, functions=None: True)
    real = facts.project_variance_case
    monkeypatch.setattr(facts, "project_variance_case", lambda t, c: (_ for _ in ()).throw(RuntimeError("Brain down")))
    t = SimpleNamespace(tenant_id="org_pending")
    cid = _accepted_case(t, monkeypatch)
    assert vc.detail(t, "head", cid)["state"] == "closed"  # the approval stands though the projection failed
    _brain_scope(monkeypatch, all=True)
    monkeypatch.setattr(facts, "project_variance_case", lambda t, c: False)
    assert facts.variance_facts(t.tenant_id, "ana")[0].certification == "PROJECTION_PENDING"
    monkeypatch.setattr(facts, "project_variance_case", real)
    assert facts.variance_facts(t.tenant_id, "ana")[0].certification == "CERTIFIED"


def test_brain_variance_facts_follow_the_readers_entities(platform, monkeypatch) -> None:
    """TS-P0-01: a reader limited to another entity, or with no FP&A scope, gets no fact of this entity."""
    from auto_ontology.server.brain import facts
    from auto_ontology.server.packs import admin

    monkeypatch.setattr(facts, "_ready", False)
    monkeypatch.setattr(admin, "person_has_module", lambda t, u, m, functions=None: True)
    t = SimpleNamespace(tenant_id="org_brain_scope")
    _accepted_case(t, monkeypatch)
    _brain_scope(monkeypatch, entities={"UP"})
    assert len(facts.variance_facts(t.tenant_id, "ana")) == 1
    _brain_scope(monkeypatch, entities={"DOWN"})
    assert facts.variance_facts(t.tenant_id, "ana") == []
    _brain_scope(monkeypatch)
    assert facts.variance_facts(t.tenant_id, "ana") == []
