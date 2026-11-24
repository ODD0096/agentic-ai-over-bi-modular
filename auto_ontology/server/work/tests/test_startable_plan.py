"""The plan the New workflow wizard shows before anything starts: each startable template's stages and steps, who
holds each role now, whether the person may start it and why not. The read writes nothing."""

from __future__ import annotations

import psycopg

from auto_ontology.server import tenancy
from auto_ontology.server.work import permissions, templates

from .conftest import ORG_A


def _grant(user: str, role: str) -> None:
    permissions.grant(ORG_A, "admin_a", user, role, True, "test set-up")


def _ops_template() -> dict:
    t = templates.adopt(ORG_A, "admin_a", "operations", "maintenance_exception_review.yaml")
    templates.publish(ORG_A, "admin_a", t["id"], "first version for the test", t["draft_rev"])
    return t


def _entry(user: str, template_id: str) -> dict:
    return next(x for x in templates.startable(ORG_A, user) if x["id"] == template_id)


def _steps(entry: dict) -> dict[str, dict]:
    return {s["key"]: s for g in entry["stages"] for s in g["steps"]}


def test_stages_and_role_holders_appear_for_a_startable_template(world):
    _grant("ben", "operations_manager")
    _grant("dan", "maintenance_engineer")
    _grant("cora", "cfo")
    t = _ops_template()
    e = _entry("dan", t["id"])
    assert e["can_start"] and e["why_not"] is None and e["start_via"] is None
    # every step except START and END, in the definition's order; branch-only steps are marked
    assert [s["key"] for g in e["stages"] for s in g["steps"]] == [
        "check_data", "resolve_data", "baseline", "review", "inspection", "cost_check", "approve"]
    steps = _steps(e)
    assert {k for k, s in steps.items() if s["conditional"]} == {"resolve_data", "inspection", "approve"}
    assert e["stage_count"] == 4
    review = steps["review"]
    assert review["role"] == "operations_manager" and review["role_label"] == "Operations manager"
    assert review["agent_prepares"] is True and review["gate"] is None
    assert review["excludes"] == ["Not the person who started it"]
    assert review["assignment"] == {"kind": "person", "names": ["Ben"], "setup_field": None}
    assert steps["check_data"]["assignment"]["kind"] == "system"
    assert steps["baseline"]["assignment"]["kind"] == "agent"
    assert e["role_holders"] == {"cfo": ["Cora"], "maintenance_engineer": ["Dan"], "operations_manager": ["Ben"]}
    assert e["startable_by_labels"] == ["Maintenance engineer", "Operations manager"]
    assert e["setup_form"]["properties"]["asset"]["title"] == "Asset or plant"


def test_stages_gates_and_agent_preparation_follow_the_definition(world, monkeypatch):
    d = {"id": "g", "title": "G", "module_id": "credit_risk", "steps": [
        {"key": "s", "type": "START", "next": "a"},
        {"key": "a", "type": "HUMAN_FORM", "stage": "Prepare", "title": "Prepare it",
         "assignee": {"role": "credit_risk_analyst"}, "next": "b"},
        {"key": "b", "type": "HUMAN_APPROVAL", "stage": "Prepare", "title": "G1 · Ready",
         "assignee": {"role": "risk_manager", "exclude": ["submitters"]}, "gate": {"id": "G1", "name": "Ready"},
         "preparation": {"agent": "work_preparer"},
         "routes": [{"key": "ok", "title": "Ready", "next": "c"}, {"key": "back", "title": "Back", "next": "a"}]},
        {"key": "c", "type": "HUMAN_REVIEW", "title": "Sign off", "assignee": {"starter": True}, "next": "e"},
        {"key": "e", "type": "END"}]}
    names = {"ana": "Ana", "ben": "Ben", "cora": "Cora"}
    stages = templates.plan(ORG_A, d, "ana", {"risk_manager": ["ben", "cora"]}, names)
    assert [g["stage"] for g in stages] == ["Prepare", "Sign off"]
    a, b = stages[0]["steps"]
    assert a["assignment"]["kind"] == "nobody" and a["assignment"]["names"] == []
    assert b["gate"] == {"id": "G1", "name": "Ready"} and b["agent_prepares"] is True
    assert b["assignment"] == {"kind": "queue", "names": ["Ben", "Cora"], "setup_field": None}
    assert stages[1]["steps"][0]["assignment"]["kind"] == "starter"
    monkeypatch.setattr(templates.policies, "agent_mode", lambda t, m: "OFF")
    assert templates.plan(ORG_A, d, "ana", {}, {})[0]["steps"][1]["agent_prepares"] is False


def test_a_person_without_the_start_permission_sees_can_start_false(world):
    _grant("ben", "operations_manager")
    _grant("cora", "cfo")
    t = _ops_template()
    ana = _entry("ana", t["id"])  # a member without a business role
    assert ana["can_start"] is False and "business role" in ana["why_not"]
    cora = _entry("cora", t["id"])  # a business role the template does not name
    assert cora["can_start"] is False
    assert cora["why_not"] == "Started by Maintenance engineer or Operations manager."
    assert _entry("admin_a", t["id"])["can_start"] is False  # an administrator configures, does not start
    ben = _entry("ben", t["id"])
    assert ben["can_start"] is True
    steps = _steps(ben)
    assert steps["review"]["assignment"]["kind"] == "excluded"  # the only holder started it
    assert steps["inspection"]["assignment"]["kind"] == "nobody"  # nobody holds the role yet
    assert ben["role_holders"]["maintenance_engineer"] == []


def test_the_read_writes_nothing(world, work_db):
    _grant("ben", "operations_manager")
    _ops_template()

    def counts() -> dict[str, int]:
        with psycopg.connect(tenancy._dsn(work_db)) as c:
            tables = [r[0] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY 1")]
            return {t: c.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0] for t in tables}

    before = counts()
    for user in ("ben", "ana", "admin_a"):
        templates.startable(ORG_A, user)
    assert counts() == before
