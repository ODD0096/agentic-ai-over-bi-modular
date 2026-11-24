"""Seeded Monte Carlo simulation over driver distributions with a Gaussian copula for correlations.

DESIGN §5.3, spec L2 C02 (M05-F03), FIN-08. Rules it keeps:

- Reproducible: numpy ``Generator(PCG64(seed))`` draws all samples up front; the same seed, configuration and
  input give identical numbers and the same ``result_hash``. Nothing depends on wall-clock time.
- Correlations through a Gaussian copula: ``z = e @ L.T`` with ``L`` the Cholesky factor of the correlation matrix.
  An asymmetric matrix, a diagonal other than 1, entries outside [-1, 1] or a matrix that is not positive
  semi-definite is refused. A singular but positive semi-definite matrix (e.g. a correlation of exactly 1) is
  factored by eigen-decomposition instead, and the result says so.
- Each iteration is a full engine run of the base input with the sampled values applied as scenario deltas, so
  every simulated figure ties out like any other run; percentiles are reported only for a real simulation.
- Iterations are bounded (1..20000). Each iteration costs one engine run (~2 ms on a two-entity, 12-month model).

``dists``: ``{driver_id: {"kind": "normal", "mean": m, "std": s} | {"kind": "triangular", "low", "mode", "high"}
| {"kind": "uniform", "low", "high"}, plus "applies": "pct_change" (sample = percent change of the base values)
| "abs_value" (sample = the driver's new value), optional "period_from" and "entity_id"}``.
``corr``: None (independent), ``{"drivers": [...], "matrix": [[...]]}``, or a bare matrix in the order of ``dists``.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from scipy.special import ndtr

from .scenario import Delta, apply_deltas, driver_entities
from .statements import ENGINE_VERSION, KPI_NAMES, EngineInputError, ModelInput, hash_obj, input_hash, run

MAX_ITERATIONS = 20_000
DEFAULT_KPIS = ("ebitda_fy", "closing_cash_end", "net_profit_fy")
CHECKPOINTS = (50, 100, 250, 500, 1_000, 2_500, 5_000, 10_000, 20_000)
_KINDS = {"normal": ("mean", "std"), "triangular": ("low", "mode", "high"), "uniform": ("low", "high")}


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise EngineInputError(f"{what} must be a finite number, got {value!r}")
    return float(value)


def _check_dist(driver_id: str, spec: Mapping[str, Any], inp: ModelInput) -> dict[str, Any]:
    kind = spec.get("kind")
    if kind not in _KINDS:
        raise EngineInputError(f"distribution for {driver_id}: kind must be one of {', '.join(_KINDS)}")
    params = {p: _number(spec.get(p), f"distribution for {driver_id}: {p}") for p in _KINDS[kind]}
    if kind == "normal" and params["std"] < 0:
        raise EngineInputError(f"distribution for {driver_id}: std must be >= 0")
    if kind == "uniform" and not params["low"] < params["high"]:
        raise EngineInputError(f"distribution for {driver_id}: low must be < high")
    if kind == "triangular" and not (params["low"] <= params["mode"] <= params["high"] and
                                     params["low"] < params["high"]):
        raise EngineInputError(f"distribution for {driver_id}: needs low <= mode <= high and low < high")
    applies = spec.get("applies", "pct_change")
    if applies not in ("pct_change", "abs_value"):
        raise EngineInputError(f"distribution for {driver_id}: applies must be pct_change or abs_value")
    entity_id = spec.get("entity_id")
    if entity_id is not None:
        inp.entity(entity_id)
    elif not driver_entities(inp, driver_id):
        raise EngineInputError(f"no entity has driver {driver_id}", code="MISSING_INPUT", driver_id=driver_id)
    period_from = spec.get("period_from") or inp.periods[0]
    return {"kind": kind, **params, "applies": applies, "period_from": period_from, "entity_id": entity_id}


def correlation_factor(matrix: Sequence[Sequence[float]], names: Sequence[str]) -> tuple[np.ndarray, str]:
    """The lower-triangular factor of a validated correlation matrix and how it was obtained."""
    m = np.asarray(matrix, dtype=float)
    n = len(names)
    if m.shape != (n, n):
        raise EngineInputError(f"correlation matrix must be {n}x{n} for drivers {list(names)}")
    if not np.all(np.isfinite(m)):
        raise EngineInputError("correlation matrix must be finite")
    if not np.allclose(m, m.T, atol=1e-12, rtol=0.0):
        raise EngineInputError("correlation matrix is not symmetric")
    if not np.allclose(np.diag(m), 1.0, atol=1e-12, rtol=0.0):
        raise EngineInputError("correlation matrix must have 1 on the diagonal")
    if np.any(np.abs(m) > 1.0 + 1e-12):
        raise EngineInputError("correlation entries must lie in [-1, 1]")
    try:
        return np.linalg.cholesky(m), "cholesky"
    except np.linalg.LinAlgError:
        eigenvalues, vectors = np.linalg.eigh(m)
        if eigenvalues.min() < -1e-10:
            raise EngineInputError(
                f"correlation matrix is not positive semi-definite (smallest eigenvalue {eigenvalues.min():.6g})"
            ) from None
        return vectors @ np.diag(np.sqrt(np.clip(eigenvalues, 0.0, None))), "eigen (singular PSD)"


def _corr_matrix(corr: Any, names: list[str]) -> tuple[list[list[float]] | None, list[str]]:
    if corr is None:
        return None, names
    if isinstance(corr, Mapping):
        order = [str(d) for d in corr.get("drivers", [])]
        if sorted(order) != sorted(names):
            raise EngineInputError(f"correlation drivers {order} must match the distributions {names}")
        index = [order.index(n) for n in names]
        matrix = np.asarray(corr.get("matrix"), dtype=float)
        if matrix.shape != (len(order), len(order)):
            raise EngineInputError("correlation matrix size does not match its drivers")
        return matrix[np.ix_(index, index)].tolist(), order
    return [[float(v) for v in row] for row in corr], names


def _marginal(spec: Mapping[str, Any], z: np.ndarray) -> np.ndarray:
    """Map correlated standard normals to the marginal distribution (inverse CDF of the copula uniforms)."""
    if spec["kind"] == "normal":
        return spec["mean"] + spec["std"] * z
    u = ndtr(z)
    low, high = spec["low"], spec["high"]
    if spec["kind"] == "uniform":
        return low + (high - low) * u
    mode = spec["mode"]
    c = (mode - low) / (high - low)
    left = low + np.sqrt(u * (high - low) * (mode - low))
    right = high - np.sqrt((1.0 - u) * (high - low) * (high - mode))
    return np.where(u < c, left, right)


def _stats(values: np.ndarray) -> dict[str, float]:
    n = len(values)
    std = float(np.std(values, ddof=1)) if n > 1 else 0.0
    p5, p50, p95 = (float(v) for v in np.percentile(values, [5, 50, 95], method="linear"))
    mean = float(np.mean(values))
    return {"p5": p5, "p50": p50, "p95": p95, "mean": mean, "std": std, "min": float(values.min()),
            "max": float(values.max()), "sem": std / math.sqrt(n),
            "relative_sem": (std / math.sqrt(n)) / abs(mean) if mean else None}


def monte_carlo(inp: ModelInput, dists: Mapping[str, Mapping[str, Any]], corr: Any = None,
                iterations: int = 1_000, seed: int = 0, kpis: Sequence[str] = DEFAULT_KPIS) -> dict[str, Any]:
    """Simulate the KPIs under the driver distributions and return P5/P50/P95, mean, std, the probability of a
    cash floor breach (any entity below its floor in any forward month), convergence (standard error of the mean
    and the running mean at checkpoints), the echoed seed and configuration, and a result hash."""
    if isinstance(iterations, bool) or not isinstance(iterations, int) or not 1 <= iterations <= MAX_ITERATIONS:
        raise EngineInputError(f"iterations must be an integer in 1..{MAX_ITERATIONS}")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise EngineInputError("seed must be a non-negative integer")
    unknown = [k for k in kpis if k not in KPI_NAMES]
    if unknown or not kpis:
        raise EngineInputError(f"unknown KPIs {unknown}; known: {', '.join(KPI_NAMES)}")
    if not dists:
        raise EngineInputError("at least one distribution is required", code="MISSING_INPUT")
    names = list(dists)
    specs = {d: _check_dist(d, dists[d], inp) for d in names}
    matrix, corr_order = _corr_matrix(corr, names)
    factor, method = (np.eye(len(names)), "independent") if matrix is None else correlation_factor(matrix, names)

    rng = np.random.Generator(np.random.PCG64(seed))
    z = rng.standard_normal((iterations, len(names))) @ factor.T
    samples = {d: _marginal(specs[d], z[:, j]) for j, d in enumerate(names)}

    floors = {e.entity_id: inp.policies.floor_for(e.entity_id) for e in inp.entities}
    values = {k: np.empty(iterations) for k in kpis}
    breaches = np.zeros(iterations, dtype=bool)
    for i in range(iterations):
        deltas = []
        for d in names:
            spec, x = specs[d], float(samples[d][i])
            change = {"pct_change": x} if spec["applies"] == "pct_change" else {"new_value": x}
            deltas.append(Delta(driver_id=d, entity_id=spec["entity_id"], period_from=spec["period_from"],
                                reason="monte carlo", **change))
        result = run(apply_deltas(inp, deltas), compute_hash=False)
        for k in kpis:
            values[k][i] = result.kpi(k)
        breaches[i] = any(result.entities[e]["closing_cash"][p] < floors[e] - 0.01
                          for e in floors for p in result.periods)

    checkpoints = sorted({n for n in CHECKPOINTS if n < iterations} | {iterations})
    stats = {k: _stats(values[k]) for k in kpis}
    running = {k: [{"n": n, "mean": float(np.mean(values[k][:n]))} for n in checkpoints] for k in kpis}
    out = {
        "kind": "monte_carlo", "seed": seed, "iterations": iterations, "rng": "numpy PCG64",
        "config": {"dists": {d: specs[d] for d in names}, "corr": matrix, "corr_order": corr_order,
                   "corr_factor": method, "kpis": list(kpis)},
        "kpis": stats,
        "prob_cash_floor_breach": float(breaches.mean()), "breach_count": int(breaches.sum()),
        "convergence": {"sem": {k: stats[k]["sem"] for k in kpis},
                        "relative_sem": {k: stats[k]["relative_sem"] for k in kpis}, "running_mean": running},
        "base_hash": input_hash(inp), "engine_version": ENGINE_VERSION, "is_official": False,
    }
    out["result_hash"] = hash_obj({k: v for k, v in out.items() if k != "result_hash"})
    return out
