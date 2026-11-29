"""FF-PF-12: an approved forecast is a Company Brain fact, certified once its run is published to the warehouse."""

from __future__ import annotations

from typing import Any

import pytest

from auto_ontology.server.brain import facts

RUN: dict[str, Any] = {"spec_id": 5, "prediction": "Gas sales", "forecast_run_id": 26, "model_version": "v1",
                       "prediction_as_of": "2026-10-01", "authorized_by": "u-cfo", "unit": "kboe/d",
                       "approved_by_name": "Head of FP&A", "published_to": "wh.predictive.approved_forecast",
                       "values": [{"target_date": "2026-11-01", "entity_type": "total", "entity_id": "all",
                                   "predicted_value": 433.2, "lower_80": 400.0, "upper_80": 460.0, "lower_95": 390.0,
                                   "upper_95": 470.0, "unit": "kboe/d"}]}


@pytest.fixture
def stored(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []

    class Cur:
        rowcount = 0

        def execute(self, sql: str, args: tuple[Any, ...]) -> "Cur":
            key = (args[0], args[1], args[8])
            self.rowcount = 0 if any((r["tenant_id"], r["business_object_id"], r["source_version"]) == key
                                     for r in rows) else 1
            if self.rowcount:
                rows.append({"tenant_id": args[0], "business_object_id": args[1], "certified_value": args[7],
                             "source_version": args[8], "content": args[11], "projected_at": "2026-11-25"})
            return self

    class Tx:
        def __enter__(self) -> Cur:
            return Cur()

        def __exit__(self, *_a: Any) -> None:
            return None

    def q(_sql: str, args: tuple[Any, ...], one: bool = False) -> Any:
        hit = [r for r in rows if (r["tenant_id"], r["business_object_id"], r["source_version"]) == args]
        return hit[0] if one and hit else (None if one else hit)

    monkeypatch.setattr(facts, "_ensure", lambda: None)
    monkeypatch.setattr(facts.store, "tx", Tx)
    monkeypatch.setattr(facts.store, "q", q)
    monkeypatch.setattr(facts.store, "j", lambda x: x)
    monkeypatch.setattr(facts.store, "event", lambda *_a, **_k: None)
    monkeypatch.setattr(facts, "_may_read_forecasts", lambda _t, uid: uid == "reader")
    # the outbox (B-02, tested on its own) projects each published run; here it projects directly into the fake store
    monkeypatch.setattr(facts.outbox, "catch_up", lambda t: [facts.project_forecast_run(t, h) for h in facts._forecast_rows(t)])
    return rows


def _runs(monkeypatch: pytest.MonkeyPatch, status: str) -> None:
    monkeypatch.setattr(facts, "_forecast_rows", lambda _t: [{**RUN, "publication_status": status}])


def test_a_published_run_is_certified_once(monkeypatch: pytest.MonkeyPatch, stored: list[dict[str, Any]]) -> None:
    _runs(monkeypatch, "published")
    f = facts.forecast_facts("org", "reader")
    facts.forecast_facts("org", "reader")
    assert len(stored) == 1
    assert [(x.business_object_id, x.certification, x.certified_value, x.source_version) for x in f] == [
        ("forecast:5:2026-11", "CERTIFIED", 433.2, "run:26")]
    assert f[0].content["not_an_outlook"] == facts.NOT_AN_OUTLOOK
    assert facts.fact("org", "reader", "forecast:5:2026-11").certified_value == 433.2


@pytest.mark.parametrize("status", ["pending", "failed"])
def test_an_unpublished_run_is_pending_without_a_value(monkeypatch: pytest.MonkeyPatch, stored: list[dict[str, Any]],
                                                       status: str) -> None:
    _runs(monkeypatch, status)
    f = facts.forecast_facts("org", "reader")
    assert not stored and f[0].certification == "PROJECTION_PENDING" and f[0].certified_value is None


def test_no_access_no_fact(monkeypatch: pytest.MonkeyPatch, stored: list[dict[str, Any]]) -> None:
    _runs(monkeypatch, "published")
    assert facts.forecast_facts("org", "someone-else") == [] and not stored
    with pytest.raises(facts.HTTPException):
        facts.fact("org", "someone-else", "forecast:5:2026-11")
