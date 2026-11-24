"""How the team's answers reach the Chief of Staff (crew.py)."""

from __future__ import annotations


def test_long_team_answers_are_shortened_each_and_every_agents_status_reaches_the_lead() -> None:
    """Review, 19 Nov 2026: the team's JSON was cut at 12,000 characters, dropping the last agent's failed flag."""
    import json

    from auto_ontology.harness.sidekick import crew

    results = [{"agent": f"A{i}", "task": "t", "answer": "x" * 9000, "failed": i == 2, "subtasks_done": ["s"]}
               for i in range(3)]
    text = json.dumps({"agents": crew._fit(results)})  # noqa: SLF001
    back = json.loads(text)["agents"]  # valid JSON
    assert [a["failed"] for a in back] == [False, False, True]
    assert all(a["truncated"] and a["subtasks_done"] == ["s"] for a in back)
    assert len(text) <= crew.MAX_TEAM_TEXT
