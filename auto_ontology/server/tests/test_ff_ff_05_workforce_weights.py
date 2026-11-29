"""TS-P1-02 (FF-FF-05): a department's unit cost is weighted by its projected FTE in the month, not by cutoff staffing."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.fpa import data, model, settings


def test_a_new_department_with_hires_weighs_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """A: 10 FTE at 1,000 a month; B opens with 0 FTE and hires 10 at 2,000 in the first month. B's month average is
    5 FTE, so the entity's unit cost is (10×1,000 + 5×2,000) / 15 = 1,333.33, not ~1,000."""
    rows = [
        {"entity_id": "E", "bu_id": "BU", "department": "A", "period": "2026-11", "hires": 0, "exits": 0,
         "transfers_in": 0, "transfers_out": 0, "cost_per_fte_month": 1000.0, "benefits_pct": 0.0, "bonus_pct": 0.0},
        {"entity_id": "E", "bu_id": "BU", "department": "B", "period": "2026-11", "hires": 10, "exits": 0,
         "transfers_in": 0, "transfers_out": 0, "cost_per_fte_month": 2000.0, "benefits_pct": 0.0, "bonus_pct": 0.0},
    ]
    seen: dict[str, Any] = {}

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        if "FROM fpa_plan " in sql or "FROM fpa_plan WHERE" in sql:
            return {"id": "P", "status": "draft", "kind": "forecast"}
        if "fpa_workforce_plan" in sql:
            return rows
        return []

    def read(_t: str, entity: str) -> list[dict[str, Any]]:
        if entity == "legal_entity":
            return [{"entity_id": "E", "entity_code": "E", "parent_entity_id": None}]
        if entity == "headcount_monthly":
            return [{"entity_id": "E", "bu_id": "BU", "department": "A", "period": "2026-10", "closing_fte": 10.0}]
        if entity == "bs_balance":
            from modules.budgeting_fpa.engine import statements as S

            return [{"entity_id": "E", "period": "2026-10", "line": k, "balance": 0.0, "account_id": k} for k in S.BS_LINES]
        return []

    monkeypatch.setattr(model.store, "q", q)
    monkeypatch.setattr(data, "read", read)
    monkeypatch.setattr(data, "cutoff", lambda t: "2026-10")
    monkeypatch.setattr(data, "periods", lambda t: [{"period": "2026-10", "status": "closed"}])
    monkeypatch.setattr(model, "policies", lambda t: type("Pol", (), {"cash_pool_entity_id": None})())
    monkeypatch.setattr(model.S, "ModelInput", lambda **kw: seen.update(kw) or kw)
    monkeypatch.setattr(settings, "model", lambda t: type("C", (), {
        "planning": type("P", (), {"default_horizon_months": 1, "opening_not_applicable": {}})(),
        "treasury": type("T", (), {"cash_pool_asset_account": None, "cash_pool_liability_account": None})()})())
    from auto_ontology.server.fpa import intercompany

    monkeypatch.setattr(intercompany, "eliminations", lambda t, e: [])
    model._assemble("t", "P")
    assert round(seen["workforce"]["E"]["2026-11"]["cost_per_fte_month"], 2) == 1333.33
