"""The Morning brief agent (work/morning_brief.py): prompt versions are append-only; the effective prompt is the
person's own, else the organisation default, else the code default; only an administrator of that organisation sets
the default (audited); the brief GET reads stored rows and never calls a model; the grounding check drops a sentence
whose figure is not in the evidence.

The model is the conftest stand-in (``prework._call``); the store, triggers and the runtime's worker are real.
"""

from __future__ import annotations

import psycopg
import pytest
from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.packs import admin
from auto_ontology.server.work import morning_brief as mb
from auto_ontology.server.work import router, store

from .conftest import ORG_A, ORG_B, fact, run_worker

BODY = "Write a two-line brief for {person} with every figure cited."
ORG_BODY = "Organisation default: a brief for {person} at {organisation}, figures cited."


@pytest.fixture
def setup(world, monkeypatch):
    monkeypatch.setattr(tenancy, "_ready", False)
    monkeypatch.setattr(tenancy, "_app_users", lambda: [])
    monkeypatch.setattr(admin, "_ready", set())
    tenancy.ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
        for t in (ORG_A, ORG_B):
            c.execute("INSERT INTO tenant (tenant_id, config) VALUES (%s, '{}') ON CONFLICT DO NOTHING", (t,))
    return world


def test_versions_are_append_only(setup):
    v = mb.save_mine(ORG_A, "ana", BODY, "first")
    v = mb.save_mine(ORG_A, "ana", BODY + " Shorter.", "second")
    assert [x["version"] for x in v["mine"]] == [2, 1]
    v = mb.restore_mine(ORG_A, "ana", 1)
    assert [x["version"] for x in v["mine"]] == [3, 2, 1]
    assert v["mine"][0]["body"] == BODY and v["mine"][0]["restored_from"] == 1
    with pytest.raises(psycopg.errors.RaiseException):
        store.q("UPDATE work_brief_prompt SET body='x' WHERE tenant_id=%s", (ORG_A,))
    with pytest.raises(psycopg.errors.RaiseException):
        store.q("DELETE FROM work_brief_prompt WHERE tenant_id=%s", (ORG_A,))
    with pytest.raises(HTTPException) as e:  # 20–4000 characters
        mb.save_mine(ORG_A, "ana", "too short", "")
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        mb.restore_mine(ORG_A, "ana", 99)
    assert e.value.status_code == 404


def test_effective_prompt_is_user_then_org_then_code(setup):
    assert mb.effective(ORG_A, "ana")["source"] == "code"
    assert mb.effective(ORG_A, "ana")["body"] == mb.code_default()
    mb.save_org(ORG_A, "admin_a", ORG_BODY, "Shorter briefs for everyone")
    e = mb.effective(ORG_A, "ana")
    assert (e["source"], e["body"], e["version"]) == ("org", ORG_BODY, 1)
    mb.save_mine(ORG_A, "ana", BODY, "mine")
    assert (mb.effective(ORG_A, "ana")["source"], mb.effective(ORG_A, "ana")["body"]) == ("user", BODY)
    assert mb.effective(ORG_A, "ben")["source"] == "org"  # another person keeps the default
    assert mb.effective(ORG_B, "zed")["source"] == "code"  # another organisation is untouched
    v = mb.reset_mine(ORG_A, "ana")  # back to the default: a new version, history kept
    assert v["effective"]["source"] == "org" and len(v["mine"]) == 2 and v["mine"][0]["follows_default"]
    mb.reset_org(ORG_A, "admin_a")
    assert mb.effective(ORG_A, "ana")["source"] == "code"


def test_only_an_administrator_of_that_organisation_sets_the_default(setup):
    for uid in ("ana", "admin_b"):  # a member; another organisation's administrator
        for fn, args in ((mb.org_view, ()), (mb.save_org, (ORG_BODY, "A good reason")), (mb.reset_org, ()),
                         (mb.restore_org, (1,))):
            with pytest.raises(HTTPException) as e:
                fn(ORG_A, uid, *args)
            assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # a reason is required
        mb.save_org(ORG_A, "admin_a", ORG_BODY, "")
    assert e.value.status_code == 422
    v = mb.save_org(ORG_A, "admin_a", ORG_BODY, "Shorter briefs for everyone")
    assert v["effective"]["source"] == "org" and v["versions"][0]["version"] == 1
    with admin._conn() as c:
        row = c.execute("SELECT actor, action, reason FROM org_admin_audit WHERE tenant_id=%s ORDER BY id DESC LIMIT 1",
                        (ORG_A,)).fetchone()
    assert (row["actor"], row["action"], row["reason"]) == ("admin_a", "brief_prompt_default_changed",
                                                            "Shorter briefs for everyone")
    with pytest.raises(HTTPException) as e:  # a non-member cannot read or write a personal prompt either
        mb.my_view(ORG_A, "zed")
    assert e.value.status_code == 403


def test_the_brief_get_reads_stored_rows_only(setup):
    setup.model_error = AssertionError("Home must never ask a model")
    v = mb.view(ORG_A, "ana")
    assert v["brief"] is None and not v["pending"]
    v = mb.refresh(ORG_A, "ana")
    assert v["pending"] and v["brief"] is None
    assert mb.refresh(ORG_A, "ana")["pending"]  # queued once, not twice
    assert store.q("SELECT count(*) AS n FROM work_brief WHERE tenant_id=%s", (ORG_A,), one=True)["n"] == 1


def test_grounding_drops_an_uncited_figure(setup):
    setup.facts = [fact("Revenue", "Group results · Revenue: $12.4M (+3.1% vs prior month)")]
    seen: dict[str, str] = {}

    def answer(user):
        seen["user"] = user
        return mb.BriefOut(
            summary="Revenue reached $12.4M this month. Costs rose 9% overnight.",
            bullets=[mb.BulletOut(text="Revenue is $12.4M, up 3.1%.", kind="changed", evidence=["E1"]),
                     mb.BulletOut(text="Margin fell 7.5% against plan.", kind="risk", evidence=["E1"]),
                     mb.BulletOut(text="Review the 40 open variances.", kind="decide", evidence=[])])

    setup.model_out = answer
    mb.refresh(ORG_A, "ana")
    run_worker()
    assert "E1: Group results · Revenue: $12.4M" in seen["user"]
    setup.model_error = AssertionError("the GET never asks a model")
    v = mb.view(ORG_A, "ana")
    b = v["brief"]
    assert b["summary"] == "Revenue reached $12.4M this month."
    assert [x["text"] for x in b["bullets"]] == ["Revenue is $12.4M, up 3.1%."]
    assert b["dropped"] == 3 and b["evidence"][0]["id"] == "E1" and b["prompt_scope"] == "code"
    row = store.q("SELECT dropped FROM work_brief WHERE tenant_id=%s", (ORG_A,), one=True)
    assert {d["where"] for d in row["dropped"]} == {"summary", "bullet"}
    # another person of the organisation does not see Ana's brief
    assert mb.view(ORG_A, "ben")["brief"] is None


def test_the_brief_uses_the_effective_prompt(setup):
    setup.facts = [fact("Revenue", "Group results · Revenue: $12.4M")]
    mb.save_mine(ORG_A, "ana", BODY, "mine")
    setup.model_out = lambda user: mb.BriefOut(summary="Revenue is $12.4M.", bullets=[])
    mb.refresh(ORG_A, "ana")
    run_worker()
    b = mb.view(ORG_A, "ana")["brief"]
    assert (b["prompt_scope"], b["prompt_version"]) == ("user", 1)


def test_a_block_carries_its_headline_and_checked_pop_up_lines(setup):
    setup.facts = [fact("Revenue", "Group results · Revenue: $12.4M (+3.1% vs prior month)")]
    setup.model_out = lambda user: mb.BriefOut(summary="Revenue is $12.4M.", bullets=[
        mb.BulletOut(title="Revenue up", text="Revenue is $12.4M.", kind="changed", evidence=["E1"],
                     why=["Up 3.1% on the prior month.", "Margin fell 7.5%."],
                     next=["Ask the FP&A Manager to confirm the run-rate."])])
    mb.refresh(ORG_A, "ana")
    run_worker()
    b = mb.view(ORG_A, "ana")["brief"]["bullets"][0]
    assert b["title"] == "Revenue up"
    # the line with a figure the evidence does not hold is left out; the proposal without a figure stays
    assert b["why"] == ["Up 3.1% on the prior month."]
    assert b["next"] == ["Ask the FP&A Manager to confirm the run-rate."]


def test_a_person_hides_and_restores_a_block_of_their_own_brief(setup):
    setup.facts = [fact("Revenue", "Group results · Revenue: $12.4M")]
    setup.model_out = lambda user: mb.BriefOut(summary="Revenue is $12.4M.", bullets=[
        mb.BulletOut(title="Revenue", text="Revenue is $12.4M.", kind="changed", evidence=["E1"])])
    mb.refresh(ORG_A, "ana")
    run_worker()
    b = mb.view(ORG_A, "ana")["brief"]
    assert mb.hide(ORG_A, "ana", b["id"], 0, True)["brief"]["hidden"] == [0]
    # the brief itself is unchanged: the block is still there to put back
    assert len(mb.view(ORG_A, "ana")["brief"]["bullets"]) == 1
    assert mb.hide(ORG_A, "ana", b["id"], 0, False)["brief"]["hidden"] == []
    for who, idx, code in (("ben", 0, 404), ("ana", 5, 422)):  # someone else's brief; a block that does not exist
        with pytest.raises(HTTPException) as e:
            mb.hide(ORG_A, who, b["id"], idx, True)
        assert e.value.status_code == code


def test_the_routes_exist():
    paths = {(r.path, m) for r in router.router.routes for m in getattr(r, "methods", ())}
    for p, m in (("/me/morning-brief", "GET"), ("/me/morning-brief/refresh", "POST"),
                 ("/me/morning-brief/prompt", "GET"), ("/me/morning-brief/prompt", "POST"),
                 ("/me/morning-brief/prompt/restore", "POST"), ("/me/morning-brief/prompt/reset", "POST"),
                 ("/admin/morning-brief/prompt", "GET"), ("/admin/morning-brief/prompt", "POST"),
                 ("/admin/morning-brief/prompt/restore", "POST"), ("/admin/morning-brief/prompt/reset", "POST"),
                 ("/me/morning-brief/{brief_id}/blocks/{index}", "POST")):
        assert (p, m) in paths


def test_a_section_keeps_at_most_four_blocks_and_the_rule_is_always_stated() -> None:
    """Owner, 20 Nov 2026: at most 3-4 points per category, always in the system prompt."""
    refs = [{"statement": "Revenue is 12.4.", "as_of": None}]
    out = mb.BriefOut(summary="", bullets=[mb.BulletOut(title="Revenue", text="Revenue is 12.4.", kind="insight",
                                                        evidence=["E1"]) for _ in range(6)]
                      + [mb.BulletOut(title="Revenue", text="Revenue is 12.4.", kind="top", evidence=["E1"])
                         for _ in range(2)])
    _, bullets, dropped = mb.ground(out, refs, "Today is 20 Nov 2026.")
    assert sum(b["kind"] == "insight" for b in bullets) == mb.MAX_PER_SECTION
    assert sum(b["kind"] == "top" for b in bullets) == 1
    assert len(dropped) == 3
    assert f"at most {mb.MAX_PER_SECTION} blocks per section" in mb.SECTION_RULE
