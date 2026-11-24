"""The legacy Budgeting & FP&A experience switch (fpa/legacy.py): off by default, its agents deprecated while off,
the tenant tells the browser, and switching it back on restores the old state (the rollback path)."""

from __future__ import annotations

import pytest

from auto_ontology.server import agents_registry, tenancy
from auto_ontology.server.fpa import legacy


@pytest.mark.parametrize("value,on", [(None, False), ("0", False), ("off", False), ("1", True), ("true", True)])
def test_flag_values(monkeypatch: pytest.MonkeyPatch, value: str | None, on: bool) -> None:
    if value is None:
        monkeypatch.delenv(legacy.FLAG, raising=False)
    else:
        monkeypatch.setenv(legacy.FLAG, value)
    assert legacy.ui_enabled() is on
    assert legacy.state()["status"] == ("ACTIVE_LEGACY" if on else "DEPRECATED_OFF")


def test_tenant_public_carries_the_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    t = next(x for x in tenancy.SEED if x.tenant_id == "qarnet_energy_group")
    monkeypatch.delenv(legacy.FLAG, raising=False)
    assert t.public()["features"] == {"legacy_fpa_ui": False}
    monkeypatch.setenv(legacy.FLAG, "1")
    assert t.public()["features"] == {"legacy_fpa_ui": True}


def test_legacy_agents_deprecated_while_off_and_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(legacy.FLAG, raising=False)
    agents = {a.id: a for a in agents_registry.module_agents(("budgeting_fpa",))}
    if not agents:
        pytest.skip("module registry not loadable here")
    for name in legacy.LEGACY_AGENTS:
        if f"budgeting_fpa.{name}" in agents:
            assert agents[f"budgeting_fpa.{name}"].status == "deprecated"
    # the Work agents of the processes stay active: W01–W07 keep running
    for name in ("work_preparer", "workflow_review"):
        if f"budgeting_fpa.{name}" in agents:
            assert agents[f"budgeting_fpa.{name}"].status == "active"
    # a deprecated agent is never picked for a platform function
    assert agents_registry.module_agent_id("budgeting_fpa", "tile_analysis") != "budgeting_fpa.finance_review"
    monkeypatch.setenv(legacy.FLAG, "1")
    on = {a.id: a for a in agents_registry.module_agents(("budgeting_fpa",))}
    assert all(a.status == "active" for a in on.values())
