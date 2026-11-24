"""The plugins the Chief of Staff and its team could work with (owner, 19 Nov 2026: "plugins like Outlook, SharePoint and
other systems, maybe Bloomberg — think big"), shown in Admin → Agents (the Agent Studio's Plugins tab).

Every plugin says what agents could read, what they could only draft (a person sends, books, posts or approves), and
what connecting it needs. Its status is never invented: **connected** only for what this platform reaches today (the
organisation's warehouse, its document library, web search when switched on, the public market data of Predictive
Intelligence when switched on); every other plugin's connector is not built here, and an administrator can **request**
it, with a reason (the setting ``plugins.requested``, kept in the organisation's admin audit) — the list of requests is
the backlog for the integrations to build. Nothing here connects to an outside system or holds its credentials.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class Plugin:
    id: str
    name: str
    vendor: str
    category: str
    summary: str
    reads: tuple[str, ...]
    drafts: tuple[str, ...]
    needs: tuple[str, ...]
    agents: tuple[str, ...]  # the team agents it would serve (team.TEAM ids; "chief_of_staff" for the lead)
    built: bool = False  # the platform reaches it today


_M365 = ("A Microsoft Entra app registration with admin consent", "Microsoft Graph permissions, read-only first",
         "Data stays in the organisation's Microsoft 365 tenant; agents see only what the person may open")

CATALOGUE: tuple[Plugin, ...] = (
    # --- what the platform reaches today
    Plugin("warehouse", "Organisation warehouse", "Frontier Finance", "Connected today",
           "The organisation's own data: general ledger, plans, operations, capex and the forecast series.",
           ("Catalogued tables and columns, read-only SQL with the query as evidence",), (),
           ("Nothing more: the catalogue and its read-only login are in place",),
           ("chief_of_staff", "data_config", "planning_forecasting", "variance_commentary", "budget_control"), True),
    Plugin("documents", "Document library", "Frontier Finance", "Connected today",
           "Policies, board papers and reports uploaded to the platform, searched with access checked per person.",
           ("Passages of documents the person may open, cited",), (), ("Nothing more",),
           ("chief_of_staff", "variance_commentary", "management_reporting"), True),
    Plugin("web", "Web search", "Frontier Finance", "Connected today",
           "Public news and context for an answer; never a source of the organisation's own figures.",
           ("Public web pages, cited",), (), ("Switched on in the Chief of Staff settings (web.enabled)",),
           ("chief_of_staff", "management_reporting"), True),
    Plugin("public_markets", "Public macro and market data", "ECB · NASA POWER · World Bank", "Connected today",
           "Exchange rates, weather and commodity series for forecast drivers (Predictive Intelligence).",
           ("Published series with their licence and source link",), ("A driver proposal for a forecast",),
           ("Switched on in Predictive Intelligence → Test & drivers",), ("planning_forecasting", "scenario_planning"), True),
    # --- Microsoft 365
    Plugin("outlook", "Outlook mail and calendar", "Microsoft 365", "Productivity",
           "The person's mail and calendar: find the latest numbers someone sent, prepare a meeting, follow up.",
           ("Mail the person can read (search, one message)", "Calendar availability and meetings"),
           ("A draft email the person sends", "A meeting invitation the person sends"), _M365,
           ("chief_of_staff", "management_reporting")),
    Plugin("sharepoint", "SharePoint and OneDrive", "Microsoft 365", "Productivity",
           "Budget files, board packs and policies where the finance team keeps them.",
           ("Files and pages the person may open, cited by path and version",),
           ("A new file in a draft folder the person moves",), _M365,
           ("chief_of_staff", "data_config", "management_reporting")),
    Plugin("teams", "Microsoft Teams", "Microsoft 365", "Productivity",
           "Channel decisions and threads about a variance or a forecast.",
           ("Messages in channels the person is a member of",), ("A message the person posts",), _M365,
           ("chief_of_staff",)),
    Plugin("excel", "Excel workbooks", "Microsoft 365", "Productivity",
           "Planning workbooks and their named ranges, read as tables.",
           ("Workbook tables and named ranges",), ("A new workbook with the answer's tables",), _M365,
           ("data_config", "planning_forecasting", "budget_control")),
    Plugin("google", "Google Workspace", "Google", "Productivity",
           "Gmail, Calendar, Drive and Sheets for organisations on Google.",
           ("Mail, files and sheets the person may open",), ("A draft email or document",),
           ("A Google Cloud OAuth client with domain-wide consent", "Read-only scopes first"), ("chief_of_staff",)),
    Plugin("slack", "Slack", "Salesforce", "Productivity",
           "Finance channels and threads.", ("Messages in channels the person is in",), ("A message the person posts",),
           ("A Slack app installed by a workspace admin",), ("chief_of_staff",)),
    # --- market and reference data
    Plugin("bloomberg", "Bloomberg", "Bloomberg L.P.", "Market data",
           "Prices, curves, FX, fundamentals and news for drivers, peers and the market context.",
           ("Reference and pricing data the licence covers (Data License / B-PIPE / BQL)", "News headlines"), (),
           ("A Bloomberg Data License or B-PIPE entitlement", "The licence's terms on storing and showing data",
            "A server-side connection with the organisation's credentials"),
           ("planning_forecasting", "scenario_planning", "management_reporting")),
    Plugin("lseg", "LSEG Workspace (Refinitiv)", "LSEG", "Market data",
           "Market data, estimates and filings.", ("Prices, estimates and filings the licence covers",), (),
           ("An LSEG Data Platform licence and API key",), ("planning_forecasting", "management_reporting")),
    Plugin("capiq", "S&P Capital IQ", "S&P Global", "Market data",
           "Company financials and peer comparisons.", ("Peer financials and multiples",), (),
           ("A Capital IQ API entitlement",), ("variance_commentary", "management_reporting")),
    Plugin("factset", "FactSet", "FactSet", "Market data",
           "Fundamentals, estimates and ownership.", ("Fundamentals and consensus estimates",), (),
           ("A FactSet API subscription",), ("planning_forecasting", "management_reporting")),
    Plugin("platts", "Platts price assessments", "S&P Global Commodity Insights", "Market data",
           "Crude, product and gas price assessments for an energy company's drivers and scenarios.",
           ("Daily and monthly assessments the subscription covers",), ("A driver proposal for a forecast",),
           ("A Platts market data subscription and API key",), ("planning_forecasting", "scenario_planning")),
    Plugin("argus", "Argus Media", "Argus", "Market data",
           "Energy and commodity prices.", ("Assessments the subscription covers",), (),
           ("An Argus Direct API subscription",), ("scenario_planning",)),
    # --- ERP and finance systems
    Plugin("sap", "SAP S/4HANA", "SAP", "ERP and finance",
           "Postings, open items, commitments and master data straight from the ERP.",
           ("Journal entries, open items and commitments (read-only OData)",), ("A posting proposal a controller books",),
           ("A technical user with read-only roles", "SAP BTP or an OData gateway"),
           ("data_config", "budget_control", "variance_commentary")),
    Plugin("oracle", "Oracle Fusion Cloud ERP", "Oracle", "ERP and finance",
           "General ledger, payables and receivables.", ("Balances and transactions (REST, read-only)",), (),
           ("An integration user with read-only roles",), ("data_config", "budget_control")),
    Plugin("dynamics", "Dynamics 365 Finance", "Microsoft", "ERP and finance",
           "General ledger and budgets.", ("Ledger and budget register entries",), (), _M365[:2],
           ("data_config", "budget_control")),
    Plugin("workday", "Workday Financials and HCM", "Workday", "ERP and finance",
           "Headcount, payroll cost and ledger for workforce planning.", ("Headcount and cost by cost centre",), (),
           ("An integration system user and a read-only report",), ("planning_forecasting", "budget_control")),
    Plugin("anaplan", "Anaplan", "Anaplan", "ERP and finance",
           "Planning models and versions kept in Anaplan.", ("Modules and versions exported as lists",),
           ("A import file for a planner to load",), ("An Anaplan integration user",), ("planning_forecasting",)),
    Plugin("kyriba", "Kyriba", "Kyriba", "ERP and finance",
           "Cash positions and forecasts for treasury.", ("Bank balances and cash forecasts",), (),
           ("A Kyriba API client",), ("planning_forecasting", "budget_control")),
    Plugin("coupa", "Coupa", "Coupa", "ERP and finance",
           "Purchase requests, orders and spend.", ("Requisitions, orders and invoices",), (),
           ("A Coupa API key with read scopes",), ("budget_control",)),
    Plugin("blackline", "BlackLine", "BlackLine", "ERP and finance",
           "Reconciliations and close tasks.", ("Reconciliation status and close tasks",), (),
           ("A BlackLine API client",), ("variance_commentary",)),
    # --- BI, data and CRM
    Plugin("powerbi", "Power BI", "Microsoft", "BI and data",
           "Existing reports and semantic models.", ("Datasets and report pages the person may open",), (), _M365[:2],
           ("data_config", "management_reporting")),
    Plugin("tableau", "Tableau", "Salesforce", "BI and data",
           "Existing workbooks and data sources.", ("Published data sources",), (), ("A Tableau personal access token",),
           ("data_config",)),
    Plugin("snowflake", "Snowflake", "Snowflake", "BI and data",
           "A second warehouse alongside the organisation's own.", ("Catalogued schemas, read-only",), (),
           ("A read-only role and a key-pair user", "Its schemas ingested into the catalogue"), ("data_config",)),
    Plugin("databricks", "Databricks", "Databricks", "BI and data",
           "Lakehouse tables and Unity Catalog.", ("Catalogued tables, read-only",), (),
           ("A service principal with read access",), ("data_config",)),
    Plugin("salesforce", "Salesforce", "Salesforce", "BI and data",
           "Pipeline and bookings for revenue forecasts.", ("Opportunities and bookings",), (),
           ("A connected app with read-only scopes",), ("planning_forecasting", "variance_commentary")),
)
BY_ID = {p.id: p for p in CATALOGUE}


def _connected(p: Plugin, tenant_id: str, settings: dict[str, Any]) -> bool:
    if not p.built:
        return False
    if p.id == "web":
        return bool(settings.get("web.enabled", True))
    if p.id == "public_markets":
        try:
            from auto_ontology.server.predict import external  # noqa: PLC0415

            return bool(external.enabled(tenant_id))
        except Exception:  # noqa: BLE001 — no predictive store: not connected
            return False
    return True


def view(tenant_id: str, settings: dict[str, Any]) -> list[dict[str, Any]]:
    """Every plugin with its status for this organisation: connected, requested (with who, when and why), or not."""
    requested = set(settings.get("plugins.requested") or [])
    out = []
    for p in CATALOGUE:
        on = _connected(p, tenant_id, settings)
        status = "connected" if on else "requested" if p.id in requested else "available" if p.built else "not_connected"
        out.append({**asdict(p), "status": status, "requested": p.id in requested})
    return out
