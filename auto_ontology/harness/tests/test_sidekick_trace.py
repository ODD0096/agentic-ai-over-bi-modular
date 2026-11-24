"""Flow Explorer instrumentation: what a call read comes from the executed capability's own evidence, and each call
is linked to its run and agent by the code that made it — never inferred from text or time."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.harness.contracts import CapabilityResult, EvidenceRef, PolicyDecision
from auto_ontology.harness.rag.store import observed_resources
from auto_ontology.harness.sidekick import crew, trace
from auto_ontology.harness.sidekick.steps import Steps
from auto_ontology.harness.sidekick.tools import RunBudget, ToolKit


def result(status: str = "completed", refs: list[EvidenceRef] | None = None) -> CapabilityResult:
    return CapabilityResult(execution_id="exec-1", trace_id="t", capability_id="data.sql_read", status=status,
                            output={"columns": [], "rows": [], "row_count": 0, "truncated": False},
                            evidence_refs=refs or [], policy=PolicyDecision(allowed=status == "completed", reason="r"))


def sql_ref(relations: dict[str, Any]) -> EvidenceRef:
    return EvidenceRef(kind="query_result", ref="sql:abc", source="corvane_energy_group", version="v",
                       detail={"row_count": 3, "snapshot": "snap", "relations": relations})


def test_a_completed_read_records_the_relations_the_database_resolved() -> None:
    r = result(refs=[sql_ref({"erp_fin.gl_line": {"kind": "r", "columns": ["a"]}, "totals": {}})])
    assert observed_resources(r) == [{"kind": "relation", "database": "corvane_energy_group", "relation":
                                      "erp_fin.gl_line", "relkind": "r", "snapshot": "snap",
                                      "query_fingerprint": "sql:abc"}]  # the CTE 'totals' is not a read


def test_a_call_that_did_not_complete_read_nothing_and_says_so() -> None:
    assert observed_resources(result("denied")) is None
    assert observed_resources(result("failed", [sql_ref({"erp_fin.gl_line": {"kind": "r"}})])) is None
    assert observed_resources(result()) == []  # completed, no resource named: an empty list, not "everything"


def test_never_a_row_sql_text_or_passage_in_what_is_recorded() -> None:
    r = result(refs=[sql_ref({"erp_fin.gl_line": {"kind": "r", "columns": ["amount"]}}),
                     EvidenceRef(kind="document", ref="doc-9#p3", source="policies", version="2")])
    text = str(observed_resources(r))
    assert "amount" not in text and "select" not in text.lower()
    assert {"kind": "document", "ref": "doc-9#p3", "version": "2", "source": "policies"} in observed_resources(r)


class Gw:
    def __init__(self, status: str = "completed") -> None:
        self.status = status

    def invoke(self, turn: Any, capability: str, payload: dict[str, Any], **_: Any) -> CapabilityResult:
        r = result(self.status)
        r.capability_id = capability
        return r


@pytest.fixture
def links(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, ...]]:
    seen: list[tuple[Any, ...]] = []
    monkeypatch.setattr(trace, "link", lambda tid, run, agent, r: seen.append((tid, run, agent, r.execution_id,
                                                                               r.status)))
    return seen


def kit(run_id: str = "sk_1", status: str = "completed") -> ToolKit:
    return ToolKit(Gw(status), SimpleNamespace(tenant_id="corvane_energy_group"), Steps(), RunBudget(5, 0), {},
                   run_id=run_id)


def test_every_executed_call_of_a_run_is_linked_to_the_run_and_the_lead(links: list[tuple[Any, ...]]) -> None:
    k = kit()
    k.call("data.sql_read", {"sql": "select 1"})
    kit(status="denied").call("data.sql_read", {"sql": "select 1"})
    assert links == [("corvane_energy_group", "sk_1", "chief_of_staff", "exec-1", "completed"),
                     ("corvane_energy_group", "sk_1", "chief_of_staff", "exec-1", "denied")]


def test_a_kit_outside_a_run_links_nothing(links: list[tuple[Any, ...]]) -> None:
    kit(run_id="").call("data.sql_read", {"sql": "select 1"})
    assert links == []


def test_a_team_members_calls_are_its_own_and_it_still_cannot_draft(links: list[tuple[Any, ...]]) -> None:
    from auto_ontology.harness.sidekick.team import BY_ID

    lead = kit()
    member = crew._member_kit(lead, BY_ID["data_config"], lambda e: None)  # noqa: SLF001
    member.call("data.sql_read", {"sql": "select 1"})
    assert links == [("corvane_energy_group", "sk_1", "data_config", "exec-1", "completed")]
    assert member.run_id == "" and member.draft_task("t") == "Drafts are not available here."


def test_a_lost_link_never_breaks_the_call(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom() -> Any:
        raise RuntimeError("store down")

    monkeypatch.setattr(trace, "ensure", boom)
    trace.link("t", "sk_1", "chief_of_staff", result())  # logged, not raised
