"""Acceptance 9: the baseline passes DQ; each named injection gives predictable exceptions and is reversible."""

import pytest

from data_demo.nerava.pipeline import inject
from data_demo.nerava.pipeline.validate import injection_expectations


def test_baseline_clean(pipeline):
    s = pipeline["report"]["summary"]
    assert s["errors"] == 0 and s["warnings"] == 0 and s["failed"] == 0, pipeline["report"]["rules"]
    assert s["rules"] > 250


@pytest.mark.parametrize("case", sorted(injection_expectations()))
def test_injection_is_predictable_and_reversible(params, pipeline, case):
    r = inject.apply(params, case)
    assert r["matches_expectation"], r
    back = inject.revert(params, case)
    assert back["baseline_clean"], back
