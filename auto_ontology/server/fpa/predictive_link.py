"""Which predictive run a business forecast is built on (M6 FF-FF-07, TS-P1-06).

A forecast plan version names the official Predictive run it used — run, specification, model version, data as-of and
which plan driver it feeds — or a named person declares that this version is built without a predictive input. The W02
model-policy control (G2) passes only on that link for *this* plan, never because some official run exists somewhere.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from auto_ontology.server.work import permissions

from . import store

DDL = """
CREATE TABLE IF NOT EXISTS fpa_plan_predictive_link (
    tenant_id text NOT NULL, plan_id text NOT NULL, kind text NOT NULL CHECK (kind IN ('run', 'manual')),
    forecast_run_id bigint, spec_id bigint, model_version_id bigint, data_asof date, driver_id text,
    actor text NOT NULL, reason text NOT NULL, at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, plan_id));
"""
_ready = False


def _ensure() -> None:
    global _ready
    if not _ready:
        store.ensure()
        with store.tx() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtext('fpa_plan_predictive_link_ddl'))")
            cur.execute(DDL)
        _ready = True


def _bad(status: int, message: str) -> HTTPException:
    return HTTPException(status, {"code": "MISSING_INPUT" if status in (404, 409, 422) else "ACCESS_DENIED",
                                  "message": message})


def _name(tenant_id: str, uid: str) -> str:
    """A person as people know them, never their id on a screen."""
    try:
        from auto_ontology.server.work import items  # noqa: PLC0415

        return (items.people(tenant_id).get(uid) or {}).get("name") or "a person of the organisation"
    except Exception:  # noqa: BLE001
        return "a person of the organisation"


def link_of(tenant_id: str, plan_id: str) -> dict[str, Any] | None:
    _ensure()
    row = store.q("SELECT * FROM fpa_plan_predictive_link WHERE tenant_id=%s AND plan_id=%s", (tenant_id, plan_id),
                  one=True)
    return {**row, "actor_name": _name(tenant_id, row["actor"])} if row else None


def _run(tenant_id: str, run_id: int) -> dict[str, Any] | None:
    from auto_ontology.server.predict import store as ps  # noqa: PLC0415

    return ps.q("SELECT r.id, r.spec_id, r.model_version_id, r.prediction_as_of, r.official, s.name AS spec_name, "
                "mv.version_label FROM pi_forecast_run r JOIN pi_spec s ON s.id=r.spec_id "
                "JOIN pi_model_version mv ON mv.id=r.model_version_id WHERE r.id=%s AND r.tenant_id=%s",
                (run_id, tenant_id), one=True)


def _write(tenant_id: str, actor: str, plan_id: str, reason: str, **row: Any) -> dict[str, Any]:
    permissions.need(tenant_id, actor, "fpa:plan:edit", "Only the FP&A team links a forecast to its inputs.")
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise _bad(422, "Give a reason of at least 10 characters.")
    plan = store.q("SELECT status FROM fpa_plan WHERE tenant_id=%s AND id=%s AND kind='forecast'", (tenant_id, plan_id),
                   one=True)
    if not plan:
        raise _bad(404, "No such forecast version.")
    if plan["status"] != "draft":
        raise _bad(409, "Only a draft forecast is linked: a released version keeps the input it was released with.")
    _ensure()
    cols = ("kind", "forecast_run_id", "spec_id", "model_version_id", "data_asof", "driver_id")
    with store.tx() as cur:
        cur.execute(f"""INSERT INTO fpa_plan_predictive_link (tenant_id, plan_id, {', '.join(cols)}, actor, reason)
                        VALUES (%s,%s,{', '.join(['%s'] * len(cols))},%s,%s) ON CONFLICT (tenant_id, plan_id) DO UPDATE SET
                        {', '.join(f'{c}=excluded.{c}' for c in cols)}, actor=excluded.actor, reason=excluded.reason,
                        at=now()""", (tenant_id, plan_id, *[row.get(c) for c in cols], actor, reason))
        store.event(cur, tenant_id, "fpa_plan_predictive_linked", actor_type="human", actor_id=actor,
                    correlation_id=f"fpa-plan:{plan_id}", reason=reason[:300], origin_service="fpa",
                    payload={k: (str(v) if v is not None else None) for k, v in row.items()})
    return link_of(tenant_id, plan_id) or {}


def link_run(tenant_id: str, actor: str, plan_id: str, run_id: int, driver_id: str, reason: str) -> dict[str, Any]:
    r = _run(tenant_id, run_id)
    if not r or not r["official"]:
        raise _bad(422, "Only an official run of a model approved for production can feed a business forecast.")
    return _write(tenant_id, actor, plan_id, reason, kind="run", forecast_run_id=r["id"], spec_id=r["spec_id"],
                  model_version_id=r["model_version_id"], data_asof=r["prediction_as_of"], driver_id=driver_id)


def declare_manual(tenant_id: str, actor: str, plan_id: str, reason: str) -> dict[str, Any]:
    return _write(tenant_id, actor, plan_id, reason, kind="manual")


def check(tenant_id: str, plan_id: str | None) -> tuple[bool, str, str]:
    """(ok, code, detail) for the W02 model-policy control on this plan version."""
    lk = link_of(tenant_id, plan_id) if plan_id else None
    if not lk:
        return False, "no_predictive_link", ("This forecast version names no predictive run and is not declared as "
                                             "built without one: link the official run it uses, or declare it.")
    if lk["kind"] == "manual":
        return True, "declared_manual", f"Built without a predictive input, declared by {lk['actor_name']}: {lk['reason']}"
    r = _run(tenant_id, lk["forecast_run_id"])
    if not r or not r["official"] or r["model_version_id"] != lk["model_version_id"]:
        return False, "linked_run_not_official", f"The linked run {lk['forecast_run_id']} is no longer an official run."
    return True, "official_run_linked", (f"Official run {r['id']} of {r['spec_name']} ({r['version_label']}), data to "
                                         f"{r['prediction_as_of']}, feeds driver {lk['driver_id']}.")
