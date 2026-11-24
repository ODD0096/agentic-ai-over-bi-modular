"""Test helpers: plan variants in the throw-away store (never the live one) and a minimal project."""

from __future__ import annotations

import uuid
from typing import Any

from auto_ontology.server.fpa import model
from auto_ontology.server.fpa import store as fstore
from auto_ontology.server.simulation import service

TABLES = (
    ("fpa_driver_value", "driver_id, entity_id, period, value"),
    (
        "fpa_workforce_plan",
        "entity_id, bu_id, department, period, hires, exits, transfers_in, transfers_out, "
        "cost_per_fte_month, benefits_pct, bonus_pct",
    ),
    ("fpa_capex_plan", "entity_id, period, project, amount"),
)


def copy_plan(
    t: str,
    src: str,
    *,
    kind: str = "forecast",
    status: str = "draft",
    min_period: str | None = None,
    drop: tuple[str, str, str] | None = None,
    extend_to_dec: bool = False,
) -> str:
    """A copy of ``src`` in the test store: optionally without the months before ``min_period``, without one
    (driver, entity, period) value, or extended to Dec 2027 by repeating Oct 2027 (synthetic test data only)."""
    pid = f"plan-t-{uuid.uuid4().hex[:8]}"
    with fstore.tx() as cur:
        cur.execute(
            "INSERT INTO fpa_plan (tenant_id, id, kind, fiscal_year, name, status, cutoff, created_by) "
            "SELECT tenant_id, %s, %s, 2027, %s, %s, cutoff, 'test' FROM fpa_plan WHERE tenant_id=%s AND id=%s",
            (pid, kind, f"test copy {pid}", status, t, src),
        )
        for table, cols in TABLES:
            cur.execute(
                f"INSERT INTO {table} (tenant_id, plan_id, {cols}) SELECT tenant_id, %s, {cols} FROM {table} "  # noqa: S608
                "WHERE tenant_id=%s AND plan_id=%s AND period >= %s",
                (pid, t, src, min_period or "0000-00"),
            )
            if extend_to_dec:
                for p in ("2027-11", "2027-12"):
                    sel = cols.replace("period", f"'{p}'")
                    cur.execute(
                        f"INSERT INTO {table} (tenant_id, plan_id, {cols}) SELECT tenant_id, %s, {sel} "  # noqa: S608
                        f"FROM {table} WHERE tenant_id=%s AND plan_id=%s AND period='2027-10'",
                        (pid, t, pid),
                    )
        if drop:
            cur.execute(
                "DELETE FROM fpa_driver_value WHERE tenant_id=%s AND plan_id=%s AND driver_id=%s AND "
                "entity_id=%s AND period=%s",
                (t, pid, *drop),
            )
    model.clear(t)
    service.clear_memo()
    return pid


def set_value(
    t: str, plan: str, driver: str, entity: str, period: str, value: float
) -> None:
    with fstore.tx() as cur:
        cur.execute(
            "UPDATE fpa_driver_value SET value=%s WHERE tenant_id=%s AND plan_id=%s AND driver_id=%s AND "
            "entity_id=%s AND period=%s",
            (value, t, plan, driver, entity, period),
        )
    model.clear(t)
    service.clear_memo()


def project(t: str, owner: str, name: str = "Annual Budget FY2027 (test)") -> str:
    with fstore.tx() as cur:
        r = cur.execute(
            "INSERT INTO work_project (tenant_id, name, owner_id, created_by) VALUES (%s,%s,%s,%s) "
            "RETURNING id",
            (t, name, owner, owner),
        ).fetchone()
    return r["id"]


def key() -> str:
    return f"k-{uuid.uuid4().hex}"


def adj(
    driver: str,
    entity: str | None,
    period: str,
    method: str,
    value: float | None = None,
    **kw: Any,
) -> dict:
    d = {
        "driver_ref": driver,
        "entity_id": entity,
        "period_from": period,
        "method": method,
        "reason": "test",
    }
    if value is not None:
        d["value"] = value
    d.update(kw)
    return d
