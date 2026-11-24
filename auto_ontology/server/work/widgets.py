"""The AI Cockpit's Prioritization column as a list of widgets an organisation administrator manages (owner, 12 Nov
2026: "make this column a list of widgets that can be added and deleted; admin per company should be able to manage it").

The catalogue is code: one entry per block the column can show. Each block renders figures the Home overview already
reads (``GET /api/home/overview``): a widget adds no figure of its own. A widget that needs a module the organisation
does not use is not offered and is never shown. The organisation's ordered list is stored with its setup
(``tenant_setup.home_widgets``); never set, the column shows the default order (what the column showed before).

Approved forecasts are widgets too (owner, 13 Nov 2026): every prediction with an approved forecast
(``predict/approved.py``) adds an entry ``forecast:<prediction id>`` to this organisation's catalogue, offered while it
has one. It shows the next month with its 80% band from the approved rows; a forecast that loses its approval leaves
the catalogue and every list, like a widget whose module the organisation dropped. The administrator's on/off switch
works for them as for any other widget.

"Your projects" is retired from Home (owner, 20 Nov 2026: "I want to see projects only under tasks, and projects are
called workspaces"): the workspaces are shown once, in the fourth column, "Workspaces and Tasks". The entry stays in the
catalogue, marked ``retired``, so it is still documented, but it is no longer offered, and a stored or personal list
that still names it drops it.
"""

from __future__ import annotations

import logging
import re
from typing import Any

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import store

logger = logging.getLogger(__name__)

CATALOGUE_VERSION = 1
FPA = "budgeting_fpa"

# in the default order; ``default: False`` entries are offered but not shown until an administrator adds them
CATALOGUE: tuple[dict[str, Any], ...] = (
    {"id": "decisions_waiting", "title": "Decisions waiting",
     "description": "The green hero: how many decisions wait for the person; with none, the most urgent open item.",
     "requires": None, "default": True},
    {"id": "fpa_material_variances", "title": "Material variances open",
     "description": "Open material variance cases at the latest close, with the change against the previous close.",
     "requires": FPA, "default": True},
    {"id": "fpa_submissions_outstanding", "title": "Submissions outstanding",
     "description": "Budget submissions not yet in, in the person's FP&A scope.",
     "requires": FPA, "default": True},
    {"id": "fpa_open_variances", "title": "Open variances across the group",
     "description": "Open material variance cases per business unit, as a bar or pie chart.",
     "requires": FPA, "default": True},
    {"id": "projects", "title": "Your workspaces",
     "description": "The person's workspaces and loose processes, with their stage line (retired: shown under "
                    "Workspaces and Tasks).",
     "requires": None, "default": False, "retired": True},
    {"id": "open_work_by_module", "title": "Open work by module",
     "description": "The person's open work items counted per module, each opening Work filtered to it.",
     "requires": None, "default": False},
    {"id": "fpa_head_queue", "title": "FP&A Head approval queue",
     "description": "FP&A gates waiting for the FP&A Head and their final reviews; shown only to people who approve them.",
     "requires": FPA, "default": False},
)
BY_ID = {w["id"]: w for w in CATALOGUE}
FORECAST = "forecast:"
TILE = "tile:"
_TILE_ID = re.compile(r"^tile:[a-z0-9_-]{1,80}:[a-z0-9_-]{1,80}$")
#: tile types that make no sense alone on Home (the KPI row and the interactive scenario)
_NOT_A_WIDGET = {"kpis", "scenario"}
_FORECAST_ID = re.compile(r"^forecast:[1-9][0-9]{0,9}$")


def is_tile(wid: str) -> bool:
    return bool(_TILE_ID.match(wid or ""))


def _tiles(tenant_id: str) -> list[dict[str, Any]]:
    """One entry per tile of the dashboards this organisation sees (owner, 19 Nov 2026: "more widgets on Home, the
    widget types of the dashboards we are updating"): ``tile:<dashboard>:<tile>``, drawn on Home from that dashboard's
    own figures. A dashboard's detail tiles, its KPI row and interactive tiles are not offered."""
    try:
        from auto_ontology.server.packs import dashboards  # noqa: PLC0415

        tenant = tenancy._load(tenant_id)
        if tenant is None:
            return []
        pack = dashboards.pack_for(tenant)
        out = []
        for d in dashboards.visible_dashboards(tenant, pack):
            for t in d.get("tiles", []):
                if t.get("detail") or t.get("type") in _NOT_A_WIDGET or not t.get("title"):
                    continue
                out.append({"id": f"{TILE}{d['id']}:{t['id']}", "title": f"{d['title']} · {t['title']}",
                            "description": t.get("subtitle") or d.get("subtitle") or "",
                            "requires": None, "default": False, "kind": "tile",
                            "dashboard_id": d["id"], "tile_id": t["id"]})
        return out
    except Exception as exc:  # noqa: BLE001 — the library never fails on a dashboard that cannot be read
        logger.info("dashboard tiles unavailable for %s: %s", tenant_id, exc)
        return []


def is_forecast(wid: str) -> bool:
    return bool(_FORECAST_ID.match(wid or ""))


def _forecasts(tenant_id: str) -> list[dict[str, Any]]:
    """One entry per prediction of this organisation with an approved forecast (none when there is none)."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    rows = approved.safe_latest(tenant_id)
    # two specifications that forecast the same thing were listed under one title (screen audit 20 Nov 2026: "Forecast:
    # Upstream production" twice); such titles say which specification and model they are
    seen: dict[str, int] = {}
    for r in rows:
        seen[str(r["prediction"])] = seen.get(str(r["prediction"]), 0) + 1

    def title(r: dict[str, Any]) -> str:
        base = f"Forecast: {r['prediction']}"
        if seen[str(r["prediction"])] < 2:
            return base
        return f"{base} (specification {int(r['spec_id'])}, model {r.get('model_version') or '—'})"

    return [
        {"id": f"{FORECAST}{int(r['spec_id'])}", "title": title(r),
         "description": f"The approved forecast of {r['prediction']}: the next month with its 80% band, the unit and "
                        f"the date it is as of; ↗ opens the full forecast.",
         "requires": None, "default": False, "kind": "forecast", "spec_id": int(r["spec_id"])}
        for r in rows
    ]


def catalogue(tenant_id: str, modules: tuple[str, ...]) -> dict[str, dict[str, Any]]:
    """What this organisation may use, in catalogue order: the code catalogue (modules it uses) and its approved
    forecasts."""
    out = {w["id"]: w for w in CATALOGUE if _offered(w, modules)}
    out.update({w["id"]: w for w in _forecasts(tenant_id)})
    out.update({w["id"]: w for w in _tiles(tenant_id)})
    return out


def _entry(w: dict[str, Any], tenant_id: str) -> dict[str, Any]:
    """A catalogue entry as the library shows it; an approved-forecast widget carries its card (for the preview)."""
    out = {k: w[k] for k in ("id", "title", "description", "requires", "default")}
    if w.get("kind") == "forecast":
        out |= {"kind": "forecast", "spec_id": w["spec_id"],
                "card": forecast_cards(tenant_id, [w["id"]]).get(w["id"])}
    if w.get("kind") == "tile":
        out |= {"kind": "tile", "dashboard_id": w["dashboard_id"], "tile_id": w["tile_id"]}
    return out


def forecast_cards(tenant_id: str, ids: list[str]) -> dict[str, dict[str, Any]]:
    """The approved-forecast widgets of a column, by id: the figures of each card, read from the approved rows."""
    from auto_ontology.server.predict import approved  # noqa: PLC0415

    out = {}
    for wid in ids:
        if not is_forecast(wid):
            continue
        try:
            c = approved.card(tenant_id, int(wid[len(FORECAST):]))
        except Exception as exc:  # noqa: BLE001 — Home never fails on a card
            logger.info("forecast card %s unavailable for %s: %s", wid, tenant_id, exc)
            c = None
        if c:
            from auto_ontology.server.widgets.providers import approved_forecast as af  # noqa: PLC0415

            # the same forecast as a registry widget (its full chart in the pop-up: /api/widgets/preview)
            out[wid] = {**c, "widget_id": af.lid_of(c["spec_id"])}
    return out


def _modules(tenant_id: str) -> tuple[str, ...]:
    """The modules whose widgets the organisation is offered: Budgeting & FP&A's widgets read its ledger part, so an
    organisation with only the cockpit part is not offered them (fpa/ledger.py)."""
    t = tenancy._load(tenant_id)
    if not t:
        return ()
    from auto_ontology.server.fpa import ledger  # noqa: PLC0415

    return ledger.offered(tenant_id, t.modules)


def _offered(w: dict[str, Any], modules: tuple[str, ...]) -> bool:
    return not w.get("retired") and (not w["requires"] or w["requires"] in modules)


def switched_off(tenant_id: str) -> set[str]:
    """The widgets the organisation's administrator switched off in the widget library (owner, 12 Nov 2026)."""
    try:
        row = store.q("SELECT off FROM work_widget_library WHERE tenant_id=%s", (tenant_id,), one=True)
    except Exception as exc:  # noqa: BLE001 — Home never fails on this: nothing is switched off
        logger.info("widget library unavailable for %s: %s", tenant_id, exc)
        return set()
    return set(row["off"]) if row else set()


def default_list(modules: tuple[str, ...]) -> list[str]:
    return [w["id"] for w in CATALOGUE if w["default"] and _offered(w, modules)]


def _stored(tenant_id: str) -> list[str] | None:
    try:
        return tenancy.home_widgets(tenant_id)
    except Exception as exc:  # noqa: BLE001 — Home never fails because the setup could not be read: the default
        logger.info("Home widget list unavailable for %s: %s", tenant_id, exc)
        return None


def resolved(tenant_id: str, modules: tuple[str, ...] | None = None) -> list[str]:
    """The column's widgets, in order: the stored list (minus ids no longer in the catalogue or whose module the
    organisation dropped), or the default."""
    mods = _modules(tenant_id) if modules is None else modules
    stored = _stored(tenant_id)
    off = switched_off(tenant_id)
    if stored is None:
        return [i for i in default_list(mods) if i not in off]
    cat = catalogue(tenant_id, mods)
    return [i for i in stored if i in cat and i not in off]


def _need_admin(tenant_id: str, user_id: str) -> None:
    if not tenancy.is_org_admin(user_id, tenant_id):
        raise HTTPException(403, "Only an administrator of your organisation can manage the AI Cockpit.")


def view(tenant_id: str, user_id: str) -> dict[str, Any]:
    """Admin → AI Cockpit: the catalogue (what this organisation may use) and the column's current list."""
    _need_admin(tenant_id, user_id)
    mods = _modules(tenant_id)
    stored = _stored(tenant_id)
    off = switched_off(tenant_id)
    return {
        "version": CATALOGUE_VERSION,
        "catalogue": [_entry(w, tenant_id) | {"on": w["id"] not in off} for w in catalogue(tenant_id, mods).values()],
        "widgets": resolved(tenant_id, mods),
        "is_default": stored is None,
        "default": default_list(mods),
    }


def save(tenant_id: str, user_id: str, ids: list[str], reason: str) -> dict[str, Any]:
    """An organisation administrator stores the column's ordered list (with a reason, audited)."""
    _need_admin(tenant_id, user_id)
    from auto_ontology.server.packs import admin  # noqa: PLC0415

    why = admin._reason(reason)
    mods = _modules(tenant_id)
    _known(tenant_id, ids, mods)
    off = [i for i in ids if i in switched_off(tenant_id)]
    if off:
        raise HTTPException(400, f"Switched off in the widget library: {', '.join(off)}.")
    before = resolved(tenant_id, mods)
    tenancy.set_setup(tenant_id, user_id, home_widgets=list(ids))
    admin._ensure()
    with admin._conn() as c:
        admin._audit(c, tenant_id, user_id, "home_widgets_changed", "prioritization",
                     {"before": before, "after": list(ids), "catalogue_version": CATALOGUE_VERSION}, why)
    return view(tenant_id, user_id)


# ----------------------------------------------------------------------------------------------- a person's own list
# Owner, 12 Nov 2026 ("edit widgets werkt niet"): everyone can arrange their own Prioritization column; the
# administrator's list (above) is the organisation's default and a person can go back to it.


def _personal(tenant_id: str, user_id: str) -> list[str] | None:
    try:
        row = store.q("SELECT widgets FROM work_user_home_widgets WHERE tenant_id=%s AND user_id=%s",
                      (tenant_id, user_id), one=True)
    except Exception as exc:  # noqa: BLE001 — Home never fails on this: the organisation's list is used
        logger.info("personal Home widgets unavailable for %s: %s", user_id, exc)
        return None
    return list(row["widgets"]) if row else None


def for_person(tenant_id: str, user_id: str, modules: tuple[str, ...] | None = None) -> list[str]:
    """The person's column: their own list (filtered like the organisation's), else the organisation's."""
    mods = _modules(tenant_id) if modules is None else modules
    own = _personal(tenant_id, user_id)
    if own is None:
        return resolved(tenant_id, mods)
    off = switched_off(tenant_id)
    cat = catalogue(tenant_id, mods)
    return [i for i in own if i in cat and i not in off]


def _known(tenant_id: str, ids: list[str], mods: tuple[str, ...]) -> None:
    """Every id is a widget this organisation may use, once."""
    unknown = [i for i in ids if i not in BY_ID and not is_forecast(i) and not is_tile(i)]
    if unknown:
        raise HTTPException(400, f"Unknown widget: {', '.join(unknown)}.")
    cat = catalogue(tenant_id, mods)
    missing = [i for i in ids if i in BY_ID and i not in cat]
    if missing:
        raise HTTPException(400, f"Your organisation does not use the module these widgets need: {', '.join(missing)}.")
    unapproved = [i for i in ids if is_forecast(i) and i not in cat]
    if unapproved:
        raise HTTPException(400, f"No approved forecast for: {', '.join(unapproved)}.")
    gone_tiles = [i for i in ids if is_tile(i) and i not in cat]
    if gone_tiles:
        raise HTTPException(400, f"No such dashboard tile for your organisation: {', '.join(gone_tiles)}.")
    if len(set(ids)) != len(ids):
        raise HTTPException(400, "A widget can be in the column once.")


def _check(tenant_id: str, ids: list[str], mods: tuple[str, ...], off: set[str] | None = None) -> None:
    gone = [i for i in ids if off and i in off]
    if gone:
        raise HTTPException(400, f"Your administrator switched these widgets off: {', '.join(gone)}.")
    _known(tenant_id, ids, mods)


def my_view(tenant_id: str, user_id: str) -> dict[str, Any]:
    """The person's widget library: the widgets switched on for the organisation, and their own column."""
    mods = _modules(tenant_id)
    off = switched_off(tenant_id)
    return {
        "version": CATALOGUE_VERSION,
        "catalogue": [_entry(w, tenant_id) for w in catalogue(tenant_id, mods).values() if w["id"] not in off],
        "widgets": for_person(tenant_id, user_id, mods),
        "follows_organisation": _personal(tenant_id, user_id) is None,
        "organisation": resolved(tenant_id, mods),
        "is_admin": tenancy.is_org_admin(user_id, tenant_id),
    }


def my_save(tenant_id: str, user_id: str, ids: list[str]) -> dict[str, Any]:
    mods = _modules(tenant_id)
    _check(tenant_id, ids, mods, switched_off(tenant_id))
    import json  # noqa: PLC0415

    with store.tx() as cur:
        cur.execute("""INSERT INTO work_user_home_widgets (tenant_id, user_id, widgets) VALUES (%s,%s,%s)
                       ON CONFLICT (tenant_id, user_id) DO UPDATE SET widgets=EXCLUDED.widgets, updated_at=now()""",
                    (tenant_id, user_id, json.dumps(list(ids))))
    return my_view(tenant_id, user_id)


def my_reset(tenant_id: str, user_id: str) -> dict[str, Any]:
    """Back to the organisation's list: the person's own list is removed (it is a preference, not a record)."""
    with store.tx() as cur:
        cur.execute("DELETE FROM work_user_home_widgets WHERE tenant_id=%s AND user_id=%s", (tenant_id, user_id))
    return my_view(tenant_id, user_id)


def library_save(tenant_id: str, user_id: str, off: list[str], reason: str) -> dict[str, Any]:
    """An organisation administrator switches widgets of the library on and off (with a reason, audited)."""
    _need_admin(tenant_id, user_id)
    from auto_ontology.server.packs import admin  # noqa: PLC0415
    import json  # noqa: PLC0415

    why = admin._reason(reason)
    unknown = [i for i in off if i not in BY_ID and not is_forecast(i)]
    if unknown:
        raise HTTPException(400, f"Unknown widget: {', '.join(unknown)}.")
    before = sorted(switched_off(tenant_id))
    after = sorted(set(off))
    with store.tx() as cur:
        cur.execute("""INSERT INTO work_widget_library (tenant_id, off, updated_by) VALUES (%s,%s,%s)
                       ON CONFLICT (tenant_id) DO UPDATE SET off=EXCLUDED.off, updated_by=EXCLUDED.updated_by,
                       updated_at=now()""", (tenant_id, json.dumps(after), user_id))
    admin._ensure()
    with admin._conn() as c:
        admin._audit(c, tenant_id, user_id, "widget_library_changed", "prioritization",
                     {"off_before": before, "off_after": after}, why)
    return view(tenant_id, user_id)
