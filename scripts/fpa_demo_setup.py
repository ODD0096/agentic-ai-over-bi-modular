"""Budgeting & FP&A demo set-up: Cedarline Group and Qarnet Energy Group (fictional; ADR-FPA-007).

Runs INSIDE the backend container, after the warehouses were loaded (modules/budgeting_fpa/data/fixtures/generate.py):

    docker compose exec -T -e FPA_DEMO_PASSWORD="$FPA_DEMO_PASSWORD" auto-ontology python - < scripts/fpa_demo_setup.py

Idempotent. Steps:
  1. the people of both plan fixtures plus one administrator per organisation get an account (the app's admin API,
     one shared local demo password from .env), each in their own organisation;
  2. both warehouses become app connections (copied from an existing one) and are ingested into the catalog;
  3. the FP&A store is seeded (auto_ontology/server/fpa/seed.py): settings, roles and scopes, plans, drivers,
     peers, the seven templates adopted and published by the organisation's administrator, scenario presets;
  4. the demo workspaces of the fixtures are created through the API as the people who own them and taken through
     their gates for real — form steps submitted, gates decided with a rationale, the final agent review run by the
     server's worker — up to the step the fixture says each one is at. Nothing is written around the process.
"""

import json
import os
import sys
import time
import uuid

import httpx
import psycopg

from auto_ontology.server import identity, tenancy

FRONTEND = os.environ.get("DEMO_FRONTEND_URL", "http://auto-ontology-frontend:3000")
BACKEND = "http://localhost:3001/api"
INGEST = os.environ.get("INGESTION_SERVICE_URL", "http://ingestion-service:3002").rstrip("/")
ORIGIN = os.environ.get("APP_URL", "http://localhost:3000")
PASSWORD = os.environ.get("FPA_DEMO_PASSWORD", "")
TENANTS = {
    "cedarline_group": {"admin": ("it.admin@cedarline.example", "Cedarline IT administrator"),
                        "head": "daan.kuipers@cedarline.example"},
    "qarnet_energy_group": {"admin": ("it.admin@qarnet.example", "Qarnet IT administrator"),
                            "head": "hessa.almansoori@qarnet.example"},
}


def say(msg: str) -> None:
    print(f"  {msg}", flush=True)


def users() -> dict[str, dict]:
    with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as c:
        return {e.lower(): {"id": i, "role": r} for i, e, r in c.execute('SELECT id, email, role FROM frontend."user"')}


def fixture(tenant_id: str) -> dict:
    from auto_ontology.server.fpa import seed  # noqa: PLC0415

    return seed.fixture(tenant_id)


class Api:
    """The backend API as one person (signed identity, as the gateway sends it)."""

    def __init__(self, user_id: str) -> None:
        self.uid = user_id
        self.c = httpx.Client(base_url=BACKEND, timeout=180)

    def __call__(self, method: str, path: str, body: dict | None = None) -> dict:
        r = self.c.request(method, path, json=body, headers=identity.signed_headers(self.uid))
        if r.status_code >= 400:
            raise RuntimeError(f"{method} {path} → {r.status_code} {r.text[:400]}")
        return r.json()


def accounts() -> dict[str, str]:
    admin_email = os.environ["AUTO_ONTOLOGY_ADMIN_EMAIL"].strip().lower()
    web = httpx.Client(base_url=FRONTEND, headers={"Origin": ORIGIN}, timeout=30)
    r = web.post("/api/auth/sign-in/email", json={"email": admin_email, "password": os.environ["AUTO_ONTOLOGY_ADMIN_PASSWORD"]})
    if r.status_code >= 400:
        sys.exit(f"bootstrap admin sign-in failed: {r.status_code}")
    known = users()
    plan: list[tuple[str, str, str, str]] = []  # email, name, app role, tenant
    for t, cfg in TENANTS.items():
        plan.append((cfg["admin"][0], cfg["admin"][1], "admin", t))
        for p in fixture(t)["people"]:
            plan.append((p["email"].lower(), p["name"], "viewer", t))
    for email, name, role, _t in plan:
        if email in known:
            continue
        r = web.post("/api/auth/admin/create-user", json={"email": email, "password": PASSWORD, "name": name, "role": role})
        if r.status_code >= 400:
            sys.exit(f"creating {email} failed: {r.status_code} {r.text[:200]}")
        say(f"{email}: created ({role})")
    known = users()
    api = httpx.Client(base_url=BACKEND, timeout=60)
    boot = known[admin_email]["id"]
    for email, _n, _r, t in plan:
        r = api.put(f"/tenancy/assignments/{known[email]['id']}", json={"tenant_id": t}, headers=identity.signed_headers(boot))
        if r.status_code >= 400:
            say(f"{email} -> {t}: {r.status_code} {r.text[:120]}")
    return {e: v["id"] for e, v in known.items()}


def connections() -> None:
    from auto_ontology.connectors.registry import invalidate_connectors_cache  # noqa: PLC0415
    from auto_ontology.dal.connections import list_connections  # noqa: PLC0415
    from auto_ontology.server.connections.service import create_connection  # noqa: PLC0415

    known = {str(c.get("database")): c for c in list_connections()}
    template = known.get("demo_mena_energy_001") or next(iter(known.values()), None)
    if template is None:
        sys.exit("No app connection to copy: run scripts/demo_setup.py first.")
    for db in TENANTS:
        if db not in known:
            create_connection(connection={**template, "database": db})
            say(f"connection {db}: added")
        r = httpx.post(f"{INGEST}/ingest", json={"database": db}, timeout=30)
        say(f"ingest {db}: {'started' if r.status_code < 400 else f'refused ({r.status_code})'}")
    invalidate_connectors_cache()


def wait_reviews(tenant_id: str, process_id: str, timeout_s: int = 600) -> None:
    """Wait until no final agent review of the process is queued or running (the server's worker runs them)."""
    from auto_ontology.server.work import store  # noqa: PLC0415

    t0 = time.time()
    while time.time() - t0 < timeout_s:
        n = store.q("SELECT count(*) AS n FROM gate_review_request WHERE tenant_id=%s AND process_id=%s "
                    "AND status IN ('queued','running')", (tenant_id, process_id), one=True)["n"]
        if not n:
            return
        time.sleep(4)
    say(f"  ! reviews of {process_id} still running after {timeout_s}s")


def waiting(tenant_id: str, process_id: str, key: str) -> tuple[dict, dict] | None:
    from auto_ontology.server.work import store  # noqa: PLC0415

    st = store.q("SELECT * FROM process_step_instance WHERE tenant_id=%s AND process_id=%s AND step_key=%s "
                 "AND status='waiting' ORDER BY iteration DESC LIMIT 1", (tenant_id, process_id, key), one=True)
    if not st:
        return None
    it = store.q("SELECT * FROM work_item WHERE tenant_id=%s AND step_instance_id=%s", (tenant_id, st["id"]), one=True)
    return st, it


def submit(api: Api, tenant_id: str, pid: str, key: str, data: dict) -> bool:
    w = waiting(tenant_id, pid, key)
    if not w:
        return False
    st, it = w
    api("POST", f"/processes/{pid}/steps/{st['id']}/submit", {"data": data, "expected_version": it["version"]})
    say(f"    {key}: submitted")
    return True


def decide(api: Api, tenant_id: str, pid: str, key: str, rationale: str) -> str | None:
    w = waiting(tenant_id, pid, key)
    if not w:
        return None
    _st, it = w
    out = api("POST", f"/work/items/{it['id']}/decision", {"option_key": "approve", "rationale": rationale,
                                                            "expected_work_item_version": it["version"],
                                                            "idempotency_key": f"demo-{uuid.uuid4().hex[:16]}"})
    say(f"    {key}: approved, final review {out.get('review_request')}")
    wait_reviews(tenant_id, pid)
    return out.get("review_request")


def resolve_if_needed(head: Api, tenant_id: str, pid: str, reason: str) -> None:
    """A business finding after a gate: the FP&A Head overrides it with a reason (a hard control is never overridden)."""
    from auto_ontology.server.work import store  # noqa: PLC0415

    req = store.q("""SELECT q.id, v.status, v.overridable FROM gate_review_request q JOIN gate_review v
                       ON v.tenant_id=q.tenant_id AND v.id=q.result_id WHERE q.tenant_id=%s AND q.process_id=%s
                      ORDER BY q.created_at DESC LIMIT 1""", (tenant_id, pid), one=True)
    if not req or req["status"] not in ("ADVISORY", "BLOCKER"):
        return
    if req["status"] == "BLOCKER" and not req["overridable"]:
        say(f"    ! hard control failed on {pid}: left blocked for a person")
        return
    action = "accept_advisory" if req["status"] == "ADVISORY" else "override_business"
    head("POST", f"/work/reviews/{req['id']}/resolve", {"action": action, "reason": reason,
                                                        "idempotency_key": f"demo-{uuid.uuid4().hex[:16]}"})
    say(f"    {action} by the FP&A Head")
    wait_reviews(tenant_id, pid)


def create(api: Api, tenant_id: str, body: dict) -> dict | None:
    from auto_ontology.server.fpa import store  # noqa: PLC0415

    t = api("GET", "/fpa/context")
    have = store.q("SELECT 1 FROM fpa_workspace WHERE tenant_id=%s AND title=%s", (tenant_id, body["name"]), one=True)
    if have:
        say(f"  {body['name']}: exists")
        return None
    plan = api("POST", "/fpa/workspaces/plan", body)
    if not plan["ready_to_create"]:
        say(f"  ! {body['name']}: not ready — {plan['blockers']}")
        return None
    owners = {st["key"]: st["owner"] for g in plan["stages"] for st in g["steps"] if st.get("owner")}
    out = api("POST", "/fpa/workspaces", {**body, "owners": owners, "idempotency_key": f"demo-{uuid.uuid4().hex[:16]}"})
    say(f"  {body['name']}: created ({out['workspace']['id']}, process {out['process_id']}) for {t['organisation']}")
    return out


def story(tenant_id: str, ids: dict[str, str]) -> None:
    fx = fixture(tenant_id)
    people = {p["email"].lower(): p for p in fx["people"]}
    by_role = {}
    for e, p in people.items():
        for r in p["roles"]:
            by_role.setdefault(r, e)
    who = lambda role: Api(ids[by_role[role]])  # noqa: E731
    head = who("head_fpa")
    ents = [e["id"] for e in head("GET", "/fpa/context")["entities"]]
    cut = fx["cutoff"]
    fy = int(cut[:4]) + 1
    for pr in fx["projects"]:
        tk, title = pr["template"], pr["title"]
        starter = Api(ids[pr["owner_email"].lower()]) if pr["owner_email"].lower() in ids else head
        roles = set(people.get(pr["owner_email"].lower(), {}).get("roles", []))
        start_role = {"W01": {"head_fpa", "fpa_analyst"}, "W02": {"head_fpa", "fpa_analyst"},
                      "W05": {"project_owner", "fpa_analyst", "head_fpa"}, "W06": {"hr_partner", "fpa_analyst", "head_fpa"}}
        if not roles & start_role.get(tk, set()):
            starter = who("hr_partner") if tk == "W06" else head
        scope = [pr["entity_id"]] if pr.get("entity_id") else ents
        body = {"template_key": tk, "name": title, "goal": pr.get("goal"), "fiscal_year": pr.get("fiscal_year") or fy,
                "entity_scope": scope, "actuals_cutoff": cut, "reference_ids": []}
        out = create(starter, tenant_id, body)
        if not out:
            from auto_ontology.server.fpa import store  # noqa: PLC0415

            ws = store.q("SELECT process_id FROM fpa_workspace WHERE tenant_id=%s AND title=%s", (tenant_id, title), one=True)
            if ws and tk == "W01":  # a rerun: finish what a person still has to resolve on the last gate
                resolve_if_needed(head, tenant_id, ws["process_id"], "Open submissions are known exceptions; the gap "
                                                                     "goes to the challenge round.")
            continue
        pid = out["process_id"]
        analyst, controller = who("fpa_analyst"), who("financial_controller")
        if tk == "W01":
            submit(analyst, tenant_id, pid, "scope", {"targets_confirmed": True, "owners_confirmed": True,
                                                       "definitions": "FY targets per unit as set by the CFO; actuals "
                                                                      f"closed to {cut}; amounts in the group currency."})
            decide(head, tenant_id, pid, "scope_gate", "Targets and owners are set for every unit; cutoff is closed.")
            resolve_if_needed(head, tenant_id, pid, "Units without a target carry no revenue; accepted for this cycle.")
            submit(analyst, tenant_id, pid, "collect", {"chased": True, "accepted_exceptions":
                                                        "Units still in progress are accepted as exceptions; they "
                                                        "submit in the challenge round, the gap stays visible."})
            decide(head, tenant_id, pid, "collect_gate", "Submissions in or accepted as exceptions with a date.")
            resolve_if_needed(head, tenant_id, pid, "Late units accepted as exceptions; challenge round follows.")
            submit(analyst, tenant_id, pid, "calculate", {"calculation_run": True, "gap_explanation":
                                                          "The bottom-up proposal is below the top-down target; the "
                                                          "gap is shown per unit and is not plugged."})
            decide(controller, tenant_id, pid, "calculate_gate", "Totals tie and the statements balance in the engine.")
            resolve_if_needed(head, tenant_id, pid, "Open submissions are known exceptions; the gap goes to challenge.")
        elif tk == "W02":
            steward = who("data_steward")
            if submit(steward, tenant_id, pid, "cutoff", {"cutoff": cut, "horizon_months": 12,
                                                          "late_records": "None found at the close."}):
                decide(analyst, tenant_id, pid, "cutoff_gate", "Cutoff is the last closed month; no late records.")
                resolve_if_needed(head, tenant_id, pid, "Cutoff accepted by the FP&A Head after the review.")
        elif tk == "W06":
            hr = who("hr_partner")
            submit(hr, tenant_id, pid, "positions", {"reconciled": True, "exceptions": ""})
            decide(analyst, tenant_id, pid, "positions_gate", "Positions reconcile with the headcount for this entity.")
            resolve_if_needed(head, tenant_id, pid, "Position differences are outside this workspace's entity.")
        elif tk == "W05" and pr.get("blocked_reason"):
            w = waiting(tenant_id, pid, "case")
            if w:
                owner = Api(w[1]["human_owner_id"]) if w[1]["human_owner_id"] else starter
                owner("POST", f"/work/items/{w[1]['id']}/transition", {"to": "BLOCKED", "expected_version": w[1]["version"],
                                                                       "reason": pr["blocked_reason"][:290]})
                say("    case: blocked — " + pr["blocked_reason"][:80])


def main() -> None:
    if not PASSWORD:
        sys.exit("FPA_DEMO_PASSWORD is not set (see .env).")
    print("FP&A demo set-up", flush=True)
    ids = accounts()
    connections()
    from auto_ontology.server.fpa import seed  # noqa: PLC0415

    for t, cfg in TENANTS.items():
        admin_id = ids[cfg["admin"][0]]
        # the house look of the demo organisations (Admin → Brand): violet and lime, light by default, like the others
        tenancy.set_setup(t, "system:fpa-demo-setup", brand={"palette": "classic"})
        rep = seed.seed_tenant(t, ids, admin_id, cfg["head"])
        say(f"{t}: {json.dumps(rep, default=str)[:400]}")
    for t in TENANTS:
        print(f"Demo workspaces of {t}", flush=True)
        story(t, ids)
    print("done", flush=True)


if __name__ == "__main__":
    main()
