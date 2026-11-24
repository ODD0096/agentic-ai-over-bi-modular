"""The organisation's forecast quality policy (Predictive Admin V3, slice 1).

One versioned policy per organisation: every change is a new row in `pi_policy_version` with who, when and why, and
the latest row is the policy. Nothing is edited in place, so the history is the audit. The policy feeds:

  - the screening rule of discovery and the monitoring thresholds (through `store.settings`);
  - the acceptance criteria a new specification starts from (`router.create_spec` copies them into the spec, with the
    policy version). A specification keeps the copy it was made with: a policy change never applies to a prediction
    that was already configured or approved without a new review.

Four keys are new in V3 and are a product proposal, not an industry standard: the train-to-rolling WAPE gap
(overfitting), the rolling-origin WAPE spread (stability) and the top-1 / top-2 attribution shares (dependence on one
or two drivers). They are stored and carried into every new specification now; the checks that measure them come with
the model risk dashboard (slice 2).
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from . import governance, store

# key: (default, minimum, maximum, unit, label). Ranges are hard limits the API enforces for every role; within them an
# administrator decides. Fractions are stored as fractions (0.02 = 2%); "pp" are WAPE percentage points.
# the widest 80% coverage tolerance a new approval may use (owner decision, 23 November 2026)
MAX_COVERAGE_GAP = 0.10
FIELDS: dict[str, tuple[float, float, float, str, str]] = {
    "min_history_periods": (24, 10, 120, "months", "Recommended history"),
    "min_improvement_vs_baseline": (
        0.02,
        0.0,
        0.5,
        "fraction",
        "Baseline improvement",
    ),
    "max_abs_bias": (0.08, 0.005, 0.25, "fraction", "Maximum absolute bias"),
    "max_train_to_rolling_wape_gap_pp": (
        3.0,
        0.5,
        20.0,
        "pp",
        "Overfitting gap",
    ),
    "max_top1_attribution_share_pct": (
        55.0,
        20.0,
        100.0,
        "pct",
        "Max top-1 dependence",
    ),
    "max_top2_attribution_share_pct": (
        80.0,
        30.0,
        100.0,
        "pct",
        "Max top-2 dependence",
    ),
    "max_origin_wape_sd_pp": (
        4.0,
        0.5,
        25.0,
        "pp",
        "Origin stability",
    ),
    "holdout_tolerance": (
        0.10,
        0.0,
        0.5,
        "fraction",
        "Holdout tolerance",
    ),
    "max_coverage_gap": (
        MAX_COVERAGE_GAP,
        0.02,
        MAX_COVERAGE_GAP,
        "fraction",
        "80% interval coverage gap",
    ),
    "drift_psi_warn": (0.10, 0.02, 1.0, "psi", "Drift warning (PSI)"),
    "drift_psi_alert": (0.25, 0.05, 2.0, "psi", "Drift alert (PSI)"),
    "freshness_days": (45, 1, 365, "days", "Data freshness"),
}
INTEGER = {"min_history_periods", "freshness_days"}
# the acceptance criteria a specification copies (the rest are screening and monitoring settings)
ACCEPTANCE_KEYS = (
    "min_improvement_vs_baseline",
    "holdout_tolerance",
    "max_coverage_gap",
    "max_abs_bias",
    "max_train_to_rolling_wape_gap_pp",
    "max_origin_wape_sd_pp",
    "max_top1_attribution_share_pct",
    "max_top2_attribution_share_pct",
)
# which direction is looser: +1 when a higher value lets more models through, -1 when a lower one does
LOOSER = {
    "min_improvement_vs_baseline": -1,
    "holdout_tolerance": 1,
    "max_coverage_gap": 1,
    "max_abs_bias": 1,
    "max_train_to_rolling_wape_gap_pp": 1,
    "max_origin_wape_sd_pp": 1,
    "max_top1_attribution_share_pct": 1,
    "max_top2_attribution_share_pct": 1,
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pi_policy_version (
    tenant_id text NOT NULL, version int NOT NULL, policy jsonb NOT NULL, reason text NOT NULL,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, version));
"""
_ready = False


def ensure() -> None:
    global _ready
    if not _ready:
        store.ensure()
        store.q(SCHEMA)
        _ready = True


def _iso(v: Any) -> str:
    """The store returns timestamps as datetimes or, through its JSON layer, already as text."""
    return v if isinstance(v, str) else v.isoformat()


def defaults() -> dict[str, Any]:
    return {k: v[0] for k, v in FIELDS.items()}


def current(tenant_id: str) -> dict[str, Any]:
    """The policy in force: {version (0 = the product defaults), policy, created_by, created_at, reason}."""
    ensure()
    row = store.q(
        "SELECT * FROM pi_policy_version WHERE tenant_id=%s ORDER BY version DESC LIMIT 1",
        (tenant_id,),
        one=True,
    )
    if not row:
        return {
            "version": 0,
            "policy": defaults(),
            "created_by": None,
            "created_at": None,
            "reason": None,
        }
    return {
        "version": row["version"],
        "policy": {
            **defaults(),
            **row["policy"],
            "max_coverage_gap": min(
                row["policy"].get("max_coverage_gap", MAX_COVERAGE_GAP),
                MAX_COVERAGE_GAP,
            ),
        },
        "created_by": row["created_by"],
        "created_at": _iso(row["created_at"]),
        "reason": row["reason"],
    }


def values(tenant_id: str) -> dict[str, Any]:
    return current(tenant_id)["policy"]


def history(tenant_id: str, limit: int = 20) -> list[dict[str, Any]]:
    ensure()
    rows = store.q(
        "SELECT version, policy, reason, created_by, created_at FROM pi_policy_version WHERE tenant_id=%s "
        "ORDER BY version DESC LIMIT %s",
        (tenant_id, limit),
    )
    return [{**r, "created_at": _iso(r["created_at"])} for r in rows]


def fields() -> list[dict[str, Any]]:
    return [
        {"key": k, "default": d, "min": lo, "max": hi, "unit": u, "label": lbl}
        for k, (d, lo, hi, u, lbl) in FIELDS.items()
    ]


def validate(policy: dict[str, Any]) -> dict[str, Any]:
    """Every value present, numeric, in range and consistent; returns the normalised policy or raises 422."""
    unknown = set(policy) - set(FIELDS)
    if unknown:
        raise HTTPException(422, f"Unknown policy keys: {', '.join(sorted(unknown))}.")
    out: dict[str, Any] = {}
    for k, (_, lo, hi, unit, label) in FIELDS.items():
        if k not in policy:
            raise HTTPException(422, f"{label} is missing.")
        v = policy[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise HTTPException(422, f"{label} must be a number.")
        if k in INTEGER and float(v) != int(v):
            raise HTTPException(422, f"{label} must be a whole number of {unit}.")
        if not lo <= v <= hi:
            raise HTTPException(422, f"{label} must be between {lo} and {hi} ({unit}).")
        out[k] = int(v) if k in INTEGER else float(v)
    if out["max_top1_attribution_share_pct"] > out["max_top2_attribution_share_pct"]:
        raise HTTPException(
            422,
            "The top-1 driver share cannot be higher than the combined top-2 share.",
        )
    if out["drift_psi_warn"] >= out["drift_psi_alert"]:
        raise HTTPException(
            422, "The drift warning must be lower than the drift alert."
        )
    return out


def save(
    tenant_id: str,
    actor: str,
    policy: dict[str, Any],
    reason: str,
    expected_version: int,
) -> dict[str, Any]:
    """An administrator saves a new policy version, with a reason. `expected_version` is the version the editor
    started from: if someone saved in between, the save is refused (409) instead of silently overwriting."""
    ensure()
    governance.need(
        tenant_id,
        actor,
        "admin",
        why="Only an administrator can change the forecast quality policy.",
    )
    reason = (reason or "").strip()
    if len(reason) < 8:
        raise HTTPException(422, "Give a reason of at least 8 characters.")
    clean = validate(policy)
    cur = current(tenant_id)
    if expected_version != cur["version"]:
        raise HTTPException(
            409,
            f"The policy changed since you opened it (now version {cur['version']}). Reload and try again.",
        )
    changed = {
        k: {"from": cur["policy"].get(k), "to": v}
        for k, v in clean.items()
        if cur["policy"].get(k) != v
    }
    if not changed:
        raise HTTPException(422, "Nothing changed.")
    version = cur["version"] + 1
    try:
        store.q(
            "INSERT INTO pi_policy_version (tenant_id, version, policy, reason, created_by) VALUES (%s,%s,%s,%s,%s)",
            (tenant_id, version, store.j(clean), reason, actor),
        )
    except (
        Exception
    ) as exc:  # the primary key catches two saves of the same version at once
        raise HTTPException(
            409,
            "Someone else saved the policy at the same moment. Reload and try again.",
        ) from exc
    store.audit(
        tenant_id,
        actor,
        "policy_changed",
        "policy",
        version,
        {"changed": changed, "reason": reason},
    )
    return current(tenant_id)


def acceptance_for(
    tenant_id: str, actor: str, requested: dict[str, Any], deviation_reason: str | None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The acceptance criteria a new specification is made with: the policy's, or the requested ones where they differ.
    A stricter value is always allowed; a looser one needs an administrator and a reason, and is recorded.
    Returns (acceptance, provenance)."""
    cur = current(tenant_id)
    pol = cur["policy"]
    acc = {k: pol[k] for k in ACCEPTANCE_KEYS}
    looser: dict[str, dict[str, Any]] = {}
    for k, v in requested.items():
        if v is None or k not in acc:
            continue
        lo, hi = FIELDS[k][1], FIELDS[k][2]
        if not lo <= v <= hi:
            raise HTTPException(422, f"{FIELDS[k][4]} must be between {lo} and {hi}.")
        if (v - pol[k]) * LOOSER[k] > 0:
            looser[k] = {"policy": pol[k], "requested": v}
        acc[k] = v
    if looser:
        governance.need(
            tenant_id,
            actor,
            "admin",
            why="Only an administrator can configure looser criteria than the policy.",
        )
        if not (deviation_reason and len(deviation_reason.strip()) >= 8):
            raise HTTPException(
                422,
                "These criteria are looser than the organisation's policy: give a reason of at least 8 characters.",
            )
    prov = {
        "policy_version": cur["version"],
        "looser_than_policy": looser,
        **({"deviation_reason": deviation_reason.strip()} if looser else {}),
    }
    return acc, prov
