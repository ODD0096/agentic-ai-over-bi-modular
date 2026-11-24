"""Demo accounts, organisations and catalog for a fresh stack. Called by scripts/start-demo.sh.

Runs INSIDE the backend container (it reads the container's environment, which comes from .env):

    docker compose exec -T auto-ontology python - < scripts/demo_setup.py

Idempotent. Steps:
  1. the demo accounts (<PREFIX>_EMAIL / <PREFIX>_PASSWORD in .env) through the app's own admin API (Better Auth),
     signed in as the bootstrap admin that the frontend creates at start-up (AUTO_ONTOLOGY_ADMIN_*);
  2. each person in their organisation (PUT /api/tenancy/assignments): the bank admin and Sahra people in
     sahra_gulf_bank, the Azirra people in demo_mena_energy_001; Sahra's validator and approver roles for predictions;
  3. ingest of both demo databases into the catalog (ingestion service, POST /ingest), then wait until the catalog
     has their tables; then a semantic compilation pass when a model is configured.
"""

import os
import sys
import time

import httpx
import psycopg

from auto_ontology.server import identity, tenancy

FRONTEND = os.environ.get("DEMO_FRONTEND_URL", "http://auto-ontology-frontend:3000")
BACKEND = "http://localhost:3001/api"
INGEST = os.environ.get("INGESTION_SERVICE_URL", "http://ingestion-service:3002").rstrip("/")
ORIGIN = os.environ.get("APP_URL", "http://localhost:3000")
BANK, ENERGY = "sahra_gulf_bank", "demo_mena_energy_001"

# prefix in .env, app role, organisation
ACCOUNTS = [
    ("AZIRRA_DEMO_ADMIN", "admin", ENERGY),
    ("AZIRRA_OWNER", "viewer", ENERGY),
    ("AZIRRA_VALIDATOR", "viewer", ENERGY),
    ("AZIRRA_APPROVER", "viewer", ENERGY),
    ("SAHRA_VALIDATOR", "viewer", BANK),
    ("SAHRA_APPROVER", "viewer", BANK),
]
DATABASES = ["mena_ecl", ENERGY, "azirra_sap_s4hana", "azirra_scada_historian", "azirra_maximo_eam", "azirra_hse_env",
             "azirra_commercial"]


def say(msg: str) -> None:
    print(f"  {msg}", flush=True)


def wait(url: str, label: str, tries: int = 120) -> None:
    for _ in range(tries):
        try:
            if httpx.get(url, timeout=5).status_code < 500:
                return
        except httpx.HTTPError:
            pass
        time.sleep(3)
    sys.exit(f"{label} did not answer at {url}")


def users() -> dict[str, dict]:
    with psycopg.connect(tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as c:
        return {e.lower(): {"id": i, "role": r} for i, e, r in c.execute('SELECT id, email, role FROM frontend."user"')}


DESCRIPTIONS = {
    "mena_ecl": (
        "Credit risk data mart for the IFRS 9 expected credit loss process. Holds the loan book at account level "
        "(customers, products, regions, sectors) with month-end snapshots of exposure, stage, PD, LGD and ECL "
        "allowance, plus the approved forecasts published by Predictive Intelligence. Source of record for the ECL "
        "dashboard, provisioning analysis and the credit risk chat. Fictional bank; demonstration data."
    ),
    ENERGY: (
        "Enterprise data warehouse: the integrated, conformed copy of all operational and financial source systems "
        "(production, gas processing, maintenance, logistics, commercial, finance, HR, HSE and market data), with "
        "the governed metric definitions, policy targets and dataset versions. Single source for management "
        "dashboards, the analytics chat, reporting and forecasting. Synthetic demonstration data."
    ),
    "azirra_sap_s4hana": (
        "SAP S/4HANA ERP. Finance (FI/CO): customer invoices, revenue allocation to fields, monthly operating cost by "
        "cost centre, FX rates, purchase orders and the supplier master. HCM: headcount and timesheets. PM: plant "
        "maintenance orders. PP: daily plant output. MM: spare-part issues from stores. System of record for "
        "financial results and the supply chain. Synthetic demonstration data."
    ),
    "azirra_scada_historian": (
        "Operational historian fed by the field and plant SCADA systems. Daily well production and gas throughput "
        "per plant, high-frequency compressor sensor readings (vibration, pressure, temperature), site power "
        "consumption, and the asset hierarchy from basin and division to field, zone and well. System of record "
        "for volumes and equipment condition. Synthetic demonstration data."
    ),
    "azirra_maximo_eam": (
        "IBM Maximo enterprise asset management. Equipment and facility register, preventive and corrective work "
        "orders, downtime events with cause codes, fleet fuel issues by depot, and IT service management (incidents "
        "and system changes). System of record for asset reliability and maintenance execution. Synthetic "
        "demonstration data."
    ),
    "azirra_hse_env": (
        "Health, safety and environment reporting. Safety events and their classification, hours worked per "
        "organisational unit (the basis for TRIR and LTIF), daily flaring volumes and modelled greenhouse gas "
        "emission estimates. Feeds regulatory and sustainability reporting. Emissions are illustrative estimates. "
        "Synthetic demonstration data."
    ),
    "azirra_commercial": (
        "Commercial and logistics platform. Counterparty master, term contracts with pricing differentials and daily "
        "gas nominations (CRM); pipeline segments and transfers, tank inventory and crude cargoes (transport "
        "management); benchmark crude prices and macro indicators (market data feed); daily site weather. System of "
        "record for sales, nominations and product movements. Synthetic demonstration data."
    ),
}


def describe_databases() -> None:
    """The catalog description of each demo database (shown on the Data page); kept when someone edited it."""
    from auto_ontology.server.datasources import service as dal

    for row in dal.fetch_databases(zone_ids=None):
        text = DESCRIPTIONS.get(str(row.get("name")))
        current = (row.get("description") or "").strip()
        # set when empty or when it is an earlier demo text (it says synthetic or fictional); a description
        # someone wrote stays
        if text and current != text and (not current or "synthetic" in current.lower() or "fictional" in current.lower()):
            dal.update_node_properties(str(row["id"]), {"description": text})
            say(f"description {row['name']}: set")


def main() -> None:
    admin_email = os.environ["AUTO_ONTOLOGY_ADMIN_EMAIL"].strip().lower()
    wait(f"{BACKEND}/health/live", "backend")
    wait(f"{FRONTEND}/login", "frontend")

    # the frontend seeds the bootstrap admin at start-up; give it a moment
    for _ in range(40):
        if admin_email in users():
            break
        time.sleep(3)
    else:
        sys.exit("The bootstrap admin was not created by the frontend (see: docker compose logs auto-ontology-frontend)")

    # 1. accounts, through the app's admin API
    web = httpx.Client(base_url=FRONTEND, headers={"Origin": ORIGIN}, timeout=30)
    r = web.post("/api/auth/sign-in/email", json={"email": admin_email, "password": os.environ["AUTO_ONTOLOGY_ADMIN_PASSWORD"]})
    if r.status_code >= 400:
        sys.exit(f"bootstrap admin sign-in failed: {r.status_code} {r.text[:200]}")
    known = users()
    for prefix, role, _ in ACCOUNTS:
        email = (os.environ.get(f"{prefix}_EMAIL") or "").strip().lower()
        password = os.environ.get(f"{prefix}_PASSWORD") or ""
        if not email or not password:
            say(f"{prefix}: no e-mail/password in .env, skipped")
            continue
        name = os.environ.get(f"{prefix}_NAME") or email
        if email in known:
            r = web.post("/api/auth/admin/set-user-password", json={"userId": known[email]["id"], "newPassword": password})
            say(f"{email}: exists, password {'synced' if r.status_code < 400 else f'not synced ({r.status_code})'}")
        else:
            r = web.post("/api/auth/admin/create-user", json={"email": email, "password": password, "name": name, "role": role})
            if r.status_code >= 400:
                sys.exit(f"creating {email} failed: {r.status_code} {r.text[:200]}")
            say(f"{email}: created ({role})")
    known = users()

    # 2. organisations
    admin_id = known[admin_email]["id"]
    api = httpx.Client(base_url=BACKEND, timeout=60)
    plan = [(admin_email, BANK)] + [((os.environ.get(f"{p}_EMAIL") or "").strip().lower(), t) for p, _, t in ACCOUNTS]
    for email, tenant in plan:
        if email not in known:
            continue
        r = api.put(f"/tenancy/assignments/{known[email]['id']}", json={"tenant_id": tenant},
                    headers=identity.signed_headers(admin_id))
        say(f"{email} -> {tenant}: {'ok' if r.status_code < 400 else f'{r.status_code} {r.text[:120]}'}")
    for prefix, role in (("SAHRA_VALIDATOR", "validator"), ("SAHRA_APPROVER", "approver")):
        email = (os.environ.get(f"{prefix}_EMAIL") or "").strip().lower()
        if email in known:
            r = api.put("/predict/roles", json={"user_id": known[email]["id"], "role": role},
                        headers=identity.signed_headers(admin_id))
            say(f"{email}: prediction role {role} {'ok' if r.status_code < 400 else f'not set ({r.status_code})'}")

    # 3. catalog
    # Azirra's source-system databases get a connection like the warehouse's (CONNECTION_STRINGS is only read while
    # the catalog has no connections, so a running stack learns about them here)
    from auto_ontology.dal.connections import list_connections
    from auto_ontology.server.connections.service import create_connection

    known = {str(c.get("database")): c for c in list_connections()}
    if ENERGY in known:
        for db in DATABASES[2:]:
            if db not in known:
                create_connection(connection={**known[ENERGY], "database": db})
                say(f"connection {db}: added")
    for db in DATABASES:
        r = httpx.post(f"{INGEST}/ingest", json={"database": db}, timeout=30)
        say(f"ingest {db}: {'started' if r.status_code < 400 else f'refused ({r.status_code})'}")
    dsn = tenancy._dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))
    pending = set(DATABASES)
    for _ in range(200):  # up to 10 minutes
        with psycopg.connect(dsn) as c:
            for db in list(pending):
                n = c.execute(
                    "SELECT count(*) FROM catalog_table t JOIN catalog_schema s ON s.id = t.schema_id "
                    "JOIN catalog_database d ON d.id = s.database_id WHERE d.name = %s", (db,)).fetchone()[0]
                if n:
                    say(f"catalog {db}: {n} tables")
                    pending.discard(db)
        if not pending:
            break
        time.sleep(3)
    if pending:
        sys.exit(f"the catalog has no tables yet for {sorted(pending)} (see: docker compose logs ingestion-service)")
    if os.environ.get("DEMO_HAS_LLM") == "1":
        r = httpx.post(f"{INGEST}/semantic/compile", timeout=30)
        say(f"semantic compilation: {'started in the background' if r.status_code < 400 else f'refused ({r.status_code})'}")
    else:
        say("semantic compilation: skipped (no model configured)")
    describe_databases()


main()
