"""Gate 05: configured ≠ executed ≠ read; a run's tool calls and reads only from the linked ledger; replay is a
read-only list of recorded events; a run without events says so."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from auto_ontology.server.flow import model as M
from auto_ontology.server.flow import views
from auto_ontology.server.flow.tests.fixtures import (
    CEDAR,
    QARNET,
    T0,
    FakeReader,
    ctx,
    model_call,
    sidekick_run,
    tool_call,
)

RUN = "sk_1"
REL = {
    "kind": "relation",
    "database": "qarnet_energy_group",
    "relation": "erp_gl.journal_line",
    "relkind": "r",
    "snapshot": "snap-1",
    "query_fingerprint": "sql:abc",
}


def agent_view(
    r: FakeReader,
    agent: str = "cos.chief_of_staff",
    run: str | None = None,
    tenant: Any = QARNET,
) -> dict[str, Any]:
    c = ctx(tenant, r)
    g, pin, scope, extra = views.view_graph(
        c, "agent", module_id=None, agent_id=agent, run_id=run, subject_id=None, depth=3
    )
    return views.respond(c, "agent", scope, g, pin, 200, extra)


def with_run(
    r: FakeReader, tools: list[dict[str, Any]], steps: dict[str, Any] | None = None
) -> None:
    r.sidekick[QARNET.tenant_id] = [sidekick_run(RUN)]
    r.model[(QARNET.tenant_id, RUN)] = [
        model_call(1, "cos.chief_of_staff", T0),
        model_call(2, "cos.data_config", T0 + timedelta(seconds=5)),
    ]
    r.tools[(QARNET.tenant_id, RUN)] = tools
    if steps is not None:
        r.steps[(QARNET.tenant_id, RUN)] = steps


def test_configured_tools_are_declared_and_never_observed(reader: FakeReader) -> None:
    out = agent_view(reader, "cos.data_config")
    assert out["summary"]["observed_edge_count"] == 0
    assert {e["evidence_class"] for e in out["edges"]} == {M.DECLARED_CONFIG}
    assert any(n["label"] == "data.sql_read" for n in out["nodes"])
    assert all(n["evidence_state"] == "DECLARED" for n in out["nodes"])


def test_one_linked_read_is_one_observed_read_with_its_lineage(
    reader: FakeReader,
) -> None:
    with_run(
        reader,
        [
            tool_call(
                "x-1",
                "data_config",
                "data.sql_read",
                "completed",
                T0 + timedelta(seconds=8),
                [REL],
            )
        ],
    )
    out = agent_view(reader, run=RUN)
    reads = [e for e in out["edges"] if e["evidence_class"] == M.OBSERVED_DATA_ACCESS]
    assert len(reads) == 1 and reads[0]["evidence_refs"][0]["id"] == "x-1"
    table = next(n for n in out["nodes"] if n["id"] == reads[0]["to"])
    assert table["label"] == "erp_gl.journal_line" and table["stage"] == "DATA_ACCESS"
    assert table["evidence_state"] == "OBSERVED"
    tool = next(n for n in out["nodes"] if n["id"] == reads[0]["from"])
    owner = next(e for e in out["edges"] if e["to"] == tool["id"])
    assert (
        next(n for n in out["nodes"] if n["id"] == owner["from"])["label"]
        == "Mariam · Data & Configuration Agent"  # the person and the role, as Admin → Agents names them
    )
    deleg = [e for e in out["edges"] if e["relation"] == "DELEGATED_TO"]
    assert deleg and deleg[0]["evidence_refs"][0] == {"kind": "ai_agent_run", "id": "2"}
    assert out["trace_completeness"] == "LINKED"


def test_a_denied_call_reads_nothing(reader: FakeReader) -> None:
    with_run(
        reader,
        [tool_call("x-2", "chief_of_staff", "data.sql_read", "denied", T0, None)],
    )
    out = agent_view(reader, run=RUN)
    assert not [
        e for e in out["edges"] if e["evidence_class"] == M.OBSERVED_DATA_ACCESS
    ]
    assert any("TOOL_DENIED" in n["subtitle"] for n in out["nodes"])


def test_a_completed_read_without_resolved_tables_claims_no_table(
    reader: FakeReader,
) -> None:
    with_run(
        reader,
        [
            tool_call("x-3", "chief_of_staff", "data.sql_read", "completed", T0, []),
            tool_call("x-4", "chief_of_staff", "data.sql_read", "completed", T0, None),
        ],
    )
    out = agent_view(reader, run=RUN)
    assert not [
        e for e in out["edges"] if e["evidence_class"] == M.OBSERVED_DATA_ACCESS
    ]
    reasons = " ".join(r for n in out["nodes"] for r in n["reasons"])
    assert "could not be resolved" in reasons and "unknown" in reasons


def test_a_run_from_before_the_link_is_partial_and_draws_no_reads(
    reader: FakeReader,
) -> None:
    steps = {
        "info": {
            "thread_id": RUN,
            "steps": [],
            "team": [
                {
                    "id": "data_config",
                    "steps": [
                        {
                            "id": "s1",
                            "tool": "data.sql_read",
                            "status": "done",
                            "detail": "select secret from erp_gl.journal_line",
                        }
                    ],
                }
            ],
        },
        "created_at": T0,
    }
    with_run(reader, [], steps)
    out = agent_view(reader, run=RUN)
    assert out["trace_completeness"] == "PARTIAL"
    assert "TRACE_PARTIAL" in {w["code"] for w in out["warnings"]}
    inv = [e for e in out["edges"] if e["relation"] == "INVOKED_TOOL"]
    assert inv and inv[0]["certainty"] == "possible"
    assert not [
        e for e in out["edges"] if e["evidence_class"] == M.OBSERVED_DATA_ACCESS
    ]
    assert "secret" not in str(out)  # the saved step's SQL text never leaves the server


def test_a_run_with_no_recorded_events_says_so_and_replays_nothing(
    reader: FakeReader,
) -> None:
    with_run(reader, [])
    out = agent_view(reader, run=RUN)
    assert out["trace_completeness"] == "NOT_AVAILABLE"
    assert "TRACE_NOT_AVAILABLE" in {w["code"] for w in out["warnings"]}
    ev = views.run_events(ctx(QARNET, reader), RUN, 0, 100)
    assert [e["type"] for e in ev["events"]] == [
        "RUN_STARTED",
        "MODEL_INVOKED",
        "MODEL_INVOKED",
        "RUN_FINISHED",
    ]
    assert ev["trace_completeness"] == "NOT_AVAILABLE" and ev["missing"]


def test_events_are_ordered_deduplicated_and_never_re_executed(
    reader: FakeReader,
) -> None:
    call = tool_call(
        "x-1",
        "data_config",
        "data.sql_read",
        "completed",
        T0 + timedelta(seconds=8),
        [REL],
    )
    with_run(reader, [call, dict(call)])  # a retried write of the same ledger row
    ev = views.run_events(ctx(QARNET, reader), RUN, 0, 100)
    types = [e["type"] for e in ev["events"]]
    assert types == [
        "RUN_STARTED",
        "MODEL_INVOKED",
        "MODEL_INVOKED",
        "TOOL_SUCCEEDED",
        "RUN_FINISHED",
    ]
    tool = ev["events"][3]
    assert tool["observed_resources"] == [
        {
            "kind": "relation",
            "database": "qarnet_energy_group",
            "relation": "erp_gl.journal_line",
        }
    ]
    assert (
        tool["query_fingerprint"] == "sql:abc" and "sql" not in tool
    )  # a fingerprint, never the SQL text
    assert ev["replay"].startswith("read-only")
    page = views.run_events(ctx(QARNET, reader), RUN, 0, 2)
    assert len(page["events"]) == 2 and page["pagination"]["cursor"] == 2


def test_a_draft_is_proposed_not_accepted(reader: FakeReader) -> None:
    with_run(
        reader,
        [tool_call("x-5", "chief_of_staff", "sidekick.propose", "completed", T0, [])],
    )
    out = agent_view(reader, run=RUN)
    draft = next(n for n in out["nodes"] if n["label"] == "Draft proposed")
    assert (
        draft["certification_state"] == "DRAFT"
        and "keeps or discards" in draft["subtitle"]
    )


def test_another_organisations_run_is_not_found(reader: FakeReader) -> None:
    with_run(reader, [])
    with pytest.raises(LookupError):
        agent_view(reader, run=RUN, tenant=CEDAR)
    with pytest.raises(LookupError):
        views.run_events(ctx(CEDAR, reader), RUN, 0, 10)


def test_a_restricted_table_read_is_not_named_in_the_replay(reader: FakeReader) -> None:
    reader.sensitive[QARNET.catalog_database] = {"erp_gl.journal_line"}
    with_run(
        reader,
        [tool_call("x-1", "data_config", "data.sql_read", "completed", T0, [REL])],
    )
    ev = views.run_events(ctx(QARNET, reader), RUN, 0, 100)
    assert "journal_line" not in str(ev)
    out = agent_view(reader, run=RUN)
    assert "journal_line" not in str(out) and any(
        n["label"] == "Restricted table" for n in out["nodes"]
    )


def test_a_module_agent_outside_the_static_team_is_its_own_agent_not_the_lead(
    reader: FakeReader,
) -> None:
    with_run(
        reader,
        [
            tool_call(
                "x-6",
                "budgeting_fpa.scenario_agent",
                "scenario.preview",
                "completed",
                T0,
                [],
            )
        ],
    )
    out = agent_view(reader, run=RUN)
    inv = next(e for e in out["edges"] if e["relation"] == "INVOKED_TOOL")
    owner = next(n for n in out["nodes"] if n["id"] == inv["from"])
    assert owner["kind"] == "AGENT" and owner["label"] != "Chief of Staff"


def test_the_tables_an_agent_actually_read_reach_the_module_view(
    reader: FakeReader,
) -> None:
    with_run(
        reader,
        [
            tool_call(
                "x-7", "planning_forecasting", "data.sql_read", "completed", T0, [REL]
            )
        ],
    )
    g = views.base(ctx(QARNET, reader))
    agent = next(
        n
        for n in g.nodes.values()
        if n.kind == "AGENT" and n.key == "cos.planning_forecasting"
    )
    reads = [
        e for e in g.in_edges(agent.id) if e.evidence_class == M.OBSERVED_DATA_ACCESS
    ]
    assert len(reads) == 1 and g.nodes[reads[0].src].label == "erp_gl.journal_line"
    assert reads[0].evidence_refs[0]["run"] == RUN
