"""The scan card's history line reads the measured series: the last months, in order, a missing value left missing."""

import pandas as pd

from auto_ontology.server.predict.discovery import history_tail


def test_history_tail_keeps_the_last_months_in_order() -> None:
    periods = pd.period_range("2023-01", periods=40, freq="M").to_timestamp()
    df = pd.DataFrame({"period": periods[::-1], "value": range(40)})
    h = history_tail(df, 36)
    assert h["total_periods"] == 40
    assert len(h["periods"]) == 36
    assert h["periods"][0] == "2023-05-01" and h["periods"][-1] == "2026-04-01"
    assert h["values"][-1] == 0.0  # the newest period's value, not re-ordered


def test_history_tail_leaves_a_missing_value_missing() -> None:
    df = pd.DataFrame({"period": pd.period_range("2026-01", periods=3, freq="M").to_timestamp(), "value": [1.0, None, 3.0]})
    assert history_tail(df)["values"] == [1.0, None, 3.0]
