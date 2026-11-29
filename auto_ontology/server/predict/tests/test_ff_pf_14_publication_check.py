"""FF-PF-14: a run recorded as published is checked against the warehouse; missing months make it failed, so the retry
publishes it again instead of the platform saying "published" for rows that are gone."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.predict import forecasts

T = SimpleNamespace(tenant_id="t", catalog_database="wh")


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    w: dict[str, Any] = {"status": {1: "published", 2: "published"}, "months": {1: 3, 2: 3},
                         "warehouse": {1: 3, 2: 1}, "updates": [], "audit": []}

    def q(sql: str, args: Any = (), one: bool = False) -> Any:
        s = " ".join(sql.split())
        if s.startswith("SELECT id FROM pi_forecast_run"):
            return [{"id": i} for i, st in w["status"].items() if st == "published"]
        if s.startswith("SELECT forecast_run_id, count(DISTINCT target_date)"):
            return [{"forecast_run_id": i, "n": n} for i, n in w["months"].items() if i in args[0]]
        if s.startswith("UPDATE pi_forecast_run SET publication_status='failed', publication_attempts=0"):
            w["status"][args[1]] = "failed"
            w["updates"].append((args[1], args[0]))
            return {"id": args[1]}
        raise AssertionError(s)

    class Conn:
        def __enter__(self) -> "Conn":
            return self

        def __exit__(self, *_a: Any) -> None:
            return None

        def execute(self, sql: str, args: Any = ()) -> Any:
            if "to_regclass" in sql:
                return SimpleNamespace(fetchone=lambda: ("predictive.approved_forecast",))
            return SimpleNamespace(fetchall=lambda: [(i, n) for i, n in w["warehouse"].items() if i in args[0]])

    monkeypatch.setattr(forecasts.store, "q", q)
    monkeypatch.setattr(forecasts.store, "audit", lambda *a: w["audit"].append(a[2]))
    monkeypatch.setattr(forecasts.psycopg, "connect", lambda _dsn: Conn())
    monkeypatch.setenv("AO_WAREHOUSE_WRITER_DSN_WH", "postgresql://writer@x/wh")
    return w


def test_a_run_missing_from_the_warehouse_is_published_again(world: dict[str, Any]) -> None:
    assert forecasts.verify_publication(T) == 1
    assert world["status"] == {1: "published", 2: "failed"}
    assert world["updates"][0][1].startswith("2 of 3 published months are no longer in the warehouse")
    assert world["audit"] == ["forecast_publication_missing"]


def test_a_complete_warehouse_changes_nothing(world: dict[str, Any]) -> None:
    world["warehouse"][2] = 3
    assert forecasts.verify_publication(T) == 0 and not world["updates"]


def test_a_replaced_table_marks_every_run(world: dict[str, Any]) -> None:
    world["warehouse"] = {}
    assert forecasts.verify_publication(T) == 2


def test_without_the_writer_role_nothing_is_checked(world: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AO_WAREHOUSE_WRITER_DSN_WH")
    assert forecasts.verify_publication(T) == 0 and world["status"] == {1: "published", 2: "published"}
