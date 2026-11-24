"""Placement and the publish job (Predictive Admin V3, slice 5).

Placement registry: a forecast widget can go to the coarse places it always could (Home, the Forecasts page, Budgeting
& FP&A …) or to a concrete **module → dashboard → Forecast row**. The rows are read from the organisation's own
dashboard catalog for the person publishing (`packs.dashboards.catalog`): a destination the catalog does not hold is
refused, never stored as free text.

The publish job records each step of putting a forecast live, in order, and stops at the first that fails:

1. authorised deployment — the prediction has an active deployment (a version people authorised);
2. official run — the newest official run is of exactly that version (never a superseded version's run);
3. widget published — the widget is created, or an identical published one is reused (idempotent), with the place;
4. placement verified — the widget is read back for that place as a viewer would get it, with that run.

A failed step leaves the job **needs attention** with the reason and a retry; it is never shown as live. The
specification's "warehouse published" and "semantic refresh" steps do not exist in this platform (widgets read the
official run directly); the job lists them as not applicable rather than claiming them.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import store

LEGACY = {
    "home": "Home",
    "dashboards": "Dashboards (all)",
    "forecasts": "Forecasts page",
    "planning.forecast": "Budgeting & FP&A → Forecasting",
    "cockpit": "AI Cockpit",
    "workspace.forecast_cycle": "Forecast cycle workspace",
}
SLOT = "forecast-row"

DDL = """
CREATE TABLE IF NOT EXISTS pi_publish_job (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, spec_id bigint NOT NULL REFERENCES pi_spec(id),
    widget_id bigint, request jsonb NOT NULL, idem_key text NOT NULL, status text NOT NULL, steps jsonb NOT NULL,
    error text, created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(), UNIQUE (tenant_id, idem_key));
"""
_ready = False


def ensure() -> None:
    global _ready
    if not _ready:
        store.q(DDL)
        _ready = True


def _name(user_id: str) -> str:
    """A person's name for the job's lines, never their id or e-mail."""
    acc = next((a for a in tenancy._accounts() if a["id"] == user_id), None)
    return (
        tenancy.display_name(acc.get("name"), acc.get("email"))
        if acc
        else "a person no longer in the organisation"
    )


def slot_id(dashboard_id: str) -> str:
    return f"dashboard:{dashboard_id}/{SLOT}"


def registry(tenant: tenancy.Tenant, uid: str) -> list[dict[str, Any]]:
    """Every place a forecast can go for this person: the coarse places, then each dashboard of the organisation they
    can see, by module, with its Forecast row."""
    from auto_ontology.server.packs import dashboards

    cat = dashboards.catalog(tenant, uid)
    titles = {m["id"]: m.get("title") or m["id"] for m in cat.get("modules", [])}
    out = [{"id": k, "kind": "page", "label": v} for k, v in LEGACY.items()]
    for d in cat.get("dashboards", []):
        mod = d.get("module") or ""
        out.append(
            {
                "id": slot_id(d["id"]),
                "kind": "dashboard_row",
                "module": mod,
                "module_title": titles.get(mod, mod or "Dashboards"),
                "dashboard_id": d["id"],
                "dashboard_title": d["title"],
                "slot": SLOT,
                "label": f"{titles.get(mod, mod or 'Dashboards')} → {d['title']} → Forecast row",
            }
        )
    return out


def validate(tenant: tenancy.Tenant, uid: str, placements: list[str]) -> list[str]:
    """The placements, each one the registry holds for this person; anything else is refused (422)."""
    known = {r["id"] for r in registry(tenant, uid)}
    bad = [p for p in placements if p not in known]
    if bad:
        raise HTTPException(
            422, f"Not a place in your organisation's dashboards: {', '.join(bad)}."
        )
    if not placements:
        raise HTTPException(422, "Choose at least one place.")
    return list(dict.fromkeys(placements))


def _key(tenant_id: str, req: dict[str, Any]) -> str:
    body = json.dumps(
        {
            k: req[k]
            for k in ("spec_id", "kind", "title", "horizon", "placements", "audience")
        },
        sort_keys=True,
    )
    return hashlib.sha256(f"{tenant_id}:{body}".encode()).hexdigest()[:32]


def _step(name: str, label: str, state: str, detail: str) -> dict[str, Any]:
    return {"step": name, "label": label, "state": state, "detail": detail}


NOT_HERE = [
    _step(
        "warehouse",
        "Warehouse published",
        "not_applicable",
        "Widgets read the official run directly; there is no warehouse copy to publish.",
    ),
    _step(
        "semantic",
        "Semantic refresh",
        "not_applicable",
        "There is no semantic layer to refresh for a forecast widget.",
    ),
]


def run(
    tenant: tenancy.Tenant, uid: str, req: dict[str, Any], job_id: int | None = None
) -> dict[str, Any]:
    """Run (or re-run) the publish job for a request; returns the job row. Every step is re-checked on a retry."""
    from . import insights

    ensure()
    insights._ensure()
    tid, spec_id = tenant.tenant_id, int(req["spec_id"])
    key = _key(tid, req)
    if job_id is None:
        old = store.q(
            "SELECT * FROM pi_publish_job WHERE tenant_id=%s AND idem_key=%s",
            (tid, key),
            one=True,
        )
        still = (
            old
            and old["widget_id"]
            and store.q(
                "SELECT 1 FROM pi_widget WHERE id=%s AND tenant_id=%s AND status='published'",
                (old["widget_id"], tid),
                one=True,
            )
        )
        if old and old["status"] == "live" and still:
            return old  # the same publication is live and its widget still shown: nothing is done twice
        job_id = old["id"] if old else None
    steps: list[dict[str, Any]] = []
    widget_id = None
    error = None

    def fail(name: str, label: str, detail: str) -> None:
        nonlocal error
        error = detail
        steps.append(_step(name, label, "failed", detail))

    dep = store.q(
        """SELECT d.id, d.model_version_id, d.authorized_by, d.at, mv.version_label FROM pi_deployment d
                     JOIN pi_model_version mv ON mv.id = d.model_version_id
                     WHERE d.spec_id=%s AND d.tenant_id=%s AND d.status='active' ORDER BY d.at DESC LIMIT 1""",
        (spec_id, tid),
        one=True,
    )
    if not dep:
        fail(
            "deployment",
            "Authorised deployment",
            "No version of this prediction is authorised for production.",
        )
    else:
        steps.append(
            _step(
                "deployment",
                "Authorised deployment",
                "done",
                f"{dep['version_label']} authorised by {_name(dep['authorized_by'])}.",
            )
        )
        run_ = store.q(
            """SELECT id, model_version_id, prediction_as_of FROM pi_forecast_run
                          WHERE spec_id=%s AND tenant_id=%s AND official ORDER BY created_at DESC LIMIT 1""",
            (spec_id, tid),
            one=True,
        )
        if not run_:
            fail(
                "official_run",
                "Official forecast run",
                "The authorised version has no official run yet.",
            )
        elif run_["model_version_id"] != dep["model_version_id"]:
            fail(
                "official_run",
                "Official forecast run",
                f"The newest official run (#{run_['id']}) is of another version than the authorised "
                f"{dep['version_label']}: run the authorised version first.",
            )
        else:
            steps.append(
                _step(
                    "official_run",
                    "Official forecast run",
                    "done",
                    f"Run #{run_['id']} of {dep['version_label']}, as of {run_['prediction_as_of']}.",
                )
            )
            steps += NOT_HERE
            same = store.q(
                """SELECT * FROM pi_widget WHERE tenant_id=%s AND spec_id=%s AND kind=%s AND horizon=%s
                              AND audience=%s AND title=%s AND status='published' ORDER BY id DESC LIMIT 1""",
                (
                    tid,
                    spec_id,
                    req["kind"],
                    req["horizon"],
                    req["audience"],
                    req["title"],
                ),
                one=True,
            )
            if same:
                places = list(
                    dict.fromkeys([*(same["placements"] or []), *req["placements"]])
                )
                if places != same["placements"]:
                    store.q(
                        "UPDATE pi_widget SET placements=%s WHERE id=%s",
                        (store.j(places), same["id"]),
                    )
                widget_id = same["id"]
                steps.append(
                    _step(
                        "widget",
                        "Widget published",
                        "done",
                        f"Widget #{widget_id} reused; its places updated.",
                    )
                )
            else:
                w = store.q(
                    """INSERT INTO pi_widget (tenant_id, spec_id, kind, title, horizon, placements, audience, reason,
                                                     created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                    (
                        tid,
                        spec_id,
                        req["kind"],
                        req["title"],
                        req["horizon"],
                        store.j(req["placements"]),
                        req["audience"],
                        req["reason"],
                        uid,
                    ),
                    one=True,
                )
                widget_id = w["id"]
                store.audit(
                    tid,
                    uid,
                    "widget_published",
                    "widget",
                    widget_id,
                    {
                        "spec": spec_id,
                        "kind": req["kind"],
                        "placements": req["placements"],
                        "reason": req["reason"],
                    },
                )
                steps.append(
                    _step(
                        "widget",
                        "Widget published",
                        "done",
                        f"Widget #{widget_id} published.",
                    )
                )
            missing = []
            for place in req["placements"]:
                got = insights.widgets(tenant, uid, place)
                hit = next((x for x in got if x["id"] == widget_id), None)
                if not hit or hit["data"].get("run_id") != run_["id"]:
                    missing.append(place)
            if missing:
                fail(
                    "placement",
                    "Placement verified",
                    f"Not read back with run #{run_['id']} at: {', '.join(missing)}.",
                )
            else:
                steps.append(
                    _step(
                        "placement",
                        "Placement verified",
                        "done",
                        f"Read back at {len(req['placements'])} place(s) with run #{run_['id']}.",
                    )
                )
    status = "needs_attention" if error else "live"
    if job_id:
        job = store.q(
            """UPDATE pi_publish_job SET status=%s, steps=%s, error=%s, widget_id=%s, updated_at=now()
                         WHERE id=%s AND tenant_id=%s RETURNING *""",
            (status, store.j(steps), error, widget_id, job_id, tid),
            one=True,
        )
    else:
        job = store.q(
            """INSERT INTO pi_publish_job (tenant_id, spec_id, widget_id, request, idem_key, status, steps, error,
                                                    created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
            (
                tid,
                spec_id,
                widget_id,
                store.j(req),
                key,
                status,
                store.j(steps),
                error,
                uid,
            ),
            one=True,
        )
    store.audit(
        tid,
        uid,
        "publish_job",
        "publish_job",
        job["id"],
        {"status": status, "error": error},
    )
    return job


def retry(tenant: tenancy.Tenant, uid: str, job_id: int) -> dict[str, Any]:
    ensure()
    job = store.q(
        "SELECT * FROM pi_publish_job WHERE id=%s AND tenant_id=%s",
        (job_id, tenant.tenant_id),
        one=True,
    )
    if not job:
        raise HTTPException(404, "No such publish job in your organisation.")
    return run(tenant, uid, job["request"], job_id)


def jobs(tenant: tenancy.Tenant, spec_id: int | None) -> list[dict[str, Any]]:
    ensure()
    return store.q(
        """SELECT * FROM pi_publish_job WHERE tenant_id=%s AND (%s::bigint IS NULL OR spec_id=%s)
                      ORDER BY id DESC LIMIT 20""",
        (tenant.tenant_id, spec_id, spec_id),
    )
