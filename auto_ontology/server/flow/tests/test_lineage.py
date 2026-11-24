"""Gates 03–04: the Qarnet GL path from recorded runs, its checks and non-certified product; feeds; modules, metrics,
predictions; PII and driver redaction; temporal cut-off."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from auto_ontology.server.flow import model as M
from auto_ontology.server.flow import views
from auto_ontology.server.flow.tests.fixtures import (
    CEDAR,
    GL_CHECKS_OK,
    QARNET,
    T0,
    FakeReader,
    ctx,
    gl_run,
)


def module_view(
    r: FakeReader, tenant: Any = QARNET, module: str = "budgeting_fpa", **kw: Any
) -> dict[str, Any]:
    c = ctx(tenant, r, **kw)
    g, pin, scope, extra = views.view_graph(
        c,
        "module",
        module_id=module,
        agent_id=None,
        run_id=None,
        subject_id=None,
        depth=3,
    )
    return views.respond(c, "module", scope, g, pin, 200, extra)


def by_label(out: dict[str, Any], label: str) -> dict[str, Any]:
    return next(n for n in out["nodes"] if n["label"] == label)


def edges_between(out: dict[str, Any], a: str, b: str) -> list[dict[str, Any]]:
    ia, ib = by_label(out, a)["id"], by_label(out, b)["id"]
    return [e for e in out["edges"] if e["from"] == ia and e["to"] == ib]


def test_the_qarnet_gl_path_comes_from_its_recorded_run(reader: FakeReader) -> None:
    out = module_view(reader)
    pipe = by_label(out, "Extract & refresh · SAP GL")
    assert (
        pipe["processing_status"] == "NO_CHANGE"
    )  # the latest run; the batch is from the succeeded one
    cand = by_label(out, "Finance Actuals candidate")
    assert cand["processing_status"] == "SUCCEEDED" and cand["quality_status"] == "PASS"
    assert cand["certification_state"] == "NOT_CERTIFIED"
    product = by_label(out, "Finance Actuals")
    assert product["certification_state"] == "NOT_CERTIFIED"
    eq = edges_between(out, "Finance Actuals candidate", "Finance Actuals")
    assert eq and eq[0]["evidence_class"] == M.OBSERVED_EXECUTION
    assert eq[0]["evidence_refs"][0]["run"] == "run-1"
    for a, b in (
        ("sap.bseg", "Extract & refresh · SAP GL"),
        ("Extract & refresh · SAP GL", "Raw journal batch"),
    ):
        e = edges_between(out, a, b)[0]
        assert (
            e["evidence_class"] == M.OBSERVED_EXECUTION
            and e["evidence_refs"][0]["id"] == "run-1"
        )
    assert {
        by_label(out, x)["quality_status"]
        for x in ("Source integrity", "Finance reconciliation")
    } == {"PASS"}
    # the product's warehouse table comes from the binding, as a definition, not an observation
    assert (
        edges_between(out, "erp_gl.journal_line", "Finance Actuals")[0][
            "evidence_class"
        ]
        == M.DERIVED_FROM_DEFINITION
    )


def test_the_product_detail_says_why_it_is_not_certified(reader: FakeReader) -> None:
    c = ctx(QARNET, reader)
    g, *_ = views.view_graph(
        c,
        "module",
        module_id="budgeting_fpa",
        agent_id=None,
        run_id=None,
        subject_id=None,
        depth=3,
    )
    pid = next(x.id for x in g.nodes.values() if x.label == "Finance Actuals")
    d = views.node_detail(c, g, pid)
    assert d["node"]["resource_ref"]["reason"] == "registry_not_available"
    assert d["node"]["resource_ref"]["published_snapshot_id"] is None
    assert set(d["tabs"]) == {
        "overview",
        "quality",
        "lineage",
        "runs",
        "usage",
        "access",
    }
    assert (
        d["tabs"]["usage"]["observed"] == []
    )  # metrics over it are definitions, not observed use


def test_a_failed_hard_check_blocks_the_candidate_and_breaks_the_equivalence_link(
    reader: FakeReader,
) -> None:
    bad = {
        **GL_CHECKS_OK,
        "FIN-DQ-03_balanced_documents": {"unbalanced": ["1000/1/2026"]},
    }
    reader.runs[QARNET.tenant_id] = [gl_run("run-9", "BLOCKED", T0, bad)]
    out = module_view(reader)
    cand = by_label(out, "Finance Actuals candidate")
    assert (
        cand["certification_state"] == "BLOCKED" and cand["quality_status"] == "FAILED"
    )
    assert by_label(out, "Source integrity")["quality_status"] == "FAILED"
    eq = edges_between(out, "Finance Actuals candidate", "Finance Actuals")
    assert eq[0]["evidence_class"] == M.NOT_VERIFIED and eq[0]["certainty"] == "unknown"
    assert by_label(out, "Finance Actuals")["certification_state"] == "NOT_CERTIFIED"


def test_a_replayed_run_record_does_not_duplicate_anything(reader: FakeReader) -> None:
    first = module_view(reader)
    reader.runs[QARNET.tenant_id] = reader.runs[QARNET.tenant_id] * 3
    again = module_view(reader)
    assert len(again["nodes"]) == len(first["nodes"]) and len(again["edges"]) == len(
        first["edges"]
    )


def test_a_cutoff_before_any_run_shows_no_processing(reader: FakeReader) -> None:
    out = module_view(reader, cutoff=(T0 - timedelta(days=1)).date().isoformat())
    assert not [
        n for n in out["nodes"] if n["kind"] in ("PIPELINE", "CANDIDATE_DATASET")
    ]
    assert by_label(out, "Finance Actuals")["certification_state"] == "NOT_CERTIFIED"


def test_daily_feeds_load_warehouse_tables_with_their_checks(
    reader: FakeReader,
) -> None:
    c = ctx(QARNET, reader)
    g = views.base(c)
    t = next(x for x in g.nodes.values() if x.label == "daily_feed.lifting_daily")
    assert (
        t.processing_status == "SUCCEEDED"
        and t.quality_status == "PASS"
        and t.evidence_state == "OBSERVED"
    )
    ins = g.in_edges(t.id)
    assert (
        ins[0].evidence_class == M.OBSERVED_EXECUTION
        and ins[0].evidence_refs[0]["id"] == "run-3"
    )


def test_nine_canonical_modules_and_an_honest_empty_module(reader: FakeReader) -> None:
    f = views.facets(ctx(QARNET, reader))
    assert [m["id"] for m in f["modules"]][:1] == ["budgeting_fpa"] and len(
        f["modules"]
    ) == 9
    assert f["modules"][0]["label"] == "Budgeting & FP&A"
    empty = module_view(reader, module="cash_treasury")
    assert [w["code"] for w in empty["warnings"] if w["code"] == "NO_EVIDENCE_YET"]
    assert [n["kind"] for n in empty["nodes"]] == ["MODULE"]
    assert f["entities"] == [] and f["adapters"]["orchestrator"] in ("NOT_CONFIGURED", "DAGSTER_UP", "DAGSTER_UNREACHABLE")


def test_what_feeds_ebitda_and_what_uses_finance_actuals(reader: FakeReader) -> None:
    c = ctx(QARNET, reader)
    g = views.base(c)
    ebitda = next(
        x.id
        for x in g.nodes.values()
        if x.kind == "METRIC" and x.key == "ebitda_margin"
    )
    sub, _, reach = views.lineage_graph(c, ebitda, 6)
    labels = {sub.nodes[k].label for k in reach if reach[k]["direction"] == "upstream"}
    assert {
        "EBITDA",
        "Revenue",
        "Finance Actuals",
        "erp_gl.journal_line",
        "Finance Actuals candidate",
    } <= labels
    assert (
        "sap.bseg" not in labels
    )  # seven hops away: past the depth cap of six, not followed
    ebitda = next(
        x.id for x in g.nodes.values() if x.kind == "METRIC" and x.key == "ebitda"
    )
    _, _, reach = views.lineage_graph(ctx(QARNET, reader), ebitda, 6)
    assert "sap.bseg" in {g.nodes[k].label for k in reach}
    fa = next(x.id for x in g.nodes.values() if x.label == "Finance Actuals")
    imp = views.impact(g, fa, "downstream", 4)
    names = {r["label"] for r in imp["affected"]}
    assert (
        "EBITDA" in names and "Budgeting & FP&A" in names and imp["possible"] == 0
    )


def test_a_pii_table_is_never_named(reader: FakeReader) -> None:
    reader.sensitive[QARNET.catalog_database] = {"erp_gl.journal_line"}
    out = module_view(reader)
    assert not [x for x in out["nodes"] if x["label"] == "erp_gl.journal_line"]
    hidden = [x for x in out["nodes"] if x["redacted"]]
    assert (
        hidden
        and hidden[0]["label"] == "Restricted table"
        and hidden[0]["evidence_state"] == "REDACTED"
    )
    assert "journal_line" not in str(out)


def test_an_unreadable_classification_is_said_not_assumed(reader: FakeReader) -> None:
    reader.unavailable.add("classification")
    out = module_view(reader)
    assert "CLASSIFICATION_UNAVAILABLE" in {w["code"] for w in out["warnings"]}


def test_prediction_driver_sources_stay_redacted_without_a_predictions_role(
    reader: FakeReader,
) -> None:
    reader.specs[QARNET.tenant_id] = [
        {
            "spec_id": 7,
            "name": "Group EBITDA",
            "spec_status": "approved",
            "target": {"table": "erp_gl.journal_line"},
            "drivers": [{"table": "mkt.brent_daily"}],
            "model_version_id": 70,
            "deployment_status": "active",
            "deployed_at": T0,
            "version_label": "v2",
            "engine": "lightgbm",
            "mlflow_run_id": "abc",
            "mv_status": "candidate",
            "data_version": "d1",
        }
    ]
    g = views.base(ctx(QARNET, reader, user="u-plain"))
    assert not [x for x in g.nodes.values() if x.label == "mkt.brent_daily"]
    model = next(x for x in g.nodes.values() if x.kind == "PREDICTION_MODEL")
    assert model.resource_ref["mlflow_run_id"] is None and any(
        "1 driver inputs" in r for r in model.reasons
    )
    reader.roles.add((QARNET.tenant_id, "u-analyst"))
    g = views.base(ctx(QARNET, reader, user="u-analyst"))
    assert [x for x in g.nodes.values() if x.label == "mkt.brent_daily"]


def test_two_organisations_with_the_same_run_ids_stay_apart(reader: FakeReader) -> None:
    a, b = views.base(ctx(QARNET, reader)), views.base(ctx(CEDAR, reader))
    assert not set(a.nodes) & set(b.nodes)
    assert not set(a.edges) & set(b.edges)


def test_an_unreachable_run_history_is_reported_not_drawn_as_empty_success(
    reader: FakeReader,
) -> None:
    reader.unavailable.add("pipelines")
    out = module_view(reader)
    assert "SOURCE_NOT_AVAILABLE" in {w["code"] for w in out["warnings"]}
    assert out["coverage"]["pipelines"] == "UNAVAILABLE"
