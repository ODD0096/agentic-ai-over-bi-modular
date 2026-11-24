"""Official forecast readiness (fpa/forecast.py): approved model ≠ official run ≠ released outlook."""

from __future__ import annotations

from auto_ontology.server.fpa.forecast import READINESS_STATES, classify_readiness


def test_nothing_is_no_model() -> None:
    assert classify_readiness([], 0, 0, []) == "NO_MODEL"


def test_candidate_model_is_draft() -> None:
    assert classify_readiness([{"id": 1, "status": "candidate"}], 0, 0, []) == "MODEL_DRAFT"


def test_approved_model_is_not_an_official_forecast() -> None:
    assert classify_readiness([{"id": 1}], 1, 0, []) == "MODEL_APPROVED_NO_OFFICIAL_RUN"


def test_official_run_is_not_a_released_outlook() -> None:
    assert classify_readiness([{"id": 1}], 1, 1, []) == "OFFICIAL_RUN_NOT_RELEASED"


def test_released_outlook() -> None:
    assert classify_readiness([{"id": 1}], 1, 1, [{"id": "o1", "status": "published"}]) == "OUTLOOK_RELEASED"


def test_state_order() -> None:
    assert READINESS_STATES[0] == "NO_MODEL" and READINESS_STATES[-1] == "OUTLOOK_RELEASED"
