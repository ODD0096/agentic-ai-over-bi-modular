"""AI insight cards for Home: the stored analyses of the organisation's dashboard tiles, most severe first.

Home only reads. An analysis is written by the background AI refresh (refresh.py) or when a person opens ✦ Analyse on a
tile (insights.get); nothing here calls a model. A stored analysis is graded again against its evidence on every read
(insights._stored) and becomes a card only when its headline is grounded. Each card names the dashboard tile it came
from, so the pop-up opens the same analysis.
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Any
from urllib.parse import urlencode

from fastapi import HTTPException

from auto_ontology.server import tenancy

from . import dashboards as D
from . import deck as DK
from . import insights, library, tenantdb

logger = logging.getLogger(__name__)

TTL = 120.0
PER_DASHBOARD = 2
RANK = {"high": 0, "medium": 1, "low": 2}

_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_lock = threading.Lock()


def _why(exc: BaseException) -> str:
    return (str(getattr(exc, "detail", "") or exc).splitlines() or [type(exc).__name__])[0][:200]


def scope(dash_id: str, tile_id: str, period: str, lang: str, skill_hash: str, org_stamp: str,
          reader: list[str] | None = None) -> str:
    """The key insights.get stores a tile's analysis under, at the default view (no filters); ``reader`` is
    insights.reader_scope (a dashboard whose rows depend on the reader's data scope, e.g. FP&A)."""
    return "|".join([dash_id, tile_id, period, *(["ar"] if lang == "ar" else []),
                     *([f"~{skill_hash}"] if skill_hash else []), f"org~{org_stamp}", *(reader or [])])


def _latest_rows(tenant_id: str, scopes: list[str]) -> dict[str, dict[str, Any]]:
    """The newest stored analysis of each scope (as insights._latest, in one query)."""
    if not scopes:
        return {}
    insights._ensure()
    with insights._conn() as c:
        rows = c.execute("SELECT DISTINCT ON (scope) scope, id, data_version, payload FROM pack_tile_insight "
                         "WHERE tenant_id=%s AND scope = ANY(%s) ORDER BY scope, created_at DESC, id DESC",
                         (tenant_id, scopes)).fetchall()
    return {r["scope"]: r for r in rows}


def reads_tile_now(a: dict[str, Any], tile: dict[str, Any]) -> bool:
    """Whether a stored analysis read the tile's figures as the tile gives them now. Its evidence keeps the figures
    paragraph it was written on (titled with the tile's title); when that text differs from today's reading of the
    same rows — e.g. an analysis written while a row type was read as "—" (screen audit, 20 Nov 2026: Home's lead
    card said "No field values shown" over a tile that has values) — the analysis describes something the tile no
    longer shows. An analysis without that paragraph is not judged here."""
    title = tile.get("title") or "The figures"
    old = next((p.get("text") for p in a.get("evidence") or [] if p.get("title") == title), None)
    if old is None:
        return True
    rows = insights._rows_for(tile)
    now = " ".join(insights._row_sentence(r, tile).rstrip(".") + "." for r in rows)
    # the failure judged here: the analysis read empty values ("—") that the tile now has; wording differences are not
    return old.count("—") <= now.count("—")


def _card(dash: dict[str, Any], data: dict[str, Any], tile: dict[str, Any], tile_id: str, a: dict[str, Any],
          period: str) -> dict[str, Any] | None:
    head = (a.get("headline") or {}).get("text") or ""
    if not head or not a.get("headline_grounded", (a.get("headline") or {}).get("grounded")):
        return None  # a headline with a figure that is not in the rows is never shown on Home
    if not a.get("data_changed") and not reads_tile_now(a, tile):
        return None  # written on a reading of the tile that differs from what it shows now: not a finding for Home
    found = [f for f in a.get("findings") or [] if f.get("grounded") and f.get("title") and f.get("text")]
    # the first of the most severe grounded findings leads, with its own text: a finding never restates the analysis
    # headline (insights.SYSTEM), so its title over the headline would pair two different facts
    top = min(found, key=lambda f: RANK.get(f.get("severity") or "", 3), default=None)
    title = tile.get("title") or "Headline figures"
    dash_title = data.get("title") or dash.get("title") or dash["id"]
    w = data.get("windows") or {}
    return {
        "id": f"{dash['id']}:{tile_id}",
        "dashboard_id": dash["id"], "dashboard_title": dash_title, "tile_id": tile_id, "tile_title": title,
        "title": title, "tag": dash_title,
        "headline": top["title"] if top else head,
        "body": top["text"] if top else "",
        "summary": head,
        "severity": (top.get("severity") if top else None) or "low",
        # an analysis that found nothing is a card, never Home's hero (the hero carries the most severe finding)
        "has_findings": top is not None,
        "evidence": [f"{dash['id']}:{tile_id}", *(f"metric:{m}" for m in tile.get("metrics") or [])][:3],
        "analysis_id": a.get("id"),
        "as_of": w.get("asof") or w.get("cur_end"),
        "generated_at": a.get("generated_at"),
        "data_changed": bool(a.get("data_changed")),
        "period": period,
        "href": f"/dashboards/{dash['id']}?" + urlencode({"period": period, "tile": tile_id}),
    }


def _read(tenant: tenancy.Tenant, uid: str | None, limit: int, lang: str) -> list[dict[str, Any]]:
    if not library.tool_setting(tenant.tenant_id, "tile_analysis").get("enabled", True):
        return []  # the organisation switched tile analysis off (Admin → Tools)
    pack = D.pack_for(tenant)
    period = D.default_period(pack)
    _, skill_hash = insights._skill(uid)
    org = library.stamp(tenant.tenant_id, "tile_analysis")
    tiles: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], str, list[str]]] = []
    for d in D.visible_dashboards(tenant, pack, uid):
        try:
            data = D.dashboard(tenant, d["id"], period, {}, uid)
        except Exception as exc:  # noqa: BLE001 — one dashboard that cannot be read never empties Home
            logger.info("Home cards: dashboard %s not read: %s", d.get("id"), _why(exc))
            continue
        # the period this dashboard was read for (a dashboard with its own periods opens on its own default)
        per = data.get("period") or period
        for t in data.get("tiles") or []:
            tid = t.get("key") or t.get("id")
            if not tid or t.get("type") == "forecast" or not t.get("rows") or t.get("error"):
                continue
            # the reader's own analysis (their AI Insights skill) first, then the shared one
            who = insights.reader_scope(tenant, uid, pack, d["id"])
            keys = list(dict.fromkeys([scope(d["id"], tid, per, lang, skill_hash, org, who),
                                       scope(d["id"], tid, per, lang, "", org, who)]))
            tiles.append((d, data, t, tid, keys))
    stored = _latest_rows(tenant.tenant_id, [k for *_, keys in tiles for k in keys])
    found = []
    for d, data, t, tid, keys in tiles:
        row = next((stored[k] for k in keys if k in stored), None)
        if row is None:
            continue
        token = DK.MONEY.set(insights.money_symbol(pack, d["id"]))  # graded in the dashboard's own currency
        try:
            card = _card(d, data, t, tid, insights._stored(row, t, insights._version(t), False),
                         data.get("period") or period)
        except Exception as exc:  # noqa: BLE001 — a stored payload that cannot be graded is left out
            logger.info("Home cards: analysis %s not read: %s", row.get("id"), _why(exc))
            continue
        finally:
            DK.MONEY.reset(token)
        if card:
            found.append(card)
    # analyses with a finding first, most severe first, then newest (stable sorts); at most PER_DASHBOARD cards of
    # one dashboard
    found.sort(key=lambda c: str(c["generated_at"] or ""), reverse=True)
    found.sort(key=lambda c: (not c["has_findings"], RANK.get(c["severity"], 3)))
    taken: dict[str, int] = {}
    out = []
    for c in found:
        if taken.get(c["dashboard_id"], 0) >= PER_DASHBOARD:
            continue
        taken[c["dashboard_id"]] = taken.get(c["dashboard_id"], 0) + 1
        out.append(c)
        if len(out) >= limit:
            break
    return out


def ai_cards(tenant: tenancy.Tenant, uid: str | None, limit: int = 4, lang: str = "en") -> list[dict[str, Any]]:
    """Up to *limit* cards from the stored, grounded analyses of the tiles this person sees, at the default period.
    Never writes an analysis; returns [] when none is stored or anything fails."""
    try:
        version = tenantdb.catalog_version(tenant.catalog_database)
    except Exception:  # noqa: BLE001
        version = "none"
    key = f"{tenant.tenant_id}|{uid or ''}|{lang}|{limit}|{version}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        out = _read(tenant, uid, limit, lang)
    except HTTPException as exc:  # e.g. no dashboards set up for this organisation
        logger.debug("Home cards: none for %s: %s", tenant.tenant_id, _why(exc))
        out = []
    except Exception as exc:  # noqa: BLE001 — Home never fails because the cards could not be read
        logger.warning("Home cards unavailable for %s: %s", tenant.tenant_id, _why(exc))
        return []
    with _lock:
        _cache[key] = (time.time(), out)
    return out
