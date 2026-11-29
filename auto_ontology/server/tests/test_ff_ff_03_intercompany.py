"""TS-P0-03 (FF-FF-03): the group plan uses the governed intercompany rules; a group that has not declared its
intercompany position does not get a plan; an unbalanced rule is refused when saved."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import data, intercompany as ic


@pytest.fixture
def db(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"decl": [], "rules": {}, "events": []}

    class Cur:
        def execute(self, sql: str, args: Any = ()) -> Any:
            s = " ".join(sql.split())
            if s.startswith("SELECT coalesce(max(version)"):
                return type("R", (), {"fetchone": lambda _s: {"v": len(w["decl"])}})()
            if s.startswith("INSERT INTO fpa_ic_declaration"):
                w["decl"].append({"kind": args[2], "version": args[1]})
            elif s.startswith("INSERT INTO fpa_ic_rule"):
                w["rules"][args[1]] = {"rule_id": args[1], "lines": args[4], "amount": args[5], "pct": args[6],
                                       "entity_id": args[7], "base_line": args[8], "periods": args[9]}
            elif s.startswith("DELETE FROM fpa_ic_rule"):
                hit = w["rules"].pop(args[1], None)
                return type("R", (), {"fetchone": lambda _s: hit and {"rule_id": args[1]}})()
            return self

    class Tx:
        def __enter__(self) -> Cur:
            return Cur()

        def __exit__(self, *_a: Any) -> None:
            return None

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        if "fpa_ic_declaration" in sql:
            return w["decl"][-1] if w["decl"] else None
        return sorted(w["rules"].values(), key=lambda r: r["rule_id"])

    monkeypatch.setattr(ic, "_ready", True)
    monkeypatch.setattr(ic.store, "q", q)
    monkeypatch.setattr(ic.store, "tx", Tx)
    monkeypatch.setattr(ic.store, "j", lambda x: x)
    monkeypatch.setattr(ic.store, "event", lambda *a, **k: w["events"].append(a[2]))
    monkeypatch.setattr(ic.permissions, "need", lambda *a: None)
    monkeypatch.setattr(ic, "_changed", lambda t: None)
    return w


SALE = {"rule_id": "IC-SALE", "seller": "HUP", "buyer": "HDN", "lines": ["revenue", "cogs"], "amount": 25.0}


def test_an_undeclared_group_gets_no_plan(db: dict[str, Any]) -> None:
    with pytest.raises(data.NeedsSetup, match="Intercompany is not declared"):
        ic.eliminations("org", ["E1", "E2"])
    assert ic.eliminations("org", ["E1"]) == []  # one entity: nothing to eliminate


def test_a_saved_rule_reaches_the_engine(db: dict[str, Any]) -> None:
    ic.save_rule("org", "controller", dict(SALE), "Crude sold from upstream to downstream")
    assert ic.eliminations("org", ["HUP", "HDN"]) == [{"rule_id": "IC-SALE", "lines": ["revenue", "cogs"],
                                                       "amount": 25.0}]
    assert db["events"] == ["fpa_ic_rule_saved"] and db["decl"][-1]["kind"] == "rules"


def test_an_unbalanced_rule_is_refused(db: dict[str, Any]) -> None:
    with pytest.raises(HTTPException) as e:
        ic.save_rule("org", "controller", {**SALE, "lines": ["revenue"]}, "Only one side of the sale")
    assert e.value.status_code == 422 and not db["rules"]


def test_certified_none_needs_no_rules_and_gives_no_elimination(db: dict[str, Any]) -> None:
    ic.save_rule("org", "controller", dict(SALE), "Crude sold from upstream to downstream")
    with pytest.raises(HTTPException):
        ic.certify_none("org", "controller", "No internal trade this year")
    ic.delete_rule("org", "controller", "IC-SALE", "The internal contract ended")
    ic.certify_none("org", "controller", "No internal trade this year")
    assert ic.eliminations("org", ["HUP", "HDN"]) == [] and db["decl"][-1]["kind"] == "none"


def test_a_reason_is_required(db: dict[str, Any]) -> None:
    with pytest.raises(HTTPException):
        ic.certify_none("org", "controller", "short")
