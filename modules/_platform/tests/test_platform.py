"""The module platform: discovery, the contract's checks and the providers' JSON handling. No database, no model."""

from pathlib import Path

import pytest
from pydantic import BaseModel

from modules._platform import registry
from modules._platform.contract import ContractError, load
from modules._platform.providers.base import parse


def test_registry_lists_every_module_folder_in_order() -> None:
    cat = registry.catalog()
    ids = {m["id"]: m for m in cat["modules"]}
    assert all(m["folder"] for m in cat["modules"])
    assert [m["id"] for m in cat["modules"]][:6] == ["executive", "credit_risk", "operations", "commercial", "supply_chain", "hse"]
    # owner, 20 Nov 2026: every module but Budgeting & FP&A (and its FP&A cockpit) is deprecated
    assert ids["operations"].get("status") == "deprecated" and ids["credit_risk"].get("status") == "deprecated"
    assert {f["id"] for f in cat["functions"]} >= {"risk", "finance", "executive"}


def _module(tmp: Path, manifest: str, agent: str | None = None) -> Path:
    d = tmp / "demo_mod"
    (d / "agents").mkdir(parents=True)
    (d / "module.yaml").write_text(manifest)
    if agent:
        (d / "agents" / "a.yaml").write_text(agent)
    return d


def test_contract_rejects_incomplete_manifests(tmp_path: Path) -> None:
    with pytest.raises(ContractError, match="lacks"):
        load(_module(tmp_path, "id: demo_mod\ntitle: Demo\n"))


def test_contract_rejects_agents_that_act(tmp_path: Path) -> None:
    d = _module(tmp_path, "id: demo_mod\ntitle: Demo\nfunctions: [finance]\ndescription: x\n",
                "tools:\n  - {name: approve, authority: approve}\n")
    with pytest.raises(ContractError, match="not read or propose"):
        load(d)


def test_contract_rejects_missing_prompts(tmp_path: Path) -> None:
    d = _module(tmp_path, "id: demo_mod\ntitle: Demo\nfunctions: [finance]\ndescription: x\n", "prompts: [nope]\n")
    with pytest.raises(ContractError, match="missing prompt"):
        load(d)


class Ans(BaseModel):
    a: int


def test_json_from_model_text() -> None:
    assert parse('Sure: {"a": 3} done', Ans) == Ans(a=3)
    assert parse("no json", Ans) is None
    assert parse('{"a": "x"}', Ans) is None


def test_catalogue_has_nine_modules_and_52_features_with_derived_status() -> None:
    from modules._platform.catalogue import catalogue

    cat = catalogue()
    feats = {f["key"]: f for m in cat["modules"] for f in m["features"]}
    assert len(cat["modules"]) == 9 and len(feats) == 52
    assert cat["modules"][0]["id"] == "budgeting_fpa"  # the legacy technical id is kept
    assert feats["budgeting_fpa.forecasting"]["status"] == "PARTIAL"
    assert "budgeting_fpa" in feats["budgeting_fpa.forecasting"]["implemented_by"]
    assert feats["risk_tax_compliance.financial_risk"]["implemented_by"] == ["credit_risk"]
    assert feats["procure_to_pay.accounts_payable"]["status"] == "CATALOGUED"
    assert not any(f["status"] == "VERIFIED_RUNNING" for f in feats.values())  # nothing claims it without evidence


def test_catalogue_rejects_a_wrong_count() -> None:
    from modules._platform.catalogue import validate

    with pytest.raises(ContractError, match="expected 9 and 52"):
        validate({"modules": [{"id": "x", "features": [{"id": "a", "code": "01.01"}]}]})
