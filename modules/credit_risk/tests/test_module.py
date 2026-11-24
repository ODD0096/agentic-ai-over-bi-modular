"""The Credit risk module follows the contract: it loads, its dashboards read only the contract, every binding maps
every contract column, its agents name existing prompts and skills and only read or propose. No database needed."""

import re

import yaml

from modules._platform import registry
from modules._platform.contract import validate

MOD = registry.get("credit_risk")


def test_module_loads_and_validates() -> None:
    assert MOD is not None and MOD.title.startswith("Credit risk")
    validate(MOD)


def test_dashboards_read_only_the_contract() -> None:
    sql = yaml.safe_dump(MOD.dashboards())
    assert "public." not in sql and "ecl_snapshot" not in sql
    shared = set(re.findall(r"^\s*(\w+) AS \(", MOD.manifest["with"], re.M))
    assert {"d", "book", "now_b", "base_b"} <= shared


def test_every_binding_maps_every_contract_column() -> None:
    cols = set(MOD.contract["entities"]["loan_book"]["columns"])
    for tenant in MOD.bindings():
        b = MOD.binding(tenant)
        body = b["with"]
        assert "loan_book AS (" in body
        missing = [c for c in cols if not re.search(rf"\b{c}\b", body)]
        assert not missing, f"{tenant} does not map {missing}"


def test_agents_and_evals() -> None:
    agents = MOD.agents()
    assert {"tile_analyst", "report_writer", "page_writer"} <= set(agents)
    assert all(t["authority"] in ("read", "propose") for a in agents.values() for t in a.get("tools", []))
    kinds = {c["kind"] for c in MOD.eval_cases()}
    assert kinds == {"figure", "analysis"}
    assert MOD.rubric()["pass_mean"] >= 4.0
