"""The provider interface and what both providers share (messages, JSON from a model's text)."""

from __future__ import annotations

import json
import re
from typing import Literal, Protocol, TypedDict, TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class Message(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class Provider(Protocol):
    name: str

    def complete(self, messages: list[Message], model: str | None = None, max_tokens: int = 2048) -> str: ...

    def structured(self, messages: list[Message], schema: type[T], model: str | None = None,
                   max_tokens: int = 2048) -> T | None: ...


def schema_instruction(schema: type[BaseModel]) -> str:
    return ("Answer with one JSON object only, no prose and no code fence, matching this JSON schema:\n"
            + json.dumps(schema.model_json_schema(), ensure_ascii=False))


def parse(text: str, schema: type[T]) -> T | None:
    """The first JSON object in a model's text, validated; None when there is none or it does not fit."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return schema.model_validate_json(m.group(0))
    except (ValidationError, ValueError):
        return None
