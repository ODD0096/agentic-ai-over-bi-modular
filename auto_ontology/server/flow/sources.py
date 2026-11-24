"""The records the Flow Explorer reads, one function per owner, every query filtered by the caller's organisation.

``Reader`` is the seam the tests replace. Each method returns plain rows and never raises for a missing store: an
unreachable or not-yet-created table is reported as unavailable (``Unavailable``) so the graph can say which adapter
is missing instead of drawing an empty success. No row contents (amounts, prompts, SQL text, passages) are read
beyond the identifiers, statuses, counts, hashes and times the graph shows.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


class Unavailable(RuntimeError):
    """An adapter's store cannot be read now (not migrated, unreachable)."""


def _platform() -> Any:
    import psycopg  # noqa: PLC0415
    from psycopg.rows import dict_row  # noqa: PLC0415

    from auto_ontology.server import tenancy  # noqa: PLC0415

    return psycopg.connect(
        tenancy._dsn(tenancy.DB), row_factory=dict_row, connect_timeout=5
    )  # noqa: SLF001


def _harness() -> Any:
    from auto_ontology.harness.rag import store  # noqa: PLC0415

    return store


def _hrows(query: Any, args: Any, *, one: bool = False) -> Any:
    """Rows as dicts from the harness store, on a cursor of their own (a pooled connection keeps its row factory)."""
    from psycopg.rows import dict_row  # noqa: PLC0415

    store = _harness()
    with store.connect() as c, c.cursor(row_factory=dict_row) as cur:
        cur.execute(query, args)
        return cur.fetchone() if one else cur.fetchall()


class Reader:
    """The production reads."""

    # ------------------------------------------------------------------ business ETL (data_pipeline_run)

    def pipeline_runs(self, tenant_id: str, limit: int = 400) -> list[dict[str, Any]]:
        try:
            with _platform() as c:
                return c.execute(
                    "SELECT run_id, pipeline, pipeline_version, batch_id, status, watermark_from, watermark_to, "
                    "source_checksum, counts, checks, candidate_hash, warehouse_hash, provenance_tier, started_at, "
                    "ended_at FROM data_pipeline_run WHERE tenant_id=%s ORDER BY started_at DESC LIMIT %s",
                    (tenant_id, limit),
                ).fetchall()
        except Exception as exc:  # noqa: BLE001
            if "data_pipeline_run" in str(exc) and "does not exist" in str(exc):
                return []  # no run has ever been recorded: an honest empty history
            raise Unavailable("data_pipeline_run") from exc

    # ------------------------------------------------------------------ catalogue classification (Admin → Sensitive data)

    def sensitive_tables(self, database: str) -> set[str]:
        """schema.table of the database's tables tagged PII on the table or on one of its columns."""
        from auto_ontology.server.packs import tenantdb  # noqa: PLC0415

        import psycopg  # noqa: PLC0415

        try:
            with psycopg.connect(tenantdb._catalog_dsn(), connect_timeout=5) as c:  # noqa: SLF001
                rows = c.execute(
                    """SELECT DISTINCT lower(s.name) || '.' || lower(t.name)
                       FROM tag g JOIN tag_target tt ON tt.tag_id = g.id
                       LEFT JOIN catalog_column col ON col.id = tt.column_id
                       JOIN catalog_table t ON t.id = coalesce(tt.table_id, col.table_id)
                       JOIN catalog_schema s ON s.id = t.schema_id
                       JOIN catalog_database d ON d.id = s.database_id
                       WHERE lower(trim(g.name)) = 'pii' AND d.name = %s""",
                    (database,),
                ).fetchall()
            return {r[0] for r in rows}
        except Exception as exc:  # noqa: BLE001
            raise Unavailable("catalog classification") from exc

    # ------------------------------------------------------------------ the Chief of Staff's runs

    def agent_runs(
        self, tenant_id: str, *, agent_id: str | None, limit: int, before: str | None
    ) -> list[dict[str, Any]]:
        """The organisation's Chief of Staff runs (newest first), with the agents the registry recorded in each. The
        person's message is never read."""
        store = _harness()
        where = ["r.tenant_id = %s"]
        args: list[Any] = [tenant_id]
        if before:  # the cursor: the start time of the last run of the previous page
            where.append("r.created_at < %s::timestamptz")
            args.append(before)
        try:
            store.ensure_ledger()
            rows = _hrows(
                store.sql.SQL(
                    "SELECT r.thread_id, r.user_id, r.status, r.created_at, r.updated_at FROM {} r WHERE "
                    + " AND ".join(where)
                    + " ORDER BY r.created_at DESC LIMIT %s"
                ).format(store.q("sidekick_run")),
                [*args, limit * 4 if agent_id else limit],
            )
        except Exception as exc:  # noqa: BLE001
            raise Unavailable("sidekick_run") from exc
        if not rows:
            return []
        calls = self.model_calls(tenant_id, [r["thread_id"] for r in rows])
        out = []
        for r in rows:
            agents = sorted({m["agent_id"] for m in calls.get(r["thread_id"], [])})
            if agent_id and agent_id not in agents:
                continue
            out.append({**r, "agents": agents})
        return out[:limit]

    def agent_run(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        store = _harness()
        try:
            store.ensure_ledger()
            return _hrows(
                store.sql.SQL(
                    "SELECT thread_id, user_id, conversation_id, status, created_at, updated_at FROM {} "
                    "WHERE thread_id=%s AND tenant_id=%s"
                ).format(store.q("sidekick_run")),
                (thread_id, tenant_id),
                one=True,
            )
        except Exception as exc:  # noqa: BLE001
            raise Unavailable("sidekick_run") from exc

    def model_calls(
        self, tenant_id: str, thread_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        """ai_agent_run rows of these runs (the registry's record of each agent's model invocation)."""
        if not thread_ids:
            return {}
        try:
            with _platform() as c:
                rows = c.execute(
                    "SELECT id, agent_id, subject_id, model, input_tokens, output_tokens, estimated, failed, "
                    "duration_ms, started_at, prompt_bundle_hash FROM ai_agent_run WHERE tenant_id=%s AND "
                    "subject_type='chief_of_staff_run' AND subject_id = ANY(%s) ORDER BY started_at, id",
                    (tenant_id, thread_ids),
                ).fetchall()
        except Exception as exc:  # noqa: BLE001
            raise Unavailable("ai_agent_run") from exc
        out: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(r["subject_id"], []).append(r)
        return out

    def tool_calls(self, tenant_id: str, thread_id: str) -> list[dict[str, Any]]:
        """The capability-ledger rows linked to this run at execution (sidekick.trace), oldest first."""
        from auto_ontology.harness.sidekick import trace  # noqa: PLC0415

        store = _harness()
        try:
            trace.ensure()
            return _hrows(
                store.sql.SQL(
                    "SELECT l.agent, l.linked_at, c.execution_id, c.capability_id, c.status, c.policy_reason, "
                    "c.evidence_refs, c.observed_resources, c.duration_ms, c.created_at "
                    "FROM {} l JOIN {} c ON c.execution_id = l.execution_id AND c.tenant_id = l.tenant_id "
                    "WHERE l.tenant_id=%s AND l.thread_id=%s ORDER BY c.created_at, c.execution_id"
                ).format(store.q(trace.TABLE), store.q("capability_call")),
                (tenant_id, thread_id),
            )
        except Exception as exc:  # noqa: BLE001
            raise Unavailable("capability_call") from exc

    def tool_calls_for(
        self, tenant_id: str, thread_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        """The linked ledger rows of several runs in one query, by run."""
        from auto_ontology.harness.sidekick import trace  # noqa: PLC0415

        if not thread_ids:
            return {}
        store = _harness()
        try:
            trace.ensure()
            rows = _hrows(
                store.sql.SQL(
                    "SELECT l.thread_id, l.agent, c.execution_id, c.capability_id, c.status, c.observed_resources, "
                    "c.created_at FROM {} l JOIN {} c ON c.execution_id = l.execution_id AND c.tenant_id = l.tenant_id "
                    "WHERE l.tenant_id=%s AND l.thread_id = ANY(%s) ORDER BY c.created_at, c.execution_id"
                ).format(store.q(trace.TABLE), store.q("capability_call")),
                (tenant_id, thread_ids),
            )
        except Exception as exc:  # noqa: BLE001
            raise Unavailable("capability_call") from exc
        out: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(r["thread_id"], []).append(r)
        return out

    def recorded_steps(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        """The team picture the chat saved with the answer (sidekick_message.info), for runs from before the ledger
        link: which agents worked and which tools their steps named. Only tool names and statuses are used."""
        store = _harness()
        try:
            row = _hrows(
                store.sql.SQL(
                    "SELECT m.info, m.created_at FROM {} m JOIN {} r ON r.conversation_id = m.conversation_id "
                    "AND r.user_id = m.user_id WHERE r.thread_id=%s AND r.tenant_id=%s AND m.info->>'thread_id'=%s "
                    "ORDER BY m.created_at DESC LIMIT 1"
                ).format(store.q("sidekick_message"), store.q("sidekick_run")),
                (thread_id, tenant_id, thread_id),
                one=True,
            )
        except Exception:  # noqa: BLE001 — the saved picture is optional
            return None
        return row

    # ------------------------------------------------------------------ predictions

    def prediction_models(self, tenant_id: str) -> list[dict[str, Any]]:
        try:
            with _platform() as c:
                return c.execute(
                    """SELECT s.id AS spec_id, s.name, s.status AS spec_status, s.config->'target' AS target,
                              s.config->'drivers' AS drivers, d.model_version_id, d.status AS deployment_status,
                              d.at AS deployed_at, mv.version_label, mv.engine, mv.mlflow_run_id, mv.status AS mv_status,
                              mv.evidence->'data_version' AS data_version,
                              s.config->>'horizon_months' AS horizon,
                              (SELECT max(v.id) FROM pi_model_version v WHERE v.spec_id = s.id AND v.tenant_id = s.tenant_id
                                 AND NOT v.is_baseline) AS latest_version_id
                       FROM pi_spec s
                       LEFT JOIN pi_deployment d ON d.spec_id = s.id AND d.tenant_id = s.tenant_id
                            AND d.ended_at IS NULL AND d.status = 'active'
                       LEFT JOIN pi_model_version mv ON mv.id = d.model_version_id AND mv.tenant_id = s.tenant_id
                       WHERE s.tenant_id = %s ORDER BY s.id""",
                    (tenant_id,),
                ).fetchall()
        except Exception as exc:  # noqa: BLE001
            if "does not exist" in str(exc):
                return []
            raise Unavailable("pi_spec") from exc

    def prediction_roles(self, tenant_id: str, user_id: str) -> bool:
        from auto_ontology.server.predict import governance  # noqa: PLC0415

        try:
            return bool(governance.roles_of(tenant_id, user_id))
        except Exception:  # noqa: BLE001 — unknown: the redacted view
            return False

    def people(self, tenant_id: str) -> dict[str, Any]:
        try:
            from auto_ontology.server.work.items import people  # noqa: PLC0415

            return people(tenant_id)
        except Exception:  # noqa: BLE001
            return {}
