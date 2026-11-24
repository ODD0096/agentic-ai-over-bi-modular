"""Which run and which agent made each gateway call (Flow Explorer, Agent View).

The capability ledger (``capability_call``) records every call with its trace and turn, but not the Chief of Staff run
or the team member that made it: the members share the lead's turn. ``ToolKit.call`` therefore writes one link row per
executed call — run (thread id), the ledger's execution id, the agent — *after* the gateway answered, from the code
path that made the call. Nothing here is inferred from text or time windows; a call without a link row (every run
before this table existed) is reported as not linked, never matched afterwards.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

TABLE = "sidekick_tool_call"
DDL = """
CREATE TABLE IF NOT EXISTS {s}.sidekick_tool_call (
    tenant_id text NOT NULL,
    thread_id text NOT NULL,
    execution_id text NOT NULL,
    agent text NOT NULL,
    capability_id text NOT NULL,
    status text NOT NULL,
    linked_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, execution_id)
);
CREATE INDEX IF NOT EXISTS sidekick_tool_call_run ON {s}.sidekick_tool_call (tenant_id, thread_id, linked_at);
"""


def ensure() -> Any:
    from auto_ontology.harness.rag import store  # noqa: PLC0415

    store.ensure_ledger()
    key = (store.schema_name(), TABLE)
    if key not in store._ready:  # noqa: SLF001
        store._run_ddl(DDL)  # noqa: SLF001
        store._ready.add(key)  # noqa: SLF001
    return store


def link(tenant_id: str, thread_id: str, agent: str, result: Any) -> None:
    """Record that ``agent`` in run ``thread_id`` made the call ``result`` (a CapabilityResult). Idempotent on the
    execution id; never raises — losing a link only makes that call 'not linked' in the explorer."""
    if not (tenant_id and thread_id and getattr(result, "execution_id", None)):
        return
    try:
        store = ensure()
        with store.connect(autocommit=True) as c:
            c.execute(
                store.sql.SQL(
                    "INSERT INTO {} (tenant_id, thread_id, execution_id, agent, capability_id, status) "
                    "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (tenant_id, execution_id) DO NOTHING"
                ).format(store.q(TABLE)),
                (
                    tenant_id,
                    thread_id,
                    result.execution_id,
                    agent,
                    result.capability_id,
                    result.status,
                ),
            )
    except Exception:  # noqa: BLE001
        logger.warning(
            "sidekick trace: call %s not linked",
            getattr(result, "execution_id", "?"),
            exc_info=True,
        )
