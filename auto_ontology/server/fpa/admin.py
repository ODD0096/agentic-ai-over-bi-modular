"""Switching Budgeting & FP&A on or off for an organisation (spec v2.0 B4, J1, J3; SEC-02).

Enable runs the checks first and switches on only when the required ones pass: the module manifest loads, the
organisation's data binding exists and every contract entity can be read, the opening balance sheets balance, the
engine runs on the working forecast with all its tie-outs, the treasury policies are set, and the peer fixtures are
present when peer benchmarking is on. A failed required check leaves the module off with a clear "Needs setup" list —
never made-up figures. Every switch is a new ``fpa_module_state`` version with the person, the reason, the checks and
the version it can roll back to. Disabling closes the module's routes, tools and agent reads for this organisation
only; its plans, decisions, snapshots and logs are kept.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy
from auto_ontology.server.work import permissions

from . import data, model, peers, scope as sc, settings, store

MODULE = "budgeting_fpa"


def _err(status: int, code: str, message: str, **extra: Any) -> HTTPException:
    return HTTPException(status, {"code": code, "message": message, **extra})


def checks(tenant_id: str) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def add(cid: str, label: str, ok: bool, detail: str, required: bool = True) -> None:
        out.append({"id": cid, "label": label, "ok": bool(ok), "detail": detail, "required": required})

    try:
        from modules._platform import registry  # noqa: PLC0415

        m = registry.get(MODULE)
        add("manifest", "Module manifest loads", m is not None, f"{m.title} with {len(m.processes())} workspace templates"
            if m else "modules/budgeting_fpa is missing")
    except Exception as exc:  # noqa: BLE001
        add("manifest", "Module manifest loads", False, str(exc)[:200])
        return out
    rd = data.readiness(tenant_id)
    bad = [r for r in rd if not r["ok"]]
    add("binding", "Data binding maps every contract entity", not bad,
        "All entities readable" if not bad else "; ".join(f"{r['entity']}: {r.get('detail') or 'no rows'}" for r in bad[:5]))
    if bad:
        return out
    try:
        cut = data.cutoff(tenant_id)
        unbal = []
        for e in data.hierarchy(tenant_id)["entities"]:
            a = sum(float(r["balance"]) for r in data.read(tenant_id, "bs_balance") if r["period"] == cut and
                    r["entity_id"] == e and r["line"] in data.ASSETS)
            le = sum(float(r["balance"]) for r in data.read(tenant_id, "bs_balance") if r["period"] == cut and
                     r["entity_id"] == e and r["line"] not in data.ASSETS)
            if abs(a - le) > 0.01:
                unbal.append(e)
        add("opening_bs", "Opening balance sheets balance at the cutoff", not unbal,
            f"Cutoff {cut}" + (f"; not balancing: {', '.join(unbal)}" if unbal else ""))
    except data.NeedsSetup as exc:
        add("opening_bs", "Opening balance sheets balance at the cutoff", False, str(exc))
    try:
        model.policies(tenant_id)
        add("policies", "Treasury policies are set", True, "Minimum cash, facility, rates, tax and depreciation set")
    except data.NeedsSetup as exc:
        add("policies", "Treasury policies are set", False, str(exc))
    pid = model.working_plan_id(tenant_id)
    if pid:
        try:
            _, res = model.run(tenant_id, pid)
            add("engine_smoke", "Engine runs with all tie-outs", res.ok,
                ", ".join(f"{c['control_id']} {c['status']}" for c in res.checks))
        except Exception as exc:  # noqa: BLE001 — reported as a failed check
            add("engine_smoke", "Engine runs with all tie-outs", False, str(exc)[:200])
    else:
        add("engine_smoke", "Engine runs with all tie-outs", True, "No forecast version yet: checked when one exists",
            required=False)
    if settings.model(tenant_id).peer_benchmarking.enabled:
        real, _ = peers._load_docs((sc.tenant_of(tenant_id).profile or {}).get("sector") or "")
        add("peers", "Peer filings available for the sector", bool(real),
            f"{len(real)} real issuers" if real else "No reviewed source for this sector yet", required=False)
    b = None
    try:
        from modules._platform import registry  # noqa: PLC0415

        b = registry.get(MODULE).binding(tenant_id)
    except Exception:  # noqa: BLE001
        pass
    add("isolation", "The binding belongs to this organisation", bool(b and b.get("tenant_id") == tenant_id),
        "tenant_id in the binding matches")
    return out


def status(tenant_id: str) -> dict[str, Any]:
    t = sc.tenant_of(tenant_id)
    hist = store.q("SELECT * FROM fpa_module_state WHERE tenant_id=%s ORDER BY version DESC LIMIT 20", (tenant_id,))
    return {"enabled": t.has_module(MODULE), "history": hist, "settings": settings.current(tenant_id),
            "readiness": data.readiness(tenant_id) if _binding(tenant_id) else [],
            "needs_setup": None if _binding(tenant_id) else "No data binding for this organisation."}


def _binding(tenant_id: str) -> bool:
    try:
        from modules._platform import registry  # noqa: PLC0415

        return bool(registry.get(MODULE).binds(tenant_id, "ledger"))
    except Exception:  # noqa: BLE001
        return False


def set_enabled(tenant_id: str, admin: str, on: bool, reason: str) -> dict[str, Any]:
    permissions.need(tenant_id, admin, "fpa:configure", "Only an administrator of this organisation switches modules.")
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise _err(422, "MISSING_INPUT", "Give a reason of at least 10 characters.")
    t = sc.tenant_of(tenant_id)
    res = checks(tenant_id) if on else []
    failed = [c for c in res if c["required"] and not c["ok"]]
    with store.tx() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"fpa_module_state:{tenant_id}",))
        last = cur.execute("SELECT coalesce(max(version), 0) AS v FROM fpa_module_state WHERE tenant_id=%s",
                           (tenant_id,)).fetchone()["v"]
        cur.execute("INSERT INTO fpa_module_state (tenant_id, version, enabled, checks, settings_version, reason, actor, "
                    "rollback_to) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (tenant_id, last + 1, on and not failed, store.j(res), settings.current(tenant_id)["version"],
                     reason if not failed else f"{reason} (refused: needs setup)", admin, last or None))
        store.event(cur, tenant_id, "fpa_module_enabled" if on and not failed else
                    ("fpa_module_enable_refused" if on else "fpa_module_disabled"), actor_type="human", actor_id=admin,
                    correlation_id=f"fpa-module:{last + 1}", reason=reason[:300], origin_service="fpa",
                    payload={"version": last + 1, "failed": [c["id"] for c in failed]})
    if failed:
        raise _err(409, "MISSING_INPUT", "Needs setup: the module stays off until these pass.", checks=res)
    mods = [m for m in (t.modules or ()) if m != MODULE] + ([MODULE] if on else [])
    tenancy.set_setup(tenant_id, admin, mods, None)
    tenancy.invalidate()
    data.clear(tenant_id)
    model.clear(tenant_id)
    return status(tenant_id)
