"""Fixtures for the Decision Optimization tests: the Scenario Simulation fixtures (Qarnet Energy Group in a
throw-away Work database, the demo warehouse read-only, the FP&A store seeded from the plan fixture)."""

from __future__ import annotations

import os

import pytest

from auto_ontology.server.simulation.tests.conftest import qrn  # noqa: F401 — fixture
from auto_ontology.server.work.tests.conftest import (  # noqa: F401 — fixtures
    ORG_A,
    ORG_B,
    World,
    work_db,
    world,
)

pytestmark = pytest.mark.skipif(
    not os.environ.get("POSTGRES_HOST"), reason="needs PostgreSQL"
)


@pytest.fixture(autouse=True)
def _fresh_store(monkeypatch):
    """Re-run the additive DDL of every platform store this package touches against the test database of this
    session (never a live store). Restored on teardown, so suites with their own throw-away database that run in
    the same session re-create their tables too."""
    import importlib

    from auto_ontology.server.optimization import service

    for name in (
        "auto_ontology.server.optimization.store",
        "auto_ontology.server.simulation.store",
        "auto_ontology.server.widgets.store",
        "auto_ontology.server.projects.store",
        "auto_ontology.server.agents_registry",
        "auto_ontology.server.ai_budget",
        "auto_ontology.server.packs.custom",
        "auto_ontology.server.packs.library",
    ):
        mod = importlib.import_module(name)
        if hasattr(mod, "_ready"):
            monkeypatch.setattr(mod, "_ready", False)
    service._busy.clear()  # noqa: SLF001
