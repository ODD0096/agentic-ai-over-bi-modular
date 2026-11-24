"""The governed path end to end on Qarnet (Step 05 §7–§9, §12; slices P0-D, P0-G): prepare → submit → the Financial
Controller certifies → the Head of FP&A accepts for targets → a pinned BaselineReference; with idempotency,
segregation of duties, stale sources, hard controls nobody can override, immutability and the Work ledger."""

from __future__ import annotations

import uuid

import psycopg
import pytest
from fastapi import HTTPException

from auto_ontology.server.baseline import service as SV
from auto_ontology.server.baseline import store
from auto_ontology.server.fpa import data
from auto_ontology.server.projects import readiness


def key() -> str:
    return f"k-{uuid.uuid4().hex}"


def code(e: pytest.ExceptionInfo) -> tuple[int, str]:
    return e.value.status_code, (e.value.detail or {}).get("code")


def prep(bl: dict, who: str | None = None, **kw) -> dict:
    return SV.prepare(
        bl["tenant"],
        who or bl["analyst"],
        {"project_id": bl["project"], "idempotency_key": key(), **kw},
    )


def through_certification(bl: dict) -> str:
    t = bl["tenant"]
    p = prep(bl)
    SV.submit_review(t, bl["analyst"], p["baseline_id"], {"idempotency_key": key()})
    SV.certify(
        t,
        bl["controller"],
        p["baseline_id"],
        {
            "reason": "Ledger and balances reconciled.",
            "expected_content_hash": p["content_hash"],
            "idempotency_key": key(),
        },
    )
    return p["baseline_id"]


def test_happy_path_prepare_certify_accept_reference(bl):
    t = bl["tenant"]
    p = prep(bl)
    assert (
        p["status"] == "CANDIDATE_VALIDATED"
        and p["allowed_use_class"] == "YTD_ONLY"
        and not p["existing"]
    )
    b = SV.get(t, bl["analyst"], p["baseline_id"])
    assert b["status"] == "CANDIDATE_VALIDATED" and b["scope_kind"] == "GROUP"
    assert b["provenance"]["tier"] == "SYNTHETIC_DEMO" and b["outlook"][
        "missing_periods"
    ] == ["2026-11", "2026-12"]
    assert b["aggregation_method"] == "sum_of_legal_entities" and b["currency"] == "AED"
    assert b["actions"]["submit"]["allowed"] and not b["actions"]["certify"]["allowed"]
    k = {x["kpi"]: x for x in b["results"]["kpis"]}
    assert (
        k["ebitda"]["value_class"] == "ACTUAL_CLOSED"
        and k["ebitda"]["full_year"]["status"] == "DATA_MISSING"
    )
    assert k["ebitda"]["vs_budget"]["favourable"] is False and k["ebitda"]["budget_ref"]
    tr = b["results"]["trend"]  # BL-025: per-month value class; nothing drawn for the open months
    assert tr["value_class"][-2:] == ["DATA_MISSING", "DATA_MISSING"] and tr["value_class"][0] == "ACTUAL_CLOSED"
    assert tr["ebitda"]["actual"][-2:] == [None, None] and tr["ebitda"]["budget"][-2:] == [None, None]
    cash = next(x for x in b["results"]["positions"] if x["kpi"] == "cash")  # BL-039: a BS position, BS ties
    assert cash["value_class"] == "ACTUAL_CLOSED" and cash["period_basis"] == "POSITION_AT_CUTOFF"
    assert {u["kpi"]: u["status"] for u in b["results"]["unavailable"]}["capex_paid"] == "NOT_CERTIFIABLE"
    # BL-070 parity with the legacy variance view at the same scope and months
    from auto_ontology.server.fpa import scope as sc
    from auto_ontology.server.fpa import variance

    legacy = variance.view(t, sc.of(t, bl["head"]), "2026-10")
    assert abs(sum(legacy["series"]["ebitda"]["actual"]) - k["ebitda"]["value"]) < 0.01
    assert (
        abs(sum(legacy["series"]["ebitda"]["budget"]) - k["ebitda"]["budget_ytd"])
        < 0.01
    )
    lb = {s["label"]: s["amount"] for s in legacy["bridge"]}
    nb = {s["line"]: s["value"] for s in b["results"]["bridge"]["steps"] if s["line"]}
    assert (
        abs(lb["COGS"] - nb["cogs"]) < 0.01
        and abs(lb["Other opex"] - nb["other_opex"]) < 0.01
    )

    s = SV.submit_review(t, bl["analyst"], p["baseline_id"], {"idempotency_key": key()})
    assert s["status"] == "IN_CERTIFICATION" and s["decision_owner"] == bl["controller"]
    wi = store.q(
        "SELECT * FROM work_item WHERE tenant_id=%s AND id=%s",
        (t, s["work_item_id"]),
        one=True,
    )
    assert (
        wi["human_owner_id"] == bl["controller"]
        and wi["impact"]["financial_baseline"] == p["baseline_id"]
    )

    c = SV.certify(
        t,
        bl["controller"],
        p["baseline_id"],
        {
            "reason": "Ledger and balances reconciled for Jan–Oct 2026.",
            "expected_content_hash": p["content_hash"],
            "idempotency_key": key(),
        },
    )
    assert c["status"] == "CERTIFIED" and c["decision_owner"] == bl["head"]
    assert (
        store.q(
            "SELECT state FROM work_item WHERE tenant_id=%s AND id=%s",
            (t, s["work_item_id"]),
            one=True,
        )["state"]
        == "COMPLETED"
    )
    assert SV.get(t, bl["head"], p["baseline_id"])["actions"]["accept"]["allowed"]

    with pytest.raises(
        HTTPException
    ) as e:  # the YTD-only qualification must be acknowledged
        SV.decide(
            t,
            bl["head"],
            p["baseline_id"],
            {
                "route": "ACCEPT_FOR_TARGETS",
                "reason": "Qualified YTD base.",
                "idempotency_key": key(),
            },
        )
    assert code(e) == (422, "YTD_ONLY_NOT_ACKNOWLEDGED")
    d = SV.decide(
        t,
        bl["head"],
        p["baseline_id"],
        {
            "route": "ACCEPT_FOR_TARGETS",
            "reason": "Qualified YTD-only reference for FY2027 targets.",
            "acknowledge_ytd_only": True,
            "expected_content_hash": p["content_hash"],
            "idempotency_key": key(),
        },
    )
    assert d["status"] == "ACCEPTED_FOR_TARGETS" and d["is_official_target"] is False
    ref = SV.reference(t, bl["head"], p["baseline_id"])
    assert ref["allowed_use_class"] == "YTD_ONLY" and ref[
        "missing_outlook_periods"
    ] == ["2026-11", "2026-12"]
    assert (
        ref["covered_actual_periods"][0] == "2026-01"
        and ref["covered_actual_periods"][-1] == "2026-10"
    )
    assert ref["target_horizon"][0] == "2027-01" and len(ref["target_horizon"]) == 12
    assert SV.require_accepted(t, bl["project"])["baseline_ref"] == p["baseline_id"]
    cert = readiness.certification(t, project_id=bl["project"])
    assert (
        cert["state"] == "CERTIFIED"
        and cert["actions"]["target_approval"]["qualification"] == "YTD_ONLY"
    )

    # BL-057 the ledger: human and system actors, one chain
    ev = store.q(
        "SELECT event_type, actor_type FROM work_event WHERE tenant_id=%s AND correlation_id=%s "
        "ORDER BY id",
        (t, f"baseline:{p['baseline_id']}"),
    )
    kinds = [x["event_type"] for x in ev]
    for k_ in (
        "baseline_prepared",
        "baseline_submitted_for_certification",
        "baseline_certified",
        "baseline_accepted_for_targets",
        "finance.baseline.accepted",
    ):
        assert k_ in kinds
    assert {x["actor_type"] for x in ev} == {"human", "system"}
    from auto_ontology.server.work import store as wstore

    assert wstore.verify_chain(t)["ok"]
    # project space references and audit
    from auto_ontology.server.projects import service as PS

    arts = PS.artifacts(t, bl["head"], bl["project"])["artifacts"]
    assert any(
        a["type"] == "financial_baseline" and a["ref"] == p["baseline_id"] for a in arts
    )


def test_bl051_bl052_idempotency_and_content_addressing(bl):
    t = bl["tenant"]
    k = key()
    a = SV.prepare(
        t, bl["analyst"], {"project_id": bl["project"], "idempotency_key": k}
    )
    again = SV.prepare(
        t, bl["analyst"], {"project_id": bl["project"], "idempotency_key": k}
    )
    assert again["replayed"] and again["baseline_id"] == a["baseline_id"]
    with pytest.raises(HTTPException) as e:
        SV.prepare(
            t,
            bl["analyst"],
            {"project_id": bl["project"], "idempotency_key": k, "cutoff": "2026-09"},
        )
    assert code(e) == (409, "IDEMPOTENCY_KEY_REUSED")
    same = prep(bl)  # another key, the same content: the existing package, no duplicate
    assert same["existing"] and same["baseline_id"] == a["baseline_id"]
    assert (
        store.q(
            "SELECT count(*) AS n FROM fpa_baseline WHERE tenant_id=%s", (t,), one=True
        )["n"]
        == 1
    )
    s1 = SV.submit_review(
        t, bl["analyst"], a["baseline_id"], {"idempotency_key": k + "s"}
    )
    s2 = SV.submit_review(
        t, bl["analyst"], a["baseline_id"], {"idempotency_key": k + "s"}
    )
    assert s2["replayed"] and s1["work_item_id"] == s2["work_item_id"]
    assert (
        store.q(
            "SELECT count(*) AS n FROM work_item WHERE tenant_id=%s AND source_id LIKE %s",
            (t, f"baseline:{a['baseline_id']}%"),
            one=True,
        )["n"]
        == 1
    )


def test_bl013_open_cutoff_refused(bl):
    with pytest.raises(HTTPException) as e:
        prep(bl, cutoff="2026-11")
    assert (
        code(e) == (422, "CUT_OFF_NOT_CLOSED")
        and e.value.detail["closed_choices"][0] == "2026-10"
    )


def test_segregation_of_duties(bl):
    t = bl["tenant"]
    p = prep(bl, who=bl["head"])  # the Head prepares
    SV.submit_review(t, bl["head"], p["baseline_id"], {"idempotency_key": key()})
    with pytest.raises(HTTPException) as e:  # an analyst holds no certify authority
        SV.certify(
            t,
            bl["analyst"],
            p["baseline_id"],
            {"reason": "I checked it myself.", "idempotency_key": key()},
        )
    assert code(e)[0] == 403
    c = SV.certify(
        t,
        bl["controller"],
        p["baseline_id"],
        {"reason": "Ledger and balances reconciled.", "idempotency_key": key()},
    )
    # no other Head of FP&A: the acceptance task waits in the Head of FP&A queue, never with the preparer
    wi = store.q(
        "SELECT human_owner_id, assignee_role FROM work_item WHERE tenant_id=%s AND id=%s",
        (t, c["work_item_id"]),
        one=True,
    )
    assert wi == {"human_owner_id": None, "assignee_role": "head_fpa"}
    with pytest.raises(
        HTTPException
    ) as e:  # the Head prepared it: they cannot accept it
        SV.decide(
            t,
            bl["head"],
            p["baseline_id"],
            {
                "route": "ACCEPT_FOR_TARGETS",
                "reason": "Self approval try.",
                "acknowledge_ytd_only": True,
                "idempotency_key": key(),
            },
        )
    assert code(e) == (403, "SEGREGATION_OF_DUTIES")


def test_preparer_cannot_certify_and_certifier_needs_independence(bl):
    t = bl["tenant"]
    from auto_ontology.server.fpa import store as fstore

    with (
        fstore.tx() as cur
    ):  # the controller also holds an analyst role, works in the project and prepares
        cur.execute(
            "INSERT INTO work_role (tenant_id, user_id, role, assigned_by) VALUES (%s,%s,'fpa_analyst',"
            "'test') ON CONFLICT DO NOTHING",
            (t, bl["controller"]),
        )
        cur.execute(
            "INSERT INTO work_item (tenant_id, type, title, project_id, human_owner_id, created_by, "
            "source_id) VALUES (%s,'task','Help',%s,%s,%s,'test:help')",
            (t, bl["project"], bl["controller"], bl["head"]),
        )
    p = prep(bl, who=bl["controller"])
    with pytest.raises(
        HTTPException
    ) as e:  # no other Financial Controller exists to certify
        SV.submit_review(
            t, bl["controller"], p["baseline_id"], {"idempotency_key": key()}
        )
    assert code(e) == (409, "NO_INDEPENDENT_DECIDER")


def test_bl058_bl081_hard_control_failure_has_no_route(bl, monkeypatch):
    t = bl["tenant"]
    real = data.read

    def broken(tid, e, **kw):
        rows = real(tid, e, **kw)
        if e == "bs_balance":
            rows = [dict(r) for r in rows]
            r = next(
                x
                for x in rows
                if x["entity_id"] == "oe-mkt"
                and x["period"] == "2026-06"
                and x["line"] == "cash"
            )
            r["balance"] = float(r["balance"]) + 5000.0
        return rows

    monkeypatch.setattr(data, "read", broken)
    p = prep(bl)
    assert p["status"] == "BLOCKED_HARD" and "DQ-B07" in p["hard_failures"]
    b = SV.get(t, bl["head"], p["baseline_id"])
    assert (
        b["status_label"] == "Financial reconciliation blocked"
        and b["actions"]["hard_controls_overridable"] is False
    )
    with pytest.raises(HTTPException) as e:
        SV.submit_review(t, bl["analyst"], p["baseline_id"], {"idempotency_key": key()})
    assert code(e) == (424, "FINANCE_CONTROL_FAILED")
    with pytest.raises(
        HTTPException
    ) as e:  # the Head's business override never reaches a hard control
        SV.decide(
            t,
            bl["head"],
            p["baseline_id"],
            {
                "route": "ACCEPT_FOR_TARGETS",
                "reason": "Override it please.",
                "override_hard_controls": True,
                "idempotency_key": key(),
            },
        )
    assert code(e) == (403, "HARD_CONTROL_NOT_OVERRIDABLE")
    with pytest.raises(HTTPException) as e:
        readiness.require_certified(t, "baseline_signoff", baseline_id=p["baseline_id"])
    assert code(e) == (422, "NOT_CERTIFIED")
    f = SV.part(t, bl["head"], p["baseline_id"], "diagnostics")["diagnostics"][
        "findings"
    ][0]
    assert f["finding_type"] == "FINANCIAL_CONTROL_FAILURE" and f["severity"] == "hard"


def test_bl050_bl053_source_change_after_review_is_stale(bl, monkeypatch):
    t = bl["tenant"]
    p = prep(bl)
    SV.submit_review(t, bl["analyst"], p["baseline_id"], {"idempotency_key": key()})
    real = data.read

    def late(tid, e, **kw):
        rows = real(tid, e, **kw)
        if e == "pl_actual":  # a late, backdated journal in a closed month
            x = dict(
                next(
                    r
                    for r in rows
                    if r["period"] == "2026-04" and r["line"] == "other_opex"
                )
            )
            x.update(source_record_id="JE-LATE-2026-04/1", amount=-250000.0)
            rows = list(rows) + [x]
        return rows

    monkeypatch.setattr(data, "read", late)
    SV.clear_memo()
    with pytest.raises(HTTPException) as e:
        SV.certify(
            t,
            bl["controller"],
            p["baseline_id"],
            {"reason": "Reconciled the ledger.", "idempotency_key": key()},
        )
    assert code(e) == (409, "STALE_BASELINE")
    runs = store.q(
        "SELECT run_no, source_current FROM fpa_baseline_control_run WHERE tenant_id=%s AND "
        "baseline_id=%s ORDER BY run_no",
        (t, p["baseline_id"]),
    )
    assert runs[-1]["source_current"] is False  # the refused attempt keeps its evidence
    st = SV.get(t, bl["controller"], p["baseline_id"])["staleness"]
    assert (
        st["stale"]
        and "pl_actual" in st["changed"]
        and st["label"] == "Baseline requires refresh"
    )
    # a send-back stays possible on a stale package; the original stays as it was
    SV.certify(
        t,
        bl["controller"],
        p["baseline_id"],
        {
            "route": "SEND_BACK",
            "reason": "Late journal in April.",
            "idempotency_key": key(),
        },
    )
    assert SV.get(t, bl["analyst"], p["baseline_id"])["status"] == "SENT_BACK"
    n = prep(bl)  # the new vintage is a new package
    assert n["baseline_id"] != p["baseline_id"] and not n["existing"]


def test_bl049_expected_hash_mismatch(bl):
    t = bl["tenant"]
    p = prep(bl)
    with pytest.raises(HTTPException) as e:
        SV.submit_review(
            t,
            bl["analyst"],
            p["baseline_id"],
            {"expected_content_hash": "sha256:other", "idempotency_key": key()},
        )
    assert code(e) == (409, "STALE_BASELINE")


def test_bl054_accepted_package_is_immutable(bl):
    t = bl["tenant"]
    bid = through_certification(bl)
    for sql in (
        "UPDATE fpa_baseline SET status='DRAFT' WHERE tenant_id=%s AND id=%s",
        "DELETE FROM fpa_baseline WHERE tenant_id=%s AND id=%s",
        "UPDATE fpa_baseline_decision SET reason='x' WHERE tenant_id=%s AND baseline_id=%s",
        "DELETE FROM fpa_baseline_control_run WHERE tenant_id=%s AND baseline_id=%s",
    ):
        with pytest.raises(psycopg.errors.RaiseException):
            with store.tx() as cur:
                cur.execute(sql, (t, bid))


def test_bl055_bl078_bl079_supersede_and_pinned_usage(bl, monkeypatch):
    t = bl["tenant"]
    bid = through_certification(bl)
    SV.decide(
        t,
        bl["head"],
        bid,
        {
            "route": "ACCEPT_FOR_TARGETS",
            "reason": "Qualified YTD-only reference.",
            "acknowledge_ytd_only": True,
            "idempotency_key": key(),
        },
    )
    use = SV.record_usage(t, bl["head"], bid, "target_package", "tp-test-1")
    assert use["content_hash"] == SV.get(t, bl["head"], bid)["content_hash"]
    with pytest.raises(
        HTTPException
    ) as e:  # BL-078 a full-year consumer refuses a YTD-only reference
        SV.record_usage(
            t, bl["head"], bid, "full_year_model", "fy-1", require_full_year=True
        )
    assert code(e) == (422, "YTD_ONLY_REFERENCE")
    # a second accepted package (another cutoff) supersedes the first for future use; the first stays readable
    p2 = prep(bl, cutoff="2026-09")
    SV.submit_review(t, bl["analyst"], p2["baseline_id"], {"idempotency_key": key()})
    SV.certify(
        t,
        bl["controller"],
        p2["baseline_id"],
        {"reason": "Ledger and balances reconciled.", "idempotency_key": key()},
    )
    d = SV.decide(
        t,
        bl["head"],
        p2["baseline_id"],
        {
            "route": "ACCEPT_FOR_TARGETS",
            "reason": "Newer reference ok.",
            "acknowledge_ytd_only": True,
            "idempotency_key": key(),
        },
    )
    assert d["superseded"] == [bid]
    old = SV.get(t, bl["auditor"], bid)
    assert (
        old["status"] == "SUPERSEDED" and old["results"]["kpis"]
    )  # historic content still readable
    assert SV.usage(t, bl["head"], bid)["usage"][0]["consumer_ref"] == "tp-test-1"
    assert store.q(
        "SELECT 1 FROM work_event WHERE tenant_id=%s AND event_type='finance.baseline.superseded'",
        (t,),
        one=True,
    )


def test_bl077_bl083_nothing_is_an_approved_target_or_budget(bl):
    t = bl["tenant"]
    bid = through_certification(bl)
    SV.decide(
        t,
        bl["head"],
        bid,
        {
            "route": "ACCEPT_FOR_TARGETS",
            "reason": "Qualified YTD-only reference.",
            "acknowledge_ytd_only": True,
            "idempotency_key": key(),
        },
    )
    from auto_ontology.server.fpa import store as fstore

    assert not fstore.q(
        "SELECT 1 FROM fpa_plan WHERE tenant_id=%s AND fiscal_year=2027 AND status IN "
        "('approved','published')",
        (t,),
    )
    b = SV.get(t, bl["head"], bid)
    assert b["is_official_target"] is False and b["is_approved_budget"] is False


def test_reject_and_send_back_routes(bl):
    t = bl["tenant"]
    bid = through_certification(bl)
    with pytest.raises(HTTPException) as e:
        SV.decide(
            t,
            bl["head"],
            bid,
            {"route": "APPROVE", "reason": "Unknown route.", "idempotency_key": key()},
        )
    assert code(e) == (422, "UNKNOWN_ROUTE")
    d = SV.decide(
        t,
        bl["head"],
        bid,
        {
            "route": "REJECT",
            "reason": "Scope must include a sixth entity.",
            "idempotency_key": key(),
        },
    )
    assert (
        d["status"] == "REJECTED" and SV.get(t, bl["head"], bid)["status"] == "REJECTED"
    )
    with pytest.raises(HTTPException) as e:
        SV.reference(t, bl["head"], bid)
    assert code(e) == (409, "NOT_ACCEPTED")


def test_recheck_appends_a_run(bl):
    t = bl["tenant"]
    p = prep(bl)
    r = SV.recheck(t, bl["analyst"], p["baseline_id"])
    assert (
        r["run_no"] == 2
        and r["source_current"]
        and r["verdict"] == "CANDIDATE_VALIDATED"
    )
    with pytest.raises(
        HTTPException
    ) as e:  # no project, no package: not even its existence
        SV.recheck(t, bl["bu_user"], p["baseline_id"])
    assert e.value.status_code in (403, 404)


def test_require_certified_without_a_package_blocks(bl):
    with pytest.raises(HTTPException) as e:
        readiness.require_certified(
            bl["tenant"], "baseline_signoff", project_id=bl["project"]
        )
    assert code(e) == (422, "NOT_CERTIFIED")
    with pytest.raises(HTTPException) as e:
        SV.require_accepted(bl["tenant"], bl["project"])
    assert code(e) == (422, "NO_ACCEPTED_BASELINE")


def test_diff_between_versions(bl):
    t = bl["tenant"]
    a = prep(bl, cutoff="2026-09")
    b = prep(bl)
    d = SV.diff(t, bl["head"], a["baseline_id"], b["baseline_id"])
    assert (
        d["cutoff"] == {"a": "2026-09", "b": "2026-10"}
        and "pl_actual" in d["sources_changed"]
    )
    assert any(f["kpi"] == "revenue" and f["delta"] for f in d["figures"])
