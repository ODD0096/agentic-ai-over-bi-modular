"""Harness V3.1 H4 (FF-H4-02): "approve / release / publish …" in chat shows the decisions waiting for this person in
Work — only those Work lets them decide — the ones the question names first, each with the link to decide it on the
Work screen. The Chief of Staff reads them and decides nothing: no capability it has can decide."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.harness.sidekick import agent as sk
from auto_ontology.harness.sidekick import capabilities as sk_caps
from auto_ontology.harness.sidekick import direct, mode
from auto_ontology.harness.tests.test_ff_h3_01_execution_mode import NoModel
from auto_ontology.harness.tests.test_sidekick import setup  # noqa: F401 — the Sidekick fixture

ITEMS = [
    {"id": "wi-1", "title": "Release the Latest Estimate November (WS5 G1)", "type": "approval",
     "state_label": "Needs a decision", "due_at": "2026-12-02T00:00:00", "module_id": "budgeting_fpa",
     "allowed_actions": ["comment", "decide"]},
    {"id": "wi-2", "title": "Accept the Upstream operating cost variance", "type": "decision",
     "state_label": "Needs a decision", "due_at": None, "module_id": "budgeting_fpa", "allowed_actions": ["decide"]},
    {"id": "wi-3", "title": "Release the budget FY2027", "type": "approval", "state_label": "Needs a decision",
     "module_id": "budgeting_fpa", "allowed_actions": ["comment"]},  # someone else decides it (separation of duties)
]


def test_only_the_decisions_work_lets_the_person_make_are_read(monkeypatch) -> None:  # noqa: ANN001
    from auto_ontology.server.work import items, permissions

    monkeypatch.setattr(items, "list_items", lambda t, u, **kw: ITEMS if kw.get("scope") == "mine" else [])
    monkeypatch.setattr(permissions, "permissions_of", lambda t, u: {"work:decide"})
    out, refs = sk_caps.decisions_read(SimpleNamespace(tenant_id="t", user_id="u"), sk_caps.DecisionsIn())
    assert [d["id"] for d in out.decisions] == ["wi-1", "wi-2"] and out.may_decide
    assert out.decisions[0]["href"] == "/work/items/wi-1" and out.decisions[0]["due_at"] == "2026-12-02"
    assert [r.ref for r in refs] == ["work_item:wi-1", "work_item:wi-2"]


def test_no_capability_of_the_chief_of_staff_can_decide() -> None:
    from auto_ontology.harness import capabilities as caps
    from auto_ontology.harness.gateway import Gateway

    gw = caps.register_all(Gateway(recorder=lambda *a, **k: None, allow_propose=True))
    assert gw._specs["work.decisions.read"].authority == "read"  # noqa: SLF001
    assert not [i for i, sp in gw._specs.items() if "decide" in i or "approve" in i]  # noqa: SLF001


class Kit:
    def __init__(self, out: dict[str, Any] | None) -> None:
        self.out, self.results = out, []

    def call(self, capability: str, payload: dict[str, Any], **_: Any) -> str:
        if self.out is not None:
            self.results.append(self.out)
        return "ok"


def _out(ds: list[dict[str, Any]], may: bool = True) -> dict[str, Any]:
    shown = [{**{k: d.get(k) for k in ("id", "title", "type", "due_at")}, "href": f"/work/items/{d['id']}"}
             for d in ds if "decide" in d["allowed_actions"]]
    return {"decisions": shown, "total": len(shown), "may_decide": may, "note": ""}


def test_the_decision_the_question_names_comes_first_with_its_link() -> None:
    q = "Approve the latest estimate"
    text = direct.decisions_answer(Kit(_out(ITEMS)), mode.resolve(q), q, "en")
    assert text.index("Release the Latest Estimate") < text.index("Accept the Upstream")
    assert "*Waiting for your decision (1)*" in text and "*Also waiting for you (1)*" in text
    assert "</work/items/wi-1|Open the decision>" in text and "due 2026-12-02" in text
    assert "budget FY2027" not in text and "approves nothing" in text


def test_nothing_named_nothing_waiting_or_no_role_is_said_plainly() -> None:
    q = "Approve the targets"
    text = direct.decisions_answer(Kit(_out(ITEMS)), mode.resolve(q), q, "en")
    assert "No decision waiting for you is about this." in text and "wi-1" in text
    assert "Nothing is waiting for your decision" in direct.decisions_answer(Kit(_out([])), mode.resolve(q), q, "en")
    assert "You hold no role in Work that decides" in direct.decisions_answer(
        Kit(_out([], may=False)), mode.resolve(q), q, "en")
    assert direct.decisions_answer(Kit(None), mode.resolve(q), q, "en") is None


def test_an_approval_question_in_chat_reads_work_and_decides_nothing(setup, monkeypatch) -> None:  # noqa: ANN001, F811
    from auto_ontology.harness import runtime

    specs = runtime._gateway._specs  # noqa: SLF001
    monkeypatch.setitem(specs, "work.decisions.read", dataclasses.replace(
        specs["work.decisions.read"], handler=lambda ctx, inp: (sk_caps.DecisionsOut(**_out(ITEMS)), [])))
    out = sk.start("u-energy", "Approve the latest estimate", model=NoModel())
    assert out["mode"]["mode"] == "WORKFLOW" and [s["tool"] for s in out["steps"]] == ["work.decisions.read"]
    assert "</work/items/wi-1|Open the decision>" in out["answer"]
    assert [d["id"] for d in out["decisions"]] == ["wi-1", "wi-2"]


@pytest.mark.parametrize("message", ["Start the FY2027 budget", "Begin the variance commentary"])
def test_starting_a_process_still_points_to_its_wizard(setup, message: str) -> None:  # noqa: ANN001, F811
    out = sk.start("u-energy", message, model=NoModel())
    assert out["steps"] == [] and "</projects?new=W0" in out["answer"]
