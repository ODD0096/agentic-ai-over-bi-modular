"""Dashboard packs: a tenant's curated dashboards, as content (YAML) the generic renderer draws.

A pack names its dashboards and tiles; each tile has a type (kpis, line, bars, stacked, waterfall, heatmap, pareto,
balance, events, table) and one read-only SQL statement on the tenant's own database. The server fills the period and
filter tokens with validated values only, runs the SQL through the tenant's connector, and returns the rows with the
tables they came from. The browser computes nothing it does not state on the tile's face.

Selling the platform to a new organisation means writing its pack (content/<tenant_id>.yaml), not code.
"""

from __future__ import annotations

import calendar
import hashlib
import importlib
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from auto_ontology.server import tenancy

from . import tenantdb

logger = logging.getLogger(__name__)
router = APIRouter()
CONTENT = Path(__file__).parent / "content"
MODULES = Path(__file__).parent / "modules.yaml"
Period = str  # one of the pack's periods (validated against it)
# every period the engine knows; a pack lists the ones it offers (`periods:`), with its own labels if it likes
PERIODS: dict[str, str] = {"month": "Month", "quarter": "Quarter", "ytd": "Year to date", "year": "12 months",
                           "mom": "MoM", "3m": "3M", "qtd": "QTD",
                           # forward-looking and filed-year windows (a module's dashboards, e.g. FP&A planning, peers)
                           "next12": "Next 12 months", "fy": "Fiscal year"}
DEFAULT_PERIODS = ["month", "quarter", "ytd", "year"]
TOKENS = ("cur_start", "cur_end", "prev_start", "prev_end", "trend_start", "asof")
_TABLE = re.compile(r"\b(?:from|join)\s+([a-z_][\w]*\.[a-z_][\w]*)", re.I)

log = logging.getLogger(__name__)

# modules whose dashboards are computed in code, not SQL (``provider:`` in the module's manifest): the provider module
# offers pack(tenant), visible(tenant, uid, dash_id), tiles(tenant, uid, dash, values) and scope_key(tenant, uid)
PROVIDERS = {"fpa": "auto_ontology.server.fpa.tiles", "fpa_v3": "auto_ontology.server.fpa_v3.tiles"}
_provider_packs: dict[str, tuple[float, dict[str, Any] | None]] = {}
PROVIDER_PACK_TTL = 30.0

_packs: dict[str, tuple[float, dict[str, Any]]] = {}
_results: dict[str, tuple[float, dict[str, Any]]] = {}
_lock = threading.Lock()
TTL = 900.0


def _folder_pack(tenant: tenancy.Tenant) -> dict[str, Any] | None:
    """The dashboards of the organisation's module folders (modules/<id>/) that it has bound its data to: each tile's
    SQL gets the organisation's binding (its tables mapped onto the module's contract) and the module's shared CTEs
    in front. Settings, periods and filters come from the module."""
    try:
        from modules._platform import registry  # noqa: PLC0415
    except ImportError:
        return None
    # in the order the organisation lists its modules (the switcher and the start dashboard follow it)
    order = list(tenant.modules or ())
    # every module the organisation bound, whatever else it has (owner, 20 Nov 2026: one package may have its own
    # screens, code-computed dashboards and SQL dashboards); only the SQL dashboards of the contract parts the
    # organisation's binding provides are taken (a dashboard names its part, default the module's main part)
    mods = []
    for m in sorted((m for m in registry.modules().values() if m.id in order and m.binding(tenant.tenant_id)),
                    key=lambda m: order.index(m.id)):
        try:
            bound = m.parts_of(tenant.tenant_id)
        except Exception:  # noqa: BLE001 — a binding that names an unknown part shows none of the module's dashboards
            log.warning("Binding of module %s for %s names an unknown part", m.id, tenant.tenant_id, exc_info=True)
            continue
        # one compiled context per contract part (VE-P0-02): a module that binds both its ledger and its cockpit part
        # composes each dashboard with its own part's settings and shared CTEs, never the first dashboard's for all
        by_part: dict[str, list[dict[str, Any]]] = {}
        for d in m.dashboards():
            part = str(d.get("part") or m.main_part)
            if part in bound:
                by_part.setdefault(part, []).append(d)
        mods.extend((m, dashes, part) for part, dashes in by_part.items())
    if not mods:
        return None
    out: dict[str, Any] = {"tenant_id": tenant.tenant_id, "dashboards": [], "filters": []}
    for m, dashes, part in mods:
        b = m.binding(tenant.tenant_id) or {}
        # the part's own settings (periods, filters, as-of date, shared CTEs) over the module's
        man = {**m.manifest, **((m.manifest.get("parts") or {}).get(part) or {})}
        shared = ",\n".join(x.strip().rstrip(",") for x in (b.get("with", ""), man.get("with", "")) if x and x.strip())
        pre = lambda sql, _s=shared: with_shared({"with": _s}, sql)  # noqa: E731
        # the as-of date and the filter options need only the binding (no period or filter tokens yet)
        pre_bind = lambda sql, _b=b.get("with", ""): with_shared({"with": _b}, sql)  # noqa: E731
        entity = next(iter((m.contract_for(tenant.tenant_id).get("entities") or {"loan_book": {}}).keys()))
        if "asof_sql" not in out and man.get("asof_sql"):  # the first part that states an as-of date sets the pack's
            out.update({k: man[k] for k in ("periods", "default_period", "period_basis") if k in man})
            out["asof_sql"] = pre_bind(man["asof_sql"])
            out["thresholds"] = {k: v.get("default") for k, v in (man.get("settings") or {}).items() if "default" in v}
        for f in man.get("filters", []):
            if any(x["id"] == f["id"] for x in out["filters"]):
                continue  # one filter per id, shared by the modules that use it (e.g. division)
            fixed = (b.get("filter_order") or {}).get(f["id"])
            # a filter on one column (value = label), or on an id and its name (value / label_column)
            val, lab = f.get("value", f.get("column")), f.get("label_column", f.get("column"))
            src = f.get("entity", entity)
            opts = (f"SELECT value, value AS label FROM ({fixed}) o" if fixed else
                    pre_bind(f"SELECT DISTINCT {val} AS value, {lab} AS label FROM {src} ORDER BY 2"))
            out["filters"].append({"id": f["id"], "label": f["label"], "all_label": f.get("all_label", "All"), "options_sql": opts})
        filter_ids = [f["id"] for f in man.get("filters", [])]
        for d in dashes:
            # a module may ask for its own page layout (``layout: cockpit``, the FP&A cockpit's owner-ordered look)
            d = {**d, "module": m.id, **({"layout": man["layout"]} if man.get("layout") else {})}
            tiles = [_with_metrics(tenant, t, filter_ids, m.id) for t in d.get("tiles", [])]
            # a tile without SQL (e.g. a module's own interactive tile, type scenario) passes through as it is
            d["tiles"] = [{**t, **({"sql": pre(t["sql"])} if t.get("sql") else {}),
                           **({"evidence": [{**e, "sql": pre(e["sql"])} for e in t["evidence"]]} if t.get("evidence") else {})}
                          for t in tiles]
            d["badges"] = [{**x, "sql": pre(x["sql"])} for x in d.get("badges", [])]
            out["dashboards"].append(d)
    return out


def _with_metrics(tenant: tenancy.Tenant, tile: dict[str, Any], filter_ids: list[str], module: str) -> dict[str, Any]:
    """A tile whose SQL reads registered metrics (``{{metric:<id>}}``, ``{{metric_prev:<id>}}``): the tokens become the
    metric registry's definition in force (spec 1.2), and the tile lists the metrics it reads. A metric that cannot be
    compiled leaves the tile with an error, never with a guessed figure."""
    from auto_ontology.server.metrics import compiler  # noqa: PLC0415

    if not compiler.has_tokens(tile.get("sql", "")):
        return tile
    try:
        from auto_ontology.server.metrics import registry  # noqa: PLC0415

        sql, used = compiler.expand_tile_sql(registry.for_tenant(tenant), tile["sql"], filters=filter_ids, module=module)
    except Exception as exc:  # noqa: BLE001 — the tile shows the reason instead of a figure
        return {**tile, "sql": "SELECT NULL::text AS label WHERE false", "metric_error": str(exc)[:300]}
    return {**tile, "sql": sql, "metrics": list(dict.fromkeys([*(tile.get("metrics") or []), *used]))}


def provider(name: str) -> Any:
    """The module that computes a provider dashboard's tiles (PROVIDERS)."""
    return importlib.import_module(PROVIDERS[name])


def _provider_pack(tenant: tenancy.Tenant) -> dict[str, Any] | None:
    """The dashboards of the organisation's modules whose tiles are computed in code (e.g. Budgeting & FP&A): the
    same catalog, switcher, tiles and Analyse pop-up as SQL dashboards. Read again after a short while (the as-of
    date moves when a month closes)."""
    hit = _provider_packs.get(tenant.tenant_id)
    if hit and time.time() - hit[0] < PROVIDER_PACK_TTL:
        return hit[1]
    try:
        from modules._platform import registry  # noqa: PLC0415
    except ImportError:
        return None
    order = list(tenant.modules or ())
    out: dict[str, Any] | None = None
    from auto_ontology.server.fpa import legacy  # noqa: PLC0415

    for m in sorted((m for m in registry.modules().values() if m.id in order and m.manifest.get("provider")),
                    key=lambda m: order.index(m.id)):
        if m.id == legacy.MODULE and not legacy.ui_enabled():
            continue  # the old FP&A dashboards are deprecated and off (fpa/legacy.py)
        # the code-computed dashboards read one part of the contract (``provider_part``): an organisation that does not
        # provide it has none of them (e.g. the FP&A cockpit's organisations have no balance sheet for the planning engine)
        if m.manifest.get("provider_part") and not m.binds(tenant.tenant_id, str(m.manifest["provider_part"])):
            continue
        try:
            p = provider(m.manifest["provider"]).pack(tenant)
        except Exception:  # noqa: BLE001 — one module that cannot answer never hides the others' dashboards
            log.warning("Dashboards of module %s could not be read", m.id, exc_info=True)
            continue
        if not p:
            continue
        if out is None:
            out = {**p, "tenant_id": tenant.tenant_id, "dashboards": list(p["dashboards"])}
        else:
            out["dashboards"] += p["dashboards"]
    with _lock:
        _provider_packs[tenant.tenant_id] = (time.time(), out)
    return out


def pack_for(tenant: tenancy.Tenant) -> dict[str, Any]:
    """The organisation's dashboards: its module folders it has bound (modules/<id>/), its legacy pack
    (content/<tenant_id>.yaml) for the modules not moved into a folder yet, and the dashboards of modules that
    compute their tiles in code (provider modules)."""
    path = CONTENT / f"{tenant.tenant_id}.yaml"
    folder = _folder_pack(tenant)
    prov = _provider_pack(tenant)
    if not path.exists() and folder is None and prov is None:
        raise HTTPException(404, "No dashboards have been set up for your organisation yet.")
    if not path.exists():
        pack = folder or prov
        if folder and prov:
            pack = {**folder, "dashboards": [*folder["dashboards"], *prov["dashboards"]]}
        return _with_org_settings(tenant, pack)
    mtime = path.stat().st_mtime
    hit = _packs.get(tenant.tenant_id)
    if hit and hit[0] == mtime:
        pack = hit[1]
    else:
        pack = yaml.safe_load(path.read_text())
        if pack.get("tenant_id") != tenant.tenant_id:
            raise HTTPException(500, "Dashboard pack does not belong to this organisation.")
        _packs[tenant.tenant_id] = (mtime, pack)
    if folder:
        pack = {**pack, "dashboards": [*folder["dashboards"], *pack["dashboards"]]}
    if prov:
        pack = {**pack, "dashboards": [*pack["dashboards"], *prov["dashboards"]]}
    return _with_org_settings(tenant, pack)


def pack_or_widgets(tenant: tenancy.Tenant) -> dict[str, Any]:
    """The organisation's pack; with no curated dashboard at all (e.g. a Budgeting & FP&A organisation while the old
    FP&A dashboards are off) and the Widget Registry on, an empty pack instead of 404: its people keep their own
    dashboards, built from the Widget Library (Step 02). The registry off: the old 404, unchanged."""
    try:
        return pack_for(tenant)
    except HTTPException as exc:
        from auto_ontology.server.widgets import access as widget_access  # noqa: PLC0415

        if exc.status_code != 404 or not widget_access.enabled():
            raise
        code = (tenant.reporting_currency or "USD").upper()
        return {"tenant_id": tenant.tenant_id, "dashboards": [], "filters": [], "asof": date.today().isoformat(),
                "default_period": "ytd", "currency": {"code": code, "symbol": f"{code} "}, "widgets_only": True}


def _with_org_settings(tenant: tenancy.Tenant, pack: dict[str, Any]) -> dict[str, Any]:
    """The pack with what the organisation's administrator set per module: the default period and thresholds."""
    try:
        from . import admin  # noqa: PLC0415

        cfg = admin.module_settings(tenant.tenant_id)
    except Exception:  # noqa: BLE001
        return pack
    mods = [m for m in (tenant.modules or ()) if m in cfg]
    if not mods:
        return pack
    out = dict(pack)
    period = next((cfg[m].get("default_period") for m in mods if cfg[m].get("default_period")), None)
    if period:
        out["__org_default_period"] = period
    thr: dict[str, Any] = {}
    for m in mods:
        thr.update(cfg[m].get("settings") or {})
    if thr:
        out["__org_thresholds"] = thr
    return out


def _month_start(d: date, back: int = 0) -> date:
    y, m = d.year, d.month - back
    while m <= 0:
        m += 12
        y -= 1
    return date(y, m, 1)


def _month_end(d: date) -> date:
    return date(d.year, d.month, calendar.monthrange(d.year, d.month)[1])


def _quarter_start(d: date) -> date:
    return date(d.year, 3 * ((d.month - 1) // 3) + 1, 1)


def windows(asof: date, period: str, basis: str = "flow") -> dict[str, date]:
    """This period ends on the last day of data; the previous period is the same span just before it.

    basis "snapshot" (balances at month-ends, e.g. a loan book): the comparison point of year to date is the last
    year-end, as in IFRS 9 reporting; mom / 3m / qtd compare with the previous month-end, three months back and the
    last quarter-end."""
    end = asof
    if period == "qtd":
        cur_start = _quarter_start(end)
        prev_end = cur_start - timedelta(days=1)
        prev_start = _quarter_start(prev_end)
    elif period == "ytd" and basis == "snapshot":
        cur_start = date(end.year, 1, 1)
        prev_start, prev_end = date(end.year - 1, 1, 1), date(end.year - 1, 12, 31)
    elif period in ("month", "mom"):
        cur_start = _month_start(end)
        prev_start, prev_end = _month_start(end, 1), cur_start - timedelta(days=1)
    elif period in ("quarter", "3m"):
        cur_start = _month_start(end, 2)
        prev_start, prev_end = _month_start(end, 5), cur_start - timedelta(days=1)
    elif period == "next12":  # the twelve months after the last day of data; compared with the twelve before it
        cur_start = _month_end(end) + timedelta(days=1)
        k = cur_start.year * 12 + cur_start.month - 1 + 11
        end = _month_end(date(k // 12, k % 12 + 1, 1))
        prev_start, prev_end = _month_start(asof, 11), _month_end(asof)
    elif period == "fy":  # the calendar fiscal year of the last day of data, against the year before
        cur_start, end = date(asof.year, 1, 1), date(asof.year, 12, 31)
        prev_start, prev_end = date(asof.year - 1, 1, 1), date(asof.year - 1, 12, 31)
    elif period == "ytd":
        cur_start = date(end.year, 1, 1)
        prev_start = date(end.year - 1, 1, 1)
        prev_end = date(end.year - 1, end.month, min(end.day, calendar.monthrange(end.year - 1, end.month)[1]))
    else:  # year: twelve months
        cur_start = _month_start(end, 11)
        prev_start, prev_end = _month_start(end, 23), cur_start - timedelta(days=1)
    return {"cur_start": cur_start, "cur_end": end, "prev_start": prev_start, "prev_end": prev_end,
            "trend_start": _month_start(end, 35), "asof": asof}


def render(sql: str, values: dict[str, Any]) -> str:
    """Fill :tokens (period dates, filter values, thresholds) with validated values only."""
    if not values:
        return sql
    pattern = re.compile(r"(?<![:\w]):(" + "|".join(sorted(map(re.escape, values), key=len, reverse=True)) + r")\b")

    def sub(m: re.Match[str]) -> str:
        v = values[m.group(1)]
        if isinstance(v, date):
            return f"DATE '{v.isoformat()}'"
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return repr(float(v))
        return "'" + str(v).replace("'", "''") + "'"

    return pattern.sub(sub, sql)


# ----------------------------------------------------------------------------------------------- modules and profile


def _ctes(shared: str) -> list[tuple[str, str]] | None:
    """The shared SQL split into its named CTEs (name, full text), or None when it does not split cleanly."""
    out, depth, start, i, n = [], 0, 0, 0, len(shared)
    while i < n:
        ch = shared[i]
        if ch == "-" and shared.startswith("--", i):
            i = shared.find("\n", i)
            i = n if i < 0 else i
            continue
        if ch == "'":
            j = i + 1
            while j < n and not (shared[j] == "'" and (j + 1 >= n or shared[j + 1] != "'")):
                j += 2 if shared[j] == "'" else 1
            i = j + 1
            continue
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        elif ch == "," and depth == 0:
            out.append(shared[start:i])
            start = i + 1
        i += 1
    out.append(shared[start:])
    named = []
    for part in out:
        m = re.match(r"\s*(?:--[^\n]*\n\s*)*([A-Za-z_][A-Za-z0-9_]*)\s+AS\b", part)
        if not m or depth != 0:
            return None
        named.append((m.group(1), part.strip()))
    return named


def _used(shared: str, body: str) -> str:
    """Only the CTEs the statement reads, directly or through another kept CTE (the guard's 20,000-character limit;
    an unread CTE changes nothing). The shared SQL as it is when it does not split cleanly."""
    ctes = _ctes(shared)
    if not ctes:
        return shared
    names = [n for n, _ in ctes]
    text = {n: t for n, t in ctes}
    keep: set[str] = set()
    todo = [body]
    while todo:
        src = todo.pop()
        for name in names:
            if name not in keep and re.search(rf"\b{re.escape(name)}\b", src):
                keep.add(name)
                todo.append(text[name].split("(", 1)[1] if "(" in text[name] else "")
    return ",\n".join(text[n] for n in names if n in keep)


def with_shared(pack: dict[str, Any], sql: str) -> str:
    """A pack's shared SQL (`with:`, named CTEs such as the as-of and base snapshot dates and the filtered rows) in
    front of a tile's own statement, so every tile reads the same definitions — those it reads (``_used``)."""
    shared = (pack.get("with") or "").strip().rstrip(",")
    if not shared:
        return sql
    shared = _used(shared, sql)
    if not shared:
        return sql
    body = sql.strip()
    if re.match(r"(?i)^with\s", body):
        return f"WITH {shared},\n" + body[5:]
    return f"WITH {shared}\n{body}"


def modules_catalog() -> dict[str, Any]:
    """Every module (folders in modules/ and the legacy list), from the module registry."""
    try:
        from modules._platform import registry  # noqa: PLC0415

        return registry.catalog()
    except ImportError:  # running without the modules folder (e.g. some unit tests)
        return yaml.safe_load(MODULES.read_text())


def applies(item: dict[str, Any], profile: dict[str, Any]) -> bool:
    """`when:` on a dashboard, tile or headline row: every key must match the organisation's profile, e.g.
    when: {entity_type: [commercial]} shows EBITDA to commercial entities only."""
    for key, allowed in (item.get("when") or {}).items():
        allowed = allowed if isinstance(allowed, list) else [allowed]
        if profile.get(key) not in allowed:
            return False
    return True


def apply_order(dashes: list[dict[str, Any]], cfg: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Each module's dashboards in the order its administrator set (Admin → Modules; owner, 20 Nov 2026), in the
    places that module's dashboards already take, so other modules' dashboards do not move. Dashboards not in the
    saved order keep their pack order after the ordered ones."""
    out = list(dashes)
    for mid, row in (cfg or {}).items():
        order = [str(x) for x in (row or {}).get("dashboard_order") or []]
        if not order:
            continue
        slots = [i for i, d in enumerate(out) if d.get("module") == mid]
        mine = [out[i] for i in slots]
        rank = {k: n for n, k in enumerate(order)}
        mine.sort(key=lambda d: rank.get(d["id"], len(order)))
        for i, d in zip(slots, mine, strict=True):
            out[i] = d
    return out


def visible_dashboards(tenant: tenancy.Tenant, pack: dict[str, Any], uid: str | None = None) -> list[dict[str, Any]]:
    """The pack's dashboards this organisation sees: of a module it uses, and that fit its profile; with a reader,
    only the ones pushed to their business function (packs/admin.py)."""
    mods = set(tenant.modules or ())
    out = [d for d in pack["dashboards"]
           if applies(d, tenant.profile or {}) and (not mods or not d.get("module") or d["module"] in mods)]
    # the administrator's module settings: which dashboards are on, and the start dashboard first
    try:
        from . import admin  # noqa: PLC0415

        cfg = admin.module_settings(tenant.tenant_id)
    except Exception:  # noqa: BLE001 — no settings yet
        cfg = {}
    out = [d for d in out if not (cfg.get(d.get("module") or "") or {}).get("default_dashboards")
           or d["id"] in cfg[d["module"]]["default_dashboards"]]
    # the dashboards of a feature the organisation switched off (module.yaml features; Admin → Modules)
    try:
        off = admin.dashboards_off(tenant.tenant_id)
    except Exception:  # noqa: BLE001 — a setting that cannot be read switches nothing off
        off = set()
    out = [d for d in out if d["id"] not in off]
    out = apply_order(out, cfg)
    starts = {c.get("start_dashboard") for c in cfg.values() if c.get("start_dashboard")}
    out.sort(key=lambda d: 0 if d["id"] in starts else 1)
    if uid:
        from . import admin  # noqa: PLC0415

        cache: dict[str, Any] = {}
        out = [d for d in out if admin.sees(tenant, uid, d["id"], d.get("module"), cache=cache)]
    # a provider module also decides who sees its dashboards (e.g. FP&A: the reader's business roles and data scope)
    out = [d for d in out if not d.get("provider") or provider(d["provider"]).visible(tenant, uid, d["id"])]
    return out


def pack_periods(pack: dict[str, Any]) -> list[dict[str, str]]:
    out = []
    for p in pack.get("periods") or DEFAULT_PERIODS:
        v, label = (p, None) if isinstance(p, str) else (p["value"], p.get("label"))
        if v in PERIODS:
            out.append({"value": v, "label": label or PERIODS[v]})
    return out


def default_period(pack: dict[str, Any]) -> str:
    vals = [p["value"] for p in pack_periods(pack)]
    d = pack.get("__org_default_period") or pack.get("default_period")
    return d if d in vals else ("quarter" if "quarter" in vals else vals[0])


def period_label(pack: dict[str, Any], period: str) -> str:
    return next((p["label"] for p in pack_periods(pack) if p["value"] == period), PERIODS.get(period, period))


def dash_periods(pack: dict[str, Any], dash: dict[str, Any]) -> list[dict[str, str]]:
    """A dashboard's own periods (``periods`` on the dashboard, e.g. a provider module's), else the pack's."""
    return pack_periods({"periods": dash["periods"]}) if dash.get("periods") else pack_periods(pack)


def dash_default_period(pack: dict[str, Any], dash: dict[str, Any]) -> str:
    vals = [p["value"] for p in dash_periods(pack, dash)]
    for d in (dash.get("default_period"), pack.get("__org_default_period"), pack.get("default_period")):
        if d in vals:
            return d
    return vals[0]


def thresholds(pack: dict[str, Any], uid: str | None) -> dict[str, float]:
    """The pack's thresholds (`thresholds:` name: default), with the reader's own where they set them in
    Personalisation (or the organisation's policy), usable as :tokens in badge and tile SQL."""
    base = {k: float(v) for k, v in (pack.get("thresholds") or {}).items()}
    if not base:
        return {}
    base.update({k: float(v) for k, v in (pack.get("__org_thresholds") or {}).items() if k in base})
    try:
        from auto_ontology.server.ecl_dashboard import personal  # noqa: PLC0415

        mine = personal.thresholds(uid)
        base.update({k: float(v) for k, v in mine.items() if k in base and isinstance(v, (int, float))})
    except Exception:  # noqa: BLE001 — the defaults hold
        pass
    return base


def filters_from(pack: dict[str, Any], params: Any) -> dict[str, str]:
    """Each of the pack's filters from the request's query (any filter, not only division)."""
    return {f["id"]: str(params.get(f["id"]) or "all") for f in pack.get("filters", [])}


def _asof(tenant: tenancy.Tenant, pack: dict[str, Any]) -> date:
    if pack.get("asof") and not pack.get("asof_sql"):  # a provider pack states its own as-of date
        return date.fromisoformat(str(pack["asof"])[:10])
    rows = tenantdb.query(tenant.catalog_database, pack["asof_sql"])
    v = rows[0]["asof"] if rows else None
    if not v:
        raise HTTPException(503, "Your data has no dates yet.")
    return date.fromisoformat(str(v)[:10])


def _options(tenant: tenancy.Tenant, f: dict[str, Any]) -> list[dict[str, str]]:
    if "options" in f:
        return f["options"]
    return [{"value": str(r["value"]), "label": str(r["label"])} for r in tenantdb.query(tenant.catalog_database, f["options_sql"])]


def catalog(tenant: tenancy.Tenant, uid: str | None = None) -> dict[str, Any]:
    """The tenant's dashboards and filters (no figures)."""
    pack = pack_or_widgets(tenant)
    asof = _asof(tenant, pack)
    return {
        "tenant": tenant.public(),
        "asof": asof.isoformat(),
        "periods": pack_periods(pack),
        "default_period": default_period(pack),
        "filters": [{"id": f["id"], "label": f["label"], "all_label": f.get("all_label", "All"),
                     "options": _options(tenant, f)} for f in pack.get("filters", [])],
        "dashboards": [{"id": d["id"], "title": d["title"], "subtitle": d.get("subtitle"), "question": d.get("question"),
                        "module": d.get("module"), "fixed_period": bool(d.get("fixed_period")), "layout": d.get("layout"),
                        # the pack's filters this dashboard's figures use (``filters:`` on the dashboard); the others
                        # are not offered there, a control that changes nothing being a defect
                        **({"filter_ids": list(d["filters"])} if isinstance(d.get("filters"), list) else {}),
                        # a dashboard with its own periods (a provider module's) lists them and opens on its own
                        **({"periods": dash_periods(pack, d), "default_period": dash_default_period(pack, d)}
                           if d.get("periods") else {})}
                       for d in visible_dashboards(tenant, pack, uid)],
        "currency": pack.get("currency") or {"code": "USD", "symbol": "$"},
        "modules": [m for m in modules_catalog()["modules"] if not tenant.modules or m["id"] in tenant.modules],
        "widgets_only": bool(pack.get("widgets_only")),
    }


def _sources(sql: str) -> list[str]:
    return sorted({t.lower() for t in _TABLE.findall(sql)})


# ----------------------------------------------------------------------------------------------- readable source names

_CLAUSE = re.compile(r"[.;:(]| - | — | – ")
_labels: dict[str, tuple[float, str, dict[str, dict[str, str]]]] = {}


def first_clause(text: str | None, limit: int = 60) -> str:
    """The first clause of a description, in sentence case ('' when there is none or it is too long to be a name)."""
    head = _CLAUSE.split(str(text or ""), maxsplit=1)[0].strip().rstrip(",")
    if not head or len(head) > limit:
        return ""
    return head[0].upper() + head[1:]


def humanize_table(table: str) -> str:
    """`well_ops.production_daily` -> 'Production daily': the schema dropped, underscores as spaces, sentence case."""
    name = table.rsplit(".", 1)[-1].replace("_", " ").strip()
    return (name[:1].upper() + name[1:].lower()) if name else table


def source_names(tables: dict[str, str], systems: dict[str, str]) -> dict[str, dict[str, str]]:
    """A readable name for each table: the first clause of its catalog description, else its humanized name. The
    source system it belongs to (by schema) is kept alongside, for a tooltip."""
    out: dict[str, dict[str, str]] = {}
    for table in tables:
        label = first_clause(tables[table]) or humanize_table(table)
        entry = {"table": table, "label": label}
        system = first_clause(systems.get(table.split(".", 1)[0]), limit=90)
        if system:
            entry["system"] = system
        out[table] = entry
    return out


def source_labels(tenant: tenancy.Tenant, pack: dict[str, Any]) -> dict[str, dict[str, str]]:
    """Readable names of the organisation's tables, from its catalog and the pack's `sources_sql` (schema ->
    source system description); cached per catalog version."""
    db = tenant.catalog_database
    try:
        version = tenantdb.catalog_version(db)
    except Exception:  # noqa: BLE001 — names are a courtesy; the raw table stays available
        return {}
    hit = _labels.get(tenant.tenant_id)
    if hit and hit[1] == version and time.time() - hit[0] < TTL:
        return hit[2]
    try:
        described = tenantdb.table_descriptions(db)
        tables = {t: described.get(t, "") for t in tenantdb.tables(db)}
    except Exception:  # noqa: BLE001
        tables = {}
    systems: dict[str, str] = {}
    if pack.get("sources_sql"):
        try:
            systems = {str(r["schema"]).lower(): str(r["description"] or "")
                       for r in tenantdb.query(db, pack["sources_sql"]) if r.get("schema")}
        except Exception:  # noqa: BLE001
            systems = {}
    names = source_names(tables, systems)
    _labels[tenant.tenant_id] = (time.time(), version, names)
    return names


def label_sources(sources: list[str], names: dict[str, dict[str, str]]) -> list[dict[str, str]]:
    """Each source table with its readable name (a table the catalog does not know is humanized)."""
    return [names.get(t) or {"table": t, "label": humanize_table(t)} for t in sources]


def approved_predictions(tenant_id: str) -> set[str]:
    """The predictions whose model governance approved and deployed: an official forecast run of the organisation."""
    from auto_ontology.server.predict import store as pstore  # noqa: PLC0415

    try:
        rows = pstore.q("""SELECT DISTINCT s.name FROM pi_forecast_run r JOIN pi_spec s ON s.id = r.spec_id
                            WHERE r.tenant_id = %s AND r.official""", (tenant_id,))
    except Exception:  # noqa: BLE001 — no governance store: nothing counts as approved
        return set()
    return {str(r["name"]) for r in rows}


def _approved_only(tenant: tenancy.Tenant, rows: list[dict[str, Any]], series: set[str],
                   forecasts: bool = True) -> list[dict[str, Any]]:
    """A tile's model series only for the predictions whose model is approved (owner, 19 Nov 2026: a model that is not
    approved never shows); each metric row says whether its model is. ``forecasts=False``: a reader whose FP&A scope
    is narrower than the organisation (PF-P1-07) gets no model series at all."""
    ok = approved_predictions(tenant.tenant_id) if forecasts else set()
    governed = _governed_points(tenant.tenant_id, ok, series)
    cands = _governed_candidates(tenant.tenant_id, ok)
    current = next((str(r.get("current_month"))[:10] for r in rows if r.get("part") == "metric" and r.get("current_month")), "")
    out = []
    for r in rows:
        # an approved model's months ahead are its approved run's own values (below), not the warehouse publication
        if (r.get("series") in series and r.get("part") in (None, "series") and r.get("prediction") in governed
                and str(r.get("x"))[:10] > current):
            continue
        if r.get("series") in series and r.get("part") in (None, "series") and r.get("prediction") not in ok:
            continue
        if r.get("part") == "metric":
            r = {**r, "model_approved": r.get("prediction") in ok}
            top = (cands.get(str(r.get("prediction"))) or [None])[0]
            if top:  # the approved version names the model and its back-test, not a demo or warehouse run's
                r |= {"model": f"{top['engine']} · {top['model']}", "accuracy": top["accuracy"]}
        if r.get("part") == "candidate" and r.get("prediction") in cands:
            continue  # an approved prediction shows its governed versions (below), the approved one first
        if r.get("part") == "candidate" and r.get("prediction") not in ok:
            # a candidate keeps its back-test; a forecast figure only once its model is approved
            r = {**r, "forecast": None, "vs_plan": None}
        out.append(r)
    for pred, pts in governed.items():
        out += [{**p, "prediction": pred} for p in pts if p["x"] > current]
    for cs in cands.values():
        out += cs
    return out


def _governed_health(tenant: tenancy.Tenant, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A model-health row per prediction (label = prediction) for an approved prediction: the approved version's engine
    and back-test, and the best other candidate of that prediction, instead of a demo run's."""
    cands = _governed_candidates(tenant.tenant_id, approved_predictions(tenant.tenant_id))
    out = []
    for r in rows:
        cs = cands.get(str(r.get("label")))
        if cs:
            top, other = cs[0], (cs[1] if len(cs) > 1 else None)
            r = {**r, "engine": top["engine"], "accuracy": top["accuracy"], "wape": top["wape"],
                 "best_engine": other["engine"] if other else None, "best_accuracy": other["accuracy"] if other else None}
        out.append(r)
    return out


def _governed_candidates(tenant_id: str, ok: set[str]) -> dict[str, list[dict[str, Any]]]:
    """Per approved prediction, the version its latest approved run came from (promoted) and the two most accurate other
    candidates of the same prediction, with their rolling back-test, as candidate rows."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415
    from auto_ontology.server.predict import store as pstore  # noqa: PLC0415

    try:
        runs = {str(r["prediction"]): r for r in approved.latest(tenant_id) if r["prediction"] in ok}
    except Exception:  # noqa: BLE001 — no governance store: the tile's own candidates stay
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for pred, run in runs.items():
        rows = pstore.q("""SELECT mv.id, mv.engine, mv.version_label, mv.id = r.model_version_id AS promoted,
                                  (mv.evidence->'backtest'->'rolling'->>'wape')::float AS wape
                             FROM pi_forecast_run r JOIN pi_model_version mv ON mv.spec_id = r.spec_id AND mv.tenant_id = r.tenant_id
                            WHERE r.id=%s AND r.tenant_id=%s AND NOT mv.is_baseline AND mv.engine NOT IN ('naive', 'seasonal_naive')
                              AND mv.evidence->'backtest'->'rolling'->>'wape' IS NOT NULL
                            ORDER BY (mv.id = r.model_version_id) DESC, wape""", (run["forecast_run_id"], tenant_id))
        if not rows or not rows[0]["promoted"]:
            continue
        out[pred] = [{"part": "candidate", "prediction": pred, "engine": c["engine"], "model": c["version_label"],
                      "promoted": bool(c["promoted"]), "accuracy": 100 - 100 * c["wape"], "wape": 100 * c["wape"],
                      "rmse": None, "forecast": None, "vs_plan": None, "o": 9} for c in rows[:3]]
    return out


def _approved_totals(tenant: tenancy.Tenant, rows: list[dict[str, Any]], forecasts: bool = True) -> list[dict[str, Any]]:
    """Per metric row, the approved run's forecast over its months (summed; averaged for a rate such as kboe/d) and its
    model version; a metric whose model governance did not approve gets none (owner, 19 Nov 2026)."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    ok = approved_predictions(tenant.tenant_id) if forecasts else set()
    try:
        runs = {str(r["prediction"]): r for r in approved.latest(tenant.tenant_id)}
    except Exception:  # noqa: BLE001 — no governance store: no approved forecast
        runs = {}
    out = []
    for r in rows:
        run = runs.get(str(r.get("prediction"))) if r.get("prediction") in ok else None
        vals = approved.values(tenant.tenant_id, run["forecast_run_id"]) if run else []
        if vals:
            v = [float(x["predicted_value"]) for x in vals]
            rate = str(r.get("unit") or vals[0].get("unit") or "").endswith("/d")
            r = {**r, "forecast": sum(v) / len(v) if rate else sum(v), "approved": True, "forecast_months": len(v),
                 "approved_model": run.get("model_version"), "forecast_run_id": run["forecast_run_id"],
                 **_approved_model_figures(tenant.tenant_id, int(run["forecast_run_id"]))}
        else:
            r = {**r, "forecast": None, "approved": False}
        out.append(r)
    return out


def _approved_model_figures(tenant_id: str, run_id: int) -> dict[str, Any]:
    """The model an approved run came from — its engine and rolling back-test accuracy — and the best other candidate of
    the same prediction, so the row names the model whose forecast it shows (not a demo run's)."""
    from auto_ontology.server.predict import store as pstore  # noqa: PLC0415

    acc = "100 - 100 * (mv.evidence->'backtest'->'rolling'->>'wape')::float"
    try:
        own = pstore.q(f"""SELECT mv.id, mv.spec_id, mv.engine, {acc} AS accuracy FROM pi_forecast_run r
                           JOIN pi_model_version mv ON mv.id = r.model_version_id WHERE r.id=%s AND r.tenant_id=%s""",
                       (run_id, tenant_id), one=True)
        if not own:
            return {}
        best = pstore.q(f"""SELECT mv.engine, {acc} AS accuracy FROM pi_model_version mv
                            WHERE mv.spec_id=%s AND mv.tenant_id=%s AND mv.id<>%s AND NOT mv.is_baseline
                              AND mv.engine NOT IN ('naive', 'seasonal_naive')
                              AND mv.evidence->'backtest'->'rolling'->>'wape' IS NOT NULL
                            ORDER BY accuracy DESC LIMIT 1""", (own["spec_id"], tenant_id, own["id"]), one=True)
    except Exception:  # noqa: BLE001 — no governance store: the row keeps its own figures
        return {}
    out: dict[str, Any] = {"model": own["engine"], "accuracy": own["accuracy"]}
    if best:
        out |= {"best_engine": best["engine"], "best_accuracy": best["accuracy"]}
    return out


def _governed_points(tenant_id: str, ok: set[str], series: set[str]) -> dict[str, list[dict[str, Any]]]:
    """Per approved prediction, its latest approved run month by month (owner, 19 Nov 2026: "for each time point what
    it predicts"): the forecast and, when the tile shows them, the 80% band as P10 / P90."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    model = next((s for s in series if s not in ("P10", "P90")), None)
    out: dict[str, list[dict[str, Any]]] = {}
    try:
        runs = {str(r["prediction"]): r["forecast_run_id"] for r in approved.latest(tenant_id)}
    except Exception:  # noqa: BLE001 — no governance store: the tile keeps its own rows
        return out
    for pred, run_id in runs.items():
        if pred not in ok or model is None:
            continue
        pts: list[dict[str, Any]] = []
        for v in approved.values(tenant_id, run_id):
            x = str(v["target_date"])[:8] + "01"
            pts.append({"part": "series", "x": x, "series": model, "value": float(v["predicted_value"])})
            if "P10" in series and v.get("lower_80") is not None:
                pts.append({"part": "series", "x": x, "series": "P10", "value": float(v["lower_80"])})
            if "P90" in series and v.get("upper_80") is not None:
                pts.append({"part": "series", "x": x, "series": "P90", "value": float(v["upper_80"])})
        if pts:
            out[pred] = pts
    return out


def _run_tile(tenant: tenancy.Tenant, tile: dict[str, Any], values: dict[str, Any],
              forecasts: bool = True) -> dict[str, Any]:
    out = {k: v for k, v in tile.items() if k not in ("sql", "when", "row_when", "evidence", "metric_error")}
    if not tile.get("sql"):
        # a tile that reads no SQL here (a module's own interactive tile, e.g. Scenario Planning): no rows, no sources
        return {**out, "sources": [], "rows": [], "ms": 0}
    out["sources"] = _sources(tile["sql"])
    if tile.get("metric_error"):
        out.update(rows=[], ms=0, error=f"This tile could not be read: {tile['metric_error']}")
        return out
    t0 = time.time()
    try:
        rows = tenantdb.query(tenant.catalog_database, render(tile["sql"], values))
        # row_when: {label: {when}}: a headline row only for organisations it fits (EBITDA for commercial entities)
        rules = tile.get("row_when") or {}
        out["rows"] = [r for r in rows if str(r.get("label")) not in rules
                       or applies({"when": rules[str(r.get("label"))]}, tenant.profile or {})]
        if tile.get("approved_totals"):
            out["rows"] = _approved_totals(tenant, out["rows"], forecasts)
        if tile.get("governed_models"):
            out["rows"] = _governed_health(tenant, out["rows"])
        if tile.get("approved_series"):
            names = tile["approved_series"]
            out["rows"] = _approved_only(tenant, out["rows"], {names} if isinstance(names, str) else set(names),
                                         forecasts)
    except Exception as exc:  # noqa: BLE001 — one tile failing never blanks the dashboard
        out["rows"] = []
        out["error"] = f"This tile could not be read: {str(exc).splitlines()[0][:200]}"
    out["ms"] = round((time.time() - t0) * 1000)
    return out


def filter_values(tenant: tenancy.Tenant, pack: dict[str, Any], period: str, filters: dict[str, str],
                  uid: str | None = None) -> dict[str, Any]:
    """The pack's filter tokens, each checked against its options query (422 for an unknown value or period), and its
    threshold tokens."""
    if period not in {p["value"] for p in pack_periods(pack)}:
        raise HTTPException(422, "Unknown period.")
    values: dict[str, Any] = dict(thresholds(pack, uid))
    for f in pack.get("filters", []):
        chosen = filters.get(f["id"], "all")
        if chosen != "all" and chosen not in {o["value"] for o in _options(tenant, f)}:
            raise HTTPException(422, f"Unknown {f['label'].lower()}.")
        values[f["id"]] = chosen
    return values


def period_values(tenant: tenancy.Tenant, pack: dict[str, Any], period: str) -> dict[str, date]:
    """The period tokens (this period, the previous one, the trend start and the as-of date) from the last day of data."""
    return windows(_asof(tenant, pack), period, pack.get("period_basis", "flow"))


def tile_values(tenant: tenancy.Tenant, pack: dict[str, Any], period: str, filters: dict[str, str],
                uid: str | None = None) -> dict[str, Any]:
    """Every token a tile's SQL may use, for this period, these filters and this reader."""
    values = filter_values(tenant, pack, period, filters, uid)
    values.update(period_values(tenant, pack, period))
    return values


def glossary_rows(tenant: tenancy.Tenant, pack: dict[str, Any]) -> list[dict[str, Any]]:
    """The organisation's own metric glossary, as its pack reads it (``glossary_sql``); [] without one."""
    if not pack.get("glossary_sql"):
        return []
    return tenantdb.query(tenant.catalog_database, pack["glossary_sql"])


def pack_meta(tenant: tenancy.Tenant, pack: dict[str, Any]) -> dict[str, Any]:
    """Metric definitions, policy targets and the dataset version, from the pack's own queries. A metric in the
    metric registry is defined by the registry (spec 1.2): its glossary row is replaced by the definition in force, so
    every surface that reads the glossary (tiles, analyses, the chat) reads one definition."""
    db = tenant.catalog_database
    meta: dict[str, Any] = {}
    for name in ("glossary_sql", "targets_sql", "version_sql"):
        try:
            meta[name.replace("_sql", "")] = tenantdb.query(db, pack[name]) if pack.get(name) else []
        except Exception:  # noqa: BLE001
            meta[name.replace("_sql", "")] = []
    try:
        from auto_ontology.server.metrics import registry  # noqa: PLC0415

        org = registry.for_tenant(tenant)
        force = org.in_force()
        rows = [registry.glossary_row(org, v) for v in force.values()]
        meta["glossary"] = rows + [g for g in meta["glossary"] if str(g.get("metric_id")) not in force]
    except Exception:  # noqa: BLE001 — without the registry the glossary stands as it is
        logger.warning("metric registry unreadable for the glossary", exc_info=True)
    return meta


def dashboard(tenant: tenancy.Tenant, dash_id: str, period: str | None, filters: dict[str, str],
              uid: str | None = None, only: frozenset[str] | None = None) -> dict[str, Any]:
    """One dashboard with its tiles; *only* limits it to those tile ids (All dashboards reads the KPI tile alone)."""
    pack = pack_for(tenant)
    dash = next((d for d in visible_dashboards(tenant, pack, uid) if d["id"] == dash_id), None)
    if dash is None:
        raise HTTPException(404, "No such dashboard.")
    if only:
        dash = {**dash, "tiles": [t for t in dash["tiles"] if t.get("id") in only], "badges": []}
    if dash.get("provider"):
        return _provider_dashboard(tenant, pack, dash, period, filters, uid)
    period = period or default_period(pack)
    values = filter_values(tenant, pack, period, filters, uid)
    version = tenantdb.catalog_version(tenant.catalog_database)
    from auto_ontology.server.fpa import forecast as fpa_forecast  # noqa: PLC0415

    sees_forecasts = not (uid and fpa_forecast.limited(tenant.tenant_id, uid))
    key = hashlib.sha256(repr((tenant.tenant_id, dash_id, period, sorted(values.items()), version,
                               repr(dash), sees_forecasts)).encode()).hexdigest()  # the dashboard's definition, wherever it came from
    hit = _results.get(key)
    if hit and time.time() - hit[0] < TTL:
        return _with_certified(tenant, dash, {**hit[1], "cached": True}, uid)
    asof = _asof(tenant, pack)
    values.update(windows(asof, period, pack.get("period_basis", "flow")))
    profile = tenant.profile or {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        tiles = list(ex.map(lambda t: _run_tile(tenant, {**t, **({"sql": with_shared(pack, t["sql"])} if t.get("sql") else {})}, values,
                                                sees_forecasts),
                            [t for t in dash["tiles"] if applies(t, profile)]))
    badges = []
    for b in dash.get("badges", []):
        try:
            r = tenantdb.query(tenant.catalog_database, render(with_shared(pack, b["sql"]), values))
            if r and r[0].get("value") is not None:
                badges.append({"label": b["label"], "value": str(r[0]["value"]), "tone": r[0].get("tone") or b.get("tone", "ink")})
        except Exception:  # noqa: BLE001 — a badge that cannot be read is left out, never guessed
            pass
    names = source_labels(tenant, pack)
    for t in tiles:
        t["source_labels"] = label_sources(t["sources"], names)
    meta = pack_meta(tenant, pack)
    used = {m for t in dash["tiles"] for m in t.get("metrics", [])} | {t["target_metric"] for t in dash["tiles"] if t.get("target_metric")}
    out = {
        "id": dash["id"], "title": dash["title"], "subtitle": dash.get("subtitle"), "question": dash.get("question"),
        "notice": dash.get("notice"), "period": period, "period_label": period_label(pack, period),
        "module": dash.get("module"), "layout": dash.get("layout"), "badges": badges, "basis": pack.get("period_basis", "flow"),
        # a dashboard whose figures the period does not change (shown, not offered), the pack's filters its figures use
        # (``filters:`` on the dashboard; all of them when it does not say) and the line that names its window instead
        # of the compared period (e.g. "Fiscal year 2027 what-if")
        "fixed_period": bool(dash.get("fixed_period")),
        **({"filter_ids": list(dash["filters"])} if isinstance(dash.get("filters"), list) else {}),
        "window_label": dash.get("window_label"),
        # the invisible grid below the KPI row that fills the screen (row heights as fractions; tiles carry row/cols)
        "fit": dash.get("fit"),
        "thresholds": {k: v for k, v in values.items() if k in (pack.get("thresholds") or {})},
        "windows": {k: v.isoformat() for k, v in values.items() if isinstance(v, date)},
        "filters": {f["id"]: values[f["id"]] for f in pack.get("filters", [])},
        "filter_labels": [{"id": f["id"], "label": f["label"], "all_label": f.get("all_label", "All")}
                          for f in pack.get("filters", [])],
        "tiles": tiles,
        "glossary": [g for g in meta["glossary"] if g["metric_id"] in used],
        "targets": [t for t in meta["targets"] if t["metric_id"] in used],
        "dataset": (meta["version"] or [None])[0],
        "tenant": tenant.public(),
        "cached": False,
    }
    with _lock:
        _results[key] = (time.time(), out)
    return _with_certified(tenant, dash, out, uid)


CERTIFIED_STATUS = {"CERTIFIED": "Certified", "STALE": "Not current", "PROJECTION_PENDING": "Certification pending",
                    "CONFLICT": "Conflict"}


def _with_certified(tenant: tenancy.Tenant, dash: dict[str, Any], out: dict[str, Any],
                    uid: str | None) -> dict[str, Any]:
    """M7 B-05: a tile with ``certified: variance_case`` lists, before its own rows, the Company Brain's certified WS4
    variances of the tile's month for this reader — the same value and version WS4 and the Chief of Staff show, or an
    honest state with no value (not current, pending, conflict). Per reader, never cached (module access and scope)."""
    want = {t["id"]: t["certified"] for t in dash["tiles"] if t.get("certified") == "variance_case"}
    if not want or not out.get("windows", {}).get("cur_end"):
        return out
    from auto_ontology.server.brain import consistency, facts  # noqa: PLC0415

    month = out["windows"]["cur_end"][:7]
    entity = (out.get("filters") or {}).get("entity", "all")
    try:
        got = [f for f in facts.variance_facts(tenant.tenant_id, uid, month)
               if entity in ("all", None) or f.entity_id == entity]
    except Exception:  # noqa: BLE001 — the Brain unreadable: the tile keeps its own rows, nothing is claimed certified
        log.warning("certified variances unreadable for %s", tenant.tenant_id, exc_info=True)
        return out
    rows = []
    for f in sorted(got, key=lambda f: -abs(f.certified_value or 0.0)):
        j = consistency.judge(f)
        c = f.content or {}
        name = f"{c.get('entity_name') or f.entity_id} · {c.get('line') or f.metric_id.split(':', 1)[-1]}"
        if j.state == "CERTIFIED":
            text = (f"{c.get('commentary') or 'Accepted without commentary'} · certified in WS4, revision "
                    f"{c.get('revision')}" + (f", approved by {j.approved_by_name}" if j.approved_by_name else ""))
        else:
            text = j.message
        rows.append({"line": name, "amount": j.certified_value, "status": CERTIFIED_STATUS[j.state], "text": text,
                     "certified": j.model_dump()})
    tiles = [{**t, "rows": rows + list(t.get("rows") or [])} if t.get("id") in want else t for t in out["tiles"]]
    return {**out, "tiles": tiles}


def _provider_dashboard(tenant: tenancy.Tenant, pack: dict[str, Any], dash: dict[str, Any], period: str | None,
                        filters: dict[str, str], uid: str | None) -> dict[str, Any]:
    """A dashboard whose tiles a module computes in code, in the same shape as a SQL dashboard. Not cached here: its
    rows depend on the reader's data scope and on the module's own store; the module caches its engine runs."""
    own = dash_periods(pack, dash)
    if dash.get("fixed_period") or period not in {p["value"] for p in own}:
        # a period carried over from another dashboard that this one does not offer: this one's own default
        period = dash_default_period(pack, dash)
    values = filter_values(tenant, {**pack, "periods": own}, period, filters, uid)
    values.update(windows(_asof(tenant, pack), period, pack.get("period_basis", "flow")))
    got = provider(dash["provider"]).tiles(tenant, uid, dash, {**values, "period": period})
    # the provider may state the window its figures cover itself (e.g. no previous window when they are compared
    # with a budget of the same months); else the engine's windows
    win = got.get("windows") if got.get("windows") is not None else {
        k: v.isoformat() for k, v in values.items() if isinstance(v, date)}
    return {
        "id": dash["id"], "title": dash["title"], "subtitle": dash.get("subtitle"), "question": dash.get("question"),
        "notice": dash.get("notice"), "period": period,
        "period_label": next((p["label"] for p in own if p["value"] == period), period_label(pack, period)),
        "periods": own,
        "module": dash.get("module"), "basis": pack.get("period_basis", "flow"), "thresholds": {},
        "windows": win,
        "filters": {f["id"]: values.get(f["id"], "all") for f in pack.get("filters", [])},
        "filter_labels": [{"id": f["id"], "label": f["label"], "all_label": f.get("all_label", "All")}
                          for f in pack.get("filters", [])],
        "tiles": got["tiles"], "glossary": got.get("glossary", []),
        "targets": got.get("targets", []), "dataset": None, "tenant": tenant.public(), "cached": False,
        "fixed_period": bool(dash.get("fixed_period")), "window_label": got.get("window_label"),
        "badges": got.get("badges", []),
        "currency": dash.get("currency") or pack.get("currency"),
        # the organisation, the window and the version badges on a line under the title (the module asks for it)
        "header_meta": bool(dash.get("header_meta")),
    }


# ----------------------------------------------------------------------------------------------- API


@router.get("/packs/dashboards")
async def list_dashboards(request: Request) -> dict[str, Any]:
    """Your organisation's dashboards, its periods and its filters."""
    tenant = await run_in_threadpool(tenancy.require, request)
    return await run_in_threadpool(catalog, tenant, request.headers.get(tenancy.USER_HEADER))


@router.get("/packs/dashboards/{dash_id}")
async def get_dashboard(dash_id: str, request: Request, period: str | None = None,
                        tiles: str | None = None) -> dict[str, Any]:
    """One dashboard of your organisation: every tile with the rows it draws, for a period and its filters (each
    filter of the pack is a query parameter, e.g. ?region=…&product=…). ``tiles=kpis`` (comma-separated tile ids)
    computes only those tiles: All dashboards reads each dashboard's headline figures without running the rest."""
    tenant = await run_in_threadpool(tenancy.require, request)
    pack = await run_in_threadpool(pack_for, tenant)
    only = frozenset(t.strip() for t in tiles.split(",") if t.strip()) if tiles else None
    return await run_in_threadpool(dashboard, tenant, dash_id, period, filters_from(pack, request.query_params),
                                   request.headers.get(tenancy.USER_HEADER), only)
