"""Organisation policies for Work, versioned (spec §8.2, §9.12, §13): what the agent may do per module, and the
evidence baseline every decision of a module must meet.

A policy only tightens: an evidence baseline adds gates to a decision step on top of the template's own (the higher
``min_verified`` wins), it never removes one; the agent policy can switch automatic preparation off or down to
ASSIST, never past AUTO_PREPARE (DELEGATED_EXECUTION and GOVERNED_AUTONOMY are not offered: no agent executes or
closes a finance step here). Every change is a new version with a reason, kept; decisions record the version applied.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import items, permissions, store

AGENT_MODES = ("OFF", "ASSIST", "AUTO_PREPARE")
KINDS = ("agent", "evidence")
# Without a saved policy (screen audit 20 Nov 2026: the default was "Prepare automatically", the least restrictive):
# ASSIST — the agent prepares only when a person asks, never on its own. A saved choice is never overwritten; one less
# restrictive than this default is flagged in the listing for the administrator to review.
DEFAULT_AGENT_MODE = "ASSIST"
_STRICTNESS = {"OFF": 0, "ASSIST": 1, "AUTO_PREPARE": 2}


def current(tenant_id: str, kind: str, scope_key: str) -> dict[str, Any] | None:
    return store.q("SELECT * FROM work_policy WHERE tenant_id=%s AND kind=%s AND scope_key=%s ORDER BY version DESC LIMIT 1",
                   (tenant_id, kind, scope_key), one=True)


def agent_mode(tenant_id: str, module_id: str | None) -> str:
    p = current(tenant_id, "agent", module_id or "*") or current(tenant_id, "agent", "*")
    return (p or {}).get("config", {}).get("mode", DEFAULT_AGENT_MODE)


def evidence_gates(tenant_id: str, module_id: str | None) -> list[dict[str, Any]]:
    """Extra gates the organisation's evidence baseline puts on every decision of the module."""
    p = current(tenant_id, "evidence", module_id or "*") or current(tenant_id, "evidence", "*")
    if not p:
        return []
    c = p["config"]
    out: list[dict[str, Any]] = []
    if c.get("min_verified"):
        out.append({"name": "evidence_complete", "params": {"min_verified": int(c["min_verified"]),
                                                            "allow_unsupported": not c.get("block_unsupported", True)},
                    "policy": f"evidence:{p['scope_key']}:v{p['version']}"})
    if c.get("block_contradicted", True):
        out.append({"name": "no_contradicted_evidence", "policy": f"evidence:{p['scope_key']}:v{p['version']}"})
    if c.get("max_data_age_days"):
        out.append({"name": "data_fresh", "params": {"max_age_days": int(c["max_data_age_days"])},
                    "policy": f"evidence:{p['scope_key']}:v{p['version']}"})
    if c.get("required_documents"):
        out.append({"name": "required_documents", "params": {"relations": list(c["required_documents"])},
                    "policy": f"evidence:{p['scope_key']}:v{p['version']}"})
    return out


def _check(kind: str, config: dict[str, Any]) -> dict[str, Any]:
    if kind == "agent":
        mode = config.get("mode")
        if mode not in AGENT_MODES:
            raise HTTPException(422, f"The agent mode is one of {', '.join(AGENT_MODES)} (no agent executes or closes a step).")
        return {"mode": mode}
    from . import documents  # noqa: PLC0415

    out: dict[str, Any] = {}
    mv = config.get("min_verified", 0)
    if not isinstance(mv, int) or not 0 <= mv <= 20:
        raise HTTPException(422, "min_verified is a whole number from 0 to 20.")
    out["min_verified"] = mv
    out["block_unsupported"] = bool(config.get("block_unsupported", True))
    out["block_contradicted"] = True  # a baseline never lets contradicting evidence through
    age = config.get("max_data_age_days")
    if age is not None and (not isinstance(age, int) or not 1 <= age <= 400):
        raise HTTPException(422, "max_data_age_days is 1 to 400, or empty.")
    out["max_data_age_days"] = age
    docs = [d for d in config.get("required_documents") or []]
    bad = [d for d in docs if d not in documents.RELATIONS]
    if bad:
        raise HTTPException(422, f"Unknown document relation(s): {', '.join(bad)}.")
    out["required_documents"] = docs
    out["retention_class"] = str(config.get("retention_class") or "finance_decision")[:40]
    return out


def put(tenant_id: str, admin: str, kind: str, scope_key: str, config: dict[str, Any], reason: str) -> dict[str, Any]:
    permissions.need(tenant_id, admin, "work:admin", "Only an administrator sets Work policies.")
    if kind not in KINDS:
        raise HTTPException(404, "No such policy kind")
    t = tenancy._load(tenant_id)
    if scope_key != "*" and (not t or scope_key not in t.modules):
        raise HTTPException(422, "A policy is for one of your organisation's modules, or '*' for all.")
    if len((reason or "").strip()) < 5:
        raise HTTPException(422, "Give a reason (at least 5 characters).")
    cfg = _check(kind, config or {})
    with store.tx() as cur:
        n = cur.execute("SELECT coalesce(max(version), 0) AS n FROM work_policy WHERE tenant_id=%s AND kind=%s AND scope_key=%s",
                        (tenant_id, kind, scope_key)).fetchone()["n"]
        row = store.row(cur.execute("INSERT INTO work_policy (tenant_id, kind, scope_key, version, config, reason, set_by) "
                                    "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
                                    (tenant_id, kind, scope_key, n + 1, store.j(cfg), reason.strip(), admin)).fetchone())
        store.event(cur, tenant_id, "policy_changed", actor_type="human", actor_id=admin, correlation_id=items.correlation(),
                    reason=reason.strip(), policy_version=f"{kind}:{scope_key}:v{n + 1}", payload={"config": cfg})
    return row


def listing(tenant_id: str) -> dict[str, Any]:
    rows = store.q("SELECT DISTINCT ON (kind, scope_key) * FROM work_policy WHERE tenant_id=%s ORDER BY kind, scope_key, "
                   "version DESC", (tenant_id,))
    flags = []
    for r in rows:
        mode = (r.get("config") or {}).get("mode")
        if r["kind"] == "agent" and _STRICTNESS.get(mode, 0) > _STRICTNESS[DEFAULT_AGENT_MODE]:
            flags.append({"kind": "agent", "scope_key": r["scope_key"], "version": r["version"],
                          "message": f"Saved as {mode}: the agent prepares decisions on its own. Less restrictive than "
                                     f"the default ({DEFAULT_AGENT_MODE}); review it."})
    if not any(r["kind"] == "evidence" for r in rows):
        flags.append({"kind": "evidence", "scope_key": "*", "version": 0,
                      "message": "No evidence baseline: decisions need only what each process template asks. Setting "
                                 "one (e.g. at least one verified piece of evidence) is recommended."})
    return {"policies": rows, "agent_modes": list(AGENT_MODES), "default_agent_mode": DEFAULT_AGENT_MODE,
            "flags": flags}
