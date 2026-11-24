"""Corvane Energy Group (fictional) in the Cockpit: the warehouse story as real processes, through the API only.

Runs in the backend image, against the running API (the API's own worker runs the steps and the agent preparation):

    docker run --rm -u root --network auto-ontology_default --env-file .env -e POSTGRES_HOST=postgres \
      -e PYTHONPATH=/app -v "$PWD":/app -w /app --entrypoint python auto-ontology:latest scripts/corvane_cockpit_setup.py

Needs scripts/corvane_app_setup.py to have run (the eight people and the organisation). Same approach and helpers as
scripts/cockpit_demo_setup.py; idempotent (templates by code, roles by holder, projects by name, processes by title,
manual items by title and owner; decisions replay by idempotency key).

Steps, each as the person who would act:
  1. the platform administrator (Jonas Ekdahl) grants the people their Work roles and authors and publishes four
     organisation templates for Budgeting & FP&A's cockpit part (the module's own W01–W07 read its ledger part): the FP&A review cycle, the budget
     owner input cycle, the interval close and the budget change under the delegation of authority (DOA bands from
     fpa_store.doa_rule: above 10 M goes to the CFO);
  2. the owners create the projects and start the processes of the warehouse story (fpa_store.process_task) and the
     pending budget change requests (fpa_store.budget_change_request), taking each to the step the story says it is
     at: forms submitted, gates decided with a rationale, blocked steps blocked with the warehouse's blocker text;
  3. the work_preparer agent prepares the decision packages; nothing here writes a claim.
Every figure in a title, setup or reason is read from the warehouse rows at run time.
"""

from __future__ import annotations

import os
import sys
from typing import Any

import psycopg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cockpit_demo_setup as c  # noqa: E402

from auto_ontology.server import tenancy  # noqa: E402

T = "corvane_energy_group"
MODULE = "budgeting_fpa"  # the FP&A cockpit is Budgeting & FP&A's cockpit part since 20 Nov 2026
PEOPLE = {"admin": "platform.admin@corvane.example", "cfo": "cfo@corvane.example",
          "fpa_mgr": "fpa.manager@corvane.example", "analyst": "fpa.analyst@corvane.example",
          "controller": "controller@corvane.example", "owner": "budget.owner@corvane.example",
          "bu_head": "bu.head@corvane.example", "audit": "internal.audit@corvane.example"}
ROLES = [("cfo", "cfo", "Adrian Vossberg approves above the FP&A Manager's authority (DOA: above 10 M)."),
         ("fpa_mgr", "head_fpa", "Noor Haldane runs the FP&A cycle and approves within 5-10 M (DOA)."),
         ("analyst", "fpa_analyst", "Tarik Lemaire prepares forecasts, packs and change requests."),
         ("controller", "financial_controller", "Sanne Okafor owns the interval close."),
         ("owner", "budget_owner", "Rui Castellan submits budget input and variance commentary."),
         ("bu_head", "budget_owner", "Dalia Ferreira owns the Upstream budget lines and their commentary."),
         ("audit", "auditor", "Ilse Varga reviews the decisions and their evidence (read and export only).")]

# FP&A data scope per person (which figures they may read): the head office sees the whole group, the budget owners
# too (their budget lines span entities); granted by the platform administrator with a reason, like the roles.
SCOPES = [("cfo", "CFO: the whole group."), ("fpa_mgr", "Head of FP&A: the whole group."),
          ("analyst", "FP&A analyst: the whole group."), ("controller", "Financial controller: the whole group."),
          ("owner", "Budget owner: budget lines across the group."), ("bu_head", "BU head: budget lines across the group."),
          ("audit", "Internal audit: reads the whole group, decides nothing.")]

# Home's Prioritization column (owner, 20 Nov 2026: the finance widgets on Home too): Corvane has the cockpit part
# only, so the column carries the Executive Overview's own tiles — EBITDA by month, budget to forecast and the
# performance by entity — next to the decisions waiting.
HOME = ["decisions_waiting", "tile:fpa-executive:trend", "tile:fpa-executive:bridge", "tile:fpa-executive:heat"]

NOTE = {"type": "object", "x-order": ["summary"], "required": ["summary"],
        "properties": {"summary": {"type": "string", "format": "textarea", "title": "What was done", "minLength": 5}}}
CYCLE_SETUP = {"type": "object", "x-order": ["workflow", "period", "open_issue"], "required": ["workflow"],
               "properties": {"workflow": {"type": "string", "title": "Workflow"},
                              "period": {"type": "string", "title": "Period"},
                              "open_issue": {"type": "string", "format": "textarea", "title": "Open issue"}}}
CHANGE_SETUP = {"type": "object", "required": ["request_id", "amount_usd_m"],
                "x-order": ["request_id", "request_type", "entity", "from_line", "to_line", "amount_usd_m",
                            "approval_route"],
                "properties": {"request_id": {"type": "string", "title": "Request"},
                               "request_type": {"type": "string", "title": "Type"},
                               "entity": {"type": "string", "title": "Entity"},
                               "from_line": {"type": "string", "title": "From"},
                               "to_line": {"type": "string", "title": "To"},
                               "amount_usd_m": {"type": "number", "title": "Amount (USD m)"},
                               "approval_route": {"type": "string", "title": "Approval route (DOA)"}}}
PREP = {"agent": "work_preparer", "trigger": "on_ready"}


def _cycle(code: str, title: str, desc: str, first_role: str, first_title: str, starters: list[str]) -> dict:
    return {"id": code, "title": title, "module_id": MODULE, "description": desc, "startable_by": starters,
            "instance_setup": {"form": CYCLE_SETUP},
            "steps": [{"key": "start", "type": "START", "next": "prepare"},
                      {"key": "prepare", "type": "HUMAN_FORM", "title": first_title, "assignee": {"role": first_role},
                       "form": NOTE, "due_in_days": 3, "next": "baseline"},
                      {"key": "baseline", "type": "AGENT_PREPARE", "title": "Gather the evidence",
                       "agent": "work_preparer", "next": "review"},
                      {"key": "review", "type": "HUMAN_DECISION", "title": "FP&A Manager review",
                       "assignee": {"role": "head_fpa"}, "preparation": PREP, "due_in_days": 3, "priority": 2,
                       "routes": [{"key": "approve", "title": "Approve for CFO sign-off", "next": "signoff"},
                                  {"key": "send_back", "title": "Send back", "next": "prepare"}]},
                      {"key": "signoff", "type": "HUMAN_APPROVAL", "title": "CFO sign-off",
                       "assignee": {"role": "cfo", "exclude": ["deciders"]}, "preparation": PREP, "due_in_days": 3,
                       "priority": 1,
                       "routes": [{"key": "approve", "title": "Sign off", "next": "done"},
                                  {"key": "send_back", "title": "Send back to FP&A", "next": "review"}]},
                      {"key": "done", "type": "END"}]}


TEMPLATES = [
    _cycle("corvane_fpa_review_cycle", "FP&A review cycle",
           "The analyst prepares (targets, latest estimate, management pack, scenario), the FP&A Manager reviews, "
           "the CFO signs off.", "fpa_analyst", "Prepare the analysis", ["fpa_analyst", "head_fpa", "cfo"]),
    _cycle("corvane_owner_input_cycle", "Budget owner input cycle",
           "A budget owner submits input or commentary, the FP&A Manager reviews, the CFO signs off.",
           "budget_owner", "Submit the owner's input", ["fpa_analyst", "head_fpa"]),
    {"id": "corvane_interval_close", "title": "Interval close", "module_id": MODULE,
     "description": "The Financial Controller reconciles the interval and signs the close off.",
     "startable_by": ["financial_controller"], "instance_setup": {"form": CYCLE_SETUP},
     "steps": [{"key": "start", "type": "START", "next": "reconcile"},
               {"key": "reconcile", "type": "HUMAN_FORM", "title": "Reconcile partner billing and sub-ledgers",
                "assignee": {"role": "financial_controller"}, "form": NOTE, "due_in_days": 3, "next": "baseline"},
               {"key": "baseline", "type": "AGENT_PREPARE", "title": "Gather the evidence", "agent": "work_preparer",
                "next": "signoff"},
               {"key": "signoff", "type": "HUMAN_DECISION", "title": "Sign the close off",
                "assignee": {"role": "financial_controller"}, "preparation": PREP, "due_in_days": 2, "priority": 1,
                "routes": [{"key": "close", "title": "Close the interval", "next": "done"},
                           {"key": "hold", "title": "Hold the close and reconcile again", "next": "reconcile"}]},
               {"key": "done", "type": "END"}]},
    {"id": "corvane_budget_change", "title": "Budget change under the DOA", "module_id": MODULE,
     "description": "A transfer, contingency release or revision: the FP&A Manager reviews; above 10 M the CFO "
                    "approves (the delegation of authority).",
     "startable_by": ["budget_owner", "fpa_analyst", "head_fpa", "cfo"], "instance_setup": {"form": CHANGE_SETUP},
     "steps": [{"key": "start", "type": "START", "next": "baseline"},
               {"key": "baseline", "type": "AGENT_PREPARE", "title": "Gather the evidence", "agent": "work_preparer",
                "next": "review"},
               {"key": "review", "type": "HUMAN_DECISION", "title": "FP&A Manager review",
                "assignee": {"role": "head_fpa", "exclude": ["started_by"]}, "preparation": PREP, "due_in_days": 3,
                "priority": 2,
                "routes": [{"key": "approve", "title": "Approve (within authority) or recommend", "next": "authority"},
                           {"key": "reject", "title": "Reject the request", "next": "done"}]},
               {"key": "authority", "type": "GATE", "title": "Is the amount within the FP&A Manager's authority?",
                "checks": [{"name": "field_within", "params": {"field": "amount_usd_m", "max": 10}}],
                "next": "done", "on_failure": "cfo_approve"},
               {"key": "cfo_approve", "type": "HUMAN_APPROVAL", "title": "CFO approval above 10 M",
                "assignee": {"role": "cfo", "exclude": ["deciders"]}, "preparation": PREP, "due_in_days": 2,
                "priority": 1,
                "routes": [{"key": "approve", "title": "Approve the change", "next": "done"},
                           {"key": "send_back", "title": "Send back to FP&A", "next": "review"}]},
               {"key": "done", "type": "END"}]},
]


def say(msg: str) -> None:
    c.say(msg)


def wh(sql: str, args: tuple = ()) -> list[dict[str, Any]]:
    """A read of the Corvane warehouse (the story's rows)."""
    with psycopg.connect(tenancy._dsn(T), row_factory=psycopg.rows.dict_row) as conn:
        return list(conn.execute(sql, args))


def accounts() -> None:
    with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as conn:
        known = {e.lower(): i for i, e in conn.execute('SELECT id, email FROM frontend."user"')}
    for k, e in PEOPLE.items():
        if e not in known:
            sys.exit(f"no account {e}: run scripts/corvane_app_setup.py first")
        c.ID[k] = known[e]


def configure() -> dict[str, str]:
    have = {(r["user_id"], r["role"]) for r in c.q("SELECT user_id, role FROM work_role WHERE tenant_id=%s", (T,))}
    for who, role, why in ROLES:
        if (c.ID[who], role) not in have:
            c.api("admin", "PUT", "/admin/work-roles", {"user_id": c.ID[who], "role": role, "on": True, "reason": why})
            say(f"role {role} -> {who}: granted by the platform administrator")
    scoped = {r["user_id"] for r in c.q("SELECT user_id FROM fpa_scope WHERE tenant_id=%s", (T,))}
    for who, why in SCOPES:
        if c.ID[who] not in scoped:
            c.api("admin", "POST", "/fpa/admin/scopes",
                  {"user_id": c.ID[who], "kind": "all", "ref": "*", "on": True, "reason": why})
            say(f"FP&A scope all -> {who}: granted by the platform administrator")
    if (c.q("SELECT home_widgets FROM tenant_setup WHERE tenant_id=%s", (T,), one=True) or {}).get("home_widgets") != HOME:
        c.api("admin", "PUT", "/admin/home-widgets",
              {"widgets": HOME, "reason": "Corvane's finance figures on Home: the Executive Overview's tiles."})
        say("Home column: decisions waiting, EBITDA by month, budget to forecast, performance by entity")
    ids = {}
    for d in TEMPLATES:
        t = c.q("SELECT * FROM process_template WHERE tenant_id=%s AND code=%s", (T, d["id"]), one=True)
        if not t:
            t = c.api("admin", "POST", "/admin/processes/templates", {"definition": d})
            say(f"template {d['id']}: drafted")
        if t.get("status") != "active" or not t.get("latest_version_id"):
            c.api("admin", "POST", f"/admin/processes/templates/{t['id']}/publish",
                  {"reason": "Publish Corvane's FP&A workflow for the cockpit (warehouse story).",
                   "draft_rev": t.get("draft_rev", 1)})
            say(f"template {d['id']}: published")
        ids[d["id"]] = t["id"]
    return ids


def project(owner: str, name: str, desc: str) -> str:
    p = c.q("SELECT id, description FROM work_project WHERE tenant_id=%s AND name=%s AND status <> 'retired'", (T, name),
            one=True)
    if p:
        # a description is shown to the people in the project: plain words, no warehouse ids (screen audit 20 Nov 2026);
        # an earlier run's wording is brought up to date
        if p["description"] != desc:
            c.q("UPDATE work_project SET description=%s, updated_at=now() WHERE tenant_id=%s AND id=%s RETURNING id",
                (desc, T, p["id"]), one=True)
            say(f"project {name}: description updated")
        return p["id"]
    p = c.api(owner, "POST", "/projects", {"name": name, "description": desc, "module_refs": [MODULE]})
    say(f"project {name}: created by {owner}")
    return p["id"]


def start(key: str, tpl: str, title: str, setup: dict, project_id: str) -> str | None:
    have = c.q("SELECT id FROM process_instance WHERE tenant_id=%s AND title=%s ORDER BY started_at LIMIT 1",
               (T, title), one=True)
    if have:
        return have["id"]
    t = c.q("SELECT id FROM process_template WHERE tenant_id=%s AND code=%s AND status='active'", (T, tpl), one=True)
    p = c.api(key, "POST", "/processes", {"template_id": t["id"], "title": title, "setup": setup,
                                          "project_id": project_id})
    say(f"  {title}: started by {key} ({p['id']})")
    c.wait_process(T, p["id"])
    return p["id"]


def take(key: str, pid: str, step: str) -> dict | None:
    """The waiting step's item, claimed from the role queue by ``key`` when nobody owns it yet."""
    it = c.waiting(T, pid, step)
    if it and not it["human_owner_id"]:
        c.api(key, "POST", f"/work/items/{it['id']}/claim", {"expected_version": it["version"]})
        say(f"    {step}: claimed by {key}")
        it = c.waiting(T, pid, step)
    return it


def mark(key: str, pid: str, step: str, to: str, reason: str | None = None) -> None:
    it = take(key, pid, step)
    if not it or it["state"] == to:
        return
    c.api(key, "POST", f"/work/items/{it['id']}/transition",
          {"to": to, "expected_version": it["version"], "reason": reason})
    say(f"    {step}: {to.lower()}" + (f" - {reason}" if reason else ""))


def prep(key: str, pid: str, step: str, query: str) -> None:
    it = take(key, pid, step)
    if not it:
        say(f"! {query}: step {step} is not waiting")
        return
    pkg = c.prepared(key, T, it["id"])
    docs = c.link_documents(key, T, it["id"], query)
    say(f"  -> {it['id']} for {key}: package {pkg['status'] if pkg else 'none'}, {docs} document(s) linked")


def story() -> None:
    tasks = wh("SELECT * FROM fpa_store.process_task ORDER BY project_id, step_id")
    wf: dict[str, dict[str, Any]] = {}
    for r in tasks:
        w = wf.setdefault(r["workflow_id"], {"name": r["project_name"], "blocker": None, "period": None})
        if r["blocker"]:
            w["blocker"] = r["blocker"]
    var = wh("SELECT * FROM fpa_store.variance_commentary WHERE commentary_status='Owner input' "
             "ORDER BY abs(amount_usd_m) DESC LIMIT 1")
    plan = project("fpa_mgr", "FY27 plan & price deck",
                   "Targets, the annual budget and the low-price case for FY27.")
    close = project("controller", "October close & reporting",
                    "The October interval close, variance commentary, LE-10 and the management pack.")
    doa = project("fpa_mgr", "Budget changes under the DOA",
                  "Pending budget change requests: the FP&A Manager reviews each one; above the manager's authority the "
                  "delegation of authority sends it on to the CFO.")

    def setup(w: str) -> dict:
        s = {"workflow": f"{w} · {wf[w]['name']}"}
        if wf[w]["blocker"]:
            s["open_issue"] = wf[w]["blocker"]
        return s

    def guarded(fn, *a) -> None:  # noqa: ANN001
        try:
            fn(*a)
        except c.ApiError as exc:
            say(f"! {fn.__name__}: {exc}")

    def targets() -> None:  # W1: completed (1.1-1.4)
        pid = start("analyst", "corvane_fpa_review_cycle", wf["W1"]["name"], setup("W1"), plan)
        c.submit("analyst", T, pid, "prepare", {"summary": "FY27 targets per unit and the price deck prepared."})
        c.decide("fpa_mgr", T, pid, "review", "approve", "Targets and the price deck are complete for every unit.")
        c.decide("cfo", T, pid, "signoff", "approve", "FY27 targets and price deck locked.")

    def budget() -> None:  # W2: 2.3 budget owner input in progress
        pid = start("fpa_mgr", "corvane_owner_input_cycle", wf["W2"]["name"], setup("W2"), plan)
        mark("owner", pid, "prepare", "IN_PROGRESS")

    def lowprice() -> None:  # W6: 6.3 FP&A Manager, driver set not agreed
        pid = start("fpa_mgr", "corvane_fpa_review_cycle", wf["W6"]["name"], setup("W6"), plan)
        c.submit("analyst", T, pid, "prepare", {"summary": "Low-price case and the capex deferral options built."})
        prep("fpa_mgr", pid, "review", "low price case capex deferral driver set")

    def interval_close() -> None:  # W3: 3.4 blocked on the partner billing break
        pid = start("controller", "corvane_interval_close", wf["W3"]["name"], setup("W3"), close)
        mark("controller", pid, "reconcile", "BLOCKED", wf["W3"]["blocker"])
        prep("controller", pid, "reconcile", "partner billing reconciliation interval close")

    def variance() -> None:  # W4: 4.4 owner commentary missing
        pid = start("analyst", "corvane_owner_input_cycle", wf["W4"]["name"], setup("W4"), close)
        reason = wf["W4"]["blocker"]
        if var:
            reason = f"{reason} ({var[0]['variance_line']}, USD {float(var[0]['amount_usd_m']):g} m)"
        mark("bu_head", pid, "prepare", "BLOCKED", reason)

    def le10() -> None:  # W5: 5.5 analyst in progress
        pid = start("analyst", "corvane_fpa_review_cycle", wf["W5"]["name"], setup("W5"), close)
        mark("analyst", pid, "prepare", "IN_PROGRESS")

    def pack() -> None:  # W7: 7.1 analyst in progress
        pid = start("analyst", "corvane_fpa_review_cycle", wf["W7"]["name"], setup("W7"), close)
        mark("analyst", pid, "prepare", "IN_PROGRESS")

    for fn in (targets, budget, lowprice, interval_close, variance, le10, pack):
        guarded(fn)

    # pending budget change requests: above 10 M waits for the CFO after the FP&A Manager's review
    for r in wh("SELECT * FROM fpa_store.budget_change_request WHERE request_status='Pending' "
                "AND amount_usd_m > 5 ORDER BY amount_usd_m DESC"):
        amt = float(r["amount_usd_m"])
        title = (f"{wf['W8']['name']} ({r['request_id']}, USD {amt:g} m)" if "W8" in wf and
                 r["to_line"] and r["to_line"].endswith(wf["W8"]["name"].split(", ")[-1]) else
                 f"{r['request_type']} {r['request_id']}: {r['to_line']} (USD {amt:g} m)")
        s = {"request_id": r["request_id"], "request_type": r["request_type"], "entity": r["entity_id"],
             "from_line": r["from_line"] or "", "to_line": r["to_line"] or "", "amount_usd_m": amt,
             "approval_route": r["approval_route"]}

        def change(title: str = title, s: dict = s, amt: float = amt) -> None:
            pid = start("analyst", "corvane_budget_change", title, s, doa)
            if amt > 10:
                c.decide("fpa_mgr", T, pid, "review", "approve",
                         f"Reviewed; {s['approval_route']} - recommended to the CFO.")
                prep("cfo", pid, "cfo_approve", f"{s['request_type']} {s['to_line']}")
            else:
                prep("fpa_mgr", pid, "review", f"{s['request_type']} {s['to_line']}")
        guarded(change)

    # the platform administrator holds no business role: a manual check from the FP&A Manager, prepared by the agent
    loads = wh("SELECT load_id, source_system FROM fpa_store.data_load ORDER BY started_at DESC, load_id DESC LIMIT 1")
    work = [("fpa_mgr", "admin", "Check that the October loads reached the FP&A dashboards", "investigation",
             "Confirm the latest source loads (last: " + (f"{loads[0]['load_id']}, {loads[0]['source_system']}"
                                                          if loads else "none") +
             ") reached the dashboards the close and LE-10 read."),
            ("controller", "bu_head", "Confirm the Field C partner billing with the operator", "evidence_request",
             f"The partner billing statement behind the close blocker: {wf['W3']['blocker']}.")]
    for creator, owner, title, typ, desc in work:
        try:
            iid = c.standalone(creator, owner, T, title, desc, typ, MODULE)
            if iid:
                pkg = c.prepared(owner, T, iid)
                say(f"  -> {iid} for {owner}: package {pkg['status'] if pkg else 'none'}")
        except c.ApiError as exc:
            say(f"! {title}: {exc}")


def report() -> None:
    print("\nWhat each Corvane person sees on Home", flush=True)
    for key in PEOPLE:
        try:
            h = c.api(key, "GET", "/home/overview")
        except c.ApiError as exc:
            print(f"- {key}: {exc}")
            continue
        n = h["counts"]
        print(f"- {key}: open {n['open']}, decisions {n['decisions']}, prepared {n['prepared']}, blocked "
              f"{n['blocked']}, projects {len(h['projects'])}, processes {len(h['processes'])}, startable "
              f"{len(h['startable'])}, agent runs {len(h['agent_runs'])}, by module {h['by_module']}")
        for x in h["decisions"]:
            print(f"    decision {x['id']} [{x['type']}, readiness {x.get('readiness')}] {x['title'][:90]}")


def main() -> None:
    print("Corvane cockpit set-up", flush=True)
    accounts()
    configure()
    story()
    report()
    print("done", flush=True)


if __name__ == "__main__":
    main()
