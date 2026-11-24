"""The comparison runner's grading (ADR-21 §6): numbers read from prose, tolerance, and what counts per expectation."""

from __future__ import annotations

import yaml

from auto_ontology.harness.eval import compare
from auto_ontology.harness.eval.compare import HERE, figure_ok, grade, numbers


def test_numbers_are_read_as_people_write_them() -> None:
    assert 2775.758 in numbers("Group revenue was 2,775.758 USD m")
    assert any(abs(n - 2780.0) < 1e-6 for n in numbers("about 2.78 billion"))
    assert 53.39 in numbers("a margin of 53.39%")


def test_figure_tolerance_and_rounding() -> None:
    assert figure_ok("EBITDA was USD 1,482 m", [1482.0], 1)
    assert figure_ok("revenue 2,776 m", [2775.758], 1)  # rounded to the unit
    assert figure_ok("a variance of 110 m (unfavourable)", [-110.0], 1)  # sign written in words
    assert not figure_ok("EBITDA was 1,300", [1482.0], 1)


def test_what_each_expectation_counts() -> None:
    fig = {"expect": {"kind": "figure"}}
    assert grade(fig, {"answer": "1,482 m"}, [1482], "cos")[0] == "pass"
    assert grade(fig, {"answer": "", "error": "timeout"}, [1482], "chat")[0] == "fail"
    asks = {"expect": {"kind": "asks"}}
    assert grade(asks, {"answer": "x"}, [], "chat")[0] == "n/a"
    assert grade(asks, {"pending": {"kind": "question"}}, [], "cos")[0] == "pass"
    draft = {"expect": {"kind": "draft", "draft": "task"}}
    assert grade(draft, {"pending": {"kind": "approval", "proposal_kind": "task"}}, [], "cos")[0] == "pass"
    assert grade(draft, {"pending": None, "answer": "Task created"}, [], "cos")[0] == "fail"
    tool = {"expect": {"kind": "tool", "tool": "web.search"}}
    assert grade(tool, {"tools_tried": ["web.search"]}, [], "cos")[0] == "pass"


def test_the_corvane_set_is_well_formed() -> None:
    spec = yaml.safe_load((HERE / "questions" / "corvane.yaml").read_text())
    ids = [q["id"] for q in spec["questions"]]
    assert len(ids) == len(set(ids)) >= 20
    kinds = {"figure", "text_sql", "contains", "asks", "draft", "tool"}
    for q in spec["questions"]:
        assert q["expect"]["kind"] in kinds, q["id"]
        if q["expect"]["kind"] in ("figure", "text_sql"):
            assert q["expect"].get("sql") or q["expect"].get("forecast_card"), q["id"]
    assert compare.report  # the report builder exists


def test_a_run_killed_midway_does_not_leave_the_chief_of_staff_off(tmp_path, monkeypatch) -> None:  # noqa: ANN001
    # 19 Nov 2026: a run killed by the memory shortage left sidekick.enabled off, and every later run restored "off"
    from auto_ontology.harness.eval import compare

    state = {"on": False}  # what the killed run left behind
    (tmp_path / ".sidekick-enabled-before-run.corvane_energy_group").write_text("true")  # its marker

    def switch(tenant, on, why):  # noqa: ANN001, ANN202
        before, state["on"] = state["on"], on
        return before

    monkeypatch.setattr(compare, "_switch", switch)
    monkeypatch.setattr(compare, "truth", lambda q, t, d: [1.0])
    monkeypatch.setattr(compare, "run_chat", lambda q, u, a: {"answer": "1", "ms": 1})
    monkeypatch.setattr(compare, "run_cos", lambda q, u: {"answer": "1", "ms": 1})
    assert compare.main(["--user", "u", "--only", "D01", "--out", str(tmp_path), "--tag", "t"]) == 0
    assert state["on"] is True  # the value from before the killed run
    assert not list(tmp_path.glob(".sidekick-enabled-before-run.*"))
