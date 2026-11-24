"""The widget contract without a database: shipped templates, the reserved catalog, validators and the generated
legacy alias map (WL-T03, WL-T08 static part, WL-T21)."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
from pydantic import ValidationError

from auto_ontology.server.widgets import migration, registry, validators
from auto_ontology.server.widgets.providers import ALLOWED, fpa_legacy
from auto_ontology.server.widgets.schemas import WidgetDefinition


def _fin02() -> dict:
    return copy.deepcopy(registry.content_of(registry.templates()["FIN-02"].definition))


OPT_IDS = ("OPT-01", "OPT-02", "OPT-03", "OPT-04", "OPT-05", "AIOPT-01")
BASE_IDS = ("BASE-01", "BASE-02", "BASE-03")  # Financial Baseline (Step 05 §10)
TARGET_IDS = ("PLAN-01", "PLAN-04")  # Target Processing (Step 06 §11.2)
BUDGET_IDS = ("PLAN-05", "PLAN-08", "PLAN-09", "CTRL-04")  # Budget submissions (Step 07 §10.1)


def test_twelve_canonical_templates_validate_with_honest_lifecycle():
    t = registry.templates()
    assert sorted(t) == sorted(
        [
            "FIN-01",
            "FIN-02",
            "FIN-03",
            "FIN-04",
            "AI-01",
            "FIN-05",
            "PLAN-01",
            "PLAN-02",
            "PLAN-03",
            "PLAN-04",
            "AI-02",
            "GOV-01",
            "RISK-01",
            # Decision Optimization (spec 02 §9.1)
            "OPT-01",
            "OPT-02",
            "OPT-03",
            "OPT-04",
            "OPT-05",
            "AIOPT-01",
            *BASE_IDS,
            *BUDGET_IDS,
        ]
    )
    for lid, tpl in t.items():
        rep = validators.check_definition(registry.content_of(tpl.definition))
        assert rep["ok"], (lid, rep)
        # a definition without an operational provider is never shipped as published
        if tpl.definition.provider.ref == "contract.only":
            assert tpl.lifecycle == "draft", lid
    published = {lid for lid, tpl in t.items() if tpl.lifecycle == "published"}
    assert published == {
        "FIN-01",
        "FIN-02",
        "FIN-03",
        "FIN-04",
        "PLAN-02",
        "PLAN-03",
        "RISK-01",
        "GOV-01",
        *OPT_IDS,
        *BASE_IDS,
        *TARGET_IDS,
        *BUDGET_IDS,
    }


def test_reserved_catalog_is_manifest_only():
    ids = {r.logical_id for r in registry.reserved()}
    assert (
        len(ids) == 10 and {"CTRL-01", "FCST-01", "FCST-02", "PEER-01", "AI-03"} <= ids
    )
    assert not ids & set(registry.templates())


def test_T03_unknown_provider_invalid_type_unknown_filter_and_code_are_rejected():
    bad = _fin02()
    bad["provider"] = {"kind": "finance_view", "ref": "auto_ontology.server.fpa.data"}
    rep = validators.check_definition(
        WidgetDefinition.model_validate(bad).model_dump(mode="json")
    )
    failed = {c["id"] for c in rep["checks"] if not c["ok"]}
    assert {
        "provider_allowlisted",
        "no_code_in_definition",
    } <= failed  # a module path is neither allowed nor run
    bad["provider"] = {"kind": "finance_view", "ref": "x; drop"}
    with pytest.raises(ValidationError):
        WidgetDefinition.model_validate(bad)
    bad = _fin02()
    bad["provider"] = {"kind": "approved_query", "ref": "raw.sql"}
    rep = validators.check_definition(
        WidgetDefinition.model_validate(bad).model_dump(mode="json")
    )
    assert (
        not rep["ok"]
        and not next(c for c in rep["checks"] if c["id"] == "provider_allowlisted")[
            "ok"
        ]
    )
    bad = _fin02()
    bad["visualization"] = {"kind": "radar"}
    with pytest.raises(ValidationError):
        WidgetDefinition.model_validate(bad)
    bad = _fin02()
    bad["visualization"] = {"kind": "donut"}
    rep = validators.check_definition(
        WidgetDefinition.model_validate(bad).model_dump(mode="json")
    )
    assert not next(c for c in rep["checks"] if c["id"] == "renderer_supported")["ok"]
    bad = _fin02()
    bad["filter_schema"]["sql"] = {"type": "enum", "label": "x", "values": ["a"]}
    with pytest.raises(ValidationError):
        WidgetDefinition.model_validate(bad)
    bad = _fin02()
    bad["sql"] = "SELECT 1"
    with pytest.raises(ValidationError):  # unknown fields are refused by the contract
        WidgetDefinition.model_validate(bad)
    bad = _fin02()
    bad["description"] = "Revenue: select amount from pl_actual where line='revenue'"
    rep = validators.check_definition(
        WidgetDefinition.model_validate(bad).model_dump(mode="json")
    )
    assert not next(c for c in rep["checks"] if c["id"] == "no_code_in_definition")[
        "ok"
    ]
    bad = _fin02()
    bad["filter_schema"]["view"]["values"].append("hr_positions")
    rep = validators.check_definition(
        WidgetDefinition.model_validate(bad).model_dump(mode="json")
    )
    assert not next(c for c in rep["checks"] if c["id"] == "filters_declared")["ok"]
    bad = _fin02()
    bad["permission_policy"] = {"require": []}
    rep = validators.check_definition(
        WidgetDefinition.model_validate(bad).model_dump(mode="json")
    )
    assert not next(c for c in rep["checks"] if c["id"] == "permission_policy")["ok"]


def test_T03_config_outside_the_filter_schema_is_rejected_before_any_run():
    c = _fin02()
    assert validators.check_config(c, {})["view"] == "revenue_months"
    for cfg in (
        {"sql": "select 1"},
        {"view": "positions"},
        {"unit": "BU1; drop table x"},
        {"period": "decade"},
        {"metric_expression": "sum(amount)"},
        {"forecast_spec_id": "7"},
    ):
        with pytest.raises(validators.ConfigError):
            validators.check_config(c, cfg)


def test_T08_hr_position_detail_cannot_enter_a_general_widget():
    bad = _fin02()
    bad["required_data_product_refs"] = [{"product_id": "hr.position"}]
    rep = validators.check_definition(
        WidgetDefinition.model_validate(bad).model_dump(mode="json"),
        author_perms={"fpa:read"},
    )
    assert not next(c for c in rep["checks"] if c["id"] == "hr_restricted")["ok"]
    with pytest.raises(validators.ConfigError):
        validators.check_config(_fin02(), {"position": "P-1"})
    # no provider reads the HR-restricted position entity
    src = "\n".join(
        p.read_text() for p in (Path(fpa_legacy.__file__).parent).glob("*.py")
    )
    assert "hr_positions" not in src and '"position"' not in src


def test_providers_are_a_closed_allowlist():
    assert set(ALLOWED) == {
        "fpa.kpi",
        "fpa.trend",
        "fpa.variance",
        "fpa.contribution",
        "fpa.scenarios",
        "forecast.official",
        "predict.approved",
        "evidence.metrics",
        "analysis.diagnostics",
        "simulation.drivers",
        "simulation.compare",
        "simulation.sensitivity",
        "optimization.tradeoffs",
        "optimization.headroom",
        "optimization.mix",
        "optimization.impact",
        "optimization.evidence",
        "optimization.advisor",
        "baseline.kpis",
        "baseline.controls",
        "baseline.diagnostics",
        "targets.comparison",
        "targets.allocation",
        "budget.gap",
        "budget.vs_target",
        "budget.phasing",
        "budget.validation",
        "contract.only",
    }


# ----------------------------------------------------------------------------------------------- legacy alias map


def test_alias_map_is_generated_from_the_code_and_complete():
    am = migration.alias_map()
    assert not [a for a in am if a["state"] == "UNMAPPED"], (
        "every legacy FP&A tile has a destination"
    )
    legacy = migration.legacy_fpa_tiles()
    for dash, tl in legacy.items():
        for tile_id, _, _ in tl:
            assert any(
                a["legacy_dashboard"] == dash and a["legacy_tile"] == tile_id
                for a in am
            ), (dash, tile_id)
    keys = [a["alias_key"] for a in am]
    assert len(keys) == len(set(keys)), "alias keys are unique"


def test_T21_kpis_tiles_split_without_logical_id_collisions():
    am = [a for a in migration.alias_map() if a["legacy_source"] == "fpa_provider"]
    kp = [a for a in am if a["legacy_tile"] == "kpis"]
    assert {a["legacy_dashboard"] for a in kp} == set(migration.LEGACY_FPA_DASHBOARDS)
    assert "kpis" in migration.collisions()
    assert all(a["logical_id"] in ("FIN-01", "PEER-01") for a in kp)
    assert all(a["logical_id"] != "kpis" for a in am)
    fin01 = [a for a in kp if a["logical_id"] == "FIN-01"]
    # each split row names exactly one KPI; two dashboards with the same KPI resolve to the same canonical config
    assert all(set(a["default_config"]) >= {"kpi"} for a in fin01)
    assert (
        migration.resolve("planning", "kpis", "revenue_fy")["default_config"]["kpi"]
        == "revenue_fy"
    )
    assert migration.resolve("budget-control", "kpis", "revenue_fy") is None


def test_template_filters_mirror_the_code_they_wrap():
    t = registry.templates()
    kpis = set(migration.kpi_rows()) - set(migration.PEER_KPIS)
    assert set(t["FIN-01"].definition.filter_schema["kpi"].values) == kpis
    assert set(fpa_legacy.KPI_CLASS) == kpis
    views = {
        a["default_config"]["view"]
        for a in migration.alias_map()
        if a.get("default_config", {}).get("view")
    }
    served = (
        set(t["FIN-02"].definition.filter_schema["view"].values)
        | set(t["FIN-03"].definition.filter_schema["view"].values)
        | set(t["FIN-04"].definition.filter_schema["view"].values)
    )
    assert views <= served
    assert served - {"official_forecast"} <= set(fpa_legacy.VIEW_SOURCE)


def test_mapping_document_is_current():
    doc = (
        Path(migration.ROOT) / "docs" / "widgets" / "LEGACY_FP_AND_A_WIDGET_MAPPING.md"
    )
    assert doc.exists() and doc.read_text() == migration.document(), (
        "run python -m auto_ontology.server.widgets.migration"
    )
