# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""FastAPI application entry-point — middleware, routers, lifespan."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import uvicorn
from auto_ontology.env import load_env

import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

load_env()

logger = logging.getLogger(__name__)

from auto_ontology.version import get_app_version  # noqa: E402
from auto_ontology.dal import close_store  # noqa: E402
from auto_ontology.dal.schema_version import require_current_schema  # noqa: E402
from auto_ontology.server.chat.router import router as chat_router  # noqa: E402
from auto_ontology.server.chat.sidekick_chat import router as chat_sidekick_router  # noqa: E402
from auto_ontology.server.chat.tools import router as chat_tools_router  # noqa: E402
from auto_ontology.server.chat.worker import get_pool, shutdown_pool  # noqa: E402
from auto_ontology.server.connections.router import router as connections_router  # noqa: E402
from auto_ontology.server.datasources.router import router as datasources_router  # noqa: E402
from auto_ontology.server.exploration.router import router as exploration_router  # noqa: E402
from auto_ontology.server.health.router import router as health_router  # noqa: E402
from auto_ontology.server.metadata.router import router as metadata_router  # noqa: E402
from auto_ontology.server.rules.router import router as rules_router  # noqa: E402
from auto_ontology.server.semantic_compilation.router import (  # noqa: E402
    router as semantic_compilation_router,
)
from auto_ontology.server.sql_attributes.router import router as sql_attributes_router  # noqa: E402
from auto_ontology.server.users.router import router as users_router  # noqa: E402
from auto_ontology.server.zones.router import router as zones_router  # noqa: E402
from auto_ontology.server.tags.router import router as tags_router  # noqa: E402
from auto_ontology.server.terms.router import router as terms_router  # noqa: E402
from auto_ontology.server.model_interchange.router import (  # noqa: E402
    router as model_interchange_router,
)
from auto_ontology.server.search.router import router as search_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.router import router as ecl_dashboard_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.tests_api import answers_router as answer_ratings_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.tests_api import router as ecl_tests_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.skill_evals import router as ecl_skill_evals_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.ai_deck import router as ecl_ai_deck_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.i18n import router as ecl_i18n_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.personal import router as ecl_personal_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.plugins import router as ecl_plugins_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.oiu import router as ecl_oiu_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.report import router as ecl_report_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.automation import router as ecl_automation_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.synth import router as ecl_synth_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.canvas import router as ecl_canvas_router  # noqa: E402
from auto_ontology.server.ecl_dashboard.agent_tasks import router as ecl_tasks_router  # noqa: E402
from auto_ontology.server.scope import tenant_scope  # noqa: E402
from auto_ontology.server.tenancy import ecl_workspace, router as tenancy_router  # noqa: E402
from auto_ontology.server.packs.dashboards import router as packs_router  # noqa: E402
from auto_ontology.server.packs.custom import router as packs_custom_router  # noqa: E402
from auto_ontology.server.predict.router import router as predict_router  # noqa: E402
from auto_ontology.server.predict.insights import router as predict_insights_router  # noqa: E402
from auto_ontology.server.packs.reports import router as packs_reports_router  # noqa: E402
from auto_ontology.server.exports import router as exports_router  # noqa: E402
from auto_ontology.server.packs.insights import router as packs_insights_router  # noqa: E402
from auto_ontology.server.packs.admin import router as packs_admin_router  # noqa: E402
from auto_ontology.server.packs.brand import router as packs_brand_router  # noqa: E402
from auto_ontology.server.packs.library import router as packs_library_router  # noqa: E402
from auto_ontology.server.ai_governance.router import router as ai_governance_router  # noqa: E402
from auto_ontology.server.ai_governance.hub import router as ai_hub_router  # noqa: E402
from auto_ontology.server.packs.refresh import router as packs_refresh_router  # noqa: E402
from auto_ontology.server.data_feed import router as data_feed_router  # noqa: E402
from auto_ontology.server.data_operations import router as data_operations_router  # noqa: E402
from auto_ontology.server.flow.router import router as flow_router  # noqa: E402
from auto_ontology.server.packs.designed import router as packs_designed_router  # noqa: E402
from auto_ontology.server.packs.suggest import router as packs_suggest_router  # noqa: E402
from auto_ontology.harness.router import router as harness_router  # noqa: E402
from auto_ontology.server.metrics.router import router as metrics_router  # noqa: E402
from auto_ontology.server.projects.router import router as projects_router  # noqa: E402
from auto_ontology.server.voice.router import router as voice_router  # noqa: E402
from auto_ontology.server.work.router import router as work_router  # noqa: E402
from auto_ontology.server.fpa.router import router as fpa_router  # noqa: E402
from auto_ontology.server.brain.router import router as brain_router  # noqa: E402
from auto_ontology.server.widgets.router import router as widgets_router  # noqa: E402
from auto_ontology.server.simulation.router import router as simulation_router  # noqa: E402
from auto_ontology.server.optimization.router import router as optimization_router  # noqa: E402
from auto_ontology.server.baseline.router import router as baseline_router  # noqa: E402
from auto_ontology.server.targets.router import router as targets_router  # noqa: E402
from auto_ontology.server.budget.router import router as budget_router  # noqa: E402
from auto_ontology.server.fpa.cockpit.router import router as fpa_cockpit_router  # noqa: E402
from fastapi import Depends  # noqa: E402


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Before anything else: refuse to serve against a schema this build does not
    # expect. Here rather than in `create_app` deliberately — the OpenAPI spec
    # generator builds the app with no database at all (see that docstring), so
    # requiring one to construct it would break the spec check in CI. The
    # lifespan runs only when the app is actually served, which covers both
    # documented commands: `python -m auto_ontology.server` and `uvicorn ... --factory`.
    require_current_schema()

    # Kick off the chat worker pool's initial warm spawn at boot. The pool
    # itself is lazy on first use, but eagerly initialising here means the
    # very first chat request doesn't pay a cold start.
    get_pool()
    # The background workers start here and only here (never at import: OpenAPI generation, tests and the CLI import
    # the modules without serving), and stop on shutdown. Each one reclaims at once the work a stopped process left.
    from auto_ontology.server.ecl_dashboard import agent_tasks as ecl_agent_tasks
    from auto_ontology.server.ecl_dashboard import automation as ecl_automation
    from auto_ontology.server.packs import designed as packs_designed
    from auto_ontology.server import data_feed
    from auto_ontology.server.packs import refresh as packs_refresh
    from auto_ontology.server.packs import reports as packs_reports
    from auto_ontology.server.predict import explain as predict_explain
    from auto_ontology.server.predict import pipeline as predict_pipeline
    from auto_ontology.server.work import runtime as work_runtime

    workers = [
        # the weekly dashboard reports of dashboard-pack organisations
        (packs_reports.start_scheduler, packs_reports.stop_scheduler),
        # every minute: has an organisation's data changed? then its AI content is written again (packs/refresh.py)
        (packs_refresh.start, packs_refresh.stop),
        # every hour: does an organisation's source systems have today yet? if not, its daily feed runs (data_feed.py)
        (data_feed.start, data_feed.stop),
        # designed decks (SlidePoise on the host): follow running ones again after a restart, start queued ones
        (packs_designed.start_worker, packs_designed.stop_worker),
        # forecast explanations: every forecast run gets its own, calculated once and stored (predict/explain.py)
        (predict_explain.start, predict_explain.stop),
        # experiments a stopped process left: failed and said so, or started again when never claimed (pipeline.py)
        (predict_pipeline.start_worker, predict_pipeline.stop_worker),
        # the Automation Center's scheduler and the agent task worker
        (ecl_automation.start, ecl_automation.stop),
        (ecl_agent_tasks.start, ecl_agent_tasks.stop),
        # the Work process runtime: system and agent steps from the outbox (work/runtime.py)
        (work_runtime.start_worker, work_runtime.stop_worker),
    ]
    for start_worker, _ in workers:
        start_worker()
    try:
        yield
    finally:
        for _, stop_worker in reversed(workers):
            try:
                stop_worker()
            except Exception:  # noqa: BLE001 — one worker failing to stop must not keep the others running
                logger.exception("Stopping a background worker failed")
        # Tear down warm subprocesses before exiting so we don't leak them.
        shutdown_pool()
        close_store()


def create_app() -> FastAPI:
    """Build the API app without serving it.

    Kept separate from ``main`` so tooling — the OpenAPI spec generator,
    tests — can construct the app and read ``app.openapi()`` without
    starting uvicorn.
    """
    app = FastAPI(title="Auto Ontology API", lifespan=lifespan)
    # Signed identity (x-auto-ontology-identity-sig): refuse unsigned or forged user headers before any route.
    from auto_ontology.server import identity as _identity

    _identity.install(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:3000",
            "http://localhost:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # The inherited catalogue routers: every request names a person of an organisation and sees only that
    # organisation's catalogue (auto_ontology/server/scope.py; roadmap spec 0.4).
    _SCOPED = [Depends(tenant_scope)]
    app.include_router(
        datasources_router, prefix="/api", dependencies=_SCOPED, tags=["datasources", "connectors"]
    )
    app.include_router(exploration_router, prefix="/api", dependencies=_SCOPED, tags=["exploration"])
    app.include_router(connections_router, prefix="/api", dependencies=_SCOPED, tags=["connections"])
    app.include_router(chat_router, prefix="/api", tags=["chat"])
    app.include_router(voice_router, prefix="/api", tags=["voice"])
    app.include_router(chat_sidekick_router, prefix="/api", tags=["chat"])
    app.include_router(chat_tools_router, prefix="/api", tags=["chat"])
    app.include_router(metadata_router, prefix="/api", dependencies=_SCOPED, tags=["metadata"])
    app.include_router(health_router, prefix="/api", tags=["health"])
    app.include_router(sql_attributes_router, prefix="/api", dependencies=_SCOPED, tags=["sql-attributes"])
    app.include_router(
        semantic_compilation_router, prefix="/api", dependencies=_SCOPED, tags=["semantic-compilation"]
    )
    app.include_router(zones_router, prefix="/api", tags=["zones"])
    app.include_router(users_router, prefix="/api", tags=["users"])
    app.include_router(tags_router, prefix="/api", dependencies=_SCOPED, tags=["tags"])
    app.include_router(rules_router, prefix="/api", tags=["rules"])
    app.include_router(terms_router, prefix="/api", dependencies=_SCOPED, tags=["terms"])
    app.include_router(
        model_interchange_router, prefix="/api", dependencies=_SCOPED, tags=["model-interchange"]
    )
    app.include_router(search_router, prefix="/api", dependencies=_SCOPED, tags=["search"])
    app.include_router(ecl_ai_deck_router, prefix="/api", dependencies=[Depends(ecl_workspace)], tags=["ecl-ai-deck"])
    app.include_router(ecl_dashboard_router, prefix="/api", dependencies=[Depends(ecl_workspace)], tags=["ecl-dashboard"])
    # before the test cases: their /tests/{case_id} routes would otherwise catch /tests/skill-evals
    app.include_router(ecl_skill_evals_router, prefix="/api", tags=["ecl-skill-evals"])
    app.include_router(answer_ratings_router, prefix="/api", tags=["chat"])
    app.include_router(ecl_tests_router, prefix="/api", tags=["ecl-tests"])
    app.include_router(ecl_i18n_router, prefix="/api", tags=["ecl-i18n"])
    app.include_router(ecl_personal_router, prefix="/api", tags=["ecl-personal"])
    app.include_router(ecl_plugins_router, prefix="/api", tags=["ecl-plugins"])
    app.include_router(ecl_oiu_router, prefix="/api", tags=["ecl-oiu"])
    app.include_router(ecl_report_router, prefix="/api", dependencies=[Depends(ecl_workspace)], tags=["ecl-report"])
    app.include_router(ecl_automation_router, prefix="/api", tags=["ecl-automation"])
    app.include_router(ecl_synth_router, prefix="/api", tags=["ecl-synth"])
    app.include_router(ecl_canvas_router, prefix="/api", tags=["ecl-canvas"])
    app.include_router(ecl_tasks_router, prefix="/api", tags=["ecl-tasks"])
    app.include_router(tenancy_router, prefix="/api", tags=["tenancy"])
    app.include_router(packs_router, prefix="/api", tags=["packs"])
    app.include_router(packs_custom_router, prefix="/api", tags=["packs"])
    app.include_router(predict_router, prefix="/api", tags=["predictive-intelligence"])
    app.include_router(predict_insights_router, prefix="/api", tags=["predictive-intelligence"])
    app.include_router(packs_reports_router, prefix="/api", tags=["packs"])
    app.include_router(exports_router, prefix="/api", tags=["exports"])
    app.include_router(packs_insights_router, prefix="/api", tags=["packs"])
    app.include_router(packs_admin_router, prefix="/api", tags=["packs"])
    app.include_router(packs_brand_router, prefix="/api", tags=["packs"])
    app.include_router(packs_library_router, prefix="/api", tags=["packs"])
    app.include_router(ai_governance_router, prefix="/api", tags=["packs"])
    app.include_router(ai_hub_router, prefix="/api", tags=["packs"])
    app.include_router(packs_refresh_router, prefix="/api", tags=["packs"])
    app.include_router(data_feed_router, prefix="/api", tags=["data-feed"])
    app.include_router(data_operations_router, prefix="/api", tags=["data-operations"])
    # Admin → Data Operations → Data & AI Flow Explorer (organisation administrators; FRONTIER_FLOW_EXPLORER=0 turns it off)
    app.include_router(flow_router, prefix="/api")
    app.include_router(packs_designed_router, prefix="/api", tags=["packs"])
    app.include_router(packs_suggest_router, prefix="/api", tags=["packs"])
    app.include_router(metrics_router, prefix="/api", tags=["metrics"])
    # 404 unless FRONTIER_HARNESS_ENABLED=1 (docs/harness/01-architecture-decisions.md, ADR-01)
    app.include_router(harness_router, prefix="/api", tags=["harness"])
    # before Work: /projects/templates must not be read as a project id (Step 04 canonical project facade)
    app.include_router(projects_router, prefix="/api", dependencies=_SCOPED, tags=["projects"])
    app.include_router(work_router, prefix="/api", dependencies=_SCOPED, tags=["work"])
    app.include_router(fpa_router, prefix="/api", dependencies=_SCOPED, tags=["fpa"])
    app.include_router(brain_router, prefix="/api", dependencies=_SCOPED, tags=["brain"])
    # the Widget Registry and Library (Step 02; docs/widgets/): 404 everywhere when WIDGET_REGISTRY is off
    app.include_router(widgets_router, prefix="/api", dependencies=_SCOPED, tags=["widgets"])
    app.include_router(simulation_router, prefix="/api", dependencies=_SCOPED, tags=["simulation"])
    app.include_router(optimization_router, prefix="/api", dependencies=_SCOPED, tags=["optimization"])
    app.include_router(baseline_router, prefix="/api", dependencies=_SCOPED, tags=["finance-baseline"])
    app.include_router(targets_router, prefix="/api", dependencies=_SCOPED, tags=["finance-targets"])
    app.include_router(budget_router, prefix="/api", dependencies=_SCOPED, tags=["finance-budget"])
    # FP&A cockpit Scenario Planning: the promoted Group EBITDA driver model rerun with the drivers a reader moves
    app.include_router(fpa_cockpit_router, prefix="/api", dependencies=_SCOPED, tags=["fpa-cockpit"])
    # AI budget per organisation: the admin usage route, and 429/503 for refused or busy model calls
    from auto_ontology.server import ai_budget as _ai_budget

    _ai_budget.install(app)
    # every model call is a registered agent's run: Admin -> Agents, and the runs in every member's audit trails
    from auto_ontology.server import agents_registry as _agents_registry

    _agents_registry.install(app)

    return app


def main() -> None:
    logger.info("Starting Auto Ontology API server — app version %s", get_app_version())

    app = create_app()

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=3001,
        log_config=None,
    )


if __name__ == "__main__":
    main()
