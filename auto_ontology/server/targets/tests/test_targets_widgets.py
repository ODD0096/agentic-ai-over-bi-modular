"""PLAN-01 Target Comparison and PLAN-04 Target Allocation through the widget registry (Step 06 §11.2; TP-071…074):
the widget reads the stored revision, never recomputes; scope is re-checked on every read; a proposed target is DRAFT
and only a G1-approved one is APPROVED_TARGET — never an approved budget."""

from __future__ import annotations

from auto_ontology.server.targets import service as T
from auto_ontology.server.widgets import execute, registry
from auto_ontology.server.work.tests.conftest import run_worker

from . import test_targets_flow as F
from .conftest import item_at


def _eval(q: dict, user: str, lid: str, cfg: dict | None = None) -> dict:
    t = q["tenant"]
    _st, rev = registry.readable(t, user, lid)
    return execute.evaluate(
        q["tenants"][t], user, lid, rev, cfg or {}, use_cache=True
    ).model_dump()


def test_tp071_tp074_widgets_read_the_exact_revision_and_say_what_is_qualified(
    tp, monkeypatch
):
    execute.invalidate()
    t = tp["tenant"]
    r = _eval(tp, tp["head"], "PLAN-01")
    assert (
        r["data_status"] == "NOT_READY"
        and "No target package" in r["reason"]
        and r["rows"] == []
    )
    pkg = F.ready(tp, F.open_pkg(tp)["package_id"])
    execute.invalidate()
    c = _eval(tp, tp["head"], "PLAN-01")
    assert c["data_status"] == "QUALIFIED" and c["value_class"] == "DRAFT"
    assert (
        c["data_product_versions"]["finance.targets"]["content_hash"]
        == pkg["content_hash"]
    )
    by = {row["metric_id"]: row for row in c["rows"]}
    assert by["REV_FY"]["value"] == 110e9 and by["REV_FY"]["vs"].startswith(
        "FY2026 approved budget"
    )
    assert by["CASH_YE"]["vs"].startswith(
        "Cash at Oct 2026"
    )  # a stock against the latest closed month
    assert (
        by["CAPEX_FY"]["prev"] is None
    )  # no certifiable prior CAPEX: no comparison, not a zero
    assert c["limitations"][0] == "Proposed targets · not approved at G1"
    assert any(
        "year to date only" in x for x in c["limitations"]
    )  # TP-074: the YTD qualification is on the widget
    py = _eval(tp, tp["head"], "PLAN-01", {"comparison": "prior_year"})
    assert {row["metric_id"]: row for row in py["rows"]}["REV_FY"]["vs"].startswith(
        "FY2025 actual"
    )

    a = _eval(tp, tp["head"], "PLAN-04", {"kpi": "ebitda"})
    assert a["data_status"] == "QUALIFIED" and len(a["rows"]) == 5
    assert (
        sum(x["value"] for x in a["rows"]) == 37.5e9
        and min(x["value"] for x in a["rows"]) == -1e9
    )
    rev = _eval(tp, tp["head"], "PLAN-04")
    assert round(sum(x["value"] for x in rev["rows"]), 2) == 110e9
    # TP-047/073: a business-unit reader never sees the group target or the other units' figures
    execute.invalidate()
    for lid in ("PLAN-01", "PLAN-04"):
        x = _eval(tp, tp["bu_owner"], lid)
        assert x["data_status"] == "ACCESS_DENIED" and x["rows"] == [], x["data_status"]

    F.submit(tp, pkg)
    F.approve(tp, item_at(t, tp["process"], "approve"), pkg["content_hash"])
    run_worker()
    execute.invalidate()
    ok = _eval(tp, tp["head"], "PLAN-01")
    assert (
        ok["value_class"] == "APPROVED_TARGET"
        and "Proposed targets · not approved at G1" not in ok["limitations"]
    )
    assert T.get(t, tp["head"], pkg["package_id"])["is_approved_budget"] is False

    monkeypatch.setenv(
        "FF_TARGETS_V1", "0"
    )  # rollback switch: calm NOT_READY, nothing deleted
    execute.invalidate()
    off = _eval(tp, tp["head"], "PLAN-01")
    assert off["data_status"] == "NOT_READY" and "switched off" in off["reason"]
