"""The FP&A cockpit's registered metrics (19 Nov 2026): shipped as drafts for an organisation's administrator to
approve, and read month by month for the forecast block's "+ Add metric" (approved versions only)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from fastapi import HTTPException

from auto_ontology.server.metrics import compiler, registry
from auto_ontology.server.metrics import router as metrics_router
from auto_ontology.server.metrics.tests.conftest import seed_tenant, shipped

CORVANE = seed_tenant("corvane_energy_group")
SHIPPED = {"operating_cost", "g_and_a", "capex", "payroll", "fte", "brent_price"}


def test_the_cockpit_ships_its_metrics_as_drafts() -> None:
    org = shipped(CORVANE)
    assert not org.seed_conflicts
    assert set(org.versions) >= SHIPPED
    # none is in force until the organisation's administrator approves it
    assert not SHIPPED & set(org.in_force())
    assert all(org.versions[m][0].status == "draft" for m in SHIPPED)


def _approved(org: registry.OrgMetrics, mid: str) -> registry.OrgMetrics:
    v = org.versions[mid][0]
    m = v.metric.model_copy(update={"status": "approved"})
    org.versions[mid] = [replace(v, metric=m, status="approved", approver="test")]
    return org


def test_monthly_reads_an_approved_metric_and_the_same_months_a_year_earlier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    org = _approved(shipped(CORVANE), "operating_cost")
    monkeypatch.setattr(registry, "for_tenant", lambda t: org)
    seen: list[str] = []

    def query(db: str, sql: str, **kw: Any) -> list[dict[str, Any]]:
        seen.append(sql)
        return [{"value": 10.0}]

    from auto_ontology.server.packs import tenantdb

    monkeypatch.setattr(tenantdb, "query", query)
    from datetime import date

    out = metrics_router.monthly(CORVANE, "operating_cost", date(2026, 10, 31), back=2)
    xs = [(r["x"], r["series"]) for r in out["rows"]]
    assert xs == [
        ("2026-08-01", "Actual"),
        ("2026-08-01", "Prior year"),
        ("2026-09-01", "Actual"),
        ("2026-09-01", "Prior year"),
        ("2026-10-01", "Actual"),
        ("2026-10-01", "Prior year"),
    ]
    assert out["unit"] == "USD m" and out["version"] == 1
    # the prior year reads the same month a year earlier, through the registry's compiled statement
    assert "DATE '2025-08-01' AND DATE '2025-08-31'" in seen[1]
    assert "pl_line = 'Operating cost'" in seen[0]


def test_monthly_refuses_a_draft(monkeypatch: pytest.MonkeyPatch) -> None:
    org = shipped(CORVANE)
    monkeypatch.setattr(registry, "for_tenant", lambda t: org)
    from datetime import date

    with pytest.raises(HTTPException) as e:
        metrics_router.monthly(CORVANE, "operating_cost", date(2026, 10, 31))
    assert e.value.status_code == 404
    with pytest.raises(compiler.CompileError, match="draft"):
        compiler.compile_sql(
            org, "operating_cost", start=date(2026, 10, 1), end=date(2026, 10, 31)
        )
