"""M4 FF-PF-04: a measurement that is missing is not a pass (PF-P1-03) and monitoring never says ok about it (PF-P1-06)."""

from __future__ import annotations

import pytest

from auto_ontology.server.predict import forecasts, governance, risk


def _crit(status: str) -> dict:
    return risk.criteria([{"check": "origin_stability", "limit": 1.0, "value": None, "status": status}])[0]


@pytest.mark.parametrize(("status", "tier", "met"), [
    ("pass", 2, True), ("review", 2, False), ("not_measured", 2, False), ("not_measured", 3, False),
    ("na", 2, True), ("not_measured", 1, True),
])
def test_a_missing_measurement_does_not_meet_a_production_criterion(status: str, tier: int, met: bool) -> None:
    assert risk.criterion_met(_crit(status), tier) is met


def test_a_not_measured_check_blocks_until_a_named_override() -> None:
    c = _crit("not_measured")
    out, ok, detail = governance.acceptance_view({"criteria": [c]}, [], 2)
    assert not ok and detail == "1 of 1 not met" and out[0]["not_measured"]
    o = {"criterion": c["criterion"], "by_user": "u", "reason": "Accepted: too little history", "at": "2026-11-23"}
    out, ok, detail = governance.acceptance_view({"criteria": [c]}, [o], 2)
    assert ok and detail == "met with 1 override" and out[0]["overridden"]["by"] == "u"


def _pair(lo: float | None, hi: float | None, actual: float = 10.0) -> tuple[dict, float]:
    return {"lower_80": lo, "upper_80": hi}, actual


@pytest.mark.parametrize("pairs", [
    [], [_pair(None, None)] * 8, [_pair(5, None)] * 8, [_pair(None, 15)] * 8, [_pair(float("nan"), 15)] * 8,
    [_pair(5, 15)] * 5,
])
def test_coverage_without_enough_usable_intervals_is_not_measured(pairs: list) -> None:
    status, _, value = forecasts.coverage_check(pairs)
    assert status == "not_measured" and value is None


def test_coverage_counts_only_usable_intervals() -> None:
    pairs = [_pair(5, 15)] * 8 + [_pair(20, 30)] * 2 + [_pair(None, 15)] * 5
    assert forecasts.coverage_check(pairs)[0::2] == ("ok", 0.8)
    assert forecasts.coverage_check([_pair(20, 30)] * 6)[0::2] == ("warn", 0.0)


@pytest.mark.parametrize(("row", "want"), [
    ({"check_name": "drift", "status": "ok", "value": None}, "not_measured"),
    ({"check_name": "performance", "status": "ok", "value": float("nan")}, "not_measured"),
    ({"check_name": "performance", "status": "ok", "value": 0.02}, "ok"),
    ({"check_name": "usage", "status": "ok", "value": None}, "ok"),
    ({"check_name": "drift", "status": "alert", "value": None}, "alert"),
])
def test_a_stored_ok_without_a_value_reads_as_not_measured(row: dict, want: str) -> None:
    assert forecasts.honest_status(row)["status"] == want
