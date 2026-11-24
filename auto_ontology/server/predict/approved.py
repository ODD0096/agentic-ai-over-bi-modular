"""The approved forecasts of an organisation, read for other modules (owner, 13 Nov 2026: "the forecasts that are
approved must be widgets").

An approved forecast is a row of the ``approved_forecasts`` view: an official run of a model in production (a run with
a deployment). The latest such run per prediction is the prediction's current approved forecast. Nothing here
forecasts, approves or changes a figure: it reads the rows, tenant by tenant, and says which run, model version and
approver they come from. A prediction without an approved run is never returned.
"""

from __future__ import annotations

import logging
from typing import Any

from . import store

logger = logging.getLogger(__name__)


def latest(tenant_id: str, spec_id: int | None = None) -> list[dict[str, Any]]:
    """One row per prediction of this organisation with an approved forecast: its latest approved run."""
    sql = (
        "SELECT DISTINCT ON (spec_id) spec_id, prediction, forecast_run_id, model_version, prediction_as_of, "
        "authorized_by, authorized_at, unit FROM approved_forecasts WHERE tenant_id=%s"
    )
    args: list[Any] = [tenant_id]
    if spec_id is not None:
        sql += " AND spec_id=%s"
        args.append(int(spec_id))
    sql += " ORDER BY spec_id, forecast_run_id DESC"
    return store.q(sql, args)


def safe_latest(tenant_id: str) -> list[dict[str, Any]]:
    """``latest`` for callers that must never fail on it (Home, the widget library): no store, no forecasts."""
    try:
        return latest(tenant_id)
    except Exception as exc:  # noqa: BLE001
        logger.info("approved forecasts unavailable for %s: %s", tenant_id, exc)
        return []


def values(tenant_id: str, run_id: int) -> list[dict[str, Any]]:
    """The approved run's values by month (one entity: the run's first, as the Forecasts page shows it)."""
    rows = store.q(
        "SELECT target_date, entity_type, entity_id, predicted_value, lower_80, upper_80, lower_95, upper_95, unit "
        "FROM approved_forecasts WHERE tenant_id=%s AND forecast_run_id=%s "
        "ORDER BY entity_type, entity_id, target_date",
        (tenant_id, int(run_id)),
    )
    if not rows:
        return []
    first = (rows[0]["entity_type"], rows[0]["entity_id"])
    return [r for r in rows if (r["entity_type"], r["entity_id"]) == first]


def spec_name(tenant_id: str, spec_id: int) -> str | None:
    """The prediction's name, in this organisation only."""
    row = store.q(
        "SELECT name FROM pi_spec WHERE id=%s AND tenant_id=%s",
        (int(spec_id), tenant_id),
        one=True,
    )
    return row["name"] if row else None


def approver_name(user_id: str | None) -> str | None:
    """The approver's name as people know it (the id when no name is on record)."""
    if not user_id:
        return None
    try:
        from auto_ontology.server.packs import custom  # noqa: PLC0415

        return custom._names([user_id]).get(user_id) or user_id  # noqa: SLF001
    except Exception:  # noqa: BLE001 — a name is a courtesy
        return user_id


def card(tenant_id: str, spec_id: int) -> dict[str, Any] | None:
    """A compact view of one prediction's approved forecast: the next month with its 80% band, the last month of
    the run, the unit, the run's as-of date, model version and approver. None when it has no approved forecast."""
    head = latest(tenant_id, spec_id)
    if not head:
        return None
    h = head[0]
    vals = values(tenant_id, h["forecast_run_id"])
    if not vals:
        return None

    def point(r: dict[str, Any]) -> dict[str, Any]:
        return {
            "date": str(r["target_date"])[:10],
            "value": r["predicted_value"],
            "lo80": r["lower_80"],
            "hi80": r["upper_80"],
        }

    return {
        "spec_id": int(h["spec_id"]),
        "name": h["prediction"],
        "unit": vals[0].get("unit") or h.get("unit"),
        "run_id": int(h["forecast_run_id"]),
        "version": h["model_version"],
        "as_of": str(h["prediction_as_of"])[:10],
        "approved_by": approver_name(h.get("authorized_by")),
        "next": point(vals[0]),
        "last": point(vals[-1]),
        "months": len(vals),
        "source": f"approved_forecasts:run {h['forecast_run_id']}",
    }
