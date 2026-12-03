"""The Work platform's store (spec: docs/work/HUMAN_COCKPIT_AGENTIC_WORK_SPEC.md §5; decisions: docs/work/ADR-WORK.md).

Lives in ``platform_store`` next to the tenants and the prediction tables, created at run time with additive
``IF NOT EXISTS`` DDL like every other run-time store (ADR-WORK-002). Every tenant-owned row carries ``tenant_id``, and
the references between Work rows are composite ``(tenant_id, id)`` foreign keys, so a row can never point at another
organisation's row, whatever the code above does.

Append-only, refused by a trigger (ADR-WORK-009): ``work_event`` (the audit ledger, hash-chained per tenant),
``decision_record``, ``decision_evidence_manifest``, ``evidence_validation_receipt``, ``process_template_version``
and the Morning brief prompt versions (``work_brief_prompt``).
The legacy ``agent_task`` / ``automation_task`` tables (database ``ecl_narrator``) are only read, by
:mod:`auto_ontology.server.work.adapters`.
"""

from __future__ import annotations

import hashlib
import json
import threading
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from auto_ontology.server import tenancy

_ready = False
_lock = threading.Lock()


def _seq(name: str) -> str:
    return f"CREATE SEQUENCE IF NOT EXISTS {name};"


SCHEMA = (
    "".join(_seq(s) for s in ("work_item_seq", "work_project_seq", "process_template_seq", "process_version_seq",
                              "process_instance_seq", "process_step_seq", "agent_run_seq", "decision_package_seq",
                              "decision_option_seq", "decision_record_seq", "evidence_seq", "claim_seq", "receipt_seq",
                              "manifest_seq", "document_ref_seq", "gate_review_request_seq", "gate_review_seq",
                              "gate_resolution_seq"))
    + """
CREATE TABLE IF NOT EXISTS work_role (
    tenant_id text NOT NULL, user_id text NOT NULL, role text NOT NULL,
    assigned_by text NOT NULL, assigned_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, user_id, role)
);
CREATE TABLE IF NOT EXISTS work_project (
    id text PRIMARY KEY DEFAULT ('pr-' || lpad(nextval('work_project_seq')::text, 5, '0')),
    tenant_id text NOT NULL, name text NOT NULL, description text NOT NULL DEFAULT '',
    owner_id text NOT NULL, module_refs text[] NOT NULL DEFAULT '{}', status text NOT NULL DEFAULT 'active',
    planned_end_at timestamptz, created_by text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS process_template (
    id text PRIMARY KEY DEFAULT ('pt-' || lpad(nextval('process_template_seq')::text, 5, '0')),
    tenant_id text NOT NULL, code text NOT NULL, module_id text NOT NULL, name text NOT NULL,
    status text NOT NULL DEFAULT 'draft',
    draft jsonb NOT NULL, draft_rev int NOT NULL DEFAULT 1,
    latest_version_id text, origin text NOT NULL DEFAULT 'tenant',
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, code)
);
CREATE TABLE IF NOT EXISTS process_template_version (
    id text PRIMARY KEY DEFAULT ('ptv-' || lpad(nextval('process_version_seq')::text, 5, '0')),
    tenant_id text NOT NULL, template_id text NOT NULL, version int NOT NULL,
    definition jsonb NOT NULL, hash text NOT NULL, validation_report jsonb NOT NULL,
    publisher_id text NOT NULL, reason text NOT NULL, published_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, template_id, version),
    FOREIGN KEY (tenant_id, template_id) REFERENCES process_template (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS process_instance (
    id text PRIMARY KEY DEFAULT ('pc-' || lpad(nextval('process_instance_seq')::text, 5, '0')),
    tenant_id text NOT NULL, template_version_id text NOT NULL, project_id text,
    title text NOT NULL, status text NOT NULL DEFAULT 'running', setup jsonb NOT NULL DEFAULT '{}',
    started_by text NOT NULL, started_at timestamptz NOT NULL DEFAULT now(), due_at timestamptz,
    completed_at timestamptz, version int NOT NULL DEFAULT 1,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, template_version_id) REFERENCES process_template_version (tenant_id, id),
    FOREIGN KEY (tenant_id, project_id) REFERENCES work_project (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS process_step_instance (
    id text PRIMARY KEY DEFAULT ('st-' || lpad(nextval('process_step_seq')::text, 6, '0')),
    tenant_id text NOT NULL, process_id text NOT NULL, step_key text NOT NULL, step_type text NOT NULL,
    iteration int NOT NULL DEFAULT 1, status text NOT NULL DEFAULT 'active', attempt int NOT NULL DEFAULT 0,
    inputs jsonb NOT NULL DEFAULT '{}', outputs jsonb NOT NULL DEFAULT '{}', route_taken text, error text,
    due_at timestamptz, started_at timestamptz NOT NULL DEFAULT now(), completed_at timestamptz,
    version int NOT NULL DEFAULT 1,
    UNIQUE (tenant_id, id), UNIQUE (process_id, step_key, iteration),
    FOREIGN KEY (tenant_id, process_id) REFERENCES process_instance (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS work_item (
    id text PRIMARY KEY DEFAULT ('wi-' || lpad(nextval('work_item_seq')::text, 6, '0')),
    tenant_id text NOT NULL, type text NOT NULL DEFAULT 'task', title text NOT NULL,
    description text NOT NULL DEFAULT '', module_id text, project_id text, process_id text, step_instance_id text,
    state text NOT NULL DEFAULT 'READY', priority int NOT NULL DEFAULT 0,
    human_owner_id text, assignee_role text, created_by text NOT NULL,
    due_at timestamptz, readiness text NOT NULL DEFAULT 'none', impact jsonb NOT NULL DEFAULT '{}',
    labels text[] NOT NULL DEFAULT '{}', blocked_reason text, snoozed_until timestamptz,
    source_system text NOT NULL DEFAULT 'frontier', source_id text NOT NULL,
    version int NOT NULL DEFAULT 1,
    created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
    completed_at timestamptz,
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, source_system, source_id),
    FOREIGN KEY (tenant_id, project_id) REFERENCES work_project (tenant_id, id),
    FOREIGN KEY (tenant_id, process_id) REFERENCES process_instance (tenant_id, id),
    FOREIGN KEY (tenant_id, step_instance_id) REFERENCES process_step_instance (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS work_item_owner ON work_item (tenant_id, human_owner_id, state);
CREATE INDEX IF NOT EXISTS work_item_role ON work_item (tenant_id, assignee_role, state);
CREATE INDEX IF NOT EXISTS work_item_process ON work_item (tenant_id, process_id);
CREATE TABLE IF NOT EXISTS work_assignment (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, work_item_id text NOT NULL,
    actor_type text NOT NULL, actor_id text NOT NULL, responsibility text NOT NULL,
    assigned_by text NOT NULL, assigned_at timestamptz NOT NULL DEFAULT now(), revoked_at timestamptz,
    delegation_reason text,
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES work_item (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS work_assignment_item ON work_assignment (tenant_id, work_item_id);
CREATE INDEX IF NOT EXISTS work_assignment_actor ON work_assignment (tenant_id, actor_id) WHERE revoked_at IS NULL;
CREATE TABLE IF NOT EXISTS work_comment (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, work_item_id text NOT NULL, author_id text NOT NULL,
    body text NOT NULL, mentions text[] NOT NULL DEFAULT '{}', created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES work_item (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS agent_work_run (
    id text PRIMARY KEY DEFAULT ('ar-' || lpad(nextval('agent_run_seq')::text, 6, '0')),
    tenant_id text NOT NULL, work_item_id text NOT NULL, agent_id text NOT NULL, run_state text NOT NULL DEFAULT 'QUEUED',
    trigger text NOT NULL, mode text NOT NULL DEFAULT 'AUTO_PREPARE', tool_policy_version text NOT NULL,
    requested_by text NOT NULL, on_behalf_of text, attempt int NOT NULL DEFAULT 1, source_hash text,
    steps jsonb NOT NULL DEFAULT '[]', result_ref text, error text, model text,
    created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz, ended_at timestamptz,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES work_item (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS agent_work_run_item ON agent_work_run (tenant_id, work_item_id, created_at DESC);
CREATE INDEX IF NOT EXISTS agent_work_run_queue ON agent_work_run (run_state, created_at);
CREATE TABLE IF NOT EXISTS decision_package (
    id text PRIMARY KEY DEFAULT ('dp-' || lpad(nextval('decision_package_seq')::text, 6, '0')),
    tenant_id text NOT NULL, work_item_id text NOT NULL, status text NOT NULL,
    summary text NOT NULL DEFAULT '', recommendation text, unknowns jsonb NOT NULL DEFAULT '[]',
    source_hash text NOT NULL, created_by_run_id text, model text,
    created_at timestamptz NOT NULL DEFAULT now(), verified_at timestamptz, expires_at timestamptz,
    superseded_at timestamptz,
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES work_item (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS decision_package_item ON decision_package (tenant_id, work_item_id, created_at DESC);
CREATE TABLE IF NOT EXISTS evidence_reference (
    id text PRIMARY KEY DEFAULT ('ev-' || lpad(nextval('evidence_seq')::text, 6, '0')),
    tenant_id text NOT NULL, subject_type text NOT NULL, subject_id text NOT NULL,
    source_type text NOT NULL, source_system text NOT NULL, source_id text NOT NULL, source_version text,
    locator text NOT NULL, statement text NOT NULL DEFAULT '', business_scope jsonb NOT NULL DEFAULT '{}',
    method jsonb NOT NULL DEFAULT '{}', acl_ref text, content_hash text NOT NULL, as_of text,
    verification_state text NOT NULL DEFAULT 'PENDING', classification text NOT NULL DEFAULT 'internal',
    authority text NOT NULL DEFAULT 'governed', checked_at timestamptz, created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS evidence_subject ON evidence_reference (tenant_id, subject_type, subject_id);
CREATE TABLE IF NOT EXISTS evidence_claim (
    id text PRIMARY KEY DEFAULT ('cl-' || lpad(nextval('claim_seq')::text, 6, '0')),
    tenant_id text NOT NULL, package_id text NOT NULL, statement text NOT NULL, kind text NOT NULL DEFAULT 'fact',
    verification_state text NOT NULL, detail text NOT NULL DEFAULT '', ordinal int NOT NULL DEFAULT 0,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, package_id) REFERENCES decision_package (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS evidence_claim_link (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, claim_id text NOT NULL, evidence_ref_id text NOT NULL,
    relation text NOT NULL DEFAULT 'supports', location text NOT NULL DEFAULT '', verification_state text NOT NULL,
    verified_at timestamptz, validator_ref text,
    FOREIGN KEY (tenant_id, claim_id) REFERENCES evidence_claim (tenant_id, id),
    FOREIGN KEY (tenant_id, evidence_ref_id) REFERENCES evidence_reference (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS decision_option (
    id text PRIMARY KEY DEFAULT ('do-' || lpad(nextval('decision_option_seq')::text, 6, '0')),
    tenant_id text NOT NULL, package_id text NOT NULL, option_key text NOT NULL, title text NOT NULL,
    recommendation text NOT NULL DEFAULT '', pros jsonb NOT NULL DEFAULT '[]', cons jsonb NOT NULL DEFAULT '[]',
    impact text NOT NULL DEFAULT '', required_checks jsonb NOT NULL DEFAULT '[]', route_key text,
    next_step text, rank int NOT NULL DEFAULT 0, claim_ids text[] NOT NULL DEFAULT '{}',
    evidence_refs text[] NOT NULL DEFAULT '{}', origin text NOT NULL DEFAULT 'agent',
    status text NOT NULL DEFAULT 'PROPOSED', status_reason text, created_by text,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id),
    FOREIGN KEY (tenant_id, package_id) REFERENCES decision_package (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS decision_record (
    id text PRIMARY KEY DEFAULT ('dr-' || lpad(nextval('decision_record_seq')::text, 6, '0')),
    tenant_id text NOT NULL, work_item_id text NOT NULL, decision_package_id text, option_id text,
    option_key text NOT NULL, route_key text, actor_id text NOT NULL, actor_roles text[] NOT NULL DEFAULT '{}',
    rationale text NOT NULL, prior_state text NOT NULL, outcome_state text NOT NULL,
    item_version int NOT NULL, process_id text, step_instance_id text, template_version_id text,
    source_hash text, policy_version text NOT NULL, idempotency_key text NOT NULL,
    decided_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES work_item (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS decision_evidence_manifest (
    id text PRIMARY KEY DEFAULT ('mf-' || lpad(nextval('manifest_seq')::text, 6, '0')),
    tenant_id text NOT NULL, decision_record_id text NOT NULL, manifest jsonb NOT NULL, manifest_hash text NOT NULL,
    source_versions_hash text NOT NULL, retention_class text NOT NULL DEFAULT 'finance_decision',
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, decision_record_id),
    FOREIGN KEY (tenant_id, decision_record_id) REFERENCES decision_record (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS evidence_validation_receipt (
    id text PRIMARY KEY DEFAULT ('rc-' || lpad(nextval('receipt_seq')::text, 6, '0')),
    tenant_id text NOT NULL, subject_type text NOT NULL, subject_id text NOT NULL, evidence_ref_id text,
    validator_type text NOT NULL, rule_version text NOT NULL, status text NOT NULL, reason_code text NOT NULL,
    detail text NOT NULL DEFAULT '', input_hash text NOT NULL, output_hash text NOT NULL,
    checked_at timestamptz NOT NULL DEFAULT now(), valid_until timestamptz,
    UNIQUE (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS receipt_subject ON evidence_validation_receipt (tenant_id, subject_type, subject_id);
CREATE TABLE IF NOT EXISTS document_reference (
    id text PRIMARY KEY DEFAULT ('doc-' || lpad(nextval('document_ref_seq')::text, 5, '0')),
    tenant_id text NOT NULL, connector_id text NOT NULL, repository text NOT NULL, external_document_id text NOT NULL,
    display_name text NOT NULL, classification text NOT NULL DEFAULT 'internal', entity_scope jsonb NOT NULL DEFAULT '{}',
    acl_ref text, created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, connector_id, external_document_id)
);
CREATE TABLE IF NOT EXISTS document_version_reference (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, document_id text NOT NULL, external_version_id text NOT NULL,
    content_hash text NOT NULL, effective_from date, source_updated_at text, status text NOT NULL,
    seen_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, document_id, external_version_id),
    FOREIGN KEY (tenant_id, document_id) REFERENCES document_reference (tenant_id, id)
);
CREATE TABLE IF NOT EXISTS context_link (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, subject_type text NOT NULL, subject_id text NOT NULL,
    object_type text NOT NULL, object_ref text NOT NULL, object_version text, relation_type text NOT NULL,
    relevance text NOT NULL DEFAULT 'relevant', note text NOT NULL DEFAULT '',
    linked_by text NOT NULL, valid_from timestamptz NOT NULL DEFAULT now(), valid_to timestamptz
);
CREATE INDEX IF NOT EXISTS context_link_subject ON context_link (tenant_id, subject_type, subject_id);
CREATE TABLE IF NOT EXISTS work_chat_message (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, work_item_id text NOT NULL, author_id text NOT NULL,
    role text NOT NULL, body text NOT NULL, citations jsonb NOT NULL DEFAULT '[]', ungrounded jsonb NOT NULL DEFAULT '[]',
    created_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES work_item (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS work_chat_item ON work_chat_message (tenant_id, work_item_id, author_id, id);
CREATE TABLE IF NOT EXISTS work_event (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, correlation_id text NOT NULL,
    work_item_id text, process_id text, decision_id text,
    actor_type text NOT NULL, actor_id text NOT NULL, on_behalf_of text,
    event_type text NOT NULL, before_state text, after_state text, reason text,
    payload jsonb NOT NULL DEFAULT '{}', source_versions jsonb NOT NULL DEFAULT '{}',
    template_version_id text, policy_version text, idempotency_key text,
    origin_service text NOT NULL DEFAULT 'work', occurred_at timestamptz NOT NULL DEFAULT now(),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), prev_hash text NOT NULL, hash text NOT NULL
);
CREATE INDEX IF NOT EXISTS work_event_item ON work_event (tenant_id, work_item_id, id);
CREATE INDEX IF NOT EXISTS work_event_process ON work_event (tenant_id, process_id, id);
CREATE INDEX IF NOT EXISTS work_event_tenant ON work_event (tenant_id, id);
CREATE TABLE IF NOT EXISTS work_notification (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, recipient_id text NOT NULL, work_item_id text,
    kind text NOT NULL, body text NOT NULL, read_at timestamptz, delivery_state text NOT NULL DEFAULT 'in_app',
    dedup_key text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, dedup_key)
);
-- H5 FF-H5-01: where a notification opens (the conversation of a Chief of Staff answer); a work item's is derived
ALTER TABLE work_notification ADD COLUMN IF NOT EXISTS href text;
CREATE INDEX IF NOT EXISTS work_notification_inbox ON work_notification (tenant_id, recipient_id, id DESC);
CREATE TABLE IF NOT EXISTS work_outbox (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, event_type text NOT NULL, payload jsonb NOT NULL,
    idempotency_key text NOT NULL UNIQUE, available_at timestamptz NOT NULL DEFAULT now(),
    processed_at timestamptz, attempts int NOT NULL DEFAULT 0, last_error text,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS work_outbox_due ON work_outbox (available_at) WHERE processed_at IS NULL;
CREATE TABLE IF NOT EXISTS work_policy (
    tenant_id text NOT NULL, kind text NOT NULL, scope_key text NOT NULL, version int NOT NULL,
    config jsonb NOT NULL, reason text NOT NULL, set_by text NOT NULL, set_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, kind, scope_key, version)
);
CREATE TABLE IF NOT EXISTS work_context_snapshot (
    id bigserial PRIMARY KEY, tenant_id text NOT NULL, work_item_id text NOT NULL, context_hash text NOT NULL,
    source_refs jsonb NOT NULL, assembled_at timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (tenant_id, work_item_id) REFERENCES work_item (tenant_id, id)
);
-- the post-gate final review (gate_review.py; spec FP&A v2.0 G): a queued request per human gate decision, append-only
-- results and append-only resolutions (an advisory accepted, a business finding overridden, sent back, reopened)
CREATE TABLE IF NOT EXISTS gate_review_request (
    id text PRIMARY KEY DEFAULT ('grq-' || lpad(nextval('gate_review_request_seq')::text, 6, '0')),
    tenant_id text NOT NULL, process_id text NOT NULL, step_instance_id text NOT NULL, decision_id text NOT NULL,
    gate_id text NOT NULL, gate_name text NOT NULL, route_key text NOT NULL, mode text NOT NULL DEFAULT 'decision',
    resolution_id text, candidate jsonb NOT NULL, candidate_hash text NOT NULL, policy_version text NOT NULL,
    prompt_version text NOT NULL, status text NOT NULL DEFAULT 'queued', result_id text, attempts int NOT NULL DEFAULT 0,
    idempotency_key text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, process_id) REFERENCES process_instance (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS gate_review_request_process ON gate_review_request (tenant_id, process_id, created_at);
CREATE TABLE IF NOT EXISTS gate_review (
    id text PRIMARY KEY DEFAULT ('rv-' || lpad(nextval('gate_review_seq')::text, 6, '0')),
    tenant_id text NOT NULL, request_id text NOT NULL, process_id text NOT NULL, step_instance_id text NOT NULL,
    decision_id text NOT NULL, gate_id text NOT NULL, mode text NOT NULL, candidate_hash text NOT NULL,
    policy_version text NOT NULL, prompt_version text NOT NULL, status text NOT NULL, controls jsonb NOT NULL,
    findings jsonb NOT NULL, unsupported jsonb NOT NULL DEFAULT '[]', next_gate_allowed boolean NOT NULL,
    overridable boolean NOT NULL, summary text NOT NULL DEFAULT '', model_trace jsonb NOT NULL DEFAULT '{}',
    idempotency_key text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, idempotency_key),
    FOREIGN KEY (tenant_id, request_id) REFERENCES gate_review_request (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS gate_review_process ON gate_review (tenant_id, process_id, created_at);
CREATE TABLE IF NOT EXISTS gate_resolution (
    id text PRIMARY KEY DEFAULT ('gres-' || lpad(nextval('gate_resolution_seq')::text, 6, '0')),
    tenant_id text NOT NULL, review_id text, request_id text NOT NULL, process_id text NOT NULL,
    action text NOT NULL, reason text NOT NULL, actor_id text NOT NULL, actor_roles text[] NOT NULL DEFAULT '{}',
    outcome jsonb NOT NULL DEFAULT '{}', idempotency_key text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), UNIQUE (tenant_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS work_widget_library (
    tenant_id text PRIMARY KEY, off jsonb NOT NULL DEFAULT '[]', updated_by text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS work_user_home_widgets (
    tenant_id text NOT NULL, user_id text NOT NULL, widgets jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id, user_id)
);
CREATE SEQUENCE IF NOT EXISTS work_brief_prompt_seq;
CREATE SEQUENCE IF NOT EXISTS work_brief_seq;
CREATE TABLE IF NOT EXISTS work_brief_prompt (
    id text PRIMARY KEY DEFAULT ('bp-' || lpad(nextval('work_brief_prompt_seq')::text, 6, '0')),
    tenant_id text NOT NULL, scope text NOT NULL CHECK (scope IN ('org', 'user')), user_id text,
    version int NOT NULL, body text NOT NULL, note text NOT NULL DEFAULT '',
    follows_default boolean NOT NULL DEFAULT false, restored_from int,
    created_by text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, id), CHECK ((scope = 'org') = (user_id IS NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS work_brief_prompt_version
    ON work_brief_prompt (tenant_id, scope, coalesce(user_id, ''), version);
CREATE TABLE IF NOT EXISTS work_brief (
    id text PRIMARY KEY DEFAULT ('mb-' || lpad(nextval('work_brief_seq')::text, 6, '0')),
    tenant_id text NOT NULL, user_id text NOT NULL, brief_date date NOT NULL DEFAULT current_date,
    status text NOT NULL DEFAULT 'QUEUED', trigger text NOT NULL DEFAULT 'requested', requested_by text NOT NULL,
    summary text NOT NULL DEFAULT '', bullets jsonb NOT NULL DEFAULT '[]', evidence jsonb NOT NULL DEFAULT '[]',
    dropped jsonb NOT NULL DEFAULT '[]', prompt_id text, prompt_scope text, prompt_version int, model text,
    data_as_of text, error text, created_at timestamptz NOT NULL DEFAULT now(), started_at timestamptz,
    generated_at timestamptz,
    UNIQUE (tenant_id, id)
);
CREATE INDEX IF NOT EXISTS work_brief_person ON work_brief (tenant_id, user_id, brief_date, created_at);
-- the blocks of a brief the person took off their Home (owner, 18 Nov 2026: "I can delete the blocks"): their
-- positions in ``bullets``; the brief itself is never changed, so a block can be put back
ALTER TABLE work_brief ADD COLUMN IF NOT EXISTS hidden jsonb NOT NULL DEFAULT '[]';
-- Step 03 (governed AI pre-work): the logical agent, the invocation origin and the pinned prompt bundle of each run
-- and review request (ai_governance.resolver). NULL on rows from before pinning: LEGACY_UNPINNED, never back-filled.
ALTER TABLE agent_work_run ADD COLUMN IF NOT EXISTS logical_agent text;
ALTER TABLE agent_work_run ADD COLUMN IF NOT EXISTS invocation_origin text;
ALTER TABLE agent_work_run ADD COLUMN IF NOT EXISTS prompt_bundle_hash text;
ALTER TABLE agent_work_run ADD COLUMN IF NOT EXISTS prompt_pin jsonb;
ALTER TABLE gate_review_request ADD COLUMN IF NOT EXISTS prompt_bundle_hash text;
ALTER TABLE gate_review_request ADD COLUMN IF NOT EXISTS prompt_pin jsonb;
ALTER TABLE gate_review ADD COLUMN IF NOT EXISTS prompt_bundle_hash text;
CREATE OR REPLACE FUNCTION work_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END $$;
"""
    + "".join(
        f"DROP TRIGGER IF EXISTS {t}_ro ON {t}; CREATE TRIGGER {t}_ro BEFORE UPDATE OR DELETE ON {t} "
        f"FOR EACH ROW EXECUTE FUNCTION work_append_only();"
        for t in ("work_event", "decision_record", "decision_evidence_manifest", "evidence_validation_receipt",
                  "process_template_version", "gate_review", "gate_resolution", "work_brief_prompt")
    )
)

GENESIS = "0" * 64


def _jsonable(v: Any) -> Any:
    if isinstance(v, datetime):
        return v.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    return v


def ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        tenancy.ensure()
        with psycopg.connect(tenancy._dsn(tenancy.DB), autocommit=True) as c:
            c.execute("SELECT pg_advisory_lock(hashtext('work_store_ddl'))")
            try:
                c.execute(SCHEMA)
            finally:
                c.execute("SELECT pg_advisory_unlock(hashtext('work_store_ddl'))")
        _ready = True


@contextmanager
def conn() -> Iterator[psycopg.Connection]:
    ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row, autocommit=True) as c:
        yield c


@contextmanager
def tx() -> Iterator[psycopg.Cursor]:
    """One transaction: commits when the block ends, rolls back when it raises."""
    ensure()
    with psycopg.connect(tenancy._dsn(tenancy.DB), row_factory=dict_row) as c:
        with c.cursor() as cur:
            yield cur


def row(r: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if r is None else {k: _jsonable(v) for k, v in r.items()}


def rows(rs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{k: _jsonable(v) for k, v in r.items()} for r in rs]


def q(sql: str, args: tuple | list = (), one: bool = False) -> Any:
    with conn() as c:
        cur = c.execute(sql, args)
        if cur.description is None:
            return None
        out = rows(cur.fetchall())
    return (out[0] if out else None) if one else out


def j(v: Any) -> str:
    return json.dumps(v, default=_jsonable, sort_keys=True)


def sha256(v: Any) -> str:
    data = v if isinstance(v, (bytes, bytearray)) else (v if isinstance(v, str) else j(v)).encode()
    return hashlib.sha256(data).hexdigest()


# ----------------------------------------------------------------------------------------------- the audit ledger

EVENT_FIELDS = ("tenant_id", "correlation_id", "work_item_id", "process_id", "decision_id", "actor_type", "actor_id",
                "on_behalf_of", "event_type", "before_state", "after_state", "reason", "payload", "source_versions",
                "template_version_id", "policy_version", "idempotency_key", "origin_service")
ACTOR_TYPES = ("human", "agent", "system")


def event(cur: psycopg.Cursor, tenant_id: str, event_type: str, *, actor_type: str, actor_id: str,
          correlation_id: str, work_item_id: str | None = None, process_id: str | None = None,
          decision_id: str | None = None, on_behalf_of: str | None = None, before_state: str | None = None,
          after_state: str | None = None, reason: str | None = None, payload: dict | None = None,
          source_versions: dict | None = None, template_version_id: str | None = None,
          policy_version: str | None = None, idempotency_key: str | None = None,
          origin_service: str = "work") -> dict[str, Any]:
    """Append one event to the tenant's ledger, inside the caller's transaction (so it commits with the change it
    records, or not at all). Each event's hash covers its envelope and the previous event's hash (a per-tenant chain,
    serialised by a transaction-scoped advisory lock). The payload is a summary: never a secret or a document's text."""
    if actor_type not in ACTOR_TYPES:
        raise ValueError(f"actor_type must be one of {ACTOR_TYPES}")
    cur.execute("SELECT pg_advisory_xact_lock(hashtext('work_event:' || %s))", (tenant_id,))
    prev = cur.execute("SELECT hash FROM work_event WHERE tenant_id=%s ORDER BY id DESC LIMIT 1", (tenant_id,)).fetchone()
    prev_hash = prev["hash"] if prev else GENESIS
    env = {"tenant_id": tenant_id, "correlation_id": correlation_id, "work_item_id": work_item_id,
           "process_id": process_id, "decision_id": decision_id, "actor_type": actor_type, "actor_id": actor_id,
           "on_behalf_of": on_behalf_of, "event_type": event_type, "before_state": before_state,
           "after_state": after_state, "reason": reason, "payload": payload or {},
           "source_versions": source_versions or {}, "template_version_id": template_version_id,
           "policy_version": policy_version, "idempotency_key": idempotency_key, "origin_service": origin_service}
    occurred = datetime.now(timezone.utc)
    h = sha256(prev_hash + "\n" + j({**env, "occurred_at": occurred}))
    cur.execute(
        f"INSERT INTO work_event ({', '.join(EVENT_FIELDS)}, occurred_at, prev_hash, hash) "
        f"VALUES ({', '.join(['%s'] * len(EVENT_FIELDS))}, %s, %s, %s) RETURNING *",
        [j(env[f]) if f in ("payload", "source_versions") else env[f] for f in EVENT_FIELDS] + [occurred, prev_hash, h],
    )
    return row(cur.fetchone())


def verify_chain(tenant_id: str) -> dict[str, Any]:
    """Recompute the tenant's hash chain. A broken link names the first event that does not match: what was
    changed, deleted or inserted below the application (the trigger refuses it above)."""
    count = 0
    prev = GENESIS
    with conn() as c:
        for r in c.execute("SELECT * FROM work_event WHERE tenant_id=%s ORDER BY id", (tenant_id,)):
            env = {f: r[f] for f in EVENT_FIELDS}
            h = sha256(prev + "\n" + j({**env, "occurred_at": r["occurred_at"]}))
            if r["prev_hash"] != prev or r["hash"] != h:
                return {"ok": False, "events": count, "broken_at": r["id"]}
            prev = r["hash"]
            count += 1
    return {"ok": True, "events": count, "head": prev}
