"""M4 FF-PF-05 (PF-P1-04): an official run's publication is its own, visible state — never swallowed — and retried.
A fake store records the state changes; the warehouse write is replaced."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.predict import forecasts, store

T = SimpleNamespace(tenant_id="t", catalog_database="wh")


class Fake:
    def __init__(self) -> None:
        self.runs: dict[int, dict[str, Any]] = {
            1: {"id": 1, "official": True, "publication_status": "pending", "publication_attempts": 0, "rows": [{"x": 1}]},
            2: {"id": 2, "official": True, "publication_status": "failed", "publication_attempts": 3, "rows": [{"x": 2}]},
            3: {"id": 3, "official": True, "publication_status": "pending", "publication_attempts": 0, "rows": []},
        }
        self.audit: list[str] = []

    def q(self, sql: str, args: Any = (), one: bool = False) -> Any:
        s = " ".join(sql.split())
        if s.startswith("SELECT * FROM approved_forecasts"):
            return self.runs[args[0]]["rows"]
        if s.startswith("UPDATE pi_forecast_run SET published_to"):
            r = self.runs[args[1]]
            r.update(publication_status="published", publication_error=None, published_to=args[0])
            r["publication_attempts"] += 1
            return {"id": r["id"]}
        if s.startswith("UPDATE pi_forecast_run SET publication_status='failed'"):
            r = self.runs[args[1]]
            r.update(publication_status="failed", publication_error=args[0])
            r["publication_attempts"] += 1
            return {"id": r["id"]}
        if s.startswith("SELECT id FROM pi_forecast_run"):
            return [{"id": i} for i, r in sorted(self.runs.items())
                    if r["publication_status"] in ("pending", "failed") and r["publication_attempts"] < args[1]]
        raise AssertionError(s)


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> Fake:
    f = Fake()
    monkeypatch.setattr(store, "q", f.q)
    monkeypatch.setattr(store, "audit", lambda t, a, action, *x, **k: f.audit.append(action))
    return f


def test_a_missing_writer_role_fails_the_publication_with_its_reason(fake: Fake, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AO_WAREHOUSE_WRITER_DSN_WH", raising=False)
    assert forecasts._publish(T, 1) == "failed"
    r = fake.runs[1]
    assert r["publication_status"] == "failed" and r["publication_attempts"] == 1
    assert "AO_WAREHOUSE_WRITER_DSN_WH is not set" in r["publication_error"]  # said, never only logged
    assert fake.audit == ["forecast_publication_failed"]


def test_a_retry_publishes_what_failed_once_the_writer_role_is_there(fake: Fake, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("AO_WAREHOUSE_WRITER_DSN_WH", "postgresql://writer@x/wh")
    written: list[int] = []
    monkeypatch.setattr(forecasts, "publish_rows", lambda dsn, rows: written.append(len(rows)))
    out = forecasts.retry_publication(T)
    # runs 1 and 2 publish; run 3 has no approved rows (no version authorised when it ran): failed, with that reason
    assert out == {"published": 2, "failed": 1}
    assert fake.runs[1]["publication_status"] == fake.runs[2]["publication_status"] == "published"
    assert "not an approved forecast" in fake.runs[3]["publication_error"]
    assert fake.audit.count("forecast_published") == 2


def test_a_retry_stops_after_the_maximum_attempts(fake: Fake, monkeypatch: pytest.MonkeyPatch):
    fake.runs[2]["publication_attempts"] = forecasts.PUBLISH_MAX_ATTEMPTS
    monkeypatch.delenv("AO_WAREHOUSE_WRITER_DSN_WH", raising=False)
    forecasts.retry_publication(T)
    assert fake.runs[2]["publication_attempts"] == forecasts.PUBLISH_MAX_ATTEMPTS  # not tried again
