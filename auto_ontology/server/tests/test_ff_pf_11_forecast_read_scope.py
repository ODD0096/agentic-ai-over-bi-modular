"""PF-P1-07: official forecasts are company-level, so only a whole-organisation FP&A scope reads them."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.fpa import forecast as f
from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.widgets.providers import approved_forecast as af
from auto_ontology.server.widgets.providers import forecast as wf

RUN = {"id": 7, "spec_id": 3, "spec_name": "Group revenue", "model_version_id": 11, "version_label": "v1",
       "engine": "ets", "metrics": {}, "prediction_as_of": "2026-10-01", "data_version": "d", "created_at": "2026-11-01"}


def scope(**kw: Any) -> sc.Scope:
    return sc.Scope("org", "u", {"fpa:read"}, set(), **kw)


@pytest.fixture(autouse=True)
def runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(f, "official_runs", lambda _t: [RUN])
    monkeypatch.setattr(f.pi, "forecast_payload", lambda *_a: {"name": "Group revenue"})
    monkeypatch.setattr(f, "readiness", lambda _t: {"state": "OFFICIAL_RUN_NOT_RELEASED", "official_runs": [RUN]})


@pytest.mark.parametrize("limit", [{"entities": {"E1"}}, {"bus": {"B1"}}, {"cost_centers": {"C1"}}])
def test_narrower_scope_sees_no_forecast_detail(limit: dict[str, set[str]]) -> None:
    s = scope(**limit)
    assert f.forecast_tab("org", s) == {"runs": [], "needs": f.OUTSIDE_SCOPE}
    r = f.readiness_for("org", s)
    assert r["official_runs"] == [] and r["models"] is None and r["state"] is None
    assert "Group revenue" not in str(r)


def test_whole_organisation_scope_reads_the_forecast() -> None:
    s = scope(all=True)
    assert [r["run_id"] for r in f.forecast_tab("org", s)["runs"]] == [7]
    assert f.readiness_for("org", s)["official_runs"] == [RUN]


@pytest.mark.parametrize(("module", "kw", "expected"), [(True, {"entities": {"E1"}}, True), (True, {"all": True}, False),
                                                        (True, {}, False), (False, {"entities": {"E1"}}, False)])
def test_limited(monkeypatch: pytest.MonkeyPatch, module: bool, kw: dict[str, Any], expected: bool) -> None:
    monkeypatch.setattr(sc, "tenant_of", lambda _t: SimpleNamespace(has_module=lambda _m: module))
    monkeypatch.setattr(sc, "of", lambda *_a: scope(**kw))
    assert f.limited("org", "u") is expected


def _ctx() -> Any:
    return SimpleNamespace(tenant=SimpleNamespace(tenant_id="org", has_module=lambda _m: True), user_id="u", config={},
                           logical_id=af.GENERIC)


def test_both_forecast_widgets_refuse_a_narrower_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sc, "tenant_of", lambda _t: SimpleNamespace(has_module=lambda _m: True))
    monkeypatch.setattr(sc, "of", lambda *_a: scope(entities={"E1"}))
    for out in (wf.run(_ctx()), af.run(_ctx())):
        assert "Group revenue" not in str(out) and f.OUTSIDE_SCOPE in str(out)
