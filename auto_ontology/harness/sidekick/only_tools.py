"""The Chief of Staff and its team use their own tools and nothing else (review, 19 Nov 2026).

Deep Agents adds a built-in tool suite to every agent it builds: a ``task`` tool that starts a general-purpose
sub-agent with the agent's own tools, and file tools (``ls``, ``read_file``, ``write_file``, ``edit_file``, ``glob``,
``grep``, ``delete``). ``task`` bypasses the team limit, the per-agent cost limits, the Admin switches and the agent
tree the person sees; the file tools are a scratch store nobody governs. Both are outside the gateway.

This middleware keeps exactly the agent's own tools: the model is offered only those, and a call of any other name is
answered with a refusal instead of running. Both are needed: the model proxy parses tool calls from text, so a model
can name a tool it was never offered.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage


def _name(tool: Any) -> str:
    if isinstance(tool, dict):
        return str(tool.get("name") or (tool.get("function") or {}).get("name") or "")
    return str(getattr(tool, "name", "") or "")


class OnlyTheseTools(AgentMiddleware):
    """Offer and run only the named tools."""

    def __init__(self, names: Iterable[str]) -> None:
        super().__init__()
        self.names = frozenset(names)

    def wrap_model_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        return handler(request.override(tools=[t for t in (request.tools or []) if _name(t) in self.names]))

    async def awrap_model_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        return await handler(request.override(tools=[t for t in (request.tools or []) if _name(t) in self.names]))

    def _refusal(self, request: Any) -> ToolMessage | None:
        call = request.tool_call
        name = str(call.get("name") or "")
        if name in self.names:
            return None
        return ToolMessage(content=f"The tool {name} is not available here; use only your own tools.",
                           tool_call_id=str(call.get("id") or ""), name=name, status="error")

    def wrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        return self._refusal(request) or handler(request)

    async def awrap_tool_call(self, request: Any, handler: Callable[[Any], Any]) -> Any:
        return self._refusal(request) or await handler(request)
