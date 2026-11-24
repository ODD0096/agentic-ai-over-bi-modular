"""Every backend route knows its caller and its organisation (review of 11 Nov 2026, S4 and S5; roadmap spec 0.4).

Walks every route of the real app (the routes the OpenAPI description is built from):

- a route either carries a dependency that resolves the caller's organisation (``scope.tenant_scope``,
  ``tenancy.ecl_workspace``) or is limited to platform administrators (``scope.platform_admin_only``), or its module
  is on :data:`ALLOWED` with the reason it is safe, and that module's source must show the check the reason names.
  A new route that does none of this fails here;
- without a signed identity, every route except the public ones (health checks, the API description) answers 401; a
  public path that checks a credential of its own (:data:`OWN_CREDENTIAL`, the voice bridge's server key) answers 401
  from that check, not from the identity middleware.
"""

from __future__ import annotations

import inspect
import re
import sys
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from auto_ontology.server import identity, scope, tenancy

#: Modules whose routes check the caller and organisation (or owner) inside the handler, with the reason. The
#: pattern must occur in the module's source: it is the check the reason names.
ALLOWED: dict[str, tuple[str, str]] = {
    "fastapi.applications": ("the API description (public; no data)", r"openapi"),
    "auto_ontology.server.health.router": ("container health checks (public; no data)", r"health"),
    "auto_ontology.server.tenancy": ("the organisation lookup itself; assignments for platform administrators",
                                     r"_require_platform_admin|def require\("),
    "auto_ontology.harness.router": ("_context: 403 without an organisation", r"_context"),
    "auto_ontology.server.agent_data": ("organisation administrators of the caller's organisation (tenancy.require "
                                        "then tenancy.is_org_admin); the warehouse is that organisation's own; "
                                        "tests/test_agent_data_routes.py", r"tenancy\.is_org_admin"),
    "auto_ontology.server.ai_budget": ("per organisation from the caller", r"tenancy\.|tenant_of_request"),
    "auto_ontology.server.agents_registry": ("per organisation from the caller", r"tenancy\.require"),
    "auto_ontology.server.ai_governance.router": ("organisation administrators (packs.admin._admin)", r"_admin"),
    "auto_ontology.server.ai_governance.hub": ("organisation administrators (packs.admin._admin); "
                                              "ai_governance/tests/test_hub.py", r"_admin"),
    "auto_ontology.server.chat.router": ("tenancy.tenant_database per question", r"tenancy\.tenant_database"),
    "auto_ontology.server.chat.sidekick_chat": ("the caller's organisation (tenancy.for_user); a run is resumed only "
                                                "by its owner in that organisation (sidekick.agent.resume)",
                                                r"tenancy\.for_user"),
    "auto_ontology.server.chat.tools": ("the caller's organisation per call", r"tenancy\.|tenant_of_request"),
    "auto_ontology.server.exports": ("the caller's own exports in their organisation (_who: tenancy.require on the "
                                     "signed person; every query matches tenant_id and owner_id); "
                                     "tests/test_exports_routes.py", r"tenancy\.require"),
    "auto_ontology.server.flow.router": ("organisation administrators of the caller's own organisation "
                                         "(tenancy.require then tenancy.is_org_admin); server/flow/tests/test_router.py",
                                         r"tenancy\.is_org_admin"),
    "auto_ontology.server.data_feed": ("organisation administrators of the caller's organisation (packs.admin._admin); "
                                       "tests/test_data_feed_routes.py", r"_admin"),
    "auto_ontology.server.data_operations": ("organisation administrators of the caller's organisation "
                                             "(packs.admin._admin via _who); every pipeline, job and run is matched to "
                                             "that organisation; tests/test_data_operations.py", r"_admin"),
    "auto_ontology.server.ecl_dashboard.agent_tasks":("the caller's own tasks in their organisation",
                                                        r"tenancy\.|tenant_of_request|workspace\."),
    "auto_ontology.server.ecl_dashboard.automation": ("the caller's organisation", r"tenancy\.|workspace\."),
    "auto_ontology.server.ecl_dashboard.canvas": ("space membership within the organisation",
                                                   r"space_member|workspace\."),
    "auto_ontology.server.ecl_dashboard.i18n": ("the caller's organisation's dictionary (spec 0.1)",
                                                 r"tenancy\.require"),
    "auto_ontology.server.ecl_dashboard.oiu": ("the owner of the answer (spec 0.4)", r"owner"),
    "auto_ontology.server.ecl_dashboard.personal": ("the caller's own settings and organisation memories",
                                                     r"tenancy\.|USER_HEADER|x-auto-ontology-user-id"),
    "auto_ontology.server.ecl_dashboard.plugins": ("the caller's own connections and organisation databases",
                                                    r"tenancy\.for_user"),
    "auto_ontology.server.ecl_dashboard.skill_evals": ("the caller's organisation", r"tenancy\.|workspace\."),
    "auto_ontology.server.ecl_dashboard.synth": ("page membership within the organisation",
                                                  r"canvas\.|tenancy\.|workspace\."),
    "auto_ontology.server.ecl_dashboard.tests_api": ("the caller's organisation", r"tenancy\.|workspace\."),
    "auto_ontology.server.packs.admin": ("organisation administrators of that organisation", r"is_org_admin"),
    "auto_ontology.server.packs.brand": ("organisation administrators (admin._admin)", r"admin\._admin"),
    "auto_ontology.server.packs.custom": ("the caller's organisation", r"tenancy\.require|tenant_of_request"),
    "auto_ontology.server.packs.dashboards": ("the caller's organisation", r"tenancy\.require"),
    "auto_ontology.server.packs.designed": ("the caller's organisation", r"tenancy\.|tenant_of_request"),
    "auto_ontology.server.packs.insights": ("the caller's organisation", r"tenancy\.|tenant_of_request"),
    "auto_ontology.server.packs.library": ("organisation administrators (_admin)", r"_admin"),
    "auto_ontology.server.packs.refresh": ("organisation administrators (_admin)", r"_admin"),
    "auto_ontology.server.packs.reports": ("the caller's organisation", r"tenancy\.|tenant_of_request"),
    "auto_ontology.server.packs.suggest": ("the caller's organisation", r"tenancy\.|tenant_of_request"),
    "auto_ontology.server.metrics.router": ("the caller's organisation; changes by its administrators",
                                            r"tenancy\.require"),
    "auto_ontology.server.predict.insights": ("the caller's organisation", r"tenancy\.|tenant_of_request|_who"),
    "auto_ontology.server.predict.router": ("the caller's organisation", r"tenancy\.|tenant_of_request|_who"),
    "auto_ontology.server.rules.router": ("writes for platform administrators; the list holds rule definitions, "
                                          "no catalogue data", r"platform_admin_only"),
    "auto_ontology.server.users.router": ("people and groups of the caller's organisation", r"_people_scope"),
    "auto_ontology.server.versions": ("organisation administrators of the caller's organisation (tenancy.require then "
                                      "tenancy.is_org_admin); history is read by that tenant_id; "
                                      "tests/test_versions_routes.py", r"tenancy\.is_org_admin"),
    "auto_ontology.server.voice.router": ("config holds platform defaults only; a session is bound to the caller's "
                                          "organisation (tenancy.for_user) and ended by its owner only; the gateway "
                                          "and the bridge take a signed one-use grant; voice/tests/test_voice_routes.py",
                                          r"tenancy\.for_user"),
    "auto_ontology.server.zones.router": ("zones touching the caller's organisation's databases", r"_scope"),
}

#: Paths public to the identity middleware (a caller that cannot sign) that refuse with 401 by a credential of their
#: own, with that check: the pattern must occur in the module's source.
OWN_CREDENTIAL: dict[str, tuple[str, str]] = {
    "/api/voice/bridge/v1/chat/completions": ("auto_ontology.server.voice.bridge",
                                              r"def _check_key|VOICE_BRIDGE_KEY"),
}

#: The dependencies that settle who is calling and for which organisation.
SCOPING_DEPENDENCIES = (scope.tenant_scope, scope.platform_admin_only, tenancy.ecl_workspace)


def _flat(routes: list[Any]) -> Iterator[Any]:
    """Every effective route, also inside included routers (FastAPI keeps those as one object each)."""
    for r in routes:
        if type(r).__name__ == "_IncludedRouter":
            yield from _flat(list(r.effective_candidates()) + list(r.effective_low_priority_routes()))
        elif hasattr(r, "routes") and not hasattr(r, "endpoint"):
            yield from _flat(list(r.routes))
        else:
            yield r


def _uses(dependant: Any, calls: tuple[Any, ...]) -> bool:
    return dependant is not None and any(d.call in calls or _uses(d, calls) for d in dependant.dependencies)


@pytest.fixture(scope="module")
def app():
    from auto_ontology.server.__main__ import create_app

    return create_app()


@pytest.fixture(scope="module")
def routes(app) -> list[Any]:
    return [r for r in _flat(app.routes) if getattr(r, "endpoint", None) is not None]


def test_every_route_resolves_its_organisation_or_is_allowed(routes: list[Any]) -> None:
    missing = []
    for r in routes:
        if _uses(getattr(r, "dependant", None), SCOPING_DEPENDENCIES):
            continue
        module = r.endpoint.__module__
        if module not in ALLOWED:
            missing.append(f"{sorted(getattr(r, 'methods', []) or [])} {r.path} ({module})")
    assert not missing, "routes with no organisation check and not on the allow-list:\n" + "\n".join(missing)


def test_each_allowed_module_shows_its_check(routes: list[Any]) -> None:
    used = {r.endpoint.__module__ for r in routes}
    for module, (reason, pattern) in ALLOWED.items():
        assert module in used, f"stale allow-list entry: {module} has no route"
        if module == "fastapi.applications":
            continue
        source = inspect.getsource(sys.modules[module])
        assert re.search(pattern, source), f"{module} is allowed for {reason!r} but shows no {pattern!r}"


def test_the_inherited_catalogue_routers_carry_the_dependency(routes: list[Any]) -> None:
    inherited = ("connections", "datasources", "exploration", "search", "terms", "tags", "sql_attributes",
                 "metadata", "semantic_compilation", "model_interchange")
    for r in routes:
        parts = r.endpoint.__module__.split(".")
        if len(parts) > 2 and parts[2] in inherited:
            assert _uses(r.dependant, (scope.tenant_scope,)), f"{r.path} has no tenant_scope"


def _concrete(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "x", path)


def test_an_unsigned_call_to_any_non_public_route_is_401(app, routes: list[Any],
                                                         monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(identity.SECRET_ENV, "0123456789abcdef0123456789abcdef-route-test")
    client = TestClient(app, raise_server_exceptions=False)
    wrong = []
    for r in routes:
        for method in sorted(getattr(r, "methods", None) or ["GET"]):
            if method in ("HEAD", "OPTIONS"):
                continue
            path = _concrete(r.path)
            response = client.request(method, path)
            status = response.status_code
            public = identity.is_public_path(path)
            if path in OWN_CREDENTIAL:
                assert public, f"{path} must be public to the identity middleware"
                if status != 401 or response.json().get("detail") == "Sign in first.":
                    wrong.append(f"{method} {path}: {status} {response.text[:60]} (expected its own 401)")
                continue
            if (status == 401) == public:
                wrong.append(f"{method} {path}: {status}")
    assert not wrong, "unsigned calls answered wrongly:\n" + "\n".join(wrong)


def test_own_credential_paths_show_their_check() -> None:
    import importlib

    for path, (module, pattern) in OWN_CREDENTIAL.items():
        source = inspect.getsource(importlib.import_module(module))
        assert re.search(pattern, source), f"{path} is listed with its own credential but {module} shows no {pattern!r}"
