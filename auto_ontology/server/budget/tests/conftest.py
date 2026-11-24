"""Fixtures for the Budget Submission tests (Step 07).

The Step 04 Qarnet organisation (throw-away Work/FP&A store ``work_test_<hex>``, the loaded demo warehouse read-only
through the binding, the Planning & Performance templates published through Work's own flow — now
``pp_targets_fy`` and ``pp_budget_submissions_fy``). ``approved`` runs the real Step 06 path to an approved target set
(wizard project → accepted baseline → targets and allocations → G1 → post-gate review). ``bp`` adds a real "Budget
submissions FY2027" project created by the canonical wizard at its first step. Skipped without PostgreSQL or the
warehouse.
"""

from __future__ import annotations

import pytest

from auto_ontology.server.projects.tests.conftest import (  # noqa: F401 — fixtures
    QRN,
    key,
    qarnet,
    work_db,
    world,
)
from auto_ontology.server.targets.tests.conftest import (  # noqa: F401 — fixtures and helpers
    accept_baseline,
    item_at,
    k,
    new_project,
    stub_review,
    submit_baseline_step,
    tq,
)

OWNERS = {
    "ob-ups": "saeed.alketbi@qarnet.example",
    "ob-mid": "mariam.alhashemi@qarnet.example",
    "ob-dwn": "rashid.alnuaimi@qarnet.example",
    "ob-mkt": "layla.mahmoud@qarnet.example",
    "ob-cor": "omar.farouk@qarnet.example",
}


def approve_targets(q: dict) -> dict:
    """The Step 06 path to an approved target set (G1 passed)."""
    from auto_ontology.server.targets import service as T
    from auto_ontology.server.targets.tests import test_targets_flow as F
    from auto_ontology.server.work.tests.conftest import run_worker

    out = new_project(q)
    accept_baseline(q, out["project_id"])
    submit_baseline_step(q, out["process_id"])
    tp = {**q, "project": out["project_id"], "process": out["process_id"]}
    pkg = F.ready(tp, F.open_pkg(tp)["package_id"])
    F.submit(tp, pkg)
    F.approve(
        tp, item_at(q["tenant"], out["process_id"], "approve"), pkg["content_hash"]
    )
    run_worker()
    done = T.get(q["tenant"], q["head"], pkg["package_id"])
    assert done["status"] == "APPROVED_FOR_BUDGET_SUBMISSIONS", done["status"]
    return done


def budget_body(q: dict, **kw) -> dict:
    return {
        "template_key": "W01S",
        "name": kw.pop("name", "Annual budget FY2027 — Budget submissions"),
        "fiscal_year": kw.pop("fiscal_year", 2027),
        "entity_scope": q["entities"],
        "actuals_cutoff": "2026-10",
        "owners": kw.pop(
            "owners",
            {
                "open": q["analyst"],
                "collect": q["analyst"],
                "g2": q["head"],
                "calculate": q["analyst"],
                "g3": q["controller"],
            },
        ),
        **kw,
    }


def new_budget_project(q: dict, **kw) -> dict:
    from auto_ontology.server.projects import service

    b = budget_body(q, **kw)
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


@pytest.fixture
def bq(tq, monkeypatch):  # noqa: F811
    """Qarnet with fresh store flags for the budget tables and the people's ids."""
    from auto_ontology.server.budget import service as bsv
    from auto_ontology.server.budget import store as bstore
    from modules.budgeting_fpa.tests.conftest import uid

    monkeypatch.setattr(bstore, "_ready", False)
    bsv.clear_memo()
    stub_review(monkeypatch)
    return {**tq, "owners": {b: uid(e) for b, e in OWNERS.items()}}


@pytest.fixture
def bp(bq):
    """An approved FY2027 target set and a budget-submissions project at 'Open the budget cycle'."""
    targets = approve_targets(bq)
    out = new_budget_project(bq)
    return {
        **bq,
        "targets": targets,
        "project": out["project_id"],
        "process": out["process_id"],
    }
