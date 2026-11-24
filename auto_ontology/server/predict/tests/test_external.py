"""External driver discovery (external.py): behind the switch, filtered here, honest states, never into a model."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import HTTPException

from auto_ontology.server.predict import external

CATALOG = [
    {
        "series_id": "T2M",
        "name": "Temperature at 2 Meters",
        "description": "Air temperature.",
        "unit": "C",
        "frequency": "Monthly",
        "geography": "Any location",
        "history": "From 1981",
        "latest": None,
        "kind": "meteorology",
        "url": "u",
    },
    {
        "series_id": "WS10M",
        "name": "Wind Speed at 10 Meters",
        "description": "Wind speed; affected by temperature.",
        "unit": "m/s",
        "frequency": "Monthly",
        "geography": "Any location",
        "history": "From 1981",
        "latest": None,
        "kind": "meteorology",
        "url": "u",
    },
]


@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"enabled": True, "calls": []}
    monkeypatch.setattr(external, "enabled", lambda t: state["enabled"])
    monkeypatch.delenv("EIA_API_KEY", raising=False)

    def nasa() -> list[dict[str, Any]]:
        state["calls"].append("nasa")
        return CATALOG

    monkeypatch.setattr(external, "LIVE", {"nasa": nasa, "ecb": lambda: []})
    return state


def test_switched_off_lists_providers_but_refuses_search(on: dict) -> None:
    on["enabled"] = False
    assert {p["state"] for p in external.providers("t")["providers"]} == {"off"}
    with pytest.raises(HTTPException) as e:
        external.search("t", "temperature", None)
    assert e.value.status_code == 409


def test_states_are_honest_and_the_query_never_leaves(on: dict) -> None:
    states = {p["id"]: p["state"] for p in external.providers("t")["providers"]}
    assert states == {
        "eia": "not_configured",
        "worldbank": "no_api",
        "ecb": "live",
        "nasa": "live",
    }
    res = external.search("t", "Temperature!! <script>", "weather")
    # the provider's whole catalog is read; the words are matched here, never passed to it
    assert on["calls"] == ["nasa"] and res["query"] == "temperature script"
    # a word in the name ranks before a word only in the description
    assert [r["series_id"] for r in res["results"]] == ["T2M", "WS10M"]
    assert res["results"][0]["licence"].startswith("Verify NASA POWER") and res[
        "results"
    ][0]["matched"] == ["temperature"]


def test_a_provider_that_does_not_answer_is_shown_as_such(
    on: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    def slow() -> list[dict[str, Any]]:
        raise httpx.ReadTimeout("slow")

    monkeypatch.setattr(external, "LIVE", {"nasa": slow, "ecb": lambda: []})
    res = external.search("t", "wind", None)
    nasa = next(p for p in res["providers"] if p["id"] == "nasa")
    assert (
        nasa["state"] == "timeout"
        and "did not answer" in nasa["detail"]
        and not res["results"]
    )


def test_a_candidate_never_reaches_a_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(external, "_name", lambda uid: "Hala Nasser")
    c = {
        "proposed_by": "u1",
        "reason": "Load follows temperature",
        "status": "owner_reviewed",
        "decisions": [
            {
                "step": "owner_review",
                "decision": "approve",
                "by": "u2",
                "reason": "Site team owns it",
            }
        ],
    }
    flow = {s["step"]: s for s in external._flow(c)}
    assert flow["proposed"]["detail"] == "By Hala Nasser: Load follows temperature"
    assert (
        flow["owner_review"]["state"] == "done"
        and flow["licence"]["state"] == "waiting"
    )
    assert all(
        flow[k]["state"] == "not_built"
        for k in ("mapping", "asof", "backtest", "approved", "retrain")
    )
    assert "stays as it is" in flow["retrain"]["detail"]
    rejected = {
        s["step"]: s["state"]
        for s in external._flow(
            {
                **c,
                "status": "rejected",
                "decisions": [
                    {
                        "step": "owner_review",
                        "decision": "reject",
                        "by": "u2",
                        "reason": "No owner",
                    }
                ],
            }
        )
    }
    assert rejected["owner_review"] == "rejected" and rejected["licence"] == "blocked"
