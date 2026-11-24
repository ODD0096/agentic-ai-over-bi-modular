"""Tenants: which organisation a signed-in person works for, and what that organisation sees.

The platform is sold to many organisations. Each one is a tenant with its own catalog database (its data), its own
app name and wording, its own agent persona and its own dashboard pack. A person is mapped to exactly one tenant;
every data path reads the tenant from here, on the server, by the user id the private gateway forwards:

  - chat: the question may only use the tenant's database (retrieval and SQL execution are narrowed to it);
  - dashboards and AI insights: a tenant's dashboards read only the tenant's database;
  - the browser only receives the tenant's public configuration (name, label, wording), never another tenant's.

Fail closed: a person with no tenant gets no data. The first time the table is created, the people who already exist
are mapped once (the demo accounts to their demo tenant, everyone else to the reference tenant), so nobody who could
work before loses access; after that, a new person must be assigned by an administrator.

Stored in its own database (`platform_store`), like the other app stores.
"""

from __future__ import annotations

import os
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any

import psycopg
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.rows import dict_row

from auto_ontology.data_ops.daily_feed.profiles import feed_databases
from pydantic import BaseModel

router = APIRouter()
USER_HEADER = "x-auto-ontology-user-id"
DB = "platform_store"


@dataclass(frozen=True)
class Tenant:
    tenant_id: str
    display_name: str
    app_name: str
    catalog_database: str
    dashboard_kind: str  # "pack": the shared dashboard engine (every organisation since 8 Nov 2026); "ecl" is retired
    persona_name: str
    domain_brief: str  # one line the AI prompts use to know whose data this is
    home_title: str
    input_placeholder: str
    short_label: str | None = None
    data_banner: str | None = None
    synthetic: bool = False
    reporting_currency: str = "USD"
    # the organisation's source-system databases next to its warehouse (catalog_database); shown on the Data page
    source_databases: tuple[str, ...] = ()
    # the business-function modules this organisation uses (packs/modules.yaml), e.g. credit_risk, operations
    modules: tuple[str, ...] = ()
    # what kind of organisation it is; dashboards and tiles adapt to it ("when:" in a pack), e.g. EBITDA only for
    # commercial entities: entity_type (commercial | government | non_profit), sector, fiscal_year_start (month 1-12)
    profile: dict[str, Any] = field(default_factory=dict)
    # the organisation's colours (Admin → Brand): {"palette": "linear" | "classic" | "custom", "name", "tokens"}
    brand: dict[str, Any] = field(default_factory=dict)

    def has_module(self, module: str) -> bool:
        return module in self.modules

    def databases(self) -> list[str]:
        """Every database of this organisation: the warehouse first, then its source systems."""
        return [self.catalog_database, *self.source_databases]

    def public(self) -> dict[str, Any]:
        """What the browser may know about the reader's own tenant."""
        d = asdict(self)
        d.pop("domain_brief")
        from auto_ontology.server.fpa import legacy  # noqa: PLC0415

        d["features"] = {"legacy_fpa_ui": legacy.ui_enabled()}
        from auto_ontology.server.fpa import ledger  # noqa: PLC0415

        # the contract parts each module's binding provides (e.g. budgeting_fpa: ["cockpit"]), so the screens offer
        # only what the organisation's data can fill
        d["module_parts"] = ledger.parts(self.tenant_id, self.modules)
        return d


SEED: list[Tenant] = [
    Tenant(
        tenant_id="sahra_gulf_bank",
        display_name="Sahra Gulf Bank",
        app_name="AI Finance Cockpit",
        catalog_database="mena_ecl",
        dashboard_kind="pack",
        persona_name="Noor",
        domain_brief="a bank's IFRS 9 expected credit loss portfolio (accounts, customers, products, regions, monthly snapshots)",
        home_title="Ask your ECL data",
        input_placeholder="Ask about your ECL portfolio…",
        short_label="Sahra Gulf Bank · fictional",
        modules=("credit_risk",),
        profile={"entity_type": "commercial", "sector": "banking", "fiscal_year_start": 1},
        # the daily data feed's source systems (data_ops/daily_feed)
        source_databases=feed_databases("sahra_gulf_bank", "banking"),
    ),
    Tenant(
        tenant_id="demo_mena_energy_001",
        display_name="Azirra Basin Energy",
        app_name="AI Finance Cockpit",
        catalog_database="demo_mena_energy_001",
        dashboard_kind="pack",
        persona_name="Rayan",
        domain_brief="an integrated oil and gas company's operations, gas processing, logistics, commercial, maintenance, HSE and finance data",
        home_title="Ask your business data",
        input_placeholder="Ask about production, margins, assets or risks…",
        short_label="Azirra Basin Energy · synthetic",
        data_banner="SYNTHETIC DEMO DATA — NOT REAL OPERATIONAL INFORMATION",
        synthetic=True,
        modules=("executive", "operations", "commercial", "supply_chain", "hse"),
        profile={"entity_type": "commercial", "sector": "energy", "fiscal_year_start": 1},
        source_databases=("azirra_sap_s4hana", "azirra_scada_historian", "azirra_maximo_eam", "azirra_hse_env",
                          "azirra_commercial", *feed_databases("demo_mena_energy_001", "energy")),
    ),
    # The Budgeting & FP&A demo companies (spec v2.0 D17; ADR-FPA-007): fictional, generated from the mock-up seeds by
    # modules/budgeting_fpa/data/fixtures/generate.py, each with its own warehouse, currency and people.
    Tenant(
        tenant_id="cedarline_group",
        display_name="Cedarline Group",
        app_name="AI Finance Cockpit",
        catalog_database="cedarline_group",
        dashboard_kind="pack",
        persona_name="Noa",
        domain_brief="a European manufacturing, distribution and retail group's finance: general ledger actuals, "
                     "budgets, commitments, workforce and treasury (amounts in EUR)",
        home_title="Ask your planning data",
        input_placeholder="Ask about budgets, variances, cash or headcount…",
        short_label="Cedarline Group · fictional",
        data_banner="SYNTHETIC DEMO DATA — FICTIONAL COMPANY",
        synthetic=True,
        reporting_currency="EUR",
        modules=("budgeting_fpa",),
        profile={"entity_type": "commercial", "sector": "distribution_logistics", "fiscal_year_start": 1},
        # the daily data feed's source systems (data_ops/daily_feed)
        source_databases=feed_databases("cedarline_group", "distribution_logistics"),
    ),
    Tenant(
        tenant_id="qarnet_energy_group",
        display_name="Qarnet Energy Group",
        app_name="AI Finance Cockpit",
        catalog_database="qarnet_energy_group",
        dashboard_kind="pack",
        persona_name="Rami",
        domain_brief="an integrated oil and gas group's finance (upstream, midstream and gas, refining, marketing): "
                     "general ledger actuals, budgets, commitments, workforce and treasury (amounts in AED)",
        home_title="Ask your planning data",
        input_placeholder="Ask about budgets, variances, cash or headcount…",
        short_label="Qarnet Energy Group · fictional",
        data_banner="SYNTHETIC DEMO DATA — FICTIONAL COMPANY",
        synthetic=True,
        reporting_currency="AED",
        modules=("budgeting_fpa",),
        profile={"entity_type": "commercial", "sector": "oil_gas_upstream", "fiscal_year_start": 1},
        # the daily data feed's source systems (data_ops/daily_feed)
        source_databases=feed_databases("qarnet_energy_group", "oil_gas_upstream"),
    ),
    # NEG-DEMO: the FP&A V3 data foundation (data_demo/nerava); its canonical layer is loaded into its own database by
    # `python -m data_demo.nerava.app.load_postgres`. It uses Budgeting & FP&A V3 (modules/fpa_v3, bound to this database).
    Tenant(
        tenant_id="nerava_energy_group",
        display_name="Nerava Energy Group",
        app_name="AI Finance Cockpit",
        catalog_database="nerava_energy_group",
        dashboard_kind="pack",
        persona_name="Lina",
        domain_brief="an integrated oil and gas group's finance across 16 entities in 5 countries (upstream fields and "
                     "joint ventures, midstream, refining, marketing): general ledger actuals, budgets, forecasts, "
                     "capex projects, joint ventures, production and workforce (reporting currency USD)",
        home_title="Ask your planning data",
        input_placeholder="Ask about EBITDA, production, capex or variances…",
        short_label="Nerava Energy Group · fictional",
        data_banner="SYNTHETIC DEMO DATA — FICTIONAL COMPANY",
        synthetic=True,
        reporting_currency="USD",
        modules=("fpa_v3",),
        profile={"entity_type": "commercial", "sector": "oil_gas_upstream", "fiscal_year_start": 1},
    ),    # Corvane (fictional): the FP&A cockpit's reference company. Its warehouse is built by dev_tools/gen_corvane_fpa.py
    # (--split copies the source systems into the corvane_* databases); accounts: scripts/corvane_app_setup.py.
    Tenant(
        tenant_id="corvane_energy_group",
        display_name="Corvane Energy Group",
        app_name="AI Finance Cockpit",
        catalog_database="corvane_energy_group",
        dashboard_kind="pack",
        persona_name="Lina",
        domain_brief="an integrated oil and gas group's finance (Upstream, Refining & Marketing, Midstream & "
                     "Corporate): general ledger actuals, budgets and latest estimates, budget codes and "
                     "commitments, capex projects (AFEs), production, market prices and approved forecasts "
                     "(reporting currency USD, figures in USD m)",
        home_title="Ask your planning data",
        input_placeholder="Ask about EBITDA, the latest estimate, budget codes or AFEs…",
        short_label="Corvane Energy Group · fictional",
        data_banner="SYNTHETIC DEMO DATA — FICTIONAL COMPANY",
        synthetic=True,
        reporting_currency="USD",
        source_databases=("corvane_erp_finance", "corvane_procurement", "corvane_capex_projects",
                          "corvane_ops_historian", "corvane_market_hr"),
        modules=("budgeting_fpa",),  # with the cockpit part of its contract (owner, 20 Nov 2026)
        profile={"entity_type": "commercial", "sector": "oil_gas_integrated", "fiscal_year_start": 1},
    ),
]
REFERENCE_TENANT = "sahra_gulf_bank"


def org_name(module: str = "credit_risk") -> str:
    """The display name of the organisation that uses this module (the credit-risk workspace's bank), from the
    tenant settings rather than typed into prompts and reports."""
    try:
        for t in all_tenants():
            if t.has_module(module):
                return t.display_name
    except Exception:  # noqa: BLE001 — the store is not reachable (tests): the seed says the same
        pass
    return next((t.display_name for t in SEED if t.has_module(module)), "the organisation")
DEMO_EMAIL_TENANT = {"demo.example": "demo_mena_energy_001"}  # demo accounts live on the reserved demo domain

_ready = False
_lock = threading.Lock()
_cache: dict[str, tuple[float, Tenant | None]] = {}
_TTL = 30.0


def app_dsn_override(dbname: str) -> str | None:
    """The store database's own application login, when configured (``AO_APP_DSN_<DBNAME>``, see
    ``scripts/provision_app_roles.sql``; roadmap spec 0.5): not a superuser, rows and objects of that database only."""
    import re  # noqa: PLC0415

    return os.environ.get("AO_APP_DSN_" + re.sub(r"[^A-Za-z0-9]", "_", dbname).upper()) or None


def _dsn(dbname: str) -> str:
    explicit = os.environ.get("PLATFORM_STORE_URL")
    if explicit and dbname == DB:
        return explicit
    override = app_dsn_override(dbname)
    if override:
        return override
    user = os.environ.get("POSTGRES_USER", "postgres")
    pw = os.environ.get("POSTGRES_PASSWORD", "")
    host = os.environ.get("POSTGRES_HOST", "postgres")
    port = os.environ.get("POSTGRES_PORT", "5432")
    return f"postgresql://{user}:{pw}@{host}:{port}/{dbname}"


def _app_users() -> list[dict[str, Any]]:
    """The people who can sign in (the frontend's user table, in the app database)."""
    try:
        with psycopg.connect(_dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology")), row_factory=dict_row) as c:
            return c.execute('SELECT id, email FROM frontend."user"').fetchall()
    except Exception:  # noqa: BLE001 — no frontend schema yet: nobody to map
        return []


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        with psycopg.connect(_dsn("postgres"), autocommit=True) as c:
            if not c.execute("SELECT 1 FROM pg_database WHERE datname=%s", (DB,)).fetchone():
                c.execute(f'CREATE DATABASE "{DB}"')
        with psycopg.connect(_dsn(DB), autocommit=True) as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS tenant (
                    tenant_id text PRIMARY KEY,
                    config jsonb NOT NULL,
                    updated_at timestamptz NOT NULL DEFAULT now()
                );
                CREATE TABLE IF NOT EXISTS user_tenant (
                    user_id text PRIMARY KEY,
                    tenant_id text NOT NULL REFERENCES tenant(tenant_id),
                    assigned_by text NOT NULL,
                    assigned_at timestamptz NOT NULL DEFAULT now()
                );
                -- what an organisation's administrator set: the modules it uses and its profile (over the seed)
                CREATE TABLE IF NOT EXISTS tenant_setup (
                    tenant_id text PRIMARY KEY REFERENCES tenant(tenant_id),
                    modules jsonb,
                    profile jsonb,
                    brand jsonb,
                    home_widgets jsonb,
                    updated_by text NOT NULL,
                    updated_at timestamptz NOT NULL DEFAULT now()
                );
                ALTER TABLE tenant_setup ADD COLUMN IF NOT EXISTS brand jsonb;
                -- the AI Cockpit's Prioritization column: an ordered list of widget ids (work/widgets.py)
                ALTER TABLE tenant_setup ADD COLUMN IF NOT EXISTS home_widgets jsonb;
                -- source databases an administrator added in Admin → Data operations (data_operations.py), after the
                -- seed's own: the organisation's scope reads them like the others
                ALTER TABLE tenant_setup ADD COLUMN IF NOT EXISTS added_sources jsonb;
                -- databases a platform administrator provisioned for the organisation on the shared server: the only
                -- ones its own administrator can connect without credentials (never chosen by name)
                ALTER TABLE tenant_setup ADD COLUMN IF NOT EXISTS offered_sources jsonb;
                CREATE TABLE IF NOT EXISTS tenant_access_denial (
                    id bigserial PRIMARY KEY,
                    user_id text,
                    tenant_id text,
                    requested text NOT NULL,
                    surface text NOT NULL,
                    at timestamptz NOT NULL DEFAULT now()
                );
            """)
            import json

            for t in SEED:
                c.execute(
                    "INSERT INTO tenant (tenant_id, config) VALUES (%s, %s) "
                    "ON CONFLICT (tenant_id) DO UPDATE SET config = EXCLUDED.config, updated_at = now()",
                    (t.tenant_id, json.dumps(asdict(t))),
                )
            first_run = not c.execute("SELECT 1 FROM user_tenant LIMIT 1").fetchone()
            if first_run:
                for u in _app_users():
                    domain = str(u["email"] or "").rsplit("@", 1)[-1].lower()
                    tid = DEMO_EMAIL_TENANT.get(domain, REFERENCE_TENANT)
                    c.execute(
                        "INSERT INTO user_tenant (user_id, tenant_id, assigned_by) VALUES (%s, %s, 'initial mapping') "
                        "ON CONFLICT DO NOTHING",
                        (u["id"], tid),
                    )
        _ready = True


_SELECT = ("SELECT t.config, s.modules AS set_modules, s.profile AS set_profile, s.brand AS set_brand, "
           "s.added_sources FROM tenant t "
           "LEFT JOIN tenant_setup s USING (tenant_id)")


def _tenant(row: dict[str, Any] | None) -> Tenant | None:
    """A tenant from its stored configuration, with what its administrator set (modules, profile) on top."""
    if not row:
        return None
    cfg = dict(row["config"])
    if row.get("set_modules") is not None:
        cfg["modules"] = tuple(row["set_modules"])
    if row.get("set_profile") is not None:
        cfg["profile"] = {**(cfg.get("profile") or {}), **row["set_profile"]}
    if row.get("set_brand") is not None:
        cfg["brand"] = row["set_brand"]
    if row.get("added_sources"):
        seed = tuple(cfg.get("source_databases") or ())
        cfg["source_databases"] = seed + tuple(d for d in row["added_sources"] if d not in seed)
    return Tenant(**cfg)


def _load(tenant_id: str) -> Tenant | None:
    ensure()
    with psycopg.connect(_dsn(DB), row_factory=dict_row) as c:
        row = c.execute(_SELECT + " WHERE t.tenant_id=%s", (tenant_id,)).fetchone()
    return _tenant(row)


def set_setup(tenant_id: str, actor: str, modules: list[str] | None = None, profile: dict[str, Any] | None = None,
              brand: dict[str, Any] | None = None, home_widgets: list[str] | None = None) -> None:
    """An administrator sets the organisation's modules, profile, brand and/or the AI Cockpit's widget list."""
    import json

    ensure()
    with psycopg.connect(_dsn(DB), autocommit=True) as c:
        c.execute(
            "INSERT INTO tenant_setup (tenant_id, modules, profile, brand, home_widgets, updated_by) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (tenant_id) DO UPDATE SET modules = coalesce(EXCLUDED.modules, tenant_setup.modules), "
            "profile = coalesce(EXCLUDED.profile, tenant_setup.profile), brand = coalesce(EXCLUDED.brand, tenant_setup.brand), "
            "home_widgets = coalesce(EXCLUDED.home_widgets, tenant_setup.home_widgets), "
            "updated_by = EXCLUDED.updated_by, updated_at = now()",
            (tenant_id, json.dumps(modules) if modules is not None else None,
             json.dumps(profile) if profile is not None else None,
             json.dumps(brand) if brand is not None else None,
             json.dumps(home_widgets) if home_widgets is not None else None, actor),
        )
    invalidate()


def add_source_database(tenant_id: str, database: str, actor: str) -> None:
    """An administrator adds a source database to the organisation (Admin → Data operations): from now on its scope,
    catalog and chat read it like the seed's source systems. Idempotent."""
    import json

    ensure()
    with psycopg.connect(_dsn(DB), autocommit=True) as c:
        c.execute(
            "INSERT INTO tenant_setup (tenant_id, added_sources, updated_by) VALUES (%s, %s, %s) "
            "ON CONFLICT (tenant_id) DO UPDATE SET added_sources = (SELECT jsonb_agg(DISTINCT x) FROM jsonb_array_elements("
            "coalesce(tenant_setup.added_sources, '[]'::jsonb) || EXCLUDED.added_sources) AS x), "
            "updated_by = EXCLUDED.updated_by, updated_at = now()",
            (tenant_id, json.dumps([database]), actor),
        )
    invalidate()


def offer_source_database(tenant_id: str, database: str, actor: str) -> None:
    """A platform administrator provisions a database of the shared server for one organisation: its administrator can
    then connect it in Admin → Data operations. Idempotent."""
    import json

    ensure()
    with psycopg.connect(_dsn(DB), autocommit=True) as c:
        c.execute(
            "INSERT INTO tenant_setup (tenant_id, offered_sources, updated_by) VALUES (%s, %s, %s) "
            "ON CONFLICT (tenant_id) DO UPDATE SET offered_sources = (SELECT jsonb_agg(DISTINCT x) FROM "
            "jsonb_array_elements(coalesce(tenant_setup.offered_sources, '[]'::jsonb) || EXCLUDED.offered_sources) AS x), "
            "updated_by = EXCLUDED.updated_by, updated_at = now()",
            (tenant_id, json.dumps([database]), actor),
        )


def offered_sources(tenant_id: str) -> list[str]:
    """The databases provisioned for this organisation (``offer_source_database``)."""
    ensure()
    with psycopg.connect(_dsn(DB), row_factory=dict_row) as c:
        row = c.execute(
            "SELECT offered_sources FROM tenant_setup WHERE tenant_id = %s",
            (tenant_id,),
        ).fetchone()
    return list((row or {}).get("offered_sources") or [])


def home_widgets(tenant_id: str) -> list[str] | None:
    """The AI Cockpit widget list an administrator stored for this organisation, or None (never set: the default)."""
    ensure()
    with psycopg.connect(_dsn(DB)) as c:
        row = c.execute("SELECT home_widgets FROM tenant_setup WHERE tenant_id=%s", (tenant_id,)).fetchone()
    return list(row[0]) if row and row[0] is not None else None


def for_user(user_id: str | None) -> Tenant | None:
    """The tenant of this person, or None (no data for them)."""
    if not user_id:
        return None
    hit = _cache.get(user_id)
    if hit and time.time() - hit[0] < _TTL:
        return hit[1]
    ensure()
    with psycopg.connect(_dsn(DB), row_factory=dict_row) as c:
        row = c.execute(
            _SELECT + " JOIN user_tenant u USING (tenant_id) WHERE u.user_id=%s", (user_id,)
        ).fetchone()
    if row is None and claim_invitation(user_id):
        # invited by an organisation administrator and the account now exists: assigned once, then read again
        with psycopg.connect(_dsn(DB), row_factory=dict_row) as c:
            row = c.execute(
                _SELECT + " JOIN user_tenant u USING (tenant_id) WHERE u.user_id=%s", (user_id,)
            ).fetchone()
    tenant = _tenant(row)
    _cache[user_id] = (time.time(), tenant)
    return tenant


def all_tenants() -> list[Tenant]:
    ensure()
    with psycopg.connect(_dsn(DB), row_factory=dict_row) as c:
        return [_tenant(r) for r in c.execute(_SELECT + " ORDER BY t.tenant_id")]


def record_denial(user_id: str | None, tenant_id: str | None, requested: str, surface: str) -> None:
    """Security evidence: someone asked for data outside their tenant."""
    try:
        ensure()
        with psycopg.connect(_dsn(DB), autocommit=True) as c:
            c.execute(
                "INSERT INTO tenant_access_denial (user_id, tenant_id, requested, surface) VALUES (%s, %s, %s, %s)",
                (user_id, tenant_id, requested, surface),
            )
    except Exception:  # noqa: BLE001 — evidence is best effort, the denial itself is not
        pass


def require(request: Request | None) -> Tenant:
    """The caller's tenant, or 403. Use in every route that reads tenant data."""
    uid = request.headers.get(USER_HEADER) if request is not None else None
    tenant = for_user(uid)
    if tenant is None:
        raise HTTPException(403, "Your account is not assigned to an organisation yet. Ask an administrator.")
    return tenant


def require_kind(request: Request | None, kind: str) -> Tenant:
    tenant = require(request)
    if tenant.dashboard_kind != kind:
        record_denial(request.headers.get(USER_HEADER) if request else None, tenant.tenant_id, f"dashboard:{kind}", "dashboard")
        raise HTTPException(403, "This page belongs to another organisation's workspace.")
    return tenant


def tenant_database(user_id: str | None, requested: str | None) -> str:
    """The one catalog database this person's chat may use. A request for any other database is denied (403) and
    recorded."""
    tenant = for_user(user_id)
    if tenant is None:
        raise HTTPException(403, "Your account is not assigned to an organisation yet. Ask an administrator.")
    if requested and requested.strip().casefold() != tenant.catalog_database.casefold():
        record_denial(user_id, tenant.tenant_id, requested, "chat")
        raise HTTPException(403, "That data belongs to another organisation.")
    return tenant.catalog_database


def invalidate(user_id: str | None = None) -> None:
    if user_id:
        _cache.pop(user_id, None)
    else:
        _cache.clear()


# Routes of the credit-risk workspace that are product-wide (chat models, speech, chat pages, the chat home's own
# endpoints, which answer per tenant): every other route of those modules belongs to the credit-risk workspace.
SHARED_PATHS = (
    "/api/ecl-dashboard/chat-models",
    "/api/ecl-dashboard/transcribe",
    "/api/ecl-dashboard/proactive",
    "/api/chat-suggestions",
    "/api/openui/",
    "/api/oiu/",
)


def require_module(request: Request | None, module: str) -> Tenant:
    tenant = require(request)
    if not tenant.has_module(module):
        record_denial(request.headers.get(USER_HEADER) if request else None, tenant.tenant_id, f"module:{module}", "module")
        raise HTTPException(403, "This page belongs to a module your organisation does not use.")
    # the module limited to named people or business functions (Admin → Modules → Access; owner, 20 Nov 2026)
    uid = request.headers.get(USER_HEADER) if request is not None else None
    if uid:
        from auto_ontology.server.packs import admin as packs_admin  # noqa: PLC0415 — packs.admin imports this module

        if not packs_admin.person_has_module(tenant.tenant_id, uid, module):
            record_denial(uid, tenant.tenant_id, f"module:{module}:person", "module")
            raise HTTPException(403, "Your administrator has not given you access to this module.")
    return tenant


def ecl_workspace(request: Request) -> None:
    """Router dependency: the credit-risk workspace's own tools (reports, decks, tasks, automations and tests that
    still read the credit-risk database directly) are for organisations with the credit_risk module. Product-wide
    routes pass. Its dashboard is a pack like every other organisation's."""
    path = request.url.path
    if any(path == p or (p.endswith("/") and path.startswith(p)) for p in SHARED_PATHS):
        return
    require_module(request, "credit_risk")


# ----------------------------------------------------------------------------------------------- API


@router.get("/tenancy/me")
async def me(request: Request) -> dict[str, Any]:
    """The signed-in person's organisation: name, wording and labels for the app chrome. 403 without one."""
    tenant = await run_in_threadpool(require, request)
    return tenant.public()


# ----------------------------------------------------------------------------------------------- who administers what
#
# Two kinds of administrator, never confused (security review of 9 Nov 2026, P0):
#
#   - an ORGANISATION administrator administers their own tenant only: the frontend role is exactly ``admin`` (no
#     substring, no comma-joined list) AND the person is assigned to that tenant in ``user_tenant``. Checked with
#     ``is_org_admin(user_id, tenant_id)``.
#   - a PLATFORM administrator may put people in organisations and list every person of every organisation. That is
#     the operator, not a customer: their frontend user id is in the env allow-list ``PLATFORM_ADMIN_USER_IDS``
#     (comma-separated Better Auth user ids; ids, not emails, because an email can be changed by its owner) AND their
#     role is exactly ``admin``. Unset or empty ⇒ nobody is a platform administrator (fail closed).
#
# Every lookup that fails (no database, unknown user) answers "not an administrator".

ADMIN_ROLE = "admin"
PLATFORM_ADMINS_ENV = "PLATFORM_ADMIN_USER_IDS"


def _user_role(user_id: str) -> str | None:
    """The frontend role of this person, exactly as stored, or None."""
    try:
        with psycopg.connect(_dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as c:
            row = c.execute('SELECT role FROM frontend."user" WHERE id=%s', (user_id,)).fetchone()
        return None if row is None or row[0] is None else str(row[0])
    except Exception:  # noqa: BLE001 — unknown ⇒ not an administrator
        return None


def _assigned_tenant(user_id: str) -> str | None:
    """The tenant this person is assigned to, read fresh (not the 30 s cache): a moved person loses rights at once."""
    try:
        ensure()
        with psycopg.connect(_dsn(DB)) as c:
            row = c.execute("SELECT tenant_id FROM user_tenant WHERE user_id=%s", (user_id,)).fetchone()
        return str(row[0]) if row else None
    except Exception:  # noqa: BLE001 — unknown ⇒ no tenant
        return None


def has_admin_role(role: str | None) -> bool:
    """Exactly the ``admin`` role. ``not_admin_really`` or ``admin,viewer`` is not an administrator."""
    return role == ADMIN_ROLE


def platform_admin_ids() -> frozenset[str]:
    raw = os.environ.get(PLATFORM_ADMINS_ENV) or ""
    return frozenset(i.strip() for i in raw.split(",") if i.strip())


def is_platform_admin(user_id: str | None) -> bool:
    """May assign people to organisations and see every organisation's people (see the block above)."""
    uid = (user_id or "").strip()
    if not uid or uid not in platform_admin_ids():
        return False
    return has_admin_role(_user_role(uid))


def is_org_admin(user_id: str | None, tenant_id: str | None) -> bool:
    """An administrator of THIS organisation: the exact admin role and assigned to this tenant."""
    uid = (user_id or "").strip()
    if not uid or not tenant_id:
        return False
    if not has_admin_role(_user_role(uid)):
        return False
    return _assigned_tenant(uid) == tenant_id


def _is_admin(user_id: str | None, tenant_id: str | None = None) -> bool:
    """Kept for older callers: an administrator of ``tenant_id`` or, without one, of the organisation the person is
    assigned to (never of another one). New code calls ``is_org_admin`` or ``is_platform_admin``."""
    uid = (user_id or "").strip()
    if not uid:
        return False
    return is_org_admin(uid, tenant_id or _assigned_tenant(uid))


async def _require_platform_admin(request: Request) -> str:
    uid = (request.headers.get(USER_HEADER) or "").strip()
    if not await run_in_threadpool(is_platform_admin, uid):
        await run_in_threadpool(record_denial, uid or None, None, "tenancy:assignments", "admin")
        raise HTTPException(403, "Platform administrators only.")
    return uid


def _assignment_rows() -> list[dict[str, Any]]:
    ensure()
    with psycopg.connect(_dsn(DB), row_factory=dict_row) as c:
        return c.execute("SELECT user_id, tenant_id, assigned_by, assigned_at FROM user_tenant").fetchall()


def people_of(tenant_id: str) -> frozenset[str]:
    """The user ids assigned to this organisation (read fresh)."""
    ensure()
    with psycopg.connect(_dsn(DB)) as c:
        return frozenset(str(r[0]) for r in c.execute("SELECT user_id FROM user_tenant WHERE tenant_id=%s", (tenant_id,)))


def _write_assignment(user_id: str, tenant_id: str, actor: str) -> None:
    with psycopg.connect(_dsn(DB), autocommit=True) as c:
        c.execute(
            "INSERT INTO user_tenant (user_id, tenant_id, assigned_by) VALUES (%s, %s, %s) "
            "ON CONFLICT (user_id) DO UPDATE SET tenant_id=EXCLUDED.tenant_id, assigned_by=EXCLUDED.assigned_by, assigned_at=now()",
            (user_id, tenant_id, actor),
        )


@router.get("/tenancy/assignments")
async def assignments(request: Request) -> dict[str, Any]:
    """Platform administrators: who works for which organisation, across organisations. An organisation's own
    administrator sees their people on the organisation's admin page (packs/admin), never this list."""
    await _require_platform_admin(request)

    def read() -> dict[str, Any]:
        users = {u["id"]: u["email"] for u in _app_users()}
        mapped = {r["user_id"]: r for r in _assignment_rows()}
        return {
            "tenants": [{"tenant_id": t.tenant_id, "display_name": t.display_name} for t in all_tenants()],
            "people": [
                {"user_id": k, "email": v, "tenant_id": mapped[k]["tenant_id"] if k in mapped else None,
                 "assigned_by": mapped[k]["assigned_by"] if k in mapped else None}
                for k, v in users.items()
            ],
        }

    return await run_in_threadpool(read)


def display_name(name: str | None, email: str | None) -> str:
    """A person's name for labels, never their e-mail (UI/UX audit H2): the stored name when it is one; when it is
    empty or is itself an e-mail address, the e-mail's local part as words (``daan.kuipers@x`` → ``Daan Kuipers``)."""
    n = (name or "").strip()
    if n and "@" not in n:
        return n
    local = (email or n).split("@", 1)[0]
    words = [w for w in local.replace("_", ".").replace("-", ".").split(".") if w]
    return " ".join(w[:1].upper() + w[1:] for w in words) or n or (email or "")


def _accounts() -> list[dict[str, Any]]:
    """Every account that can sign in (id, name, email, role), from the frontend's user table."""
    try:
        with psycopg.connect(_dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology")), row_factory=dict_row) as c:
            return c.execute('SELECT id, name, email, role FROM frontend."user" ORDER BY lower(coalesce(name, email))').fetchall()
    except Exception:  # noqa: BLE001 — no frontend schema yet: nobody
        return []


@router.get("/tenancy/accounts")
async def accounts(request: Request, scope: str = "organisation") -> dict[str, Any]:
    """Admin → Accounts and invitations (UI/UX audit AD4): the accounts an administrator may see.

    ``scope=organisation`` (the default) is the caller's own organisation only, for an organisation administrator and
    a platform administrator alike, so the bank's admin page never lists another organisation's people.
    ``scope=all`` is the explicit platform view (every organisation, each account labelled with its organisation) and
    only a platform administrator gets it. Anyone else: 403."""
    uid = (request.headers.get(USER_HEADER) or "").strip()
    if scope not in ("organisation", "all"):
        raise HTTPException(422, "scope must be organisation or all.")

    def read() -> dict[str, Any]:
        platform = is_platform_admin(uid)
        own = _assigned_tenant(uid) if uid else None
        if scope == "all" and not platform:
            record_denial(uid or None, own, "tenancy:accounts:all", "admin")
            raise HTTPException(403, "Platform administrators only.")
        if not platform and not (own and is_org_admin(uid, own)):
            record_denial(uid or None, own, "tenancy:accounts", "admin")
            raise HTTPException(403, "Administrators only.")
        tenants = {t.tenant_id: t.display_name for t in all_tenants()}
        mapped = {r["user_id"]: r["tenant_id"] for r in _assignment_rows()}
        rows = []
        for a in _accounts():
            tid = mapped.get(a["id"])
            if scope == "organisation" and (own is None or tid != own):
                continue
            rows.append({"id": a["id"], "name": display_name(a.get("name"), a.get("email")), "email": a.get("email") or "",
                         "role": a.get("role") or "viewer", "tenant_id": tid,
                         "organisation": tenants.get(tid) if tid else None})
        return {
            "scope": scope,
            "platform_admin": platform,
            "organisation": {"tenant_id": own, "display_name": tenants.get(own)} if own else None,
            "accounts": rows,
        }

    return await run_in_threadpool(read)


class Assign(BaseModel):
    tenant_id: str


@router.put("/tenancy/assignments/{user_id}")
async def assign(user_id: str, body: Assign, request: Request) -> dict[str, Any]:
    """Platform administrators: put a person in an organisation (their data access follows)."""
    admin = await _require_platform_admin(request)
    if body.tenant_id not in {t.tenant_id for t in await run_in_threadpool(all_tenants)}:
        raise HTTPException(422, "Unknown organisation.")
    await run_in_threadpool(_write_assignment, user_id, body.tenant_id, admin)
    invalidate(user_id)
    return {"user_id": user_id, "tenant_id": body.tenant_id}


# ----------------------------------------------------------------------------------------------- an organisation's own people
#
# Screen audit of 20 Nov 2026 (Accounts and invitations, H): an organisation's administrator could not add or remove
# anyone, because invitations and assignments were platform-administrator only. These routes give the organisation
# administrator exactly that, for their own organisation and nothing else:
#
#   - an invitation is the existing invite link (the frontend's ``invitations`` table, 48 h) plus a pending row here
#     that binds the address to the inviting administrator's organisation. When the invited person's account exists
#     (they redeemed the link), their first request claims the row (``for_user``) and they are assigned,
#     ``assigned_by`` the inviter.
#   - removing a person takes them out of the organisation (no data from their next request on); the account stays,
#     unassigned, and the frontend ends its sessions. Nobody removes themselves or a platform administrator.
#
# Every change is in the organisation's admin audit trail (org_admin_audit), a removal with its reason.

INVITE_CLAIM_DAYS = 7  # a pending row older than this is never claimed (the link itself lives 48 h)
_ORG_DDL = """
CREATE TABLE IF NOT EXISTS tenant_invitation (
    email text PRIMARY KEY,
    tenant_id text NOT NULL REFERENCES tenant(tenant_id),
    role text NOT NULL DEFAULT 'viewer',
    invited_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
"""
_org_ready: set[str] = set()


def _org_ensure() -> None:
    ensure()
    if DB in _org_ready:
        return
    with psycopg.connect(_dsn(DB), autocommit=True) as c:
        c.execute(_ORG_DDL)
    _org_ready.add(DB)


def _org_audit(tenant_id: str, actor: str, action: str, subject: str | None, detail: dict[str, Any],
               reason: str | None) -> None:
    """The organisation's admin audit trail (the table packs/admin.py owns and shows under People)."""
    import json

    from auto_ontology.server.packs import admin as packs_admin  # noqa: PLC0415 — packs.admin imports this module

    packs_admin._ensure()
    with psycopg.connect(_dsn(DB), autocommit=True) as c:
        c.execute("INSERT INTO org_admin_audit (tenant_id, actor, action, subject, detail, reason) VALUES (%s,%s,%s,%s,%s,%s)",
                  (tenant_id, actor, action, subject, json.dumps(detail), reason))


def _user_email(user_id: str) -> str | None:
    try:
        with psycopg.connect(_dsn(os.environ.get("POSTGRES_DATABASE", "auto_ontology"))) as c:
            row = c.execute('SELECT email FROM frontend."user" WHERE id=%s', (user_id,)).fetchone()
        return None if row is None or row[0] is None else str(row[0]).strip().lower()
    except Exception:  # noqa: BLE001 — no account: nothing to claim
        return None


def claim_invitation(user_id: str) -> str | None:
    """Assign a person who has no organisation yet to the organisation that invited their address, once. Returns the
    tenant id, or None (no pending invitation: they stay unassigned, fail closed)."""
    uid = (user_id or "").strip()
    if not uid:
        return None
    try:
        _org_ensure()
    except Exception:  # noqa: BLE001 — no store: nothing to claim
        return None
    email = _user_email(uid)
    if not email:
        return None
    with psycopg.connect(_dsn(DB), autocommit=True, row_factory=dict_row) as c:
        if c.execute("SELECT 1 FROM user_tenant WHERE user_id=%s", (uid,)).fetchone():
            return None
        row = c.execute(
            "DELETE FROM tenant_invitation WHERE email=%s AND created_at > now() - make_interval(days => %s) "
            "RETURNING tenant_id, invited_by", (email, INVITE_CLAIM_DAYS)).fetchone()
        if not row:
            return None
        c.execute("INSERT INTO user_tenant (user_id, tenant_id, assigned_by) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                  (uid, row["tenant_id"], row["invited_by"]))
    _org_audit(row["tenant_id"], row["invited_by"], "person.joined", uid, {"email": email}, None)
    invalidate(uid)
    return str(row["tenant_id"])


def _require_org_admin(request: Request) -> tuple[str, str]:
    """The caller and their organisation, when they administer it; else 403 (recorded)."""
    uid = (request.headers.get(USER_HEADER) or "").strip()
    own = _assigned_tenant(uid) if uid else None
    if not own or not is_org_admin(uid, own):
        record_denial(uid or None, own, "tenancy:organisation", "admin")
        raise HTTPException(403, "Only an administrator of your organisation can manage its people.")
    return uid, own


class OrgInvite(BaseModel):
    email: str
    role: str = "viewer"


@router.get("/tenancy/organisation/invitations")
async def org_invitations(request: Request) -> dict[str, Any]:
    """The pending invitations of the caller's organisation (organisation administrators)."""
    _uid, own = await run_in_threadpool(_require_org_admin, request)

    def read() -> dict[str, Any]:
        _org_ensure()
        with psycopg.connect(_dsn(DB), row_factory=dict_row) as c:
            rows = c.execute("SELECT email, role, invited_by, created_at FROM tenant_invitation WHERE tenant_id=%s "
                             "ORDER BY created_at DESC", (own,)).fetchall()
        return {"tenant_id": own, "invitations": rows}

    return await run_in_threadpool(read)


@router.post("/tenancy/organisation/invitations")
async def org_invite(body: OrgInvite, request: Request) -> dict[str, Any]:
    """Bind an address to the caller's organisation (the frontend makes the invite link only after this succeeded).
    An address that already has an account is refused: moving a person between organisations stays a platform
    administrator's act."""
    uid, own = await run_in_threadpool(_require_org_admin, request)
    email = body.email.strip().lower()
    if "@" not in email or len(email) > 320:
        raise HTTPException(422, "A valid email is required.")
    if body.role not in ("admin", "viewer"):
        raise HTTPException(422, "Role must be admin or viewer.")
    role = body.role

    def write() -> dict[str, Any]:
        _org_ensure()
        if any(str(u.get("email") or "").strip().lower() == email for u in _app_users()):
            raise HTTPException(409, "A user with this email already exists. A platform administrator can move them.")
        with psycopg.connect(_dsn(DB), autocommit=True) as c:
            c.execute("INSERT INTO tenant_invitation (email, tenant_id, role, invited_by) VALUES (%s,%s,%s,%s) "
                      "ON CONFLICT (email) DO UPDATE SET tenant_id=EXCLUDED.tenant_id, role=EXCLUDED.role, "
                      "invited_by=EXCLUDED.invited_by, created_at=now()", (email, own, role, uid))
        _org_audit(own, uid, "person.invited", email, {"role": role}, None)
        return {"tenant_id": own, "email": email, "role": role}

    return await run_in_threadpool(write)


@router.delete("/tenancy/organisation/invitations/{email}")
async def org_uninvite(email: str, request: Request) -> dict[str, Any]:
    """Withdraw a pending invitation of the caller's organisation (another organisation's row is never touched)."""
    uid, own = await run_in_threadpool(_require_org_admin, request)
    address = email.strip().lower()

    def write() -> dict[str, Any]:
        _org_ensure()
        with psycopg.connect(_dsn(DB), autocommit=True) as c:
            gone = c.execute("DELETE FROM tenant_invitation WHERE email=%s AND tenant_id=%s", (address, own)).rowcount
        if not gone:
            raise HTTPException(404, "No pending invitation for that address in your organisation.")
        _org_audit(own, uid, "person.invitation_withdrawn", address, {}, None)
        return {"email": address, "withdrawn": True}

    return await run_in_threadpool(write)


class OrgRemove(BaseModel):
    reason: str


@router.post("/tenancy/organisation/members/{user_id}/remove")
async def org_remove(user_id: str, body: OrgRemove, request: Request) -> dict[str, Any]:
    """Take a person out of the caller's organisation, with a reason. From their next request they see no data."""
    uid, own = await run_in_threadpool(_require_org_admin, request)
    reason = (body.reason or "").strip()
    if len(reason) < 5:
        raise HTTPException(422, "Give a reason of at least a few words.")
    if user_id == uid:
        raise HTTPException(409, "You cannot remove yourself; ask another administrator.")

    def write() -> dict[str, Any]:
        if _assigned_tenant(user_id) != own:
            raise HTTPException(404, "That person is not in your organisation.")
        if is_platform_admin(user_id):
            raise HTTPException(409, "A platform administrator is removed by the platform operator.")
        with psycopg.connect(_dsn(DB), autocommit=True) as c:
            c.execute("DELETE FROM user_tenant WHERE user_id=%s AND tenant_id=%s", (user_id, own))
        invalidate(user_id)
        _org_audit(own, uid, "person.removed", user_id, {}, reason)
        return {"user_id": user_id, "removed": True}

    return await run_in_threadpool(write)
