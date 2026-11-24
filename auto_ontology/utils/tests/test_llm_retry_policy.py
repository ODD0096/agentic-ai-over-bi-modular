"""The retry policy of a model call: at most one retry, only on a transient failure (timeout, connection, 5xx); none
on a 4xx (rate limit included) and none on a refusal by the AI gate, which is also never sent to the fallback model
nor turned into None."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
import requests
from langchain_core.messages import HumanMessage
from pydantic import BaseModel

from auto_ontology.utils import llm_invoke


class _Out(BaseModel):
    answer: str


class _HTTPError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__(f"Error code: {status}")
        self.status_code = status


class _Refused(llm_invoke.LLMGateError):
    pass


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm_invoke.time, "sleep", lambda _s: None)
    monkeypatch.setattr(llm_invoke, "_NON_REASONING_IDS", set())
    monkeypatch.setattr(llm_invoke, "_NON_REASONING_STRONG_REFS", {})
    monkeypatch.setattr(llm_invoke, "_REASONING_FALLBACK_CLIENT", None)


def _structured(effects: list[Any]) -> tuple[MagicMock, MagicMock]:
    llm = MagicMock()
    llm.model_name = "openai/test"
    runner = llm.with_structured_output.return_value
    runner.invoke.side_effect = effects
    return llm, runner


def _text(effects: list[Any]) -> MagicMock:
    llm = MagicMock()
    llm.model_name = "openai/test"
    llm.invoke.side_effect = effects
    return llm


def test_at_most_two_attempts() -> None:
    assert llm_invoke.RETRY_MAX_ATTEMPTS == 2


@pytest.mark.parametrize("exc", [_HTTPError(500), _HTTPError(503), requests.exceptions.ReadTimeout("timed out"),
                                 type("APIConnectionError", (Exception,), {})("Connection error")])
def test_a_transient_failure_is_retried_once(exc: Exception) -> None:
    llm, runner = _structured([exc, _Out(answer="ok")])
    assert llm_invoke.safe_invoke_with_structured_output(llm, [HumanMessage(content="q")], _Out).answer == "ok"
    assert runner.invoke.call_count == 2


def test_a_second_transient_failure_is_not_retried_again() -> None:
    llm, runner = _structured([_HTTPError(502), _HTTPError(502), _Out(answer="never")])
    with pytest.raises(_HTTPError):
        llm_invoke.safe_invoke_with_structured_output(llm, [HumanMessage(content="q")], _Out)
    assert runner.invoke.call_count == 2


@pytest.mark.parametrize("exc", [_HTTPError(400), _HTTPError(401), _HTTPError(429),
                                 type("RateLimitError", (Exception,), {})("429 Too Many Requests")])
def test_a_4xx_is_not_retried(exc: Exception) -> None:
    llm, runner = _structured([exc, _Out(answer="never")])
    with pytest.raises(type(exc)):
        llm_invoke.safe_invoke_with_structured_output(llm, [HumanMessage(content="q")], _Out)
    assert runner.invoke.call_count == 1
    text = _text([exc, "never"])
    with pytest.raises(type(exc)):
        llm_invoke._safe_invoke_text(text, "q")
    assert text.invoke.call_count == 1


def test_text_calls_retry_a_5xx_once() -> None:
    llm = _text([_HTTPError(500), _HTTPError(500), MagicMock(content="never")])
    with pytest.raises(_HTTPError):
        llm_invoke._safe_invoke_text(llm, "q")
    assert llm.invoke.call_count == 2


def test_a_refusal_is_raised_at_once_never_retried_nor_swallowed() -> None:
    llm, runner = _structured([_Refused("limit"), _Out(answer="never")])
    with pytest.raises(_Refused):
        llm_invoke.invoke_with_structured_output(llm, [HumanMessage(content="q")], _Out)
    assert runner.invoke.call_count == 1
    text = _text([_Refused("limit"), MagicMock(content="never")])
    with pytest.raises(_Refused):
        llm_invoke.safe_invoke_text(text, "q")
    assert text.invoke.call_count == 1


def test_a_refused_non_reasoning_call_does_not_fall_back(monkeypatch: pytest.MonkeyPatch) -> None:
    primary, _ = _structured([_Refused("limit")])
    llm_invoke._remember_non_reasoning(primary)
    fallback = MagicMock()
    monkeypatch.setattr(llm_invoke, "get_llm_client", lambda **_k: fallback)
    with pytest.raises(_Refused):
        llm_invoke.invoke_with_structured_output(primary, [HumanMessage(content="q")], _Out)
    fallback.with_structured_output.assert_not_called()
    text = _text([_Refused("limit")])
    llm_invoke._remember_non_reasoning(text)
    with pytest.raises(_Refused):
        llm_invoke.invoke_text(text, "q")
    fallback.invoke.assert_not_called()
