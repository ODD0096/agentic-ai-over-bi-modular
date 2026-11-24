"""The forecast quality policy (V3 slice 1), with an in-memory store: versioned, validated on the server, admin only,
with a reason, no lost updates, and a new specification copies it — a looser criterion needs an administrator and a
reason, a stricter one is always allowed."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server.predict import governance, policy, store

T = "t1"


class FakeDB:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.audit: list[dict[str, Any]] = []

    def q(self, sql: str, args: tuple | list = (), one: bool = False) -> Any:
        sql = " ".join(sql.split())
        a = list(args)
        out: list[dict[str, Any]] = []
        if sql.startswith("CREATE TABLE"):
            out = []
        elif sql.startswith("SELECT * FROM pi_policy_version"):
            out = sorted(
                (r for r in self.rows if r["tenant_id"] == a[0]),
                key=lambda r: -r["version"],
            )[:1]
        elif sql.startswith("SELECT version, policy"):
            out = sorted(
                (r for r in self.rows if r["tenant_id"] == a[0]),
                key=lambda r: -r["version"],
            )[: a[1]]
        elif sql.startswith("INSERT INTO pi_policy_version"):
            if any(r["tenant_id"] == a[0] and r["version"] == a[1] for r in self.rows):
                raise RuntimeError("duplicate key")
            self.rows.append(
                {
                    "tenant_id": a[0],
                    "version": a[1],
                    "policy": __import__("json").loads(a[2]),
                    "reason": a[3],
                    "created_by": a[4],
                    "created_at": datetime.now(timezone.utc),
                }
            )
        else:
            raise AssertionError(sql)
        return (out[0] if out else None) if one else out


@pytest.fixture()
def db(monkeypatch: pytest.MonkeyPatch) -> FakeDB:
    d = FakeDB()
    monkeypatch.setattr(store, "q", d.q)
    monkeypatch.setattr(store, "ensure", lambda: None)
    monkeypatch.setattr(
        store,
        "audit",
        lambda t, actor, action, ot, oid=None, detail=None: d.audit.append(
            {"actor": actor, "action": action, "object_id": oid, "detail": detail}
        ),
    )
    monkeypatch.setattr(
        governance,
        "roles_of",
        lambda t, u: (
            {"admin", "model_developer"} if u == "admin" else {"model_developer"}
        ),
    )
    monkeypatch.setattr(policy, "_ready", False)
    return d


def test_defaults_are_version_zero(db: FakeDB) -> None:
    cur = policy.current(T)
    assert cur["version"] == 0
    assert cur["policy"]["min_history_periods"] == 24
    assert cur["policy"]["max_top2_attribution_share_pct"] == 80.0


def test_admin_saves_a_new_version_with_reason_and_audit(db: FakeDB) -> None:
    p = {**policy.defaults(), "max_abs_bias": 0.06}
    out = policy.save(T, "admin", p, "Tighter bias for the budget cycle", 0)
    assert out["version"] == 1 and out["policy"]["max_abs_bias"] == 0.06
    assert db.audit[-1]["action"] == "policy_changed"
    assert db.audit[-1]["detail"]["changed"] == {
        "max_abs_bias": {"from": 0.08, "to": 0.06}
    }
    # the next save starts from version 1; a stale editor (still on 0) is refused, not silently overwritten
    with pytest.raises(HTTPException) as e:
        policy.save(T, "admin", {**p, "freshness_days": 30}, "Fresher data please", 0)
    assert e.value.status_code == 409


@pytest.mark.parametrize(
    "change, msg",
    [
        ({"max_abs_bias": 0.9}, "between"),
        ({"min_history_periods": 5}, "between"),  # below the hard minimum of 10 months
        ({"min_history_periods": 24.5}, "whole number"),
        (
            {
                "max_top1_attribution_share_pct": 90.0,
                "max_top2_attribution_share_pct": 85.0,
            },
            "top-1",
        ),
        ({"drift_psi_warn": 0.3, "drift_psi_alert": 0.25}, "warning"),
        ({"surprise": 1}, "Unknown"),
    ],
)
def test_invalid_policies_are_refused(
    db: FakeDB, change: dict[str, Any], msg: str
) -> None:
    with pytest.raises(HTTPException) as e:
        policy.save(
            T, "admin", {**policy.defaults(), **change}, "A good enough reason", 0
        )
    assert e.value.status_code == 422 and msg in e.value.detail
    assert not db.rows


def test_only_an_admin_with_a_reason(db: FakeDB) -> None:
    p = {**policy.defaults(), "max_abs_bias": 0.06}
    with pytest.raises(HTTPException) as e:
        policy.save(T, "dev", p, "I would like this", 0)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        policy.save(T, "admin", p, "short", 0)
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        policy.save(T, "admin", policy.defaults(), "No change at all here", 0)
    assert e.value.status_code == 422


def test_a_specification_copies_the_policy(db: FakeDB) -> None:
    policy.save(
        T,
        "admin",
        {**policy.defaults(), "min_improvement_vs_baseline": 0.05},
        "Ask more of the models",
        0,
    )
    acc, prov = policy.acceptance_for(T, "dev", {}, None)
    assert (
        acc["min_improvement_vs_baseline"] == 0.05
        and acc["max_train_to_rolling_wape_gap_pp"] == 3.0
    )
    assert prov == {"policy_version": 1, "looser_than_policy": {}}


def test_stricter_is_allowed_looser_needs_admin_and_reason(db: FakeDB) -> None:
    acc, prov = policy.acceptance_for(
        T, "dev", {"max_abs_bias": 0.05, "min_improvement_vs_baseline": 0.10}, None
    )
    assert acc["max_abs_bias"] == 0.05 and not prov["looser_than_policy"]
    with pytest.raises(HTTPException) as e:  # a developer cannot loosen the bias limit
        policy.acceptance_for(
            T, "dev", {"max_abs_bias": 0.12}, "Volatile series, agreed"
        )
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:  # an administrator needs a reason
        policy.acceptance_for(T, "admin", {"min_improvement_vs_baseline": 0.0}, None)
    assert e.value.status_code == 422
    acc, prov = policy.acceptance_for(
        T, "admin", {"max_abs_bias": 0.12}, "Volatile series, agreed with the CFO"
    )
    assert prov["looser_than_policy"] == {
        "max_abs_bias": {"policy": 0.08, "requested": 0.12}
    }
    assert prov["deviation_reason"].startswith("Volatile")
