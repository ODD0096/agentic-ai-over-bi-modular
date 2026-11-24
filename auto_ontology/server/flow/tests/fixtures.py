"""A recorded world for two organisations, as plain rows: what the production ``Reader`` would return.

The two organisations deliberately share run ids, thread ids and execution ids, so a test can prove that nothing of
one is reachable from the other. No row here claims to be a live observation; tests only.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest

from auto_ontology.server.flow import build
from auto_ontology.server.flow.sources import Unavailable

T0 = datetime(2026, 11, 12, 19, 40, tzinfo=timezone.utc)
QARNET = SimpleNamespace(
    tenant_id="qarnet_energy_group",
    display_name="Qarnet",
    catalog_database="qarnet_energy_group",
    modules=(),
)
CEDAR = SimpleNamespace(
    tenant_id="cedarline_group",
    display_name="Cedarline",
    catalog_database="cedarline_group",
    modules=(),
)

GL_CHECKS_OK = {
    "unmapped_codes": [],
    "equivalent_to_warehouse": {
        "ok": True,
        "candidate_hash": "sha256:c5f5",
        "warehouse_hash": "sha256:c5f5",
    },
    "unique_source_record_id": True,
    "source_to_candidate_count": {"ok": True, "source": 1298, "candidate": 1298},
    "source_to_candidate_amount": {
        "ok": True,
        "candidate": "1.00",
        "batch_source": "1.00",
    },
    "FIN-DQ-03_balanced_documents": {"unbalanced": []},
}


def gl_run(
    run_id: str,
    status: str,
    at: datetime,
    checks: dict[str, Any] | None = None,
    batch: str | None = "batch-ff71",
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "pipeline": build.GL_PIPELINE,
        "pipeline_version": "1",
        "batch_id": batch,
        "status": status,
        "watermark_from": None,
        "watermark_to": at,
        "source_checksum": "sha256:aa",
        "counts": {
            "lines": 1408,
            "documents": 110,
            "silver_lines": 1298,
            "candidate_rows": 1298,
        },
        "checks": checks if checks is not None else {},
        "candidate_hash": "sha256:c5f5",
        "warehouse_hash": "sha256:c5f5",
        "provenance_tier": "DERIVED_VALIDATED",
        "started_at": at,
        "ended_at": at + timedelta(seconds=5),
    }


def feed_run(
    run_id: str, pipeline: str, table: str, rows: int, at: datetime, ok: bool = True
) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "pipeline": pipeline,
        "pipeline_version": "1",
        "batch_id": "batch-7de8",
        "status": "SUCCEEDED",
        "watermark_from": None,
        "watermark_to": at,
        "source_checksum": "sha256:bb",
        "counts": {table: rows},
        "checks": {
            table: {
                "source_to_warehouse_count": {
                    "ok": ok,
                    "source": rows,
                    "warehouse": rows,
                },
                "no_negative_measures": {"ok": True},
            }
        },
        "candidate_hash": None,
        "warehouse_hash": None,
        "provenance_tier": "SYNTHETIC_MARKET_LINKED",
        "started_at": at,
        "ended_at": at,
    }


class FakeReader:
    """Rows per organisation; every method filters by the organisation it is given, as the SQL does."""

    def __init__(self) -> None:
        self.runs: dict[str, list[dict[str, Any]]] = {
            QARNET.tenant_id: [
                gl_run("run-1", "SUCCEEDED", T0, GL_CHECKS_OK),
                gl_run(
                    "run-2",
                    "NO_CHANGE",
                    T0 + timedelta(seconds=6),
                    {"note": "no change"},
                    None,
                ),
                feed_run(
                    "run-3",
                    "feed.qarnet_trading",
                    "lifting_daily",
                    270,
                    T0 + timedelta(days=1),
                ),
            ],
            CEDAR.tenant_id: [
                gl_run("run-1", "SUCCEEDED", T0, GL_CHECKS_OK)
            ],  # same run id, other organisation
        }
        self.sensitive: dict[str, set[str]] = {}
        self.sidekick: dict[str, list[dict[str, Any]]] = {
            QARNET.tenant_id: [],
            CEDAR.tenant_id: [],
        }
        self.model: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.tools: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.steps: dict[tuple[str, str], dict[str, Any]] = {}
        self.specs: dict[str, list[dict[str, Any]]] = {}
        self.roles: set[tuple[str, str]] = set()
        self.unavailable: set[str] = set()

    def pipeline_runs(self, tenant_id: str, limit: int = 400) -> list[dict[str, Any]]:
        if "pipelines" in self.unavailable:
            raise Unavailable("data_pipeline_run")
        return list(self.runs.get(tenant_id, []))

    def sensitive_tables(self, database: str) -> set[str]:
        if "classification" in self.unavailable:
            raise Unavailable("catalog classification")
        return set(self.sensitive.get(database, set()))

    def agent_runs(
        self, tenant_id: str, *, agent_id: str | None, limit: int, before: str | None
    ) -> list[dict]:
        rows = []
        for r in self.sidekick.get(tenant_id, []):
            agents = sorted(
                {m["agent_id"] for m in self.model.get((tenant_id, r["thread_id"]), [])}
            )
            if agent_id and agent_id not in agents:
                continue
            rows.append({**r, "agents": agents})
        return rows[:limit]

    def agent_run(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        return next(
            (
                r
                for r in self.sidekick.get(tenant_id, [])
                if r["thread_id"] == thread_id
            ),
            None,
        )

    def model_calls(
        self, tenant_id: str, thread_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        return {
            t: self.model[(tenant_id, t)]
            for t in thread_ids
            if (tenant_id, t) in self.model
        }

    def tool_calls(self, tenant_id: str, thread_id: str) -> list[dict[str, Any]]:
        return list(self.tools.get((tenant_id, thread_id), []))

    def tool_calls_for(
        self, tenant_id: str, thread_ids: list[str]
    ) -> dict[str, list[dict[str, Any]]]:
        return {
            t: self.tool_calls(tenant_id, t)
            for t in thread_ids
            if self.tool_calls(tenant_id, t)
        }

    def recorded_steps(self, tenant_id: str, thread_id: str) -> dict[str, Any] | None:
        return self.steps.get((tenant_id, thread_id))

    def prediction_models(self, tenant_id: str) -> list[dict[str, Any]]:
        return list(self.specs.get(tenant_id, []))

    def prediction_roles(self, tenant_id: str, user_id: str) -> bool:
        return (tenant_id, user_id) in self.roles

    def people(self, tenant_id: str) -> dict[str, Any]:
        return {}


class OfflineRegistry:
    """The metric registry with nothing in force (as for Qarnet, whose budgeting module is not switched on)."""

    store_state = "ok"
    versions: dict[str, Any] = {}

    def in_force(self) -> dict[str, Any]:
        return {}


@pytest.fixture
def reader(monkeypatch: pytest.MonkeyPatch) -> FakeReader:
    from auto_ontology.server.metrics import registry

    monkeypatch.setattr(registry, "for_tenant", lambda tenant: OfflineRegistry())
    monkeypatch.setattr(build.Ctx, "settings", lambda self: {})
    return FakeReader()


def ctx(
    tenant: Any, r: FakeReader, user: str = "u-admin", cutoff: str | None = None
) -> build.Ctx:
    return build.Ctx(tenant=tenant, user_id=user, reader=r, cutoff=cutoff)  # type: ignore[arg-type]


def sidekick_run(
    thread: str, status: str = "answered", at: datetime = T0
) -> dict[str, Any]:
    return {
        "thread_id": thread,
        "user_id": "u-1",
        "conversation_id": "c-1",
        "status": status,
        "created_at": at,
        "updated_at": at + timedelta(seconds=40),
    }


def model_call(i: int, agent: str, at: datetime) -> dict[str, Any]:
    return {
        "id": i,
        "agent_id": agent,
        "subject_id": "",
        "model": "sonnet-cli",
        "input_tokens": 10,
        "output_tokens": 5,
        "estimated": True,
        "failed": False,
        "duration_ms": 900,
        "started_at": at,
        "prompt_bundle_hash": None,
    }


def tool_call(
    exec_id: str,
    agent: str,
    cap: str,
    status: str,
    at: datetime,
    observed: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    return {
        "agent": agent,
        "linked_at": at,
        "execution_id": exec_id,
        "capability_id": cap,
        "status": status,
        "policy_reason": "authority read allowed",
        "evidence_refs": [{"kind": "query_result", "ref": "sql:abc"}],
        "observed_resources": observed,
        "duration_ms": 30,
        "created_at": at,
    }
