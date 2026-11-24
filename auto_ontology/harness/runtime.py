"""The process-wide gateway with the slice-1 capabilities, the database call log and the shared state (spec 2.1)."""

from __future__ import annotations

import logging
import os
import threading
import time

from auto_ontology.harness.capabilities import register_all
from auto_ontology.harness.gateway import Gateway
from auto_ontology.harness.rag.store import record_call
from auto_ontology.harness.state import GatewayState, PostgresState

logger = logging.getLogger(__name__)

_gateway: Gateway | None = None


def org_allows(tenant_id: str, capability_id: str) -> bool:
    """Admin → Tools: whether the organisation allows the capability (``org_tool_setting``, tool ``cap:<id>``)."""
    from auto_ontology.server.packs import library  # noqa: PLC0415

    return bool(library.tool_setting(tenant_id, f"cap:{capability_id}")["enabled"])


_lock = threading.Lock()

# calls of data.sql_read per chat turn: the chat agent's own queries, probes and type retries all count (spec 2.1)
CALLS_PER_CHAT_TURN = int(os.environ.get("FRONTIER_HARNESS_CALLS_PER_TURN", "24"))


def _state() -> GatewayState | None:
    """The shared state in Postgres; ``None`` (one process only) when the harness store cannot be reached."""
    try:
        return PostgresState()
    except Exception:  # noqa: BLE001 — logged; the gateway still enforces every rule, per process
        logger.warning("harness state store unavailable: turns and slots are per process", exc_info=True)
        return None


def shared_state() -> bool:
    """Whether turns and slots live in Postgres, so the chat worker subprocess sees the turn the chat route opened."""
    return isinstance(gateway()._state, PostgresState)  # noqa: SLF001


# a process that started while the harness store was down retries it this often, instead of staying on per-process
# state for its whole life (review, 19 Nov 2026): chat SQL needs the shared state and is refused without it
STATE_RETRY_S = 30.0
_state_retry_at = 0.0


def _retry_shared_state(gw: Gateway) -> None:
    global _state_retry_at
    if isinstance(gw._state, PostgresState) or time.monotonic() < _state_retry_at:  # noqa: SLF001
        return
    with _lock:
        if isinstance(gw._state, PostgresState) or time.monotonic() < _state_retry_at:  # noqa: SLF001
            return
        _state_retry_at = time.monotonic() + STATE_RETRY_S
        state = _state()
        if state is not None:
            gw._state = state  # noqa: SLF001
            logger.info("harness state store reachable again: turns and slots are shared")


def gateway() -> Gateway:
    global _gateway
    if _gateway is not None:
        _retry_shared_state(_gateway)
    if _gateway is None:
        with _lock:
            if _gateway is None:
                _gateway = register_all(
                    Gateway(
                        max_concurrent_per_tenant=4,
                        recorder=record_call,
                        org_switch=org_allows,
                        max_calls_per_turn=CALLS_PER_CHAT_TURN,
                        # report.deck asks for a deck (owner, 19 Nov 2026): the only propose capability; it never
                        # changes a figure, and its idempotency key keeps a repeated call from making a second deck
                        allow_propose=True,
                        state=_state(),
                    )
                )
    return _gateway
