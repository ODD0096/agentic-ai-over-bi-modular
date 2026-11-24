"""Home's insight cards (packs/cards.py, work/home.py): a stored, grounded tile analysis becomes a card; an ungrounded
headline does not; Home never asks a model; one dashboard that cannot be read never breaks Home.

The analyses are stored by the real ``insights.get`` (with a stand-in writer), so a card is found under exactly the key
the Analyse pop-up and the background refresh use. Dashboards, the catalog version and the tool settings are stand-ins.
"""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server import tenancy
from auto_ontology.server.packs import cards, insights, library, tenantdb
from auto_ontology.server.packs import dashboards as D
from auto_ontology.server.packs import home as pack_home
from auto_ontology.server.work import home

from .conftest import ORG_A

PACK: dict[str, Any] = {
    "tenant_id": ORG_A, "periods": ["quarter"], "filters": [],
    "dashboards": [
        {"id": "ops", "title": "Operations", "tiles": [
            {"id": "kpis", "type": "kpis", "sql": "SELECT 1"},
            {"id": "revenue", "type": "bars", "title": "Revenue by field", "sql": "SELECT 1", "metrics": ["revenue"]}]},
        {"id": "hse", "title": "HSE", "tiles": [{"id": "kpis", "type": "kpis", "sql": "SELECT 1"}]},
    ],
}
ROWS = [{"label": "Revenue", "value": 340.4e6, "prev": 370.9e6, "format": "money", "better": "up"}]
EVIDENCE = [{"title": "Revenue by field", "text": "Hadeel Field: $340.4M (previous period $370.9M, down 8.2%).",
             "source": "Field revenue", "calc": ""}]
GROUNDED = "Revenue fell 8.2% to $340.4M from $370.9M."


class Packs:
    def __init__(self) -> None:
        self.broken: set[str] = set()
        self.model_calls: list[str] = []

    def dashboard(self, tenant: Any, dash_id: str, period: str | None, filters: dict[str, str],
                  uid: str | None = None) -> dict[str, Any]:
        if dash_id in self.broken:
            raise RuntimeError("the warehouse is unavailable")
        d = next(x for x in PACK["dashboards"] if x["id"] == dash_id)
        return {"id": dash_id, "title": d["title"], "period": period or "quarter",
                "windows": {"asof": "2026-10-31", "cur_start": "2026-08-01", "cur_end": "2026-10-31"},
                "tiles": [{**{k: v for k, v in t.items() if k != "sql"}, "rows": ROWS, "sources": []} for t in d["tiles"]],
                "glossary": [], "targets": [], "filters": {}}

    def store(self, headline: str, findings: list[dict[str, str]], dash_id: str = "ops", tile_id: str = "revenue") -> None:
        """Store an analysis the way the Analyse pop-up does, with a stand-in for the model."""

        def write(tenant: Any, dash: dict[str, Any], tile: dict[str, Any], *a: Any, **k: Any) -> dict[str, Any]:
            draft = {"headline": {"text": headline}, "findings": findings,
                     "actions": [{"owner": "Finance", "text": "Check the Hadeel Field contracts."}],
                     "evidence": EVIDENCE, "generated_at": "2026-11-12T08:00:00+00:00"}
            return insights.grade(draft, insights.check_evidence(EVIDENCE, tile), "")

        real, insights.generate = insights.generate, write
        try:
            insights.get(tenancy._load(ORG_A), "", dash_id, tile_id, None, {}, False)
        finally:
            insights.generate = real
        cards._cache.clear()


@pytest.fixture
def packs(world, monkeypatch):
    p = Packs()
    monkeypatch.setattr(D, "pack_for", lambda t: PACK)
    monkeypatch.setattr(D, "visible_dashboards", lambda t, pack, uid=None: pack["dashboards"])
    monkeypatch.setattr(D, "dashboard", p.dashboard)
    monkeypatch.setattr(D, "tile_values", lambda *a, **k: {})
    monkeypatch.setattr(tenantdb, "catalog_version", lambda db: "v1")
    monkeypatch.setattr(library, "tool_setting", lambda t, tool: {"enabled": True, "content_skill": None,
                                                                 "format_skill": None})
    monkeypatch.setattr(library, "stamp", lambda t, tool: "s1")
    monkeypatch.setattr(insights, "_skill", lambda uid: ("", ""))
    monkeypatch.setattr(insights, "_ready", False)
    # no code-written headline stands in for an ungrounded one, so the check below sees the model's own headline
    monkeypatch.setattr(insights, "fallback_headline", lambda tile: "")

    def forbidden(*a: Any, **k: Any) -> dict[str, Any]:
        p.model_calls.append("generate")
        raise AssertionError("Home asked the model for an analysis")

    monkeypatch.setattr(insights, "generate", forbidden)
    monkeypatch.setattr(pack_home, "_cards", {})
    cards._cache.clear()
    insights._ensure()
    with insights._conn() as c:
        c.execute("DELETE FROM pack_tile_insight WHERE tenant_id=%s", (ORG_A,))
    yield p
    cards._cache.clear()


def test_a_stored_grounded_analysis_is_a_card(packs, monkeypatch):
    packs.store(GROUNDED, [
        {"title": "Contracts repriced", "severity": "medium", "text": "Hadeel Field fell to $340.4M."},
        {"title": "Revenue below last quarter", "severity": "high", "text": "Revenue fell 8.2% from $370.9M."},
        {"title": "Unsupported claim", "severity": "high", "text": "Costs rose to $12.0M."},
    ])
    out = cards.ai_cards(tenancy._load(ORG_A), "ana")
    assert len(out) == 1
    c = out[0]
    assert (c["dashboard_id"], c["tile_id"], c["title"], c["tag"]) == ("ops", "revenue", "Revenue by field", "Operations")
    # the most severe grounded finding leads, with its own text; the ungrounded one is never used
    assert (c["headline"], c["severity"]) == ("Revenue below last quarter", "high")
    assert (c["body"], c["summary"]) == ("Revenue fell 8.2% from $370.9M.", GROUNDED)
    assert c["evidence"] == ["ops:revenue", "metric:revenue"] and c["period"] == "quarter" and not c["data_changed"]
    assert c["href"] == "/dashboards/ops?period=quarter&tile=revenue"
    # a reader with their own AI Insights skill still sees the shared analysis when theirs is not written yet
    monkeypatch.setattr(insights, "_skill", lambda uid: ("Short sentences.", "abcd1234"))
    cards._cache.clear()
    assert [x["id"] for x in cards.ai_cards(tenancy._load(ORG_A), "ana")] == ["ops:revenue"]
    assert packs.model_calls == []


def test_an_ungrounded_headline_is_left_out(packs):
    packs.store("Revenue fell to $999.9M.", [
        {"title": "Revenue below last quarter", "severity": "high", "text": "Revenue fell 8.2% from $370.9M."}])
    assert cards.ai_cards(tenancy._load(ORG_A), "ana") == []


def test_home_never_asks_the_model(packs):
    assert cards.ai_cards(tenancy._load(ORG_A), "ana") == []
    h = home.overview(ORG_A, "ana")
    assert h["ai_cards"] == []
    # with no stored analysis, the code-written movements of the headline figures stand in, with their derivation
    assert h["movement_cards"] and all(m["derived"] and m["href"].startswith("/dashboards/") for m in h["movement_cards"])
    assert "watchlist" in h
    assert packs.model_calls == []


def test_a_failing_dashboard_does_not_break_home(packs, monkeypatch):
    packs.store(GROUNDED, [{"title": "Revenue below last quarter", "severity": "high", "text": "Revenue fell 8.2%."}])
    packs.broken = {"hse"}
    assert [c["id"] for c in cards.ai_cards(tenancy._load(ORG_A), "ana")] == ["ops:revenue"]
    cards._cache.clear()
    assert [c["id"] for c in home.overview(ORG_A, "ana")["ai_cards"]] == ["ops:revenue"]
    # nothing readable at all: Home still answers, without cards
    cards._cache.clear()

    def down(t: Any) -> dict[str, Any]:
        raise RuntimeError("the catalog is unavailable")

    monkeypatch.setattr(D, "pack_for", down)
    h = home.overview(ORG_A, "ana")
    assert h["ai_cards"] == [] and h["movement_cards"] == []
    assert packs.model_calls == []
