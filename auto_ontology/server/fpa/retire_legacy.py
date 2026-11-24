"""Retire the legacy Budgeting & FP&A workspaces and project templates (owner decision, 13 Nov 2026).

Goes with the switch-off of the legacy experience (``fpa/legacy.py``). For one organisation, as one administrator,
with a reason:

1. the seven legacy FP&A process templates (W01–W07, codes ``fpa_w0…``) are retired through Work's own
   ``templates.retire`` — no new process starts from them; their published versions stay readable;
2. every running process of those templates is closed as ``cancelled``; its open work items and the module's loose
   open items (``module_id = budgeting_fpa`` without a process) become ``CANCELED``;
3. the legacy FP&A workspaces (``fpa_workspace``) and their ProjectSpaces (``work_project``) become ``retired``.

Nothing is deleted: plans, budgets, decisions, evidence and the hash-chained ledger stay. Every change is an event in
the ledger and the exact previous state of each row is kept in ``fpa_legacy_retirement`` (append-only), so
``restore`` puts everything back as it was (rollback). The new Planning & Performance process is started from its own
template, never from a retired legacy one.

    python -m auto_ontology.server.fpa.retire_legacy plan    <tenant>
    python -m auto_ontology.server.fpa.retire_legacy retire  <tenant> [<admin user id>] "<reason>"
    python -m auto_ontology.server.fpa.retire_legacy restore <tenant> [<admin user id>] "<reason>"
"""

from __future__ import annotations

import json
import sys
import uuid
from typing import Any

from fastapi import HTTPException

from auto_ontology.server.work import items, permissions, store, templates

LEGACY_CODES = ("fpa_w01_annual_budget", "fpa_w02_forecast_cycle", "fpa_w03_budget_control",
                "fpa_w04_monthly_reporting", "fpa_w05_investment_project", "fpa_w06_workforce_plan",
                "fpa_w07_peer_review")
OPEN_ITEM_STATES = tuple(s for s in items.STATES if s not in items.TERMINAL)

DDL = """
CREATE TABLE IF NOT EXISTS fpa_legacy_retirement (
    tenant_id text NOT NULL, run_id text NOT NULL, action text NOT NULL CHECK (action IN ('retire', 'restore')),
    actor text NOT NULL, reason text NOT NULL, snapshot jsonb NOT NULL, at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, run_id));
CREATE OR REPLACE FUNCTION fpa_legacy_retirement_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'fpa_legacy_retirement is append-only'; END $$;
DROP TRIGGER IF EXISTS fpa_legacy_retirement_no_change ON fpa_legacy_retirement;
CREATE TRIGGER fpa_legacy_retirement_no_change BEFORE UPDATE OR DELETE ON fpa_legacy_retirement
    FOR EACH ROW EXECUTE FUNCTION fpa_legacy_retirement_append_only();
"""


def _ensure() -> None:
    with store.tx() as cur:
        cur.execute(DDL)


def plan(tenant_id: str) -> dict[str, Any]:
    """What retiring would change (read-only)."""
    tpls = store.q("SELECT id, code, name, status FROM process_template WHERE tenant_id=%s AND code = ANY(%s) "
                   "ORDER BY code", (tenant_id, list(LEGACY_CODES)))
    procs = store.q("""SELECT p.id, p.title, p.status, t.code FROM process_instance p
                         JOIN process_template_version v ON v.tenant_id=p.tenant_id AND v.id=p.template_version_id
                         JOIN process_template t ON t.tenant_id=v.tenant_id AND t.id=v.template_id
                        WHERE p.tenant_id=%s AND t.code = ANY(%s) AND p.status='running' ORDER BY p.id""",
                    (tenant_id, list(LEGACY_CODES)))
    pids = [p["id"] for p in procs]
    # the open items of those processes, and the module's loose items (the legacy experience's own tasks)
    open_items = store.q("SELECT id, title, state, process_id FROM work_item WHERE tenant_id=%s AND state = ANY(%s) "
                         "AND (process_id = ANY(%s) OR (process_id IS NULL AND module_id=%s)) ORDER BY id",
                         (tenant_id, list(OPEN_ITEM_STATES), pids, "budgeting_fpa"))
    ws = store.q("SELECT id, title, template_key, status, project_id FROM fpa_workspace WHERE tenant_id=%s "
                 "ORDER BY id", (tenant_id,))
    ws_open = [w for w in ws if w["status"] != "retired"]
    projects = store.q("SELECT id, name, status FROM work_project WHERE tenant_id=%s AND id = ANY(%s) AND status <> "
                       "'retired' ORDER BY id", (tenant_id, [w["project_id"] for w in ws if w["project_id"]]))
    return {"tenant_id": tenant_id, "templates": tpls, "running_processes": procs, "open_work_items": open_items,
            "workspaces": ws_open, "projects": projects}


def retire(tenant_id: str, admin: str, reason: str) -> dict[str, Any]:
    permissions.need(tenant_id, admin, "process:publish", "Only an administrator retires processes.")
    reason = (reason or "").strip()
    if len(reason) < 10:
        raise HTTPException(422, "Give a reason of at least 10 characters.")
    _ensure()
    before = plan(tenant_id)
    run_id = f"retire-{uuid.uuid4().hex[:10]}"
    for t in before["templates"]:
        if t["status"] == "active":
            templates.retire(tenant_id, admin, t["id"], f"{reason} [{run_id}]")
    with store.tx() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"fpa_legacy_retirement:{tenant_id}",))
        for it in before["open_work_items"]:
            cur.execute("UPDATE work_item SET state='CANCELED', completed_at=now(), updated_at=now(), "
                        "version=version+1 WHERE tenant_id=%s AND id=%s", (tenant_id, it["id"]))
            store.event(cur, tenant_id, "work_item_canceled", actor_type="human", actor_id=admin,
                        correlation_id=run_id, work_item_id=it["id"], process_id=it["process_id"],
                        before_state=it["state"], after_state="CANCELED", reason=reason[:300], origin_service="fpa",
                        payload={"legacy_retirement": run_id})
        for p in before["running_processes"]:
            cur.execute("UPDATE process_instance SET status='cancelled', completed_at=now(), version=version+1 "
                        "WHERE tenant_id=%s AND id=%s", (tenant_id, p["id"]))
            store.event(cur, tenant_id, "process_cancelled", actor_type="human", actor_id=admin,
                        correlation_id=run_id, process_id=p["id"], before_state="running", after_state="cancelled",
                        reason=reason[:300], origin_service="fpa", payload={"legacy_retirement": run_id,
                                                                            "template": p["code"]})
        for w in before["workspaces"]:
            cur.execute("UPDATE fpa_workspace SET status='retired' WHERE tenant_id=%s AND id=%s", (tenant_id, w["id"]))
        for pr in before["projects"]:
            cur.execute("UPDATE work_project SET status='retired', updated_at=now() WHERE tenant_id=%s AND id=%s",
                        (tenant_id, pr["id"]))
        store.event(cur, tenant_id, "fpa_legacy_retired", actor_type="human", actor_id=admin, correlation_id=run_id,
                    reason=reason[:300], origin_service="fpa",
                    payload={"templates": [t["code"] for t in before["templates"]],
                             "processes": [p["id"] for p in before["running_processes"]],
                             "work_items": [i["id"] for i in before["open_work_items"]],
                             "workspaces": [w["id"] for w in before["workspaces"]],
                             "projects": [pr["id"] for pr in before["projects"]]})
        cur.execute("INSERT INTO fpa_legacy_retirement (tenant_id, run_id, action, actor, reason, snapshot) "
                    "VALUES (%s,%s,'retire',%s,%s,%s)", (tenant_id, run_id, admin, reason, store.j(before)))
    return {"run_id": run_id, "retired": {k: len(v) for k, v in before.items() if isinstance(v, list)}}


def restore(tenant_id: str, admin: str, reason: str, run_id: str | None = None) -> dict[str, Any]:
    """Put back exactly what a retirement run changed (the rollback path)."""
    permissions.need(tenant_id, admin, "process:publish", "Only an administrator restores processes.")
    _ensure()
    row = store.q("SELECT * FROM fpa_legacy_retirement WHERE tenant_id=%s AND action='retire'"
                  + (" AND run_id=%s" if run_id else "") + " ORDER BY at DESC LIMIT 1",
                  (tenant_id, run_id) if run_id else (tenant_id,), one=True)
    if not row:
        raise HTTPException(404, "Nothing was retired for this organisation.")
    snap = row["snapshot"] if isinstance(row["snapshot"], dict) else json.loads(row["snapshot"])
    rid = f"restore-{uuid.uuid4().hex[:10]}"
    with store.tx() as cur:
        for t in snap["templates"]:
            cur.execute("UPDATE process_template SET status=%s, updated_at=now() WHERE tenant_id=%s AND id=%s",
                        (t["status"], tenant_id, t["id"]))
        for p in snap["running_processes"]:
            cur.execute("UPDATE process_instance SET status='running', completed_at=NULL, version=version+1 "
                        "WHERE tenant_id=%s AND id=%s AND status='cancelled'", (tenant_id, p["id"]))
        for it in snap["open_work_items"]:
            cur.execute("UPDATE work_item SET state=%s, completed_at=NULL, updated_at=now(), version=version+1 "
                        "WHERE tenant_id=%s AND id=%s AND state='CANCELED'", (it["state"], tenant_id, it["id"]))
        for w in snap["workspaces"]:
            cur.execute("UPDATE fpa_workspace SET status=%s WHERE tenant_id=%s AND id=%s",
                        (w["status"], tenant_id, w["id"]))
        for pr in snap.get("projects", []):
            cur.execute("UPDATE work_project SET status=%s, updated_at=now() WHERE tenant_id=%s AND id=%s",
                        (pr["status"], tenant_id, pr["id"]))
        store.event(cur, tenant_id, "fpa_legacy_restored", actor_type="human", actor_id=admin, correlation_id=rid,
                    reason=(reason or "")[:300], origin_service="fpa", payload={"restores": row["run_id"]})
        cur.execute("INSERT INTO fpa_legacy_retirement (tenant_id, run_id, action, actor, reason, snapshot) "
                    "VALUES (%s,%s,'restore',%s,%s,%s)", (tenant_id, rid, admin, reason or "", store.j(snap)))
    return {"run_id": rid, "restored": row["run_id"]}


def _admin_of(tenant_id: str) -> str:
    from auto_ontology.server import tenancy  # noqa: PLC0415

    for r in store.q("SELECT user_id FROM user_tenant WHERE tenant_id=%s ORDER BY user_id", (tenant_id,)):
        if tenancy.is_org_admin(r["user_id"], tenant_id):
            return r["user_id"]
    raise SystemExit(f"No administrator found for {tenant_id}; pass one explicitly.")


def main(argv: list[str] | None = None) -> None:
    a = argv if argv is not None else sys.argv[1:]
    if len(a) >= 2 and a[0] == "plan":
        print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in plan(a[1]).items()}, default=str))
    elif len(a) >= 3 and a[0] in ("retire", "restore"):
        tenant, rest = a[1], a[2:]
        admin, reason = (rest[0], rest[1]) if len(rest) >= 2 else (_admin_of(tenant), rest[0])
        fn = retire if a[0] == "retire" else restore
        print(json.dumps(fn(tenant, admin, reason), default=str))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
