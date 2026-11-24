"""Unit tests of the Step 01 checker's decision rules (no database): a failed or unknown hard check never yields a
validated product or a ready baseline, nothing is ever certified by the checker, the content hash is reproducible,
and the HR position entity cannot be read through the general reader."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "step01_check", Path(__file__).resolve().parents[1] / "check.py"
)
chk = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = chk  # dataclasses resolve their module by name
_spec.loader.exec_module(chk)
Check = chk.Check


def c(cid: str, outcome: str, sev: str = "hard") -> Check:
    return Check(cid, cid, sev, outcome)


def test_lifecycle_validated_only_when_every_hard_check_passes() -> None:
    assert (
        chk.lifecycle(
            [c("a", "PASS"), c("b", "NOT_APPLICABLE"), c("s", "WARN", "soft")]
        )
        == "VALIDATED"
    )
    assert chk.lifecycle([c("a", "PASS"), c("b", "FAILED")]) == "BLOCKED"


@pytest.mark.parametrize("outcome", ["NOT_RUN", "UNKNOWN", "WARN", "QUARANTINED"])
def test_lifecycle_unknown_or_not_run_is_never_validated(outcome: str) -> None:
    assert chk.lifecycle([c("a", "PASS"), c("b", outcome)]) == "BLOCKED"


def test_lifecycle_without_hard_checks_is_blocked_and_never_certified() -> None:
    assert chk.lifecycle([c("s", "PASS", "soft")]) == "BLOCKED"
    for checks in ([c("a", "PASS")], [c("a", "FAILED")], []):
        assert chk.lifecycle(checks) != "CERTIFIED"


def test_readiness_rollup() -> None:
    assert chk.readiness([c("a", "PASS")], []) == "READY"
    assert (
        chk.readiness([c("a", "PASS")], ["warehouse-seeded"])
        == "READY_WITH_DISCLOSED_LIMITATIONS"
    )
    assert (
        chk.readiness([c("a", "PASS"), c("s", "NOT_RUN", "soft")], [])
        == "READY_WITH_DISCLOSED_LIMITATIONS"
    )
    assert chk.readiness([c("a", "PASS"), c("b", "FAILED")], []) == "BLOCKED"
    assert chk.readiness([c("a", "PASS"), c("b", "NOT_RUN")], []) == "NOT_VERIFIED"
    assert chk.readiness([], []) == "NOT_VERIFIED"


def test_content_hash_is_order_independent_and_value_sensitive() -> None:
    rows = [
        {
            "period": "2026-10",
            "entity_id": "e1",
            "amount": Decimal("1.50"),
            "d": date(2026, 10, 1),
        },
        {
            "period": "2026-09",
            "entity_id": "e1",
            "amount": Decimal("-2"),
            "d": date(2026, 9, 1),
        },
    ]
    key = ["period", "entity_id"]
    h = chk.content_hash(rows, key)
    assert h.startswith("sha256:")
    assert chk.content_hash(list(reversed(rows)), key) == h
    assert (
        chk.content_hash([dict(r) for r in rows], key) == h
    )  # a replay of the same rows
    assert chk.content_hash([{**rows[0], "amount": Decimal("1.51")}, rows[1]], key) != h
    # the same value with another scale (1.5 vs 1.50) is the same amount
    assert chk.content_hash([{**rows[0], "amount": Decimal("1.5")}, rows[1]], key) == h


def test_period_class_reports_entity_month_gaps() -> None:
    periods = [
        {"period": f"2025-{m:02d}", "fiscal_year": 2025, "status": "closed"}
        for m in range(1, 13)
    ]
    covered = {
        "e1": {p["period"] for p in periods},
        "e2": {p["period"] for p in periods[:11]},
    }
    r = chk.period_class_fy_actuals(periods, 2025, {"e1", "e2"}, covered)
    assert (r["closed"], r["first"], r["last"]) == (12, "2025-01", "2025-12")
    assert r["entity_month_gaps"] == ["e2:2025-12"]


def test_position_is_restricted() -> None:
    """DQ-15 / DF-AC11: the general reader refuses the HR position entity before it touches a database."""
    from auto_ontology.server.fpa import data  # noqa: PLC0415

    with pytest.raises(PermissionError):
        data.read("qarnet_energy_group", "position")
