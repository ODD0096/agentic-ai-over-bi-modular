"""Fixtures for the Target Processing tests (Step 06).

The Step 04 Qarnet organisation (throw-away Work/FP&A store ``work_test_<hex>``, the loaded demo warehouse read-only
through the binding, the FP&A store seeded from the Qarnet fixture, the legacy fpa_* templates retired and the
Planning & Performance templates published through Work's own flow — now the 3-step ``pp_targets_fy``). ``tp`` adds a
real "Annual budget FY2027 — Set financial targets" project created by the canonical wizard, with its Step 05
baseline prepared by the analyst, certified by the Financial Controller and accepted for targets by the Head of FP&A,
and the analyst's "Analyze performance & baseline" form submitted. Skipped without PostgreSQL or the warehouse.
"""

from __future__ import annotations

import uuid

import pytest

from auto_ontology.server.projects.tests.conftest import (  # noqa: F401 — fixtures
    QRN,
    key,
    qarnet,
    work_db,
    world,
)


def k() -> str:
    return f"k-{uuid.uuid4().hex}"


def stub_review(monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server.work import gate_review

    monkeypatch.setattr(
        gate_review,
        "AGENT",
        lambda a, sy, u: (gate_review.ReviewOut(summary="ok"), {"model": "stub"}),
    )


def item_at(t: str, process_id: str, step_key: str) -> dict | None:
    from auto_ontology.server.work import store

    return store.q(
        """SELECT w.* FROM work_item w JOIN process_step_instance s ON s.tenant_id=w.tenant_id AND s.id=w.step_instance_id
           WHERE w.tenant_id=%s AND w.process_id=%s AND s.step_key=%s ORDER BY s.started_at DESC LIMIT 1""",
        (t, process_id, step_key),
        one=True,
    )


def new_project(
    q: dict,
    owners: dict | None = None,
    name: str = "Annual budget FY2027 — Set financial targets",
) -> dict:
    from auto_ontology.server.projects import service

    b = {
        "template_key": "W01",
        "name": name,
        "fiscal_year": 2027,
        "entity_scope": q["entities"],
        "actuals_cutoff": "2026-10",
        "owners": owners
        or {"baseline": q["analyst"], "define": q["analyst"], "approve": q["head"]},
    }
    p = service.plan(q["tenant"], q["analyst"], b)
    assert p["ready_to_create"], p["blocking_errors"]
    return service.create(
        q["tenant"],
        q["analyst"],
        {
            **b,
            "template_version_id": p["template"]["version_id"],
            "plan_hash": p["plan_hash"],
            "accept_plan": True,
            "idempotency_key": key(),
        },
    )


def accept_baseline(q: dict, project_id: str) -> str:
    from auto_ontology.server.baseline import service as B

    t = q["tenant"]
    p = B.prepare(t, q["analyst"], {"project_id": project_id, "idempotency_key": k()})
    B.submit_review(t, q["analyst"], p["baseline_id"], {"idempotency_key": k()})
    B.certify(
        t,
        q["controller"],
        p["baseline_id"],
        {
            "reason": "Ledger and balances reconciled.",
            "expected_content_hash": p["content_hash"],
            "idempotency_key": k(),
        },
    )
    B.decide(
        t,
        q["head"],
        p["baseline_id"],
        {
            "route": "ACCEPT_FOR_TARGETS",
            "reason": "Qualified YTD base accepted.",
            "acknowledge_ytd_only": True,
            "expected_content_hash": p["content_hash"],
            "idempotency_key": k(),
        },
    )
    return p["baseline_id"]


def submit_baseline_step(q: dict, process_id: str) -> None:
    from auto_ontology.server.work import runtime
    from auto_ontology.server.work.tests.conftest import run_worker

    it = item_at(q["tenant"], process_id, "baseline")
    runtime.submit(
        q["tenant"],
        it["human_owner_id"],
        process_id,
        it["step_instance_id"],
        {
            "baseline_reviewed": True,
            "observations": "YTD revenue and EBITDA behind budget.",
        },
        it["version"],
    )
    run_worker()


@pytest.fixture
def tq(qarnet, monkeypatch):  # noqa: F811
    """Qarnet with fresh store flags for the baseline and target tables."""
    from auto_ontology.server.baseline import service as bsv
    from auto_ontology.server.baseline import store as bstore
    from auto_ontology.server.simulation import store as sstore
    from auto_ontology.server.targets import service as tsv
    from auto_ontology.server.targets import store as tstore

    monkeypatch.setattr(bstore, "_ready", False)
    monkeypatch.setattr(tstore, "_ready", False)
    monkeypatch.setattr(sstore, "_ready", False)
    bsv.clear_memo()
    tsv.clear_memo()
    return qarnet


@pytest.fixture
def tp(tq, monkeypatch):
    """A target-setting project at "Define financial targets": baseline accepted, the analyst's form submitted."""
    stub_review(monkeypatch)
    out = new_project(tq)
    bid = accept_baseline(tq, out["project_id"])
    submit_baseline_step(tq, out["process_id"])
    return {
        **tq,
        "project": out["project_id"],
        "process": out["process_id"],
        "baseline": bid,
    }
