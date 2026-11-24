"""The answer judge sees only the stored run, and grades by a fixed rule (owner, 19 Nov 2026)."""

from auto_ontology.server.chat.answer_judge import RUBRIC, Score, Use, Verdict, grade, material

INFO = {
    "team": [
        {"id": "variance", "name": "Variance & Commentary Agent", "status": "done", "task": "Largest EBITDA variance",
         "summary": "Upstream is 4.2 under budget."},
        {"id": "budget_control", "name": "Budget Control Agent", "status": "done", "task": "Budget source",
         "summary": "No budget EBITDA table."},
    ],
    "steps": [
        {"tool": "data_sql_read", "label": "Read the data", "status": "done"},
        {"tool": "call_agents", "label": "Called 2 agents", "status": "done"},
        {"tool": "data_sql_read", "label": "Read the data", "status": "done", "agent": "variance"},
        {"tool": "data_sql_read", "label": "Checked the total", "status": "done", "detail": "SELECT 1"},
    ],
}


def test_material_holds_the_question_each_agent_and_only_the_leads_own_steps_after_the_team() -> None:
    m = material("Which entity?", INFO, "Upstream.\n```answer-check\n{}\n```\n")
    assert "Which entity?" in m
    assert "agent id variance" in m and "Upstream is 4.2 under budget." in m
    assert "Checked the total" in m and "SELECT 1" in m
    # the lead's steps before the team and an agent's own steps are not the lead's work on the answers
    after = m.split("WHAT THE LEAD DID ITSELF")[1].split("FINAL ANSWER")[0]
    assert after.count("Read the data") == 0
    assert "answer-check" not in m  # the code check's fence is stripped


def _v(scores: list[int], uses: dict[str, str]) -> Verdict:
    return Verdict(reasoning="r", scores=[Score(criterion=c, score=s, reason="x") for (c, _), s in zip(RUBRIC, scores)],
                   agents=[Use(agent=a, use=u, how="h") for a, u in uses.items()], issues=["a", "b", "c", "d"])


def test_pass_needs_every_criterion_and_no_contradicted_agent() -> None:
    ok = grade(_v([4, 4, 4, 4, 4], {"variance": "used", "budget_control": "partly"}), ["variance", "budget_control"])
    assert ok["verdict"] == "pass" and ok["mean"] == 4.0 and len(ok["issues"]) == 3
    low = grade(_v([5, 2, 5, 5, 5], {"variance": "used", "budget_control": "used"}), ["variance", "budget_control"])
    assert low["verdict"] == "review"
    contra = grade(_v([5, 5, 5, 5, 5], {"variance": "contradicted", "budget_control": "used"}), ["variance", "budget_control"])
    assert contra["verdict"] == "review"


def test_an_agent_the_judge_left_out_is_shown_as_not_judged_and_a_missing_criterion_fails() -> None:
    v = _v([5, 5, 5, 5], {"variance": "used"})
    g = grade(v, ["variance", "budget_control"])
    assert g["missing"] == [RUBRIC[-1][0]] and g["verdict"] == "review"
    assert g["agents"][1] == {"agent": "budget_control", "use": "not_judged",
                              "how": "The judge did not say how this agent's answer was used."}
