"""The semantic scheduler compiles the same databases the data scheduler ingests: the catalog's connections first,
the CONNECTION_STRINGS env var only when the catalog has none (as connectors.registry.get_connectors)."""

from __future__ import annotations

import pytest

from auto_ontology.ingestion_service import connections as mod


def test_catalog_connections_win_over_the_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONNECTION_STRINGS", "postgresql://u:p@h:5432/env_only")
    monkeypatch.setattr(mod, "list_connections", lambda: [{"db": "a"}, {"db": "b"}])
    monkeypatch.setattr(mod, "build_connection_string", lambda c: f"postgresql://u:p@h:5432/{c['db']}")
    assert mod.resolve_connection_strings() == ["postgresql://u:p@h:5432/a", "postgresql://u:p@h:5432/b"]


def test_the_env_var_is_used_when_the_catalog_has_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONNECTION_STRINGS", "postgresql://u:p@h:5432/env_only")
    monkeypatch.setattr(mod, "list_connections", lambda: [])
    assert mod.resolve_connection_strings() == ["postgresql://u:p@h:5432/env_only"]


def test_a_store_failure_falls_back_to_the_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CONNECTION_STRINGS", "postgresql://u:p@h:5432/env_only")

    def boom() -> list:
        raise RuntimeError("store down")

    monkeypatch.setattr(mod, "list_connections", boom)
    assert mod.resolve_connection_strings() == ["postgresql://u:p@h:5432/env_only"]
