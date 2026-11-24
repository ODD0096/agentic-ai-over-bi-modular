# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""The information (metadata) route never shows another organisation's catalog.

Two organisations share one catalog: the bank (database ``mena_ecl``) and the energy company
(``demo_mena_energy_001``). The turn's scope comes from its connectors (narrowed to the caller's
organisation by the chat worker); the model chooses tool arguments and may name the other database,
its tables, terms or attributes. Every such call must come back empty or not found.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from auto_ontology.retrieval.text_to_sql.agents import information_agent, information_tools as it
from auto_ontology.retrieval.text_to_sql.agents.information_agent import (
    InformationActionType,
    InformationAgent,
    InformationAgentAction,
    InformationToolArguments,
)
from auto_ontology.retrieval.text_to_sql.agents.information_tools import InformationToolName
from auto_ontology.semantic.constants import LABEL_COLUMN_ATTRIBUTE, LABEL_SQL_ATTRIBUTE, LABEL_TERM

BANK, ENERGY = "mena_ecl", "demo_mena_energy_001"

CATALOG = [  # (database id, database name, schema id, table id)
    ("db-bank", BANK, "sc-bank", "t-bank"),
    ("db-energy", ENERGY, "sc-energy", "t-energy"),
]
TABLES = {"t-bank": {"id": "t-bank", "name": "accounts"}, "t-energy": {"id": "t-energy", "name": "wells"}}
TERM_TABLES = {"term-bank": {"t-bank"}, "term-energy": {"t-energy"}, "term-both": {"t-bank", "t-energy"}}
SQL_ATTR_TABLES = {"sa-bank": {"t-bank"}, "sa-energy": {"t-energy"}}
CA_TABLE = {"ca-bank": "t-bank", "ca-energy": "t-energy"}


@pytest.fixture(autouse=True)
def catalog(monkeypatch: pytest.MonkeyPatch) -> dict[str, list]:
    calls: dict[str, list] = {"find_table": [], "search": []}

    def scope_rows(names: list[str]) -> list[dict[str, Any]]:
        wanted = {n.lower() for n in names}
        return [
            {"database_id": d, "database_name": n, "schema_id": sc, "table_id": t}
            for d, n, sc, t in CATALOG
            if n.lower() in wanted
        ]

    monkeypatch.setattr(it, "fetch_catalog_scope_rows", scope_rows)
    monkeypatch.setattr(
        it, "fetch_databases", lambda: [{"id": d, "name": n} for d, n, _sc, _t in CATALOG]
    )
    monkeypatch.setattr(
        it,
        "fetch_schemas_for_database",
        lambda db_id: {
            "schemas_count": 1,
            "schemas": [{"id": sc, "schema_name": "public"} for d, _n, sc, _t in CATALOG if d == db_id],
        },
    )
    monkeypatch.setattr(
        it,
        "fetch_tables_for_schema",
        lambda schema_id, **_k: [TABLES[t] for _d, _n, sc, t in CATALOG if sc == schema_id],
    )
    monkeypatch.setattr(
        it,
        "fetch_columns_for_table",
        lambda table_id, **_k: {"columns": [{"id": f"col-{table_id}", "table_id": table_id}]},
    )
    monkeypatch.setattr(it, "count_columns_for_table", lambda _t: 1)
    monkeypatch.setattr(it, "fetch_table_by_id", lambda table_id: TABLES.get(table_id))
    monkeypatch.setattr(
        it, "fetch_join_neighbors", lambda _t: [TABLES["t-bank"], TABLES["t-energy"]]
    )
    monkeypatch.setattr(it, "fetch_terms_and_attributes_for_table", lambda _t: ([], []))
    monkeypatch.setattr(it, "fetch_parent_table_id_for_column", lambda c: c.removeprefix("col-"))

    def find_table(name: str, database_name: str | None = None) -> str | None:
        calls["find_table"].append(database_name)
        hits = [t for d, n, _sc, t in CATALOG if TABLES[t]["name"] == name and (database_name in (None, n))]
        return hits[0] if len(hits) == 1 else None

    monkeypatch.setattr(it, "find_table_id_by_name", find_table)
    monkeypatch.setattr(it, "fetch_term_table_ids", lambda ids: {i: TERM_TABLES[i] for i in ids if i in TERM_TABLES})
    monkeypatch.setattr(
        it, "fetch_sql_attribute_table_ids", lambda ids: {i: SQL_ATTR_TABLES[i] for i in ids if i in SQL_ATTR_TABLES}
    )
    monkeypatch.setattr(
        it, "fetch_column_attribute_table_ids", lambda ids: {i: CA_TABLE[i] for i in ids if i in CA_TABLE}
    )
    monkeypatch.setattr(
        it,
        "fetch_all_terms",
        lambda search=None, limit=None, **_k: [
            {"id": tid, "name": tid} for tid in TERM_TABLES if not search or search in tid
        ],
    )
    monkeypatch.setattr(
        it, "get_full_term_by_id", lambda tid: {"id": tid, "name": tid, "tables": [TABLES[t] for t in TERM_TABLES[tid]]}
    )
    monkeypatch.setattr(
        it,
        "fetch_column_attributes_by_term_id",
        lambda tid, limit=None: [{"id": "ca-bank", "table_id": "t-bank"}, {"id": "ca-energy", "table_id": "t-energy"}],
    )
    monkeypatch.setattr(
        it, "fetch_sql_attributes_by_term_id", lambda tid, limit=None: [{"id": "sa-bank"}, {"id": "sa-energy"}]
    )
    monkeypatch.setattr(it, "get_full_sql_attribute_by_id", lambda aid: {"id": aid, "name": aid})
    monkeypatch.setattr(it, "fetch_sql_attribute_exploration_details", lambda aid: {"sql": "select 1"})
    monkeypatch.setattr(it, "find_attr_by_name", lambda name, _x: {"id": name, "name": name})

    def search(_retriever: Any, _q: str, *, database_name: str | None = None, **_k: Any) -> list[dict]:
        calls["search"].append(database_name)
        # a misbehaving index returns every organisation's rows regardless of the filter
        return [
            {"id": "term-bank", "label": LABEL_TERM},
            {"id": "term-energy", "label": LABEL_TERM},
            {"id": "term-both", "label": LABEL_TERM},
            {"id": "ca-energy", "label": LABEL_COLUMN_ATTRIBUTE},
            {"id": "ca-bank", "label": LABEL_COLUMN_ATTRIBUTE},
            {"id": "sa-energy", "label": LABEL_SQL_ATTRIBUTE, "database_name": ENERGY},
            {"id": "an-energy", "label": "CustomAnalysis", "database_name": ENERGY},
            {"id": "an-bank", "label": "CustomAnalysis", "database_name": BANK},
            {"id": "an-none", "label": "CustomAnalysis"},
        ]

    monkeypatch.setattr(it, "search_semantic_index", search)
    return calls


def run(tool: InformationToolName, allowed: list[str] | None = (BANK,), **arguments: Any) -> dict[str, Any]:
    return it.run_information_tool(tool, arguments, allowed_databases=allowed, semantic_retriever=object())


def _not_found(result: dict[str, Any]) -> bool:
    return result["ok"] is False and result["error"]["code"].startswith("not_found")


def _flat(value: Any) -> str:
    return repr(value)


@pytest.mark.parametrize("allowed", [None, [], ["no_such_database"]])
def test_no_tenant_database_returns_nothing(allowed: list[str] | None) -> None:
    for tool in InformationToolName:
        result = run(tool, allowed=allowed, query="x", dataset_name=ENERGY, table_id="t-energy")
        assert result["ok"] is False and result["error"]["code"] == "out_of_scope", tool
        assert "energy" not in _flat(result)


def test_list_databases_returns_only_the_tenants() -> None:
    names = [d["name"] for d in run(InformationToolName.LIST_DATABASES)["data"]["databases"]]
    assert names == [BANK]
    names = [d["name"] for d in run(InformationToolName.LIST_DATABASES, allowed=[ENERGY])["data"]["databases"]]
    assert names == [ENERGY]


def test_dataset_schema_table_and_column_of_another_tenant_are_not_found() -> None:
    assert _not_found(run(InformationToolName.GET_DATASET, dataset_name=ENERGY))
    assert _not_found(run(InformationToolName.GET_DATASET, dataset_id="db-energy"))
    assert _not_found(run(InformationToolName.LIST_SCHEMAS, database_id="db-energy"))
    assert _not_found(run(InformationToolName.LIST_TABLES, schema_id="sc-energy"))
    assert _not_found(run(InformationToolName.LIST_TABLES, schema_id="sc-bank", database_name=ENERGY))
    assert _not_found(run(InformationToolName.LIST_COLUMNS, table_id="t-energy"))
    assert _not_found(run(InformationToolName.GET_TABLE, table_id="t-energy"))
    assert _not_found(run(InformationToolName.GET_TABLE, table_name="wells", database_name=ENERGY))
    assert _not_found(run(InformationToolName.GET_TABLE, table_name="wells"))
    assert _not_found(run(InformationToolName.GET_COLUMN, column_id="col-t-energy"))
    assert _not_found(run(InformationToolName.GET_TABLE_SEMANTIC_FKS, table_id="t-energy"))


def test_own_dataset_and_table_are_shown_without_the_other_tenants_neighbours(catalog: dict) -> None:
    dataset = run(InformationToolName.GET_DATASET, dataset_name=BANK.upper())
    assert dataset["ok"] and dataset["data"]["dataset"]["id"] == "db-bank"
    table = run(InformationToolName.GET_TABLE, table_name="accounts")
    assert table["ok"] and table["data"]["table"]["id"] == "t-bank"
    assert [t["id"] for t in table["data"]["connected_tables"]] == ["t-bank"]
    # a name lookup without a database runs inside the turn's own database
    assert catalog["find_table"][-1] == BANK


def test_terms_and_attributes_of_another_tenant_are_not_found() -> None:
    assert _not_found(run(InformationToolName.GET_TERM, term_id="term-energy"))
    assert _not_found(run(InformationToolName.GET_TERM, term_name="term-energy"))
    # a term also represented by the other organisation's table is hidden entirely (all-or-nothing)
    assert _not_found(run(InformationToolName.GET_TERM, term_id="term-both"))
    assert _not_found(run(InformationToolName.GET_SQL_ATTRIBUTE, sql_attribute_id="sa-energy"))
    assert _not_found(run(InformationToolName.GET_SQL_ATTRIBUTE, sql_attribute_name="sa-energy"))
    assert _not_found(run(InformationToolName.GET_COLUMN_ATTRIBUTE, column_attribute_id="ca-energy"))
    terms = run(InformationToolName.LIST_TERMS)["data"]["terms"]
    assert [t["id"] for t in terms] == ["term-bank"]


def test_own_term_drops_the_other_tenants_attributes() -> None:
    result = run(InformationToolName.GET_TERM, term_id="term-bank")
    assert result["ok"]
    assert [a["id"] for a in result["data"]["column_attributes"]] == ["ca-bank"]
    assert [a["id"] for a in result["data"]["sql_attributes"]] == ["sa-bank"]
    assert "energy" not in _flat(result)


def test_semantic_search_is_forced_to_the_tenant_and_drops_foreign_rows(catalog: dict) -> None:
    result = run(InformationToolName.SEARCH_SEMANTIC_LAYER, query="production")
    assert catalog["search"] == [BANK]
    ids = [m["id"] for m in result["data"]["matches"]]
    assert ids == ["term-bank", "ca-bank", "an-bank"]
    assert "energy" not in _flat(result)
    # the model asking for the other database is refused before any search
    catalog["search"].clear()
    assert _not_found(run(InformationToolName.SEARCH_SEMANTIC_LAYER, query="production", database_name=ENERGY))
    assert catalog["search"] == []


def test_the_agent_scopes_tools_to_its_connectors_whatever_the_model_asks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    actions = iter(
        [
            InformationAgentAction(
                action=InformationActionType.TOOL,
                tool=InformationToolName.GET_DATASET,
                arguments=InformationToolArguments(dataset_name=ENERGY),
            ),
            InformationAgentAction(
                action=InformationActionType.TOOL,
                tool=InformationToolName.LIST_DATABASES,
                arguments=InformationToolArguments(),
            ),
            InformationAgentAction(
                action=InformationActionType.TOOL,
                tool=InformationToolName.SEARCH_SEMANTIC_LAYER,
                arguments=InformationToolArguments(query="wells", database_name=ENERGY),
            ),
            InformationAgentAction(action=InformationActionType.ANSWER, answer="Only your data."),
        ]
    )
    monkeypatch.setattr(information_agent, "invoke_with_structured_output", lambda *_a, **_k: next(actions))
    state = {
        "llm": MagicMock(),
        "initial_question": "Which tables does demo_mena_energy_001 have?",
        "messages": [],
        # the chat worker has narrowed the connectors to the caller's organisation (the bank)
        "connectors": [SimpleNamespace(database_name=BANK)],
        "semantic_retriever": object(),
        "path_state": {
            "question_type": "information",
            "normalized_question": "Which tables does demo_mena_energy_001 have?",
            "target_db": ENERGY,  # even a wrong target in the state does not widen the scope
            "retrieved_column_attributes": [
                {"id": "ca-energy", "name": "Well output", "database_name": ENERGY},
                {"id": "ca-bank", "name": "Exposure", "database_name": BANK},
            ],
        },
    }

    result = InformationAgent().execute(state)

    calls = result["path_state"]["information_tool_calls"]
    assert [c["ok"] for c in calls] == [False, True, False]
    assert "Well output" not in repr(information_agent._initial_context(state))


def test_the_agent_without_connectors_reads_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    actions = iter(
        [
            InformationAgentAction(
                action=InformationActionType.TOOL,
                tool=InformationToolName.LIST_DATABASES,
                arguments=InformationToolArguments(),
            ),
            InformationAgentAction(action=InformationActionType.ANSWER, answer="Nothing."),
        ]
    )
    monkeypatch.setattr(information_agent, "invoke_with_structured_output", lambda *_a, **_k: next(actions))
    seen: list[dict] = []
    real = information_agent.run_information_tool

    def spy(*args: Any, **kwargs: Any) -> dict:
        out = real(*args, **kwargs)
        seen.append(out)
        return out

    monkeypatch.setattr(information_agent, "run_information_tool", spy)
    state = {
        "llm": MagicMock(),
        "initial_question": "List the databases",
        "messages": [],
        "path_state": {"question_type": "information", "normalized_question": "List the databases"},
    }
    InformationAgent().execute(state)
    assert seen and seen[0]["error"]["code"] == "out_of_scope"
