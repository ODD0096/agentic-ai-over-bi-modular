"""O6: OPT-01…OPT-05 and AIOPT-01 through the widget registry (OPT-059 same results, OPT-061 access on every read,
OPT-063 no official status from a solve)."""

from __future__ import annotations

import pytest

from auto_ontology.server.optimization import eligibility as EL
from auto_ontology.server.optimization import service as SV
from auto_ontology.server.optimization import store
from auto_ontology.server.widgets import execute, registry

from .helpers import approve, baseline, body, key

IDS = ("OPT-01", "OPT-02", "OPT-03", "OPT-04", "OPT-05", "AIOPT-01")


def _eval(q, user, lid, cfg=None):
    t = q["tenant"]
    _st, rev = registry.readable(t, q[user], lid)
    return execute.evaluate(
        q["tenants"][t], q[user], lid, rev, cfg or {}, use_cache=True
    )


def test_not_ready_before_any_run(qrn):
    execute.invalidate()
    r = _eval(qrn, "head", "OPT-01")
    assert r.data_status == "NOT_READY" and "No optimization run yet" in r.reason


@pytest.fixture
def run(qrn):
    t = qrn["tenant"]
    execute.invalidate()
    b = baseline(qrn)
    ids = approve(qrn, "discretionary_opex_reduce", share=20.0)
    approve(qrn, "capex_defer", share=50.0)
    p = SV.create_problem(t, qrn["head"], body(b, objective="max_net_cash_end"))
    out = SV.solve(t, qrn["head"], p["problem_id"], 1, {"idempotency_key": key()})
    return {"run": out, "eligibility": ids}


def test_opt059_widgets_read_the_same_verified_results(qrn, run):
    out = run["run"]
    sel = next(c for c in out["candidates"] if c["candidate_key"] == "MAX_NET_CASH")
    r = _eval(qrn, "head", "OPT-01")
    assert (
        r.data_status == "QUALIFIED"
        and r.value_class == "SIMULATION"
        and r.currency == "AED"
    )
    row = next(x for x in r.rows if x["candidate_id"] == sel["candidate_id"])
    assert (
        row["net_cash_end"]
        == sel["verified"]["objectives"]["max_net_cash_end"]["candidate"]
    )
    assert any(e["ref"] == f"optimization_run:{out['run_id']}" for e in r.evidence_refs)
    assert any("not an approved target" in x for x in r.limitations)  # OPT-063
    h = _eval(qrn, "head", "OPT-02")
    ents = {e["entity"]: e for e in sel["verified"]["headroom"]["entities"]}
    assert {x["label"] for x in h.rows} == set(ents)  # entity names, never ids only
    assert not [x for x in h.rows if x["label"].startswith("oe-")]
    for x in h.rows:
        assert x["value"] == ents[x["label"]]["candidate"]["headroom"]
    m = _eval(qrn, "head", "OPT-03")
    assert sum(x["value"] for x in m.rows) == pytest.approx(
        sel["verified"]["lever_totals"]["total"], abs=0.05
    )
    i = _eval(qrn, "head", "OPT-04")
    ebitda = next(x for x in i.rows if x["figure"] == "EBITDA")
    k = next(x for x in sel["verified"]["kpis"] if x["kpi"] == "ebitda")
    assert (
        ebitda["option"] == k["scenario"]["covered"]
        and "10 of 12 months" in ebitda["window"]
    )
    e = _eval(qrn, "head", "OPT-05")
    assert {x["check"] for x in e.rows} >= {
        "fin cash floor",
        "objective parity",
        "fin group consolidation",
    }
    assert e.control_status.state in ("PASS", "WARN")
    a = _eval(qrn, "head", "AIOPT-01")
    assert a.data_status == "QUALIFIED" and 1 <= len(a.rows) <= 3
    assert "no language model ran" in a.subtitle
    n = store.q(
        "SELECT count(*) AS n FROM work_event WHERE tenant_id=%s AND event_type='optimization_advice_prepared'",
        (qrn["tenant"],),
        one=True,
    )["n"]
    assert n == 0  # a widget refresh writes nothing


def test_opt061_access_on_every_read_and_stale_marking(qrn, run):
    for who in ("entity_user", "bu_user", "outsider"):
        for lid in IDS:
            try:
                r = _eval(qrn, who, lid)
            except Exception as exc:  # noqa: BLE001 — not readable at all is also a refusal
                assert getattr(exc, "status_code", 403) in (403, 404)
                continue
            assert r.data_status == "ACCESS_DENIED" and not r.rows, (who, lid)
    r = _eval(qrn, "head", "OPT-01")
    assert r.data_status == "QUALIFIED"
    EL.revoke(
        qrn["tenant"],
        qrn["controller"],
        run["eligibility"][0],
        "the budget was committed after all",
    )
    execute.invalidate()
    r = _eval(qrn, "head", "OPT-01")
    assert r.data_status == "STALE" and any(
        f["code"] == "STALE_SOURCE_VERSION" for f in r.control_status.findings
    )


def test_widgets_switch_off(qrn, run, monkeypatch):
    monkeypatch.setenv("FF_OPTIMIZATION_WIDGETS_ENABLED", "0")
    execute.invalidate()
    r = _eval(qrn, "head", "OPT-01")
    assert r.data_status == "NOT_READY" and "switched off" in r.reason
