"""Nerava Energy Group (NEG-DEMO, fictional) as an organisation in the app: accounts, organisation and data connection.

Runs INSIDE the backend container, after the canonical layer was published to its database
(`python -m data_demo.nerava.app.load_postgres --profile demo` on the host):

    docker compose exec -T -e FPA_DEMO_PASSWORD="$FPA_DEMO_PASSWORD" auto-ontology python - < scripts/nerava_app_setup.py

Idempotent. Steps:
  1. the eight FP&A V3 personas (fictional people) plus one IT administrator get an account (the app's admin API,
     the shared local demo password from .env) and are assigned to the organisation nerava_energy_group;
  2. the database nerava_energy_group becomes an app connection (copied from an existing one) and is ingested into
     the catalog.
No module is switched on: the FP&A V3 product is not built yet.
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
TENANT = "nerava_energy_group"
# (email, name, app role) — fictional people, one per persona of the V3 reference (canon.dim_persona)
PEOPLE = [
    ("it.admin@nerava.example", "Nerava IT administrator", "admin"),
    ("cfo@nerava.example", "Selim Darvani · CFO", "viewer"),
    ("fpa.manager@nerava.example", "Leyla Orhan · FP&A Manager", "viewer"),
    ("fpa.analyst@nerava.example", "Tomas Veld · FP&A Analyst", "viewer"),
    ("controller@nerava.example", "Ines Marlow · Financial Controller", "viewer"),
    ("budget.owner@nerava.example", "Rafiq Senner · Budget Owner", "viewer"),
    ("bu.head@nerava.example", "Mira Castell · BU Head Upstream", "viewer"),
    ("platform.admin@nerava.example", "Odile Brant · Platform Administrator", "viewer"),
    ("internal.audit@nerava.example", "Hamid Corva · Internal Audit", "viewer"),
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


def connection() -> None:
    from auto_ontology.connectors.registry import invalidate_connectors_cache  # noqa: PLC0415
    from auto_ontology.dal.connections import list_connections  # noqa: PLC0415
    from auto_ontology.server.connections.service import create_connection  # noqa: PLC0415

    known = {str(c.get("database")): c for c in list_connections()}
    template = known.get("qarnet_energy_group") or known.get("demo_mena_energy_001") or next(iter(known.values()), None)
    if template is None:
        sys.exit("No app connection to copy.")
    if TENANT not in known:
        create_connection(connection={**template, "database": TENANT})
        say(f"connection {TENANT}: added")
    r = httpx.post(f"{INGEST}/ingest", json={"database": TENANT}, timeout=30)
    say(f"ingest {TENANT}: {'started' if r.status_code < 400 else f'refused ({r.status_code})'}")
    invalidate_connectors_cache()


print("Nerava Energy Group (NEG-DEMO) app setup")
accounts()
connection()
print("done")
