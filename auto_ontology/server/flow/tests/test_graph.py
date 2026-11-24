"""Gate 02: stable ids, evidence rules, bounded traversal over cycles, deterministic and bounded output."""

from __future__ import annotations

import pytest

from auto_ontology.server.flow import model as M
from auto_ontology.server.flow.build import _check_row, _quality
from auto_ontology.server.flow.graph import Graph
from auto_ontology.server.flow.model import EvidenceError, Node, edge, node_id


def n(key: str, kind: str = "METRIC", tenant: str = "t1") -> Node:
    return Node(id=node_id(tenant, kind, key), kind=kind, key=key, label=key)


def test_ids_are_stable_per_organisation_and_reveal_neither_organisation_nor_name() -> (
    None
):
    a = node_id("qarnet_energy_group", "METRIC", "ebitda")
    assert a == node_id("qarnet_energy_group", "METRIC", "ebitda")
    assert a != node_id(
        "cedarline_group", "METRIC", "ebitda"
    )  # same object, other organisation: another id
    assert "qarnet" not in a and "ebitda" not in a and a.startswith("n_")


def test_an_observed_edge_needs_a_record_and_a_time() -> None:
    with pytest.raises(EvidenceError):
        edge("a", "b", "READS_DATASET", M.OBSERVED_DATA_ACCESS)  # no evidence reference
    with pytest.raises(EvidenceError):
        edge(
            "a",
            "b",
            "READS_DATASET",
            M.OBSERVED_DATA_ACCESS,
            evidence_refs=[{"kind": "x", "id": "1"}],
        )  # no time
    e = edge(
        "a",
        "b",
        "READS_DATASET",
        M.OBSERVED_DATA_ACCESS,
        evidence_refs=[{"kind": "x", "id": "1"}],
        observed_at="2026-11-19T10:00:00+00:00",
    )
    assert e.certainty == "confirmed" and e.last_observed_at


def test_a_candidate_or_unverified_link_is_never_confirmed() -> None:
    for cls in (M.CANDIDATE_PROPOSAL, M.NOT_VERIFIED):
        with pytest.raises(EvidenceError):
            edge("a", "b", "X", cls, certainty="confirmed")
    assert edge("a", "b", "X", M.CANDIDATE_PROPOSAL).certainty == "possible"
    assert edge("a", "b", "X", M.NOT_VERIFIED).certainty == "unknown"


def test_a_declared_and_an_observed_link_are_two_facts_not_one() -> None:
    d = edge("a", "b", "READS", M.DECLARED_CONFIG)
    o = edge(
        "a",
        "b",
        "READS",
        M.OBSERVED_DATA_ACCESS,
        evidence_refs=[{"kind": "x", "id": "1"}],
        observed_at="t",
    )
    assert d.id != o.id and d.first_observed_at is None


def test_status_vocabulary_is_enforced() -> None:
    with pytest.raises(EvidenceError):
        Node(id="n", kind="METRIC", key="k", label="k", quality_status="GREEN")


def test_unknown_or_missing_checks_are_never_a_pass() -> None:
    run = {"run_id": "r", "ended_at": None, "started_at": None}
    assert _quality([]) == "NOT_RUN"
    assert _quality([_check_row("x", {"note": "?"}, run)]) == "UNKNOWN"
    assert (
        _quality(
            [_check_row("a", {"ok": True}, run), _check_row("b", {"ok": False}, run)]
        )
        == "FAILED"
    )
    assert (
        _quality(
            [
                _check_row(
                    "FIN-DQ-03_balanced_documents", {"unbalanced": ["1000/1/2026"]}, run
                )
            ]
        )
        == "FAILED"
    )


def test_traversal_is_bounded_safe_on_cycles_and_takes_the_weakest_link() -> None:
    g = Graph()
    a, b, c, d = (g.add(n(k)) for k in "abcd")
    g.link(edge(a.id, b.id, "X", M.DERIVED_FROM_DEFINITION))
    g.link(edge(b.id, c.id, "X", M.CANDIDATE_PROPOSAL))
    g.link(edge(c.id, a.id, "X", M.DERIVED_FROM_DEFINITION))  # a cycle
    g.link(edge(c.id, d.id, "X", M.DERIVED_FROM_DEFINITION))
    down = g.walk(a.id, "downstream", 6)
    assert set(down) == {b.id, c.id, d.id}
    assert (
        down[b.id]["certainty"] == "confirmed" and down[d.id]["certainty"] == "possible"
    )
    assert set(g.walk(a.id, "downstream", 1)) == {b.id}
    assert set(g.walk(d.id, "upstream", 6)) == {a.id, b.id, c.id}


def test_replaying_the_same_node_or_edge_adds_nothing_and_dangling_edges_are_dropped() -> (
    None
):
    g = Graph()
    a, b = g.add(n("a")), g.add(n("b"))
    for _ in range(3):
        g.add(n("a"))
        g.link(edge(a.id, b.id, "X", M.DECLARED_CONFIG))
    assert len(g.nodes) == 2 and len(g.edges) == 1
    assert g.link(edge(a.id, "n_missing", "X", M.DECLARED_CONFIG)) is None


def test_output_is_deterministic_and_bounded() -> None:
    def make() -> Graph:
        g = Graph()
        prev = None
        for i in range(30):
            x = g.add(n(f"m{i:02d}"))
            if prev:
                g.link(edge(prev.id, x.id, "X", M.DECLARED_CONFIG))
            prev = x
        return g

    one, two = make().serialise("module"), make().serialise("module")
    assert one["graph_version"] == two["graph_version"] and one["nodes"] == two["nodes"]
    cut = make().serialise("module", limit=10)
    assert cut["truncated"] and len(cut["nodes"]) == 10 and cut["total_nodes"] == 30
    ids = {x["id"] for x in cut["nodes"]}
    assert all(e["from"] in ids and e["to"] in ids for e in cut["edges"])


def test_an_empty_graph_serialises_without_claiming_anything() -> None:
    out = Graph().serialise("module")
    assert (
        out["nodes"] == []
        and out["edges"] == []
        and out["data_as_of"] is None
        and not out["truncated"]
    )
