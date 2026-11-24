"""The Anthropic SDK provider (ANTHROPIC_API_KEY). Only this file imports the Anthropic SDK. Structured answers use a
forced tool call whose input schema is the requested model."""

from __future__ import annotations

import os
from typing import TypeVar

from anthropic import Anthropic
from pydantic import BaseModel, ValidationError

from .base import Message

T = TypeVar("T", bound=BaseModel)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self) -> None:
        self.client = Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))
        self.default_model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    @staticmethod
    def _split(messages: list[Message]) -> tuple[str, list[dict[str, str]]]:
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        return system, [{"role": m["role"], "content": m["content"]} for m in messages if m["role"] != "system"]

    def complete(self, messages: list[Message], model: str | None = None, max_tokens: int = 2048) -> str:
        system, rest = self._split(messages)
        r = self.client.messages.create(model=model or self.default_model, max_tokens=max_tokens,
                                        system=system or None, messages=rest)  # type: ignore[arg-type]
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")

    def structured(self, messages: list[Message], schema: type[T], model: str | None = None,
                   max_tokens: int = 2048) -> T | None:
        system, rest = self._split(messages)
        tool = {"name": "answer", "description": "Give the answer.", "input_schema": schema.model_json_schema()}
        r = self.client.messages.create(model=model or self.default_model, max_tokens=max_tokens, system=system or None,
                                        messages=rest, tools=[tool], tool_choice={"type": "tool", "name": "answer"})  # type: ignore[arg-type]
        for b in r.content:
            if getattr(b, "type", "") == "tool_use":
                try:
                    return schema.model_validate(b.input)
                except ValidationError:
                    return None
        return None
