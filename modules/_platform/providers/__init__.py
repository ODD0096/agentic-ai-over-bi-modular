"""Model providers behind one interface. Each provider file imports exactly one SDK; nothing else imports an SDK.

    from modules._platform.providers import complete, structured
    text = complete(agent, messages)                 # agent: the agent's yaml (provider, model, max_tokens)
    obj = structured(agent, messages, PydanticModel)

Which provider: the agent's `provider` (openai | anthropic), else MODULE_PROVIDER, else openai. The openai provider
talks to any OpenAI-compatible endpoint: the OpenAI API with OPENAI_API_KEY, or the configured REASONING_ENDPOINT
(the local Claude CLI proxy in the demo)."""

from __future__ import annotations

import contextlib
import os
import time
from typing import Any, Iterator, TypeVar

from pydantic import BaseModel

from .base import Message, Provider

T = TypeVar("T", bound=BaseModel)


def _provider(agent: dict[str, Any] | None) -> Provider:
    name = ((agent or {}).get("provider") or os.environ.get("MODULE_PROVIDER") or "openai").lower()
    if name == "anthropic":
        from .anthropic import AnthropicProvider  # noqa: PLC0415

        return AnthropicProvider()
    from .openai import OpenAIProvider  # noqa: PLC0415

    return OpenAIProvider()


@contextlib.contextmanager
def _run(agent: dict[str, Any] | None, messages: list[Message]) -> Iterator[list[Any]]:
    """The AI gate around a provider call: the organisation's budget and slots, and the run recorded as the agent's
    (its registry id ``_id``, else the platform agent whose code called; agents_registry)."""
    from auto_ontology.server import agents_registry, ai_budget  # noqa: PLC0415

    ctx = agents_registry.current((agent or {}).get("_id"))
    tenant_id, feature = ai_budget.current()
    out: list[Any] = []
    started, failed = time.monotonic(), True
    try:
        with ai_budget.slot(tenant_id, feature):
            yield out
        failed = False
    finally:
        i = sum(len(str(m.get("content") or "")) for m in messages) // 4
        o = len(str(out[0])) // 4 if out else 0
        if ai_budget.enabled():
            ai_budget.record(tenant_id, feature, input_tokens=i, output_tokens=o, estimated=True, failed=failed)
        agents_registry.record(tenant_id, feature, ctx, model=(agent or {}).get("model"), input_tokens=i,
                               output_tokens=o, estimated=True, failed=failed,
                               duration_ms=int((time.monotonic() - started) * 1000))


def complete(agent: dict[str, Any] | None, messages: list[Message]) -> str:
    with _run(agent, messages) as out:
        out.append(_provider(agent).complete(messages, model=(agent or {}).get("model"),
                                             max_tokens=int((agent or {}).get("max_tokens", 2048))))
    return out[0]


def structured(agent: dict[str, Any] | None, messages: list[Message], schema: type[T]) -> T | None:
    with _run(agent, messages) as out:
        out.append(_provider(agent).structured(messages, schema, model=(agent or {}).get("model"),
                                               max_tokens=int((agent or {}).get("max_tokens", 2048))))
    return out[0]
