"""A thread pool whose tasks run in the submitter's context.

``concurrent.futures.ThreadPoolExecutor`` runs tasks without the caller's context variables, so a model call made in a
worker thread loses the organisation and the agent that ``ai_budget.for_tenant`` set: it is counted as
``unattributed`` (and refused once that budget is spent) and its run is not shown under the agent that made it. Use
this pool wherever a worker thread may call a model.
"""

from __future__ import annotations

import contextvars
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable


class ContextThreadPoolExecutor(ThreadPoolExecutor):
    """``ThreadPoolExecutor`` that runs every task in a copy of the submitting thread's context (``map`` too)."""

    def submit(self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> Future:
        return super().submit(contextvars.copy_context().run, fn, *args, **kwargs)
