"""The Sidekick's read tools (ADR-21 §2) and the Admin settings that govern them."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.harness import capabilities as caps
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.sidekick import settings as sk_settings
from auto_ontology.harness.tests.helpers import ctx


@pytest.fixture
def cfg(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    values = {s.key: s.default for s in sk_settings.CATALOGUE} | {"sidekick.enabled": True}
    monkeypatch.setattr(sk_settings, "values", lambda tenant_id: values)
    return values


@pytest.fixture
def gw() -> Gateway:
    return caps.register_all(Gateway())


def test_the_new_tools_are_read_only_capabilities(gw: Gateway) -> None:
    for cap in ("metric.read", "forecast.read", "variance.read", "scenario.preview", "memory.read", "web.search"):
        spec = gw.get(cap)
        assert spec is not None and spec.authority == "read" and not spec.chat_data_turn_only


def test_forecast_reads_the_approved_runs(gw: Gateway, cfg, monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server.predict import approved

    monkeypatch.setattr(approved, "latest", lambda tid: [{"spec_id": 3, "prediction": "Revenue", "forecast_run_id": 41,
                                                          "authorized_by": "u-41"}])
    monkeypatch.setattr(approved, "approver_name", lambda uid: {"u-41": "Jonas Ekdahl"}.get(uid, uid))
    r = gw.invoke(ctx(), "forecast.read", {})
    assert r.status == "completed" and r.output["official_only"] is True
    assert r.output["forecasts"][0]["prediction"] == "Revenue"
    assert r.output["forecasts"][0]["approved_by"] == "Jonas Ekdahl"  # by name, not the id (F02)
    assert [e.ref for e in r.evidence_refs] == ["forecast_run:41"]


def test_a_scenario_driver_beyond_the_admin_limit_is_refused(gw: Gateway, cfg, monkeypatch) -> None:  # noqa: ANN001
    from types import SimpleNamespace

    from modules._platform import registry

    from auto_ontology.server.fpa.cockpit import router as cockpit

    # the organisation's Budgeting & FP&A provides the cockpit part (the driver model's data)
    monkeypatch.setattr(registry, "get", lambda mid: SimpleNamespace(binds=lambda tenant_id, part: True))
    ran: list[dict] = []
    monkeypatch.setattr(cockpit, "baseline", lambda t: {"drivers": [{"label": "Brent", "last": 80.0}], "totals": {}})
    monkeypatch.setattr(cockpit, "what_if", lambda t, u, d: ran.append(d) or {"totals": {"fy_working": 1}})
    c = ctx()
    cfg["scenario.max_driver_change_pct"] = 10
    assert gw.invoke(c, "scenario.preview", {"drivers": {"Brent": 72.0}}).status == "completed"  # −10 %
    refused = gw.invoke(c, "scenario.preview", {"drivers": {"Brent": 60.0}})  # −25 %
    assert refused.status == "denied" and "Admin" in (refused.error or "")
    assert ran == [{"Brent": 72.0}]


def test_memories_switched_off_in_admin(gw: Gateway, cfg) -> None:  # noqa: ANN001
    cfg["memory.use"] = False
    r = gw.invoke(ctx(), "memory.read", {})
    assert r.status == "denied" and "Admin" in (r.error or "")


def test_web_search_follows_admin_and_the_persons_setting(gw: Gateway, cfg, monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server.ecl_dashboard import agent_tasks, personal

    allowed = {"me": True}
    monkeypatch.setattr(personal, "web_search_allowed", lambda uid: allowed["me"])
    monkeypatch.setattr(agent_tasks, "web_search",
                        lambda t, q: "Brent averaged about 80.\nSources: reuters.com, blog.example, eia.gov")
    cfg["web.blocked_sites"] = ["blog.example"]
    r = gw.invoke(ctx(), "web.search", {"query": "Brent outlook 2027"})
    assert r.status == "completed" and r.output["external"] is True
    assert r.output["sources"] == ["reuters.com", "eia.gov"]  # the blocked site is left out
    allowed["me"] = False
    assert gw.invoke(ctx(), "web.search", {"query": "Brent outlook"}).status == "denied"
    allowed["me"] = True
    cfg["web.enabled"] = False
    assert gw.invoke(ctx(), "web.search", {"query": "Brent outlook"}).status == "denied"


def test_variance_reads_the_dashboards_result(gw: Gateway, monkeypatch) -> None:  # noqa: ANN001
    """FF-V-04: the agent's variances are the dashboard's result (one contract), with each figure's row; a missing
    comparison reaches the agent as text, never 0."""
    from types import SimpleNamespace

    from modules._platform import registry

    from auto_ontology.server.fpa import variance_contract as vc

    res = vc.VarianceResult(
        organisation="t",
        period={"key": "mom", "label": "Month", "from": "2026-10-01", "to": "2026-10-31", "as_of": "2026-10-31"},
        filters={"entity": "all", "region": "all"},
        comparisons=[vc.Comparison(key="budget", label="Budget", version=vc.Version(id="BUD-26", status="locked"))],
        headline=[vc.Headline(ref="fpa-performance#kpis:Actual vs budget, last month",
                              label="Actual vs budget, last month", variance=11.0, unit="USD m", scope="group")],
        lines=[vc.Line(ref="fpa-performance#tree:EBITDA|e:up", id="EBITDA|e:up", parent=None, level=0, metric="EBITDA",
                       label="Upstream", unit="USD m", favourable="up",
                       variances=[vc.Variance(comparison="budget", variance=21.0, coverage=vc.Coverage(lines=40, missing=0)),
                                  vc.Variance(comparison="forecast", variance=None,
                                              coverage=vc.Coverage(lines=40, missing=40), text="No forecast")])],
        bridge=None,
        evidence=vc.Evidence(dashboard="fpa-performance", tiles=["kpis", "tree"], data_version="v1", calculation="abc"),
    )
    seen = {}

    def fake(tenant, uid, period, filters):  # noqa: ANN001, ANN202
        seen.update(period=period, filters=filters)
        return res

    monkeypatch.setattr(vc, "result", fake)
    from auto_ontology.server.brain import facts as brain

    monkeypatch.setattr(brain, "variance_facts", lambda t, u, period=None: [])
    monkeypatch.setattr(brain, "_may_read", lambda t, u, module="budgeting_fpa": False)
    # the organisation's Budgeting & FP&A provides the cockpit part (the dashboard the variances come from)
    monkeypatch.setattr(registry, "get", lambda mid: SimpleNamespace(binds=lambda tenant_id, part: True))
    r = gw.invoke(ctx(), "variance.read", {"period": "mom", "region": "RS"})
    assert r.status == "completed", r
    assert seen == {"period": "mom", "filters": {"region": "RS"}}
    facts = r.output["facts"]
    assert facts[0] == "Compared with budget: BUD-26 (locked) [fpa-performance#versions]"  # the version, every time
    assert facts[1] == ("Actual vs budget, last month: +11.0 USD m (group) "
                        "[fpa-performance#kpis:Actual vs budget, last month]")
    assert "vs forecast: No forecast" in facts[2] and "[fpa-performance#tree:EBITDA|e:up]" in facts[2]
    assert r.output["result"]["entities"][0]["variances"][1]["variance"] is None
    assert [e.ref for e in r.evidence_refs] == ["fpa-performance#kpis", "fpa-performance#tree"]
