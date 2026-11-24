"""Monte Carlo (M05-F03, FIN-08): seeded replay, seed-to-seed tolerance, copula correlations, refused matrices.

Timing (documented by ``test_500_iterations_timing``): 500 iterations on the two-entity, 12-month fixture take
about 0.5 s in the auto-ontology:latest image (one engine run per iteration); the test only fails above 30 s.
"""

from __future__ import annotations

import time

import pytest

from modules.budgeting_fpa.engine.montecarlo import correlation_factor, monte_carlo
from modules.budgeting_fpa.engine.statements import EngineInputError
from modules.budgeting_fpa.engine.tests import make_input

DISTS = {
    "price": {"kind": "normal", "mean": 0.0, "std": 4.0, "applies": "pct_change", "period_from": "2027-01"},
    "dso_days": {"kind": "triangular", "low": -5.0, "mode": 0.0, "high": 15.0, "applies": "pct_change"},
    "other_opex": {"kind": "uniform", "low": -5.0, "high": 10.0, "applies": "pct_change"},
}
CORR = {"drivers": ["price", "dso_days", "other_opex"],
        "matrix": [[1.0, -0.3, 0.2], [-0.3, 1.0, 0.0], [0.2, 0.0, 1.0]]}


def test_FIN08_same_seed_and_config_give_identical_results() -> None:
    first = monte_carlo(make_input(), DISTS, CORR, iterations=300, seed=20261112)
    second = monte_carlo(make_input(), DISTS, CORR, iterations=300, seed=20261112)
    assert first == second
    assert first["seed"] == 20261112 and first["iterations"] == 300 and first["rng"] == "numpy PCG64"
    assert first["config"]["corr_factor"] == "cholesky" and first["config"]["corr_order"] == CORR["drivers"]
    assert first["is_official"] is False
    stats = first["kpis"]["ebitda_fy"]
    assert stats["p5"] <= stats["p50"] <= stats["p95"]
    assert stats["sem"] == pytest.approx(stats["std"] / 300 ** 0.5)
    running = first["convergence"]["running_mean"]["ebitda_fy"]
    assert [c["n"] for c in running] == [50, 100, 250, 300]
    assert running[-1]["mean"] == pytest.approx(stats["mean"])


def test_FIN08_different_seeds_differ_but_agree_within_tolerance() -> None:
    a = monte_carlo(make_input(), DISTS, CORR, iterations=2000, seed=1)
    b = monte_carlo(make_input(), DISTS, CORR, iterations=2000, seed=2)
    assert a["result_hash"] != b["result_hash"]
    for kpi in ("ebitda_fy", "closing_cash_end", "net_profit_fy"):
        sa, sb = a["kpis"][kpi], b["kpis"][kpi]
        assert sa["p50"] != sb["p50"]
        # medians of two independent 2,000-draw runs agree within a few standard errors
        assert abs(sa["p50"] - sb["p50"]) <= 5 * max(sa["sem"], sb["sem"]) * 1.25, kpi
        assert abs(sa["mean"] - sb["mean"]) <= 5 * max(sa["sem"], sb["sem"]), kpi


def test_correlation_matrices_are_validated() -> None:
    names = ["price", "dso_days", "other_opex"]
    with pytest.raises(EngineInputError, match="positive semi-definite"):
        correlation_factor([[1.0, 0.9, -0.9], [0.9, 1.0, 0.9], [-0.9, 0.9, 1.0]], names)
    with pytest.raises(EngineInputError, match="symmetric"):
        correlation_factor([[1.0, 0.5, 0.0], [0.4, 1.0, 0.0], [0.0, 0.0, 1.0]], names)
    with pytest.raises(EngineInputError, match="diagonal"):
        correlation_factor([[0.9, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], names)
    with pytest.raises(EngineInputError, match="positive semi-definite"):
        monte_carlo(make_input(), DISTS, {"drivers": names,
                                          "matrix": [[1.0, 0.9, -0.9], [0.9, 1.0, 0.9], [-0.9, 0.9, 1.0]]},
                    iterations=10, seed=1)
    factor, method = correlation_factor([[1.0, 1.0], [1.0, 1.0]], ["price", "volume"])
    assert method == "eigen (singular PSD)"
    assert (factor @ factor.T).ravel().tolist() == pytest.approx([1.0, 1.0, 1.0, 1.0])


def test_correlation_changes_the_spread() -> None:
    dists = {"price": {"kind": "normal", "mean": 0.0, "std": 5.0}, "volume": {"kind": "normal", "mean": 0.0,
                                                                                 "std": 5.0}}
    together = monte_carlo(make_input(), dists, [[1.0, 0.9], [0.9, 1.0]], iterations=400, seed=5,
                           kpis=("revenue_fy",))
    opposed = monte_carlo(make_input(), dists, [[1.0, -0.9], [-0.9, 1.0]], iterations=400, seed=5,
                          kpis=("revenue_fy",))
    assert together["kpis"]["revenue_fy"]["std"] > 2 * opposed["kpis"]["revenue_fy"]["std"]


def test_cash_floor_breach_probability() -> None:
    tight = make_input(cash_floor=250_000.0, facility_limit=0.0)
    out = monte_carlo(tight, {"dso_days": {"kind": "uniform", "low": 0.0, "high": 40.0, "applies": "pct_change"}},
                      iterations=200, seed=3)
    assert 0.0 < out["prob_cash_floor_breach"] < 1.0
    assert out["breach_count"] == round(out["prob_cash_floor_breach"] * 200)
    calm = monte_carlo(make_input(), {"price": {"kind": "uniform", "low": -1.0, "high": 1.0}}, iterations=50, seed=3)
    assert calm["prob_cash_floor_breach"] == 0.0


def test_inputs_are_bounded() -> None:
    with pytest.raises(EngineInputError, match="iterations"):
        monte_carlo(make_input(), DISTS, iterations=20_001, seed=1)
    with pytest.raises(EngineInputError, match="seed"):
        monte_carlo(make_input(), DISTS, iterations=10, seed=-1)
    with pytest.raises(EngineInputError, match="kind"):
        monte_carlo(make_input(), {"price": {"kind": "lognormal"}}, iterations=10, seed=1)
    with pytest.raises(EngineInputError, match="mode"):
        monte_carlo(make_input(), {"price": {"kind": "triangular", "low": 1, "mode": 5, "high": 3}},
                    iterations=10, seed=1)
    absolute = monte_carlo(make_input(), {"dso_days": {"kind": "uniform", "low": 40.0, "high": 50.0,
                                                       "applies": "abs_value", "entity_id": "E2"}},
                           iterations=20, seed=9)
    assert absolute["config"]["dists"]["dso_days"]["applies"] == "abs_value"


def test_500_iterations_timing() -> None:
    started = time.perf_counter()
    out = monte_carlo(make_input(), DISTS, CORR, iterations=500, seed=11)
    elapsed = time.perf_counter() - started
    print(f"monte carlo: 500 iterations, 2 entities x 12 months: {elapsed:.2f} s")
    assert out["iterations"] == 500
    assert elapsed < 30.0
