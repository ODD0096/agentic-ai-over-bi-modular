"""Reading an organisation's warehouse for Budgeting & FP&A (ADR-FPA-002).

Every read goes through the module's data contract: the organisation's binding (``modules/budgeting_fpa/data/
bindings/<tenant>.yaml``) maps its own tables onto the contract entities, and this module runs ``WITH <binding>
SELECT … FROM <entity>`` through the platform's read-only connector (``packs/tenantdb.query``). Nothing here writes.

An organisation without a binding gets :class:`NeedsSetup` — the screens say "Needs setup", never a made-up figure.
Results are cached per organisation for a short while; the warehouse changes at close, not per request.
HR position detail (salaries) is a separate read that the caller must authorise (``fpa:hr:detail``).
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any

from auto_ontology.server import tenancy
from auto_ontology.server.packs import tenantdb

MODULE = "budgeting_fpa"
TTL_S = 120.0
ENTITIES = ("company", "legal_entity", "business_unit", "cost_center", "gl_account", "fiscal_period", "pl_actual",
            "bs_balance", "driver_actual", "budget_code", "pr_line", "po_line", "goods_receipt", "ap_invoice",
            "headcount_monthly", "position", "debt_facility", "fx_rate", "external_series")
RESTRICTED = {"position"}  # HR detail: read only through hr_positions() after an authorisation check
PL_LINES = ("revenue", "cogs", "personnel", "other_opex", "depreciation", "interest", "tax")
BS_LINES = ("cash", "ar", "inventory", "ppe", "other_assets", "ap", "accrued_payroll", "debt", "facility",
            "other_liabilities", "equity")
ASSETS = ("cash", "ar", "inventory", "ppe", "other_assets")
LIABILITIES = ("ap", "accrued_payroll", "debt", "facility", "other_liabilities")
_PERIOD = re.compile(r"^20\d{2}-(0[1-9]|1[0-2])$")

_cache: dict[tuple[str, str], tuple[float, list[dict[str, Any]]]] = {}
_lock = threading.Lock()


class NeedsSetup(LookupError):
    """The organisation has not bound its warehouse to the module (or the connection is missing)."""


def is_period(p: str | None) -> bool:
    return bool(p and _PERIOD.match(p))


def _module():
    from modules._platform import registry  # noqa: PLC0415

    m = registry.get(MODULE)
    if m is None:
        raise NeedsSetup("The Budgeting & FP&A module is not installed.")
    return m


def binding_sql(tenant_id: str) -> str:
    m = _module()
    if m.binding(tenant_id) and not m.binds(tenant_id, m.main_part):
        # the organisation binds only the cockpit part (fpa/ledger.py): the planning engine has nothing to read
        raise NeedsSetup("This organisation's Budgeting & FP&A has the FP&A cockpit's data, not the ledger and balance "
                         "sheet the planning engine reads: map those onto the FP&A data contract's ledger part.")
    b = m.binding(tenant_id)
    if not b or not (b.get("with") or "").strip():
        raise NeedsSetup("No data binding for this organisation: map its warehouse onto the FP&A data contract.")
    return b["with"].strip().rstrip(",")


def _tenant(tenant_id: str) -> tenancy.Tenant:
    t = next((x for x in tenancy.all_tenants() if x.tenant_id == tenant_id), None)
    if t is None:
        raise NeedsSetup("Unknown organisation.")
    return t


def read(tenant_id: str, entity: str, *, fresh: bool = False, _allow_restricted: bool = False) -> list[dict[str, Any]]:
    """Every row of a contract entity for this organisation (cached ``TTL_S`` seconds)."""
    if entity not in ENTITIES:
        raise ValueError(f"Unknown contract entity {entity}")
    if entity in RESTRICTED and not _allow_restricted:
        raise PermissionError(f"{entity} is HR-restricted: read it through hr_positions()")
    key = (tenant_id, entity)
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and not fresh and now - hit[0] < TTL_S:
            return hit[1]
    sql = f"WITH {binding_sql(tenant_id)} SELECT * FROM {entity}"  # noqa: S608 — entity is from ENTITIES
    try:
        rows = tenantdb.query(_tenant(tenant_id).catalog_database, sql, timeout_s=30, max_rows=200_000)
    except LookupError as exc:
        raise NeedsSetup(f"The organisation's warehouse is not connected: {exc}") from exc
    with _lock:
        _cache[key] = (now, rows)
    return rows


def clear(tenant_id: str | None = None) -> None:
    with _lock:
        for k in [k for k in _cache if tenant_id is None or k[0] == tenant_id]:
            _cache.pop(k, None)


def readiness(tenant_id: str) -> list[dict[str, Any]]:
    """Per contract entity: can it be read, and how many rows (the Admin enable flow and "Needs setup"). An entity the
    organisation's binding declares ``not_provided`` (e.g. Corvane's purchasing chain) may be empty: it is said so,
    and a workspace that needs it still refuses (its ``data_needs``)."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        m = registry.get("budgeting_fpa")
        absent = set(((m.binding(tenant_id) if m else None) or {}).get("not_provided") or [])
    except Exception:  # noqa: BLE001 — no registry: nothing declared absent
        absent = set()
    out = []
    for e in ENTITIES:
        try:
            n = len(read(tenant_id, e, fresh=True, _allow_restricted=True))
            out.append({"entity": e, "ok": n > 0 or e in ("external_series", "fx_rate") or e in absent, "rows": n,
                        **({"detail": "not provided by this organisation"} if not n and e in absent else {})})
        except NeedsSetup as exc:
            out.append({"entity": e, "ok": False, "rows": 0, "detail": str(exc)})
            if "binding" in str(exc):
                break
        except Exception as exc:  # noqa: BLE001 — a mapping error: reported, not raised
            out.append({"entity": e, "ok": False, "rows": 0, "detail": str(exc)[:200]})
    return out


# ----------------------------------------------------------------------------------------------- shapes the screens use


def company(tenant_id: str) -> dict[str, Any]:
    rows = read(tenant_id, "company")
    if not rows:
        raise NeedsSetup("The company row is missing in the binding.")
    return rows[0]


def periods(tenant_id: str) -> list[dict[str, Any]]:
    return sorted(read(tenant_id, "fiscal_period"), key=lambda r: r["period"])


def cutoff(tenant_id: str) -> str | None:
    """The last closed period: actuals up to and including it are final (immutable)."""
    closed = [p["period"] for p in periods(tenant_id) if p.get("status") == "closed"]
    return max(closed) if closed else None


def hierarchy(tenant_id: str) -> dict[str, Any]:
    """Entities, business units and cost centres with their parents (what the scope check and filters need)."""
    ents = {e["entity_id"]: e for e in read(tenant_id, "legal_entity")}
    bus = {b["bu_id"]: b for b in read(tenant_id, "business_unit")}
    ccs = {c["cost_center_id"]: c for c in read(tenant_id, "cost_center")}
    return {"entities": ents, "bus": bus, "cost_centers": ccs}


def accounts(tenant_id: str) -> dict[str, dict[str, Any]]:
    return {a["account_id"]: a for a in read(tenant_id, "gl_account")}


def hr_positions(tenant_id: str) -> list[dict[str, Any]]:
    """HR position detail incl. annual cost. Callers check ``fpa:hr:detail`` first (scope.require_hr)."""
    return read(tenant_id, "position", _allow_restricted=True)


def positions_aggregate(tenant_id: str) -> list[dict[str, Any]]:
    """Positions without any individual cost: counts and FTE per entity, BU, department and status."""
    agg: dict[tuple, dict[str, Any]] = {}
    for p in read(tenant_id, "position", _allow_restricted=True):
        k = (p["entity_id"], p["bu_id"], p["department"], p["status"])
        a = agg.setdefault(k, {"entity_id": k[0], "bu_id": k[1], "department": k[2], "status": k[3], "positions": 0,
                               "fte": 0.0})
        a["positions"] += 1
        a["fte"] += float(p.get("fte") or 0)
    return list(agg.values())
