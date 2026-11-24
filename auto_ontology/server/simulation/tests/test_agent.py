"""SIM-H: the Scenario Challenger's prompt as a draft revision, and the deterministic challenge pack (SIM-31)."""

from __future__ import annotations

import pytest
from fastapi import HTTPException

from auto_ontology.server.fpa import scope as sc
from auto_ontology.server.fpa import store as fstore
from auto_ontology.server.simulation import agent
from auto_ontology.server.simulation import baseline as BL
from auto_ontology.server.simulation import service as SV

from .helpers import adj, key


def test_prompt_draft_goes_through_the_prompt_library_as_a_draft(qrn):
    t = qrn["tenant"]
    with pytest.raises(HTTPException) as e:
        agent.draft_prompt(t, qrn["head"], "not an administrator")
    assert e.value.status_code == 403
    r = agent.draft_prompt(t, qrn["admin"], "Scenario Simulation spec 01 §10.2")
    assert r["status"] == "draft" and r["prompt_key"] == agent.PROMPT_KEY
    from auto_ontology.server.ai_governance import revisions

    got = revisions.get(t, r["revision_id"])
    assert (
        got["status"] == "draft"
        and "You are the Frontier Finance Scenario Challenger" in got["body"]
    )
    assert (
        revisions.active(t, agent.PROMPT_KEY) is None
        or revisions.active(t, agent.PROMPT_KEY)["id"] != r["revision_id"]
    )  # never activated by drafting


def test_sim31_challenge_pack_grounds_every_figure_and_abstains_on_a_qualified_baseline(
    qrn,
):
    t = qrn["tenant"]
    b = BL.resolve(t, sc.of(t, qrn["head"]), qrn["plan"], 2027)
    ids = []
    for name, kind, a in (
        (
            "Conservative",
            "CONSERVATIVE",
            adj("price", None, "2027-01", "PCT_CHANGE", -25.0),
        ),
        ("Stretch", "STRETCH", adj("volume", None, "2027-01", "PCT_CHANGE", 4.0)),
    ):
        ids.append(
            SV.create_scenario(
                t,
                qrn["head"],
                {
                    "baseline_id": b["id"],
                    "display_name": name,
                    "scenario_kind": kind,
                    "assumptions": [a],
                    "rationale": "Challenge pack test scenario",
                    "idempotency_key": key(),
                },
            )["scenario_id"]
        )
    r = agent.challenge(
        t,
        qrn["head"],
        {"items": [{"scenario_id": i} for i in ids], "baseline_id": b["id"]},
    )
    assert (
        r["ai_generated"] is False
        and r["llm_run"] is None
        and r["mode"] == "DETERMINISTIC_PACK"
    )
    assert (
        r["recommendation_or_null"] is None
        and "not VALIDATED" in r["abstention_reason"]
    )
    ver = r["verification"]
    assert ver["claims"] and all(
        c["label"] == "VERIFIED_CALCULATION" for c in ver["claims"]
    ), ver
    ev = {e["id"]: e["text"] for e in r["evidence"]}
    for cl in r["output"]["tradeoffs"]:
        assert all(i in ev for i in cl["evidence"])
    text = " ".join(r["output"]["counterarguments"])
    assert (
        "partly covered" in text
        and "working estimate" in text
        and "not engine-bound" in text
    )
    assert (
        "highest EBITDA is not by itself the best" in text
        and "no stress test or Monte Carlo" in text
    )
    assert any(
        "breaches" in x for x in r["output"]["counterarguments"]
    )  # the -25 % price case is infeasible
    e = fstore.q(
        "SELECT * FROM work_event WHERE tenant_id=%s AND event_type='simulation_challenge_prepared' "
        "ORDER BY id DESC LIMIT 1",
        (t,),
        one=True,
    )
    assert (
        e["actor_type"] == "system"
        and e["on_behalf_of"] == qrn["head"]
        and e["payload"]["llm"] is False
    )
    # a fabricated figure in a claim is caught by the platform guard
    from auto_ontology.server.ai_governance import contracts, guards

    bad = contracts.ScenarioChallenge(
        tradeoffs=[
            contracts.Claim(
                id="X1",
                statement="Conservative · r1: EBITDA is 123,456.7 million AED.",
                evidence=[r["evidence"][0]["id"]],
                currency="AED",
            )
        ]
    )
    v = guards.verify_result(agent.AGENT_ID, bad, r["evidence"], {"tenant_id": t})
    assert v["claims"][0]["label"] == "UNSUPPORTED"
