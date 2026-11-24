"""An approval as one object (work/approvals.py): requester, amount against the authority limit and the routes are read
from the process setup and the template — the same facts on Home, Work and a workspace (screen audit, 20 Nov 2026)."""

from __future__ import annotations

from auto_ontology.server.work import approvals, items

DEFN = {
    "instance_setup": {
        "form": {
            "properties": {
                "amount_usd_m": {"type": "number", "title": "Amount (USD m)"}
            }
        }
    },
    "steps": [
        {"key": "start", "type": "START", "next": "review"},
        {
            "key": "review",
            "type": "HUMAN_DECISION",
            "assignee": {"role": "head_fpa"},
            "routes": [
                {"key": "approve", "title": "Approve", "next": "authority"},
                {"key": "reject", "title": "Reject", "next": "done"},
            ],
        },
        {
            "key": "authority",
            "type": "GATE",
            "title": "Within the FP&A Manager's authority?",
            "checks": [
                {"name": "field_within", "params": {"field": "amount_usd_m", "max": 10}}
            ],
            "next": "done",
            "on_failure": "cfo_approve",
        },
        {
            "key": "cfo_approve",
            "type": "HUMAN_APPROVAL",
            "assignee": {"role": "cfo"},
            "routes": [
                {"key": "approve", "title": "Approve the change", "next": "done"},
                {"key": "send_back", "title": "Send back to FP&A", "next": "review"},
            ],
        },
        {"key": "done", "type": "END"},
    ],
}
NAMES = {"u-analyst": {"name": "Tarik Lemaire · FP&A Analyst"}}


def test_amount_against_the_limit_with_requester_and_routes() -> None:
    proc = {
        "id": "pc-1",
        "title": "AFE supplement",
        "started_by": "u-analyst",
        "setup": {
            "amount_usd_m": 18.0,
            "request_id": "CT-2291",
            "from_line": "Pool",
            "to_line": "AFE-1",
        },
    }
    f = approvals.facts(proc, DEFN, "cfo_approve", NAMES)
    assert f["requester"] == {"id": "u-analyst", "name": "Tarik Lemaire · FP&A Analyst"}
    assert (f["amount"], f["unit"], f["amount_label"], f["limit"]) == (
        18.0,
        "USD m",
        "Amount",
        10.0,
    )
    assert f["above_limit"] is True
    assert f["limit_holder"] == "Head of FP&A" and f["decides_above"] == "CFO"
    assert [r["key"] for r in f["routes"]] == ["approve", "send_back"]
    assert f["request_id"] == "CT-2291" and "authority" in f["basis"]


def test_within_the_limit_and_no_check_means_no_amount() -> None:
    within = approvals.facts(
        {"setup": {"amount_usd_m": 6}, "started_by": None}, DEFN, "review", {}
    )
    assert within["above_limit"] is False and within["requester"] is None
    plain = approvals.facts(
        {"setup": {"amount_usd_m": 6}}, {"steps": DEFN["steps"][:2]}, "review", {}
    )
    assert (
        plain["amount"] is None and plain["limit"] is None
    )  # no authority check: nothing is guessed


def test_a_done_item_is_not_urgent() -> None:
    done = {"state": "COMPLETED", "priority": 1, "due_at": None}
    score, why = items.priority_score(done)
    assert "Urgent" not in why and score == 0
    open_ = {"state": "AWAITING_APPROVAL", "priority": 1, "due_at": None}
    assert "Urgent" in items.priority_score(open_)[1]
