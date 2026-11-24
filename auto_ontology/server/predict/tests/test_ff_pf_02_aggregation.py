"""M3 FF-PF-02 (PF-P0-02): a monthly target from daily data, per measure kind, each expected value calculated by hand.
The warehouse read is replaced by the rows the SQL would return (one row per day: that day's sum or average)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pytest

from auto_ontology.server.predict import dataset

T = {"table": "s.t", "date_column": "d", "measure_column": "v"}


def _run(monkeypatch: pytest.MonkeyPatch, days: list[tuple[date, float, int]], **target: Any) -> dict[str, float]:
    rows = [{"d": d.isoformat(), "v": v, "n": n} for d, v, n in days]
    monkeypatch.setattr(dataset.tenantdb, "query", lambda db, sql: rows)
    df, _ = dataset.series("db", {**T, **target})
    return {p.strftime("%Y-%m"): float(v) for p, v in zip(df["period"], df["value"], strict=True)}


def _days(start: date, n: int, value: Any) -> list[tuple[date, float, int]]:
    return [(start + timedelta(days=i), float(value(i) if callable(value) else value), 1) for i in range(n)]


def test_an_average_is_over_the_days_observed_not_their_sum(monkeypatch: pytest.MonkeyPatch) -> None:
    days = _days(date(2026, 4, 1), 15, 10) + _days(date(2026, 4, 16), 15, 20)
    assert _run(monkeypatch, days, aggregation="avg") == {"2026-04": 15.0}  # (15×10 + 15×20) / 30, never 450


def test_a_leap_february_averages_over_its_29_days(monkeypatch: pytest.MonkeyPatch) -> None:
    days = _days(date(2028, 2, 1), 29, lambda i: 29 if i == 28 else 1)  # the 29th of February counts once
    assert _run(monkeypatch, days, aggregation="avg") == pytest.approx({"2028-02": (28 * 1 + 29) / 29})


def test_missing_days_do_not_count_as_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    days = [d for d in _days(date(2026, 1, 1), 31, 80) if d[0].day % 7 != 0]  # 27 days observed, 4 missing
    assert _run(monkeypatch, days, aggregation="avg") == {"2026-01": 80.0}


def test_several_rows_on_a_day_weigh_as_one_day(monkeypatch: pytest.MonkeyPatch) -> None:
    # the SQL returns one row per day with that day's average of its rows (n = rows behind it)
    days = [(date(2026, 1, 1), 10.0, 2)] + _days(date(2026, 1, 2), 30, 20)
    assert _run(monkeypatch, days, aggregation="avg") == pytest.approx({"2026-01": (10 + 30 * 20) / 31})


def test_a_flow_sums_a_rate_per_day_divides_and_a_stock_takes_the_last_day(monkeypatch: pytest.MonkeyPatch) -> None:
    jan = _days(date(2026, 1, 1), 31, 100)
    assert _run(monkeypatch, jan, aggregation="sum") == {"2026-01": 3100.0}
    assert _run(monkeypatch, jan, aggregation="sum", per_day=True) == {"2026-01": 100.0}
    stock = _days(date(2026, 1, 1), 31, lambda i: 500 + i + 1)
    assert _run(monkeypatch, stock, aggregation="sum", semantics="stock") == {"2026-01": 531.0}


def test_a_partial_last_month_is_left_out(monkeypatch: pytest.MonkeyPatch) -> None:
    days = _days(date(2026, 2, 1), 28, 30) + _days(date(2026, 3, 1), 10, 99)
    assert _run(monkeypatch, days, aggregation="avg") == {"2026-02": 30.0}  # March stops on day 10: not a month


# ----------------------------------------------------------------------------------------------- FF-PF-03: the contract


@pytest.mark.parametrize("target,ok", [
    ({"aggregation": "sum"}, True), ({"aggregation": "sum", "per_day": True}, True), ({"aggregation": "avg"}, True),
    ({"aggregation": "avg", "per_day": True}, True), ({"aggregation": "wavg"}, True), ({"aggregation": "count"}, True),
    ({"aggregation": "sum", "semantics": "stock"}, True),
    ({"aggregation": "sum", "semantics": "stock", "per_day": True}, False),
    ({"aggregation": "count", "semantics": "stock"}, True),  # accounts in a month-end snapshot (Sahra spec 74)
    ({"aggregation": "wavg", "semantics": "stock"}, False),
    ({"aggregation": "wavg", "per_day": True}, False),
])
def test_only_combinations_with_one_meaning_are_accepted(target: dict, ok: bool) -> None:
    assert (dataset.invalid_combination(target) is None) is ok


def test_an_observation_weighted_average_counts_every_row(monkeypatch: pytest.MonkeyPatch) -> None:
    # day 1: 3 rows averaging 10; days 2-30: one row of 20 each → (3×10 + 29×20) / 32, not the day-weighted (10+29×20)/30
    days = [(date(2026, 4, 1), 10.0, 3)] + _days(date(2026, 4, 2), 29, 20)
    assert _run(monkeypatch, days, aggregation="wavg") == pytest.approx({"2026-04": (3 * 10 + 29 * 20) / 32})
    assert _run(monkeypatch, days, aggregation="avg") == pytest.approx({"2026-04": (10 + 29 * 20) / 30})


def test_avg_and_avg_per_day_give_the_same_month(monkeypatch: pytest.MonkeyPatch) -> None:
    days = _days(date(2026, 1, 1), 31, lambda i: 100 + i)
    assert _run(monkeypatch, days, aggregation="avg") == _run(monkeypatch, days, aggregation="avg", per_day=True)


def test_a_monthly_source_keeps_one_value_a_month(monkeypatch: pytest.MonkeyPatch) -> None:
    # a monthly table (one row dated on each month's first day), e.g. Corvane's fpa_series: never partial, never ÷ days
    months = [(date(2026, m, 1), 1000.0 + m, 1) for m in (1, 2, 3)]
    assert _run(monkeypatch, months, aggregation="sum") == {"2026-01": 1001.0, "2026-02": 1002.0, "2026-03": 1003.0}
    assert _run(monkeypatch, months, aggregation="avg") == {"2026-01": 1001.0, "2026-02": 1002.0, "2026-03": 1003.0}
