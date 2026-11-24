"""Fixtures for the Financial Baseline tests: the Scenario Simulation tests' Qarnet organisation (throw-away Work/FP&A
store ``work_test_<hex>``, the loaded demo warehouse read-only through the binding, the FP&A store seeded from the
Qarnet fixture) plus a W01 project. Skipped without PostgreSQL or without the warehouse."""

from __future__ import annotations

import pytest

from auto_ontology.server.simulation.tests.conftest import (  # noqa: F401 — fixtures
    ORG_A,
    ORG_B,
    QRN,
    qrn,
    uid,
    work_db,
    world,
)


@pytest.fixture
def bl(qrn, monkeypatch):  # noqa: F811
    from auto_ontology.server.baseline import service
    from auto_ontology.server.baseline import store as bstore
    from auto_ontology.server.simulation.tests import helpers

    monkeypatch.setattr(bstore, "_ready", False)
    service.clear_memo()
    t = qrn["tenant"]
    pid = helpers.project(t, qrn["head"])
    from auto_ontology.server.fpa import store as fstore

    with (
        fstore.tx() as cur
    ):  # the analyst's own task in the project (how a team member sees it)
        cur.execute(
            "INSERT INTO work_item (tenant_id, type, title, project_id, human_owner_id, created_by, "
            "source_id) VALUES (%s,'task','Prepare the financial baseline',%s,%s,%s,%s)",
            (t, pid, qrn["analyst"], qrn["head"], f"test:{pid}"),
        )
    return {**qrn, "project": pid}
