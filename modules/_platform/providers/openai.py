"""The OpenAI SDK provider: the OpenAI API, or any OpenAI-compatible endpoint (the local Claude CLI proxy).
Only this file imports the OpenAI SDK."""

from __future__ import annotations

import os
from typing import TypeVar
from urllib.parse import urlsplit

from openai import OpenAI
from pydantic import BaseModel

from .base import Message, parse, schema_instruction

T = TypeVar("T", bound=BaseModel)


def _proxy_headers(base_url: str | None) -> dict[str, str] | None:
    """The Claude CLI proxy's bearer token (LLM_PROXY_TOKEN), sent only when ``base_url`` is that proxy (LLM_PROXY_URL,
    matched by host and port), never to another provider: the same rule as auto_ontology/utils/llm_invoke.py."""
    token = os.environ.get("LLM_PROXY_TOKEN", "")
    proxy = os.environ.get("LLM_PROXY_URL", "http://host.docker.internal:8787")
    if not token or not base_url or urlsplit(base_url).netloc.lower() != urlsplit(proxy).netloc.lower():
        return None
    return {"Authorization": f"Bearer {token}"}


class OpenAIProvider:
    name = "openai"

    def __init__(self) -> None:
        if os.environ.get("OPENAI_API_KEY"):
            self.client = OpenAI(api_key=os.environ["OPENAI_API_KEY"], base_url=os.environ.get("OPENAI_BASE_URL") or None)
            self.default_model = os.environ.get("OPENAI_MODEL", "gpt-5.1")
        else:  # the configured reasoning endpoint (OpenAI-compatible), e.g. the Claude CLI proxy in the demo
            base = os.environ.get("REASONING_ENDPOINT") or None
            self.client = OpenAI(api_key=os.environ.get("REASONING_API_KEY") or "none", base_url=base,
                                 default_headers=_proxy_headers(base))
            self.default_model = (os.environ.get("REASONING_MODEL") or "sonnet-cli").removeprefix("openai/")

    def complete(self, messages: list[Message], model: str | None = None, max_tokens: int = 2048) -> str:
        r = self.client.chat.completions.create(model=model or self.default_model, messages=list(messages),
                                                max_tokens=max_tokens)
        return r.choices[0].message.content or ""

    def structured(self, messages: list[Message], schema: type[T], model: str | None = None,
                   max_tokens: int = 2048) -> T | None:
        msgs = [*messages, {"role": "user", "content": schema_instruction(schema)}]
        for _ in range(2):  # one retry when the answer does not fit the schema
            out = parse(self.complete(msgs, model, max_tokens), schema)
            if out is not None:
                return out
        return None
