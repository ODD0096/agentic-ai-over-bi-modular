"""Cockpit demo set-up: for each quick sign-in account, open work in the Cockpit with an AI-prepared decision package.

Runs in the backend image, against the running API (the API's own worker runs the steps and the agent preparation):

    docker run --rm -u root --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres \
      -e PYTHONPATH=/app -v "$PWD":/app -w /app --entrypoint python auto-ontology:latest scripts/cockpit_demo_setup.py

Needs scripts/demo_setup.py and scripts/fpa_demo_setup.py to have run (accounts, organisations, FP&A templates).
Idempotent: processes, workspaces and items are found by title; decisions replay by idempotency key. Re-running it
creates nothing twice and reports per person what they have.

Everything goes through the API as the person who would do it: processes are started from the organisation's
published templates, forms submitted, gates decided with a rationale, and the platform's work_preparer agent prepares
each package (claims are checked against the evidence by the strict grounding check; nothing here writes a claim).
Sahra Gulf Bank's process template is adopted and published through the admin API; its Work roles are granted
through the admin API, except the bank administrator's own role (nobody grants their own role, and the bank has one
administrator): that one is seeded with a ledger event naming this script, as the FP&A seed seeds its people's roles.
Administrators decide nothing without a business role (Work spec §2.2), so the Azirra and FP&A administrators get
manual items (an investigation and an evidence request) from a manager, prepared by the agent: no options, since a
manual item has no routes.
"""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import psycopg

from auto_ontology.server import identity, tenancy

API = os.environ.get("COCKPIT_DEMO_API", "http://auto-ontology:3001/api")
ACTOR = "system:cockpit-demo-setup"
BANK, ENERGY, CDL, QRN = "sahra_gulf_bank", "demo_mena_energy_001", "cedarline_group", "qarnet_energy_group"

# quick sign-in key -> e-mail (prefixed accounts read from .env, FP&A people fixed, as in the dev-login route)
PREFIXED = {"admin": "AUTO_ONTOLOGY_ADMIN", "sahra_validator": "SAHRA_VALIDATOR", "sahra_approver": "SAHRA_APPROVER",
            "azirra": "AZIRRA_DEMO_ADMIN", "azirra_owner": "AZIRRA_OWNER", "azirra_validator": "AZIRRA_VALIDATOR",
            "azirra_approver": "AZIRRA_APPROVER"}
FIXED = {"cdl_admin": "it.admin@cedarline.example", "cdl_head": "daan.kuipers@cedarline.example",
         "cdl_analyst": "mei.tan@cedarline.example", "cdl_controller": "tom.bakker@cedarline.example",
         "cdl_owner": "jonas.peeters@cedarline.example", "cdl_hr": "lina.haddad@cedarline.example",
         "cdl_project": "ruben.dewit@cedarline.example", "cdl_steward": "femke.dejong@cedarline.example",
         "qrn_admin": "it.admin@qarnet.example", "qrn_head": "hessa.almansoori@qarnet.example",
         "qrn_analyst": "priya.raman@qarnet.example", "qrn_controller": "omar.farouk@qarnet.example",
         "qrn_steward": "arjun.menon@qarnet.example"}
TENANT_OF = {"admin": BANK, "sahra_validator": BANK, "sahra_approver": BANK, "azirra": ENERGY, "azirra_owner": ENERGY,
             "azirra_validator": ENERGY, "azirra_approver": ENERGY,
             **{k: CDL for k in FIXED if k.startswith("cdl_")}, **{k: QRN for k in FIXED if k.startswith("qrn_")}}
REPORT_KEYS = ["admin", "sahra_validator", "sahra_approver", "azirra", "azirra_owner", "azirra_validator",
               "azirra_approver", "cdl_admin", "cdl_head", "cdl_analyst", "cdl_controller", "cdl_owner", "cdl_hr",
               "cdl_project", "qrn_admin", "qrn_head", "qrn_analyst", "qrn_controller"]

ID: dict[str, str] = {}


def say(msg: str) -> None:
    print(f"  {msg}", flush=True)


def store():  # noqa: ANN201
    from auto_ontology.server.work import store as s  # noqa: PLC0415

    return s


def q(sql: str, args: tuple = (), one: bool = False) -> Any:
    """A read of the Work store, retried when the database drops the connection (a restart of the stack)."""
    for attempt in range(10):
        try:
            return store().q(sql, args, one=one)
        except psycopg.OperationalError:
            if attempt == 9:
                raise
            time.sleep(6)
    return None


class ApiError(RuntimeError):
    def __init__(self, status: int, text: str) -> None:
        super().__init__(f"{status} {text[:400]}")
        self.status = status


def api(key: str, method: str, path: str, body: dict | None = None, params: dict | None = None) -> Any:
    """The backend API as one person (the signed identity headers the gateway sends)."""
    for attempt in range(20):
        try:
            r = httpx.request(method, f"{API}{path}", json=body, params=params, timeout=180,
                              headers=identity.signed_headers(ID[key]))
            break
        except httpx.TransportError as exc:
            # the API restarting: a request that never reached it is sent again; so is a read or an idempotent call
            safe = isinstance(exc, httpx.ConnectError) or method == "GET" or path.endswith(("/prepare", "/decision"))
            if attempt == 19 or not safe:
                raise
            time.sleep(6)
    if r.status_code >= 400:
        raise ApiError(r.status_code, f"{method} {path} -> {r.text}")
    return r.json()


def accounts() -> None:
    emails = {k: (os.environ.get(f"{p}_EMAIL") or "").strip().lower() for k, p in PREFIXED.items()} | FIXED
    with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as c:
        known = {e.lower(): i for i, e in c.execute('SELECT id, email FROM frontend."user"')}
    for k, e in emails.items():
        if e and e in known:
            ID[k] = known[e]
    missing = [k for k in REPORT_KEYS if k not in ID]
    if missing:
        say(f"! no account for {missing}: run scripts/demo_setup.py and scripts/fpa_demo_setup.py first")


# ----------------------------------------------------------------------------------------------- waiting on the worker


def release_orphans(tenant: str, item_id: str) -> int:
    """A run left RUNNING by a restart of the API (its worker job already done, so nothing will finish it) is marked
    failed, as the worker marks a failed run; the item can then be prepared again."""
    s = store()
    n = 0
    with s.tx() as cur:
        for r in cur.execute(
                """SELECT r.id FROM agent_work_run r WHERE r.tenant_id=%s AND r.work_item_id=%s AND r.run_state='RUNNING'
                     AND r.started_at < now() - interval '3 minutes' AND EXISTS (SELECT 1 FROM work_outbox o
                     WHERE o.tenant_id=r.tenant_id AND o.idempotency_key='prepare:' || r.id AND o.processed_at IS NOT NULL)""",
                (tenant, item_id)).fetchall():
            cur.execute("UPDATE agent_work_run SET run_state='FAILED', ended_at=now(), error=%s WHERE tenant_id=%s AND id=%s",
                        ("Interrupted by a restart of the API; released by the demo set-up.", tenant, r["id"]))
            cur.execute("UPDATE work_item SET readiness='failed' WHERE tenant_id=%s AND id=%s", (tenant, item_id))
            s.event(cur, tenant, "agent_run_failed", actor_type="system", actor_id=ACTOR, correlation_id=f"orphan:{r['id']}",
                    work_item_id=item_id, reason="Interrupted by a restart of the API.", payload={"run_id": r["id"]})
            n += 1
    if n:
        say(f"    {item_id}: released {n} run(s) interrupted by an API restart")
    return n


def wait_runs(tenant: str, item_id: str, timeout_s: int = 600) -> None:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        release_orphans(tenant, item_id)
        if not q("SELECT 1 FROM agent_work_run WHERE tenant_id=%s AND work_item_id=%s "
                 "AND run_state IN ('QUEUED','RUNNING')", (tenant, item_id)):
            return
        time.sleep(3)
    say(f"! agent run on {item_id} still busy after {timeout_s}s")


def wait_process(tenant: str, pid: str, timeout_s: int = 300) -> None:
    """Until no system step of the process is still running (the worker runs checks and baseline steps)."""
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        busy = q("SELECT 1 FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND status='active'",
                         (tenant, pid))
        reviews = q("SELECT 1 FROM gate_review_request WHERE tenant_id=%s AND process_id=%s "
                            "AND status IN ('queued','running')", (tenant, pid))
        if not busy and not reviews:
            return
        time.sleep(3)
    say(f"! process {pid} still busy after {timeout_s}s")


def waiting(tenant: str, pid: str, step_key: str) -> dict | None:
    """The open work item of the process's waiting step ``step_key``."""
    return q("""SELECT w.* FROM work_item w JOIN process_step_instance s ON s.tenant_id=w.tenant_id
                          AND s.id=w.step_instance_id WHERE w.tenant_id=%s AND s.process_id=%s AND s.step_key=%s
                          AND s.status='waiting' AND w.state NOT IN ('COMPLETED','CANCELED')
                        ORDER BY s.iteration DESC LIMIT 1""", (tenant, pid, step_key), one=True)


def package(tenant: str, item_id: str) -> dict | None:
    return q("SELECT * FROM decision_package WHERE tenant_id=%s AND work_item_id=%s AND superseded_at IS NULL "
                     "ORDER BY created_at DESC LIMIT 1", (tenant, item_id), one=True)


def prepared(key: str, tenant: str, item_id: str) -> dict | None:
    """The item's current package; asks the agent (as the item's owner) when there is none yet."""
    wait_runs(tenant, item_id)
    if not package(tenant, item_id):
        try:
            api(key, "POST", f"/work/items/{item_id}/prepare")
        except ApiError as exc:
            say(f"! prepare {item_id}: {exc}")
            return None
        wait_runs(tenant, item_id)
    return package(tenant, item_id)


def link_documents(key: str, tenant: str, item_id: str, query: str, n: int = 2) -> int:
    """Link the best matching documents the owner may read to the item (the Documents tab), once."""
    have = {r["object_ref"] for r in q("SELECT object_ref FROM context_link WHERE tenant_id=%s AND "
                                                 "subject_type='work_item' AND subject_id=%s", (tenant, item_id))}
    if len(have) >= n:
        return len(have)
    try:
        hits = api(key, "GET", f"/work/items/{item_id}/documents/search", params={"q": query})["hits"]
    except ApiError as exc:
        say(f"! document search for {item_id}: {exc}")
        return len(have)
    for h in hits:
        if len(have) >= n:
            break
        if h["document_id"] in have or h.get("injection_suspect"):
            continue
        try:
            api(key, "POST", f"/work/items/{item_id}/documents/link",
                {"document_id": h["document_id"], "relation": "supporting",
                 "note": "Linked for the Cockpit demo: the passage the search found most relevant.",
                 "content_hash": h.get("content_hash")})
            have.add(h["document_id"])
        except ApiError as exc:
            say(f"! link {h['document_id']} to {item_id}: {exc}")
    return len(have)


# ----------------------------------------------------------------------------------------------- acting as people


def decide(key: str, tenant: str, pid: str, step_key: str, route: str, rationale: str) -> bool:
    """Decide the waiting step (after its package is prepared); a package with an unsupported fact is prepared again
    once, because the evidence gate refuses it."""
    it = waiting(tenant, pid, step_key)
    if not it:
        return False
    for attempt in range(5):
        prepared(key, tenant, it["id"])
        it = q("SELECT * FROM work_item WHERE tenant_id=%s AND id=%s", (tenant, it["id"]), one=True)
        try:
            api(key, "POST", f"/work/items/{it['id']}/decision",
                {"option_key": route, "rationale": rationale, "expected_work_item_version": it["version"],
                 "idempotency_key": f"cockpit-demo:{it['id']}:{route}"})
            say(f"    {step_key}: decided '{route}' by {key}")
            wait_process(tenant, pid)
            return True
        except ApiError as exc:
            if exc.status == 422 and "gate_failed" in str(exc) and attempt < 4:
                say(f"    {step_key}: evidence gate refused ({str(exc)[:120]}); preparing again")
                try:
                    api(key, "POST", f"/work/items/{it['id']}/prepare")
                except ApiError as e2:
                    say(f"    ! prepare again: {e2}")
                    return False
                continue
            say(f"    ! {step_key}: {exc}")
            return False
    return False


def submit(key: str, tenant: str, pid: str, step_key: str, data: dict) -> bool:
    it = waiting(tenant, pid, step_key)
    if not it:
        return False
    st = it["step_instance_id"]
    api(key, "POST", f"/processes/{pid}/steps/{st}/submit", {"data": data, "expected_version": it["version"]})
    say(f"    {step_key}: submitted by {key}")
    wait_process(tenant, pid)
    return True


def resolve_review(head: str, tenant: str, pid: str, reason: str) -> None:
    """An FP&A gate's final review with a business finding: the Head accepts or overrides it with a reason."""
    req = q("""SELECT q.id, v.status, v.overridable FROM gate_review_request q JOIN gate_review v
                        ON v.tenant_id=q.tenant_id AND v.id=q.result_id WHERE q.tenant_id=%s AND q.process_id=%s
                       ORDER BY q.created_at DESC LIMIT 1""", (tenant, pid), one=True)
    if not req or req["status"] not in ("ADVISORY", "BLOCKER"):
        return
    if req["status"] == "BLOCKER" and not req["overridable"]:
        say(f"    ! hard control failed on {pid}: left for a person")
        return
    action = "accept_advisory" if req["status"] == "ADVISORY" else "override_business"
    try:
        api(head, "POST", f"/work/reviews/{req['id']}/resolve",
            {"action": action, "reason": reason, "idempotency_key": f"cockpit-demo:{req['id']}"})
        say(f"    review {req['id']}: {action} by {head}")
    except ApiError as exc:
        say(f"    ! resolve {req['id']}: {exc}")
    wait_process(tenant, pid)


def start_process(key: str, tenant: str, code: str, title: str, setup: dict) -> str | None:
    have = q("SELECT id FROM process_instance WHERE tenant_id=%s AND title=%s ORDER BY started_at LIMIT 1",
                     (tenant, title), one=True)
    if have:
        return have["id"]
    t = q("SELECT id FROM process_template WHERE tenant_id=%s AND code=%s AND status='active'", (tenant, code),
                  one=True)
    if not t:
        say(f"! no active template {code} in {tenant}")
        return None
    p = api(key, "POST", "/processes", {"template_id": t["id"], "title": title, "setup": setup})
    say(f"  {title}: started by {key} ({p['id']})")
    wait_process(tenant, p["id"])
    return p["id"]


def start_workspace(key: str, tenant: str, template_key: str, title: str, *, entity_scope: str = "all",
                    fiscal_year: bool = False) -> str | None:
    """An FP&A workspace through the New workspace wizard (plan, then create with the suggested owners)."""
    have = q("SELECT process_id FROM fpa_workspace WHERE tenant_id=%s AND title=%s", (tenant, title), one=True)
    if have:
        return have["process_id"]
    from auto_ontology.server.fpa import seed  # noqa: PLC0415

    cut = seed.fixture(tenant)["cutoff"]
    ents = [e["id"] for e in api(key, "GET", "/fpa/context")["entities"]]
    body = {"template_key": template_key, "name": title, "goal": None,
            "fiscal_year": int(cut[:4]) + 1 if fiscal_year else None,
            "entity_scope": ents if entity_scope == "all" else [entity_scope], "actuals_cutoff": cut, "reference_ids": []}
    plan = api(key, "POST", "/fpa/workspaces/plan", body)
    if not plan["ready_to_create"]:
        say(f"! {title}: not ready — {plan['blockers']}")
        return None
    owners = {st["key"]: st["owner"] for g in plan["stages"] for st in g["steps"] if st.get("owner")}
    out = api(key, "POST", "/fpa/workspaces", {**body, "owners": owners, "idempotency_key": f"cockpit-demo:{tenant}:{title}"[:120]})
    say(f"  {title}: workspace created by {key} (process {out['process_id']})")
    wait_process(tenant, out["process_id"])
    return out["process_id"]


def standalone(creator: str, owner: str, tenant: str, title: str, description: str, type_: str, module_id: str,
               due_days: int = 2, priority: int = 2) -> str | None:
    """A manual work item a manager gives a colleague (types: investigation, evidence request, task)."""
    have = q("SELECT id FROM work_item WHERE tenant_id=%s AND title=%s AND human_owner_id=%s "
                     "AND source_system='frontier' AND state NOT IN ('COMPLETED','CANCELED') LIMIT 1",
                     (tenant, title, ID[owner]), one=True)
    if have:
        return have["id"]
    due = (datetime.now(timezone.utc) + timedelta(days=due_days)).replace(microsecond=0).isoformat()
    it = api(creator, "POST", "/work/items", {"title": title, "description": description, "type": type_,
                                              "module_id": module_id, "owner_id": ID[owner], "due_at": due,
                                              "priority": priority})
    say(f"  {title}: {type_} for {owner}, from {creator} ({it['id']})")
    return it["id"]


# ----------------------------------------------------------------------------------------------- organisations


def sahra_setup() -> None:
    """The ECL exception review template and the bank's Work roles (the bank had neither)."""
    s = store()
    tpl = s.q("SELECT * FROM process_template WHERE tenant_id=%s AND code='ecl_exception_review'", (BANK,), one=True)
    if not tpl:
        tpl = api("admin", "POST", "/admin/processes/templates",
                  {"module_id": "credit_risk", "file": "ecl_exception_review.yaml"})
        say(f"template ecl_exception_review: adopted ({tpl['id']})")
    if tpl.get("status") != "active" or not tpl.get("latest_version_id"):
        api("admin", "POST", f"/admin/processes/templates/{tpl['id']}/publish",
            {"reason": "Publish the module's ECL exception review for the bank's credit risk work.",
             "draft_rev": tpl.get("draft_rev", 1)})
        say("template ecl_exception_review: published")
    grants = [("sahra_validator", "risk_manager", "Rania Aziz reviews ECL exceptions as risk manager."),
              ("sahra_validator", "credit_risk_analyst", "Rania Aziz adds the requested credit risk analysis."),
              ("sahra_approver", "cfo", "Faisal Al Rashid approves remediation routes (CFO/CRO authority).")]
    have = {(r["user_id"], r["role"]) for r in s.q("SELECT user_id, role FROM work_role WHERE tenant_id=%s", (BANK,))}
    for who, role, why in grants:
        if (ID[who], role) not in have:
            api("admin", "PUT", "/admin/work-roles", {"user_id": ID[who], "role": role, "on": True, "reason": why})
            say(f"role {role} -> {who}: granted by the administrator")
    if (ID["admin"], "risk_manager") not in have:
        # the bank's only administrator cannot be granted a role through the API (nobody grants their own); seeded,
        # with the grant in the ledger, as the FP&A seed does for its people
        with s.tx() as cur:
            cur.execute("INSERT INTO work_role (tenant_id, user_id, role, assigned_by) VALUES (%s,%s,'risk_manager',%s) "
                        "ON CONFLICT DO NOTHING", (BANK, ID["admin"], ACTOR))
            s.event(cur, BANK, "role_granted", actor_type="system", actor_id=ACTOR, correlation_id=f"role:{ID['admin']}",
                    reason="Demo set-up: the bank administrator also reviews ECL exceptions as risk manager.",
                    payload={"user_id": ID["admin"], "role": "risk_manager"})
        say("role risk_manager -> admin: seeded (ledger event by the demo set-up)")


ECL = "ecl_exception_review"
OPS = "maintenance_exception_review"


def sahra() -> None:
    print("Sahra Gulf Bank (ECL exception review)", flush=True)
    sahra_setup()
    cases = [
        # (starter, title, setup, actions, (step left open, owner))
        ("sahra_validator", "Stage 3 movement in GCC corporate term loans",
         {"portfolio_scope": "Corporate Term Loan, GCC", "trigger": "Stage 3 migration", "materiality": "high"},
         [], ("review", "admin")),
        ("sahra_validator", "ECL increase in GCC project finance",
         {"portfolio_scope": "Project Finance, GCC", "trigger": "ECL increase", "materiality": "medium"},
         [], ("review", "admin")),
        ("admin", "Stage 2 migration in SME working capital",
         {"portfolio_scope": "SME Working Capital", "trigger": "Stage 2 migration", "materiality": "medium"},
         [], ("review", "sahra_validator")),
        ("admin", "Stage 2 migration in North Africa personal loans",
         {"portfolio_scope": "Personal Loan, North Africa", "trigger": "Stage 2 migration", "materiality": "medium"},
         [("decide", "review", "sahra_validator", "more_analysis",
           "The package does not show the migration by country; add that analysis before a route is chosen.")],
         ("analysis", "sahra_validator")),
        # left open on purpose: their packages carry a fact the grounding check could not verify (the evidence
        # gate then refuses the decision until the agent prepares again or evidence is added)
        ("sahra_validator", "Corporate term loan sector concentration overlay",
         {"portfolio_scope": "Corporate Term Loan, sector concentration", "trigger": "ECL increase",
          "materiality": "high"}, [], ("review", "admin")),
        ("admin", "Coverage drop in credit cards",
         {"portfolio_scope": "Credit Card, Retail", "trigger": "Coverage drop", "materiality": "medium"},
         [], ("review", "sahra_validator")),
        # decided by the risk manager, so the approver has the approval
        ("sahra_validator", "Stage 2 migration in GCC trade finance",
         {"portfolio_scope": "Trade Finance, GCC", "trigger": "Stage 2 migration", "materiality": "high"},
         [("decide", "review", "admin", "remediate",
           "The migration is material for the wholesale book: open a remediation case and review the staging triggers.")],
         ("approve", "sahra_approver")),
        ("admin", "ECL increase in residential mortgages",
         {"portfolio_scope": "Residential Mortgage, Retail", "trigger": "ECL increase", "materiality": "medium"},
         [("decide", "review", "sahra_validator", "no_action",
           "The movement is within what the stage mix explains; accept it without action and watch the next snapshot.")],
         ("approve", "sahra_approver")),
    ]
    run_cases(BANK, ECL, cases)


def azirra() -> None:
    print("Azirra Basin Energy (maintenance exception review)", flush=True)
    # estimated_cost_usd is the requester's estimate the setup form asks for; the agent labels it as such
    cases = [
        ("azirra_validator", "Compressor train C-202 repeated bearing failures",
         {"asset": "Compressor train C-202", "exception": "Unplanned downtime", "estimated_cost_usd": 310000,
          "materiality": "high"},
         [("decide", "review", "azirra_owner", "repair_now",
           "Repeated unplanned stops on this train and the deferral lesson argue for a planned repair now.")],
         ("approve", "azirra_approver")),
        ("azirra_validator", "Compressor train C-301 capacity loss at West Gas Plant",
         {"asset": "Compressor train C-301", "exception": "Capacity loss", "estimated_cost_usd": 275000,
          "materiality": "high"},
         [("decide", "review", "azirra_owner", "repair_now",
           "Capacity at the West Gas Plant is the constraint; repair in the next planned shutdown.")],
         ("approve", "azirra_approver")),
        ("azirra_validator", "Compressor train C-201 availability below plan",
         {"asset": "Compressor train C-201", "exception": "Availability below plan", "estimated_cost_usd": 140000,
          "materiality": "medium"},
         [("decide", "review", "azirra_owner", "inspect_further",
           "The package has no condition reading for this train: inspect it before choosing a remediation.")],
         ("inspection", "azirra_validator")),
        ("azirra_validator", "East Gas Plant non-routine flaring after compressor trips",
         {"asset": "East Gas Plant", "exception": "Capacity loss", "estimated_cost_usd": 90000, "materiality": "high"},
         [], ("review", "azirra_owner")),
    ]
    run_cases(ENERGY, OPS, cases)


def run_cases(tenant: str, code: str, cases: list) -> None:
    for starter, title, setup, actions, (step_key, owner) in cases:
        try:
            pid = start_process(starter, tenant, code, title, setup)
            if not pid:
                continue
            for a in actions:
                if a[0] == "decide":
                    decide(a[2], tenant, pid, a[1], a[3], a[4])
            finish(owner, tenant, pid, step_key, title)
        except ApiError as exc:
            say(f"! {title}: {exc}")


def finish(owner: str, tenant: str, pid: str, step_key: str, query: str) -> None:
    """The item left for the person: prepared by the agent and with its related documents linked."""
    it = waiting(tenant, pid, step_key)
    if not it:
        say(f"! {query}: step {step_key} is not waiting")
        return
    if it["human_owner_id"] != ID[owner]:
        say(f"! {query}: {step_key} is owned by {it['human_owner_id']}, not {owner}")
        return
    pkg = prepared(owner, tenant, it["id"])
    docs = link_documents(owner, tenant, it["id"], query)
    say(f"  -> {it['id']} for {owner}: package {pkg['status'] if pkg else 'none'}, {docs} document(s) linked")


def fpa(tenant: str, p: str) -> None:
    """Budgeting & FP&A: workspaces through the wizard taken to the gate each person decides."""
    print(f"FP&A demo items of {tenant}", flush=True)
    from auto_ontology.server.fpa import seed  # noqa: PLC0415

    cut = seed.fixture(tenant)["cutoff"]
    head, analyst, controller, steward, admin = (f"{p}_head", f"{p}_analyst", f"{p}_controller", f"{p}_steward",
                                                 f"{p}_admin")
    cutoff_data = {"cutoff": cut, "horizon_months": 12, "late_records": "None found at the close."}

    def guarded(fn, *a) -> None:  # noqa: ANN001
        try:
            fn(*a)
        except ApiError as exc:
            say(f"! {a[-1] if a else ''}: {exc}")

    def reporting() -> None:  # the controller's close gate
        title = "Monthly reporting · close review"
        pid = start_workspace(controller, tenant, "W04", title)
        if pid:
            submit(steward, tenant, pid, "close", {"period": cut, "reconciled": True,
                                                   "note": "Ledgers closed and reconciled for the period."})
            finish(controller, tenant, pid, "close_gate", "month-end close reconciliation")

    def cutoff() -> None:  # the analyst's cutoff gate
        title = "Forecast cycle · reforecast cutoff"
        pid = start_workspace(head, tenant, "W02", title, fiscal_year=True)
        if pid:
            submit(steward, tenant, pid, "cutoff", cutoff_data)
            finish(analyst, tenant, pid, "cutoff_gate", "forecast cutoff actuals")

    def models() -> None:  # the head's model gate
        title = "Forecast cycle · model selection"
        pid = start_workspace(head, tenant, "W02", title, fiscal_year=True)
        if pid:
            submit(steward, tenant, pid, "cutoff", cutoff_data)
            if decide(analyst, tenant, pid, "cutoff_gate", "approve",
                      "The cutoff is the last closed month and no late records were found."):
                resolve_review(head, tenant, pid, "Cutoff accepted by the Head of FP&A after the final review.")
            submit(analyst, tenant, pid, "models", {"comparison": "Baseline and candidate compared on the closed "
                                                                  "months; the candidate is proposed for review.",
                                                    "model_note": "No change to the driver set."})
            finish(head, tenant, pid, "models_gate", "forecast model comparison")

    guarded(reporting)
    guarded(cutoff)
    guarded(models)
    module = "budgeting_fpa"
    work = [
        (controller, head, "Explain the budget gap to target before the challenge round", "investigation",
         "Set out where the bottom-up budget falls short of the target and what the units can still close."),
        (controller, admin, "Check that the actuals feeding Planning are current", "investigation",
         "Confirm the last closed month reached every dashboard and the entities reconcile."),
        (controller, admin, "Provide the data-load log for the last close", "evidence_request",
         "The load log of the last close, as evidence for the reporting gate."),
    ]
    if p == "cdl":
        work += [
            (controller, "cdl_owner", "Explain the open commitments against the Retail budget", "investigation",
             "What the open commitments are for and whether the remaining budget covers them."),
            (controller, "cdl_owner", "Provide the Retail cost forecast for the rest of the year", "evidence_request",
             "The budget owner's view of the remaining spend, as input for the forecast cycle."),
            (controller, "cdl_hr", "Reconcile the headcount plan with the approved budget", "investigation",
             "Whether the positions in the workforce plan fit the approved personnel budget."),
            (controller, "cdl_project", "Confirm the capital spend phasing of your project", "investigation",
             "How the project's spend falls over the year against the approved budget."),
        ]
    for creator, owner, title, typ, desc in work:
        try:
            iid = standalone(creator, owner, tenant, title, desc, typ, module)
            if iid:
                pkg = prepared(owner, tenant, iid)
                docs = link_documents(owner, tenant, iid, title)
                say(f"  -> {iid} for {owner}: package {pkg['status'] if pkg else 'none'}, {docs} document(s) linked")
        except ApiError as exc:
            say(f"! {title}: {exc}")
    if p == "cdl":
        # the HR partner's positions form and the project owner's business case, left open for them
        # (the Line 4 retrofit is a project of the capex plan; Production a department of the workforce plan)
        for key, tk, title, step, q in (("cdl_hr", "W06", "Workforce plan · Production staffing", "positions",
                                         "workforce positions headcount"),
                                        ("cdl_project", "W05", "Investment case · Line 4 retrofit", "case",
                                         "investment business case")):
            try:
                pid = start_workspace(key, tenant, tk, title, entity_scope="cdl-hq", fiscal_year=tk == "W06")
                if pid:
                    finish(key, tenant, pid, step, q)
            except ApiError as exc:
                say(f"! {title}: {exc}")


def azirra_extra() -> None:
    """A second kind of item for the maintenance engineer and the administrator, given by the operations manager."""
    work = [("azirra_owner", "azirra_validator", "Review the deferred preventive work orders on the compressor trains",
             "investigation", "Which preventive tasks on the gas plant compressor trains were deferred, and whether "
                              "each deferral had the approval the maintenance standard asks for."),
            ("azirra_owner", "azirra", "Check that the maintenance data feeding the operations dashboards is current",
             "investigation", "Confirm the work orders and downtime events behind the operations dashboards reached "
                              "the last closed month."),
            ("azirra_owner", "azirra", "Provide the source-system extract behind the compressor availability figure",
             "evidence_request", "The extract the availability figure is computed from, as evidence for the "
                                 "compressor exception reviews.")]
    for creator, owner, title, typ, desc in work:
        try:
            iid = standalone(creator, owner, ENERGY, title, desc, typ, "operations")
            if iid:
                pkg = prepared(owner, ENERGY, iid)
                docs = link_documents(owner, ENERGY, iid, title)
                say(f"  -> {iid} for {owner}: package {pkg['status'] if pkg else 'none'}, {docs} document(s) linked")
        except ApiError as exc:
            say(f"! {title}: {exc}")


# ----------------------------------------------------------------------------------------------- report


def report() -> None:
    print("\nWhat each person sees in the Cockpit", flush=True)
    for key in REPORT_KEYS:
        if key not in ID:
            continue
        tenant = TENANT_OF[key]
        try:
            q = api(key, "GET", "/work/cockpit-queue")["queue"]
            home = api(key, "GET", "/home/overview")
        except ApiError as exc:
            print(f"- {key}: {exc}")
            continue
        demo = [x for x in q if not str(x.get("source_system", "")).startswith("legacy_")]
        legacy = len(q) - len(demo)
        first = q[0] if q else None
        print(f"- {key} ({tenant}): queue {len(q)} ({legacy} legacy), insights {len(home['insights'])}, "
              f"first: {first['id'] + ' ' + first['title'][:70] if first else '-'}")
        for x in demo[:4]:
            pv = api(key, "GET", f"/work/items/{x['id']}/decision-package")
            pkg = pv.get("package") or {}
            claims = pv.get("claims") or []
            ver = sum(1 for c in claims if c["verification_state"] == "VERIFIED")
            opts = pv.get("options") or []
            rec = pkg.get("recommendation")
            print(f"    {x['id']} [{x['type']}, {x['state']}, due {str(x.get('due_at'))[:10]}, "
                  f"{x.get('priority_label')}] {x['title'][:80]}")
            print(f"      package {pkg.get('status', 'none')}: {ver} verified, {len(claims) - ver} not verified, "
                  f"{len(pkg.get('unknowns') or [])} unknowns, options "
                  f"{[o['option_key'] + ('*' if o['option_key'] == rec else '') for o in opts]}")


def main() -> None:
    print("Cockpit demo set-up", flush=True)
    accounts()
    for attempt in range(4):
        try:
            build()
            break
        except (httpx.TransportError, psycopg.OperationalError) as exc:
            # the stack restarted under us: everything above is idempotent, so start over once it answers
            say(f"! interrupted ({type(exc).__name__}); starting over")
            time.sleep(20)
    report()
    print("done", flush=True)


def build() -> None:
    for fn in (sahra, azirra, azirra_extra):
        try:
            fn()
        except ApiError as exc:
            say(f"! {fn.__name__}: {exc}")
    for tenant, p in ((CDL, "cdl"), (QRN, "qrn")):
        try:
            fpa(tenant, p)
        except ApiError as exc:
            say(f"! {tenant}: {exc}")


if __name__ == "__main__":
    sys.exit(main())
