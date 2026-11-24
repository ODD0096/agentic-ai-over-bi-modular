"""Corvane Energy Group (fictional) as an organisation in the app: accounts, organisation and data connections.

Runs INSIDE the backend container, after the warehouse was generated (`python dev_tools/gen_corvane_fpa.py --reset
--split` on the host):

    docker compose exec -T -e FPA_DEMO_PASSWORD="$FPA_DEMO_PASSWORD" auto-ontology python - < scripts/corvane_app_setup.py

Idempotent. Steps:
  1. the eight people of the story (fictional) get an account (the app's admin API, the shared local demo password
     from .env) and are assigned to the organisation corvane_energy_group; the platform administrator is an app admin;
  2. the warehouse corvane_energy_group and its five source-system copies become app connections (copied from an
     existing one) and are ingested into the catalog.
"""

import os
import sys

import httpx
import psycopg

from auto_ontology.server import identity, tenancy

FRONTEND = os.environ.get("DEMO_FRONTEND_URL", "http://auto-ontology-frontend:3000")
BACKEND = "http://localhost:3001/api"
INGEST = os.environ.get("INGESTION_SERVICE_URL", "http://ingestion-service:3002").rstrip("/")
ORIGIN = os.environ.get("APP_URL", "http://localhost:3000")
PASSWORD = os.environ.get("FPA_DEMO_PASSWORD", "")
TENANT = "corvane_energy_group"
DATABASES = (TENANT, "corvane_erp_finance", "corvane_procurement", "corvane_capex_projects", "corvane_ops_historian",
             "corvane_market_hr")
# (email, name, app role) — fictional people, the roles of the FP&A cockpit
PEOPLE = [
    ("platform.admin@corvane.example", "Jonas Ekdahl · Platform Administrator", "admin"),
    ("cfo@corvane.example", "Adrian Vossberg · CFO", "viewer"),
    ("fpa.manager@corvane.example", "Noor Haldane · FP&A Manager", "viewer"),
    ("fpa.analyst@corvane.example", "Tarik Lemaire · FP&A Analyst", "viewer"),
    ("controller@corvane.example", "Sanne Okafor · Financial Controller", "viewer"),
    ("budget.owner@corvane.example", "Rui Castellan · Budget Owner", "viewer"),
    ("bu.head@corvane.example", "Dalia Ferreira · BU Head Upstream", "viewer"),
    ("internal.audit@corvane.example", "Ilse Varga · Internal Audit", "viewer"),
]


def say(msg: str) -> None:
    print(f"  {msg}", flush=True)


def users() -> dict[str, dict]:
    with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as c:
        return {e.lower(): {"id": i, "role": r} for i, e, r in c.execute('SELECT id, email, role FROM frontend."user"')}


def accounts() -> None:
    if not PASSWORD:
        sys.exit("FPA_DEMO_PASSWORD is not set.")
    admin_email = os.environ["AUTO_ONTOLOGY_ADMIN_EMAIL"].strip().lower()
    web = httpx.Client(base_url=FRONTEND, headers={"Origin": ORIGIN}, timeout=30)
    r = web.post("/api/auth/sign-in/email", json={"email": admin_email, "password": os.environ["AUTO_ONTOLOGY_ADMIN_PASSWORD"]})
    if r.status_code >= 400:
        sys.exit(f"bootstrap admin sign-in failed: {r.status_code}")
    known = users()
    for email, name, role in PEOPLE:
        if email in known:
            continue
        r = web.post("/api/auth/admin/create-user", json={"email": email, "password": PASSWORD, "name": name, "role": role})
        if r.status_code >= 400:
            sys.exit(f"creating {email} failed: {r.status_code} {r.text[:200]}")
        say(f"{email}: created ({role})")
    known = users()
    api = httpx.Client(base_url=BACKEND, timeout=60)
    boot = known[admin_email]["id"]
    for email, _n, _r in PEOPLE:
        r = api.put(f"/tenancy/assignments/{known[email]['id']}", json={"tenant_id": TENANT},
                    headers=identity.signed_headers(boot))
        say(f"{email} -> {TENANT}: {r.status_code}")


def connections() -> None:
    from auto_ontology.connectors.registry import invalidate_connectors_cache  # noqa: PLC0415
    from auto_ontology.dal.connections import list_connections  # noqa: PLC0415
    from auto_ontology.server.connections.service import create_connection  # noqa: PLC0415

    known = {str(c.get("database")): c for c in list_connections()}
    template = known.get("nerava_energy_group") or known.get("qarnet_energy_group") or next(iter(known.values()), None)
    if template is None:
        sys.exit("No app connection to copy.")
    for db in DATABASES:
        if db not in known:
            create_connection(connection={**template, "database": db})
            say(f"connection {db}: added")
        r = httpx.post(f"{INGEST}/ingest", json={"database": db}, timeout=30)
        say(f"ingest {db}: {'started' if r.status_code < 400 else f'refused ({r.status_code})'}")
    invalidate_connectors_cache()


print("Corvane Energy Group (fictional) app setup")
accounts()
connections()
print("done")
