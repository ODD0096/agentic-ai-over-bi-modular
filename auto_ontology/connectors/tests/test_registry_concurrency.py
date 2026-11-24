"""Concurrent first requests build the connectors (and their connection pools) once, not once per request."""

from __future__ import annotations

import threading
import time

from auto_ontology.connectors import registry


class _Conn:
    def __init__(self, name: str) -> None:
        self.database_name = name


def test_concurrent_first_calls_build_connectors_once(monkeypatch) -> None:
    built: list[str] = []

    def slow_create(cs, schemas=None, table_filter=None):  # noqa: ANN001, ANN202
        time.sleep(
            0.05
        )  # wide enough for every thread to arrive while the first still builds
        built.append(cs)
        return _Conn(cs)

    monkeypatch.setattr(registry, "_connectors", None)
    monkeypatch.setattr(registry, "create_connector", slow_create)
    monkeypatch.setattr(registry, "build_connection_string", lambda conn: conn["dsn"])
    monkeypatch.setattr(
        "auto_ontology.dal.connections.list_connections",
        lambda: [{"dsn": "postgresql://h/a"}, {"dsn": "postgresql://h/b"}],
    )
    results: list[int] = []
    threads = [
        threading.Thread(target=lambda: results.append(len(registry.get_connectors())))
        for _ in range(8)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [2] * 8
    assert built == ["postgresql://h/a", "postgresql://h/b"]


def test_one_unreachable_connection_does_not_take_the_others_down(monkeypatch, caplog) -> None:  # noqa: ANN001
    def create(cs, schemas=None, table_filter=None):  # noqa: ANN001, ANN202
        if cs.endswith("/down"):
            raise TimeoutError("couldn't get a connection after 30.00 sec")
        return _Conn(cs.rsplit("/", 1)[1])

    monkeypatch.setattr(registry, "_connectors", None)
    monkeypatch.setattr(registry, "create_connector", create)
    monkeypatch.setattr(registry, "build_connection_string", lambda conn: conn["dsn"])
    monkeypatch.setattr(
        "auto_ontology.dal.connections.list_connections",
        lambda: [{"dsn": "postgresql://u:secret@h/a"}, {"dsn": "postgresql://u:secret@h/down"}, {"dsn": "postgresql://u:secret@h/b"}],
    )
    assert [c.database_name for c in registry.get_connectors()] == ["a", "b"]
    assert "postgresql://h/down" in caplog.text and "secret" not in caplog.text


def test_warehouse_pools_hold_no_idle_connections() -> None:
    """19 Nov 2026: a pool per warehouse per process kept hundreds of idle connections open (287 of 300)."""
    import inspect

    from auto_ontology.connectors import postgres

    src = inspect.getsource(postgres.PostgresDatabase.__init__)
    assert "min_size=0" in src and postgres._POOL_MAX_IDLE_S <= 60  # noqa: SLF001
