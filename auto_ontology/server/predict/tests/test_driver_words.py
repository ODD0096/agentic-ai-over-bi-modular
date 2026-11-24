"""Driver analysis in words (insights.py): correlation is measured or absent, never invented; sentences say what moved."""

from __future__ import annotations

import numpy as np
import pandas as pd

from auto_ontology.server.predict import insights


def test_correlation_is_none_when_a_side_does_not_vary() -> None:
    assert (
        insights._corr(np.array([1.0, 1.0, 1.0, 1.0]), np.array([1.0, 2.0, 3.0, 4.0]))
        is None
    )
    assert insights._corr(np.array([1.0, 2.0]), np.array([2.0, 4.0])) is None
    assert (
        insights._corr(np.array([1.0, 2.0, 3.0, 4.0]), np.array([2.0, 4.0, 6.0, 8.1]))
        > 0.99
    )
    assert (
        insights._corr(
            np.array([1.0, 2.0, np.nan, 4.0]), np.array([4.0, 3.0, 9.0, 1.0])
        )
        < -0.9
    )


def test_a_driver_that_stays_put_is_explained_as_such() -> None:
    when = pd.Timestamp("2027-04-01")
    same = insights._driver_why(
        "Downtime", 44132.0, 44132.0, when, "last value", 104.0, " litres/day"
    )
    assert (
        "stay at 44,132 until Apr 2027" in same
        and "raises the forecast by 104 litres/day" in same
    )
    moved = insights._driver_why(
        "Brent", 80.0, 72.5, when, "same month last year", -30.0, ""
    )
    assert (
        "from 80.0 now to 72.5 in Apr 2027" in moved
        and "lowers the forecast by 30.0." in moved
    )
