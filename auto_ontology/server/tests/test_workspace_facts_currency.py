"""The headline facts the work preparer cites carry the dashboard's own currency, never the writer's default "$"."""

from __future__ import annotations

from types import SimpleNamespace

from auto_ontology.server import workspace
from auto_ontology.server.packs import dashboards as D
from auto_ontology.server.packs import deck as DK


def test_headline_money_is_in_the_dashboards_currency(monkeypatch):
    pack = {"dashboards": [{"id": "planning", "currency": {"code": "AED", "symbol": "AED "}}],
            "currency": {"code": "USD", "symbol": "$"}}
    monkeypatch.setattr(D, "pack_for", lambda t: pack)
    monkeypatch.setattr(D, "default_period", lambda p: "2026-10")
    monkeypatch.setattr(D, "period_label", lambda p, per: "Oct 2026")
    monkeypatch.setattr(D, "visible_dashboards", lambda t, p, uid: [{"id": "planning", "title": "Planning"}])
    monkeypatch.setattr(D, "dashboard", lambda t, i, per, f, uid: {
        "windows": {}, "tiles": [{"type": "kpis", "rows": [
            {"label": "Revenue", "value": 106.8e9, "prev": 100e9, "format": "money"}]}]})
    monkeypatch.setattr(workspace, "data_version", lambda t: "v-test")
    t = SimpleNamespace(tenant_id="t-currency-test", display_name="Test Co")
    line = workspace.facts(t)["dashboards"][0]["headline"][0]
    assert "AED 106.8B" in line and "$" not in line
    assert DK.MONEY.get() == "$"  # the default is restored for other writers


def test_headline_figures_carry_their_unit(monkeypatch):
    """A headline row's unit is written beside the value and the comparison (screen audit, 20 Nov 2026: "Opex is
    7,082, against 6,744 a year ago" had no unit); a percentage carries its own sign and gets no second unit."""
    pack = {"dashboards": [{"id": "exec"}], "currency": {"code": "USD", "symbol": "$"}}
    monkeypatch.setattr(D, "pack_for", lambda t: pack)
    monkeypatch.setattr(D, "default_period", lambda p: "ytd")
    monkeypatch.setattr(D, "period_label", lambda p, per: "YTD")
    monkeypatch.setattr(D, "visible_dashboards", lambda t, p, uid: [{"id": "exec", "title": "Executive"}])
    monkeypatch.setattr(D, "dashboard", lambda t, i, per, f, uid: {
        "windows": {}, "tiles": [{"type": "kpis", "rows": [
            {"label": "Opex", "value": 7082.0, "prev": 6743.8, "vs": "a year ago", "unit": "USD m", "format": "number"},
            {"label": "Upstream production", "value": 424.342, "prev": 436.0, "vs": "plan", "unit": "kboe/d",
             "format": "number1"},
            {"label": "Uptime", "value": 0.962, "unit": "%", "format": "pct"}]}]})
    monkeypatch.setattr(workspace, "data_version", lambda t: "v-unit")
    t = SimpleNamespace(tenant_id="t-unit-test", display_name="Test Co")
    opex, prod, up = workspace.facts(t)["dashboards"][0]["headline"]
    assert opex == "Opex: 7,082 USD m (a year ago 6,744 USD m)"
    assert prod == "Upstream production: 424.3 kboe/d (plan 436.0 kboe/d)"
    assert up == "Uptime: 96.2%"
