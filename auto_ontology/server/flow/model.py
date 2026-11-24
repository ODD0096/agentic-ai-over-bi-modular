"""The Flow Explorer's vocabulary: typed nodes and edges with independent status dimensions and an evidence class.

A node never carries one "green" flag: processing, quality, certification and evidence are separate fields, each from
its own record, and ``UNKNOWN`` / ``NOT_RUN`` are never shown as a pass. An edge says *why* it exists
(``evidence_class``) and how sure that is (``certainty``: confirmed, possible, unknown) — never a made-up number. A
declared edge (configuration, an allowed tool) is never promoted to an observed one: :func:`edge` refuses it.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

# evidence classes (contract §3); the master prompt's names map onto them: declared_dependency → declared_config,
# observed_pipeline_materialization / observed_agent_tool_call → observed_execution, candidate_hypothesis →
# candidate_proposal, unknown → not_verified
OBSERVED_EXECUTION = "observed_execution"
OBSERVED_DATA_ACCESS = "observed_data_access"
DECLARED_CONFIG = "declared_config"
DERIVED_FROM_DEFINITION = "derived_from_definition"
CANDIDATE_PROPOSAL = "candidate_proposal"
NOT_VERIFIED = "not_verified"
EVIDENCE_CLASSES = (
    OBSERVED_EXECUTION,
    OBSERVED_DATA_ACCESS,
    DECLARED_CONFIG,
    DERIVED_FROM_DEFINITION,
    CANDIDATE_PROPOSAL,
    NOT_VERIFIED,
)
OBSERVED = (OBSERVED_EXECUTION, OBSERVED_DATA_ACCESS)

PROCESSING = (
    "SUCCEEDED",
    "NO_CHANGE",
    "RUNNING",
    "FAILED",
    "BLOCKED",
    "CANCELED",
    "NOT_RUN",
    "UNKNOWN",
)
QUALITY = (
    "PASS",
    "WARN",
    "FAILED",
    "QUARANTINED",
    "NOT_RUN",
    "NOT_APPLICABLE",
    "UNKNOWN",
)
CERTIFICATION = (
    "DRAFT",
    "BUILDING",
    "BLOCKED",
    "VALIDATED",
    "CERTIFIED",
    "NOT_CERTIFIED",
    "STALE",
    "DEPRECATED",
    "RETIRED",
    "NOT_APPLICABLE",
    "UNKNOWN",
)
EVIDENCE_STATE = (
    "OBSERVED",
    "DECLARED",
    "DERIVED",
    "PROPOSED",
    "PARTIAL",
    "UNKNOWN",
    "REDACTED",
)
CERTAINTY = ("confirmed", "possible", "unknown")

# node kinds (contract §2) with the stage each is drawn in, per view
KINDS = {
    "SOURCE_SYSTEM": "SOURCE",
    "SOURCE_ASSET": "SOURCE",
    "PIPELINE": "PROCESS",
    "PIPELINE_RUN": "PROCESS",
    "RAW_ASSET": "STAGING",
    "STANDARDIZED_ASSET": "STAGING",
    "QUALITY_CHECK": "CHECKS",
    "CANDIDATE_DATASET": "WAREHOUSE",
    "WAREHOUSE_TABLE": "WAREHOUSE",
    "DATA_PRODUCT": "PRODUCT",
    "METRIC": "METRIC",
    "MODULE": "MODULE",
    "FEATURE": "MODULE",
    "DASHBOARD": "CONSUMER",
    "PREDICTION_MODEL": "CONSUMER",
    "AGENT": "AGENT",
    "AGENT_RUN": "ORCHESTRATION",
    "TOOL_INVOCATION": "TOOLS",
    "DATA_RESOURCE": "DATA_ACCESS",
    "VERIFICATION": "VERIFICATION",
    "OUTPUT_ARTIFACT": "OUTCOME",
    "USER_REQUEST": "REQUEST",
}
STAGES = {
    "module": [
        "SOURCE",
        "PROCESS",
        "STAGING",
        "WAREHOUSE",
        "CHECKS",
        "PRODUCT",
        "METRIC",
        "MODULE",
        "CONSUMER",
        "AGENT",
    ],
    "lineage": [
        "SOURCE",
        "PROCESS",
        "STAGING",
        "WAREHOUSE",
        "CHECKS",
        "PRODUCT",
        "METRIC",
        "MODULE",
        "CONSUMER",
        "AGENT",
    ],
    "agent": [
        "REQUEST",
        "ORCHESTRATION",
        "AGENT",
        "TOOLS",
        "DATA_ACCESS",
        "VERIFICATION",
        "OUTCOME",
    ],
}
STAGE_LABELS = {
    "SOURCE": "Source systems",
    "PROCESS": "Processing",
    "STAGING": "Raw & standardised",
    "WAREHOUSE": "Warehouse & candidate",
    "CHECKS": "Data quality",
    "PRODUCT": "Data products",
    "METRIC": "Metrics",
    "MODULE": "Finance module",
    "CONSUMER": "Dashboards & models",
    "AGENT": "AI agents",
    "REQUEST": "Request",
    "ORCHESTRATION": "Orchestration",
    "TOOLS": "Tools",
    "DATA_ACCESS": "Data access",
    "VERIFICATION": "Verification",
    "OUTCOME": "Outcomes",
}
TABS = ("overview", "quality", "lineage", "runs", "usage", "access")
REF_KINDS = ("AGENT", "AGENT_RUN", "TOOL_INVOCATION")


class EvidenceError(ValueError):
    """An edge or node whose claimed evidence is not supported (e.g. a declared link presented as observed)."""


def node_id(tenant_id: str, kind: str, key: str) -> str:
    """A deterministic opaque id: the same object of the same organisation always has the same id, two organisations
    never share one, and the id reveals neither the organisation nor the object's name."""
    h = hashlib.sha256(f"flow|{tenant_id}|{kind}|{key}".encode()).hexdigest()
    return "n_" + h[:24]


def edge_id(src: str, dst: str, relation: str) -> str:
    return "e_" + hashlib.sha256(f"{src}|{relation}|{dst}".encode()).hexdigest()[:24]


@dataclass
class Node:
    id: str
    kind: str
    key: str  # the canonical source key inside the organisation (never shown when redacted)
    label: str
    subtitle: str = ""
    stage: str = ""
    processing_status: str = "NOT_APPLICABLE"
    quality_status: str = "NOT_APPLICABLE"
    certification_state: str = "NOT_APPLICABLE"
    evidence_state: str = "DECLARED"
    resource_ref: dict[str, Any] = field(default_factory=dict)
    owner: dict[str, Any] = field(
        default_factory=lambda: {
            "display_name": None,
            "unassigned_reason": "not_configured",
        }
    )
    last_observed_at: str | None = None
    reasons: list[str] = field(default_factory=list)
    facts: list[dict[str, Any]] = field(
        default_factory=list
    )  # label/value pairs for the popup, each with its source
    checks: list[dict[str, Any]] = field(default_factory=list)
    runs: list[dict[str, Any]] = field(default_factory=list)
    access: list[dict[str, Any]] = field(default_factory=list)
    redacted: bool = False
    avatar: str | None = None

    def __post_init__(self) -> None:
        self.stage = self.stage or KINDS.get(self.kind, "")
        for value, allowed, name in (
            (
                self.processing_status,
                PROCESSING + ("NOT_APPLICABLE",),
                "processing_status",
            ),
            (self.quality_status, QUALITY, "quality_status"),
            (self.certification_state, CERTIFICATION, "certification_state"),
            (self.evidence_state, EVIDENCE_STATE, "evidence_state"),
        ):
            if value not in allowed:
                raise EvidenceError(
                    f"{self.kind}: {name} {value!r} is not in the vocabulary"
                )

    def public(self, *, detail: bool = False) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.id,
            "kind": self.kind,
            "label": self.label,
            "subtitle": self.subtitle,
            "stage": self.stage,
            "processing_status": self.processing_status,
            "quality_status": self.quality_status,
            "certification_state": self.certification_state,
            "evidence_state": self.evidence_state,
            "last_observed_at": self.last_observed_at,
            "reasons": list(self.reasons),
            "redacted": self.redacted,
            "avatar": self.avatar,
            # the record id a run's events name (an execution id, a run id, an agent id); never for a hidden node,
            # never a table or database name
            "ref": None
            if self.redacted or self.kind not in REF_KINDS
            else self.resource_ref.get("source_id"),
            "available_tabs": list(TABS),
        }
        if detail:
            out.update(
                resource_ref=dict(self.resource_ref),
                owner=dict(self.owner),
                facts=list(self.facts),
                checks=list(self.checks),
                runs=list(self.runs),
                access=list(self.access),
            )
        return out


@dataclass
class Edge:
    id: str
    src: str
    dst: str
    relation: str
    evidence_class: str
    certainty: str
    evidence_refs: list[dict[str, Any]] = field(default_factory=list)
    first_observed_at: str | None = None
    last_observed_at: str | None = None
    missing_evidence_reason: str | None = None
    note: str = ""

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "from": self.src,
            "to": self.dst,
            "relation": self.relation,
            "evidence_class": self.evidence_class,
            "certainty": self.certainty,
            "evidence_refs": list(self.evidence_refs),
            "first_observed_at": self.first_observed_at,
            "last_observed_at": self.last_observed_at,
            "missing_evidence_reason": self.missing_evidence_reason,
            "note": self.note,
        }


def edge(
    src: str,
    dst: str,
    relation: str,
    evidence_class: str,
    *,
    certainty: str | None = None,
    evidence_refs: list[dict[str, Any]] | None = None,
    observed_at: str | None = None,
    missing: str | None = None,
    note: str = "",
) -> Edge:
    """An edge, checked: an observed class needs an evidence reference and an observation time; a declared, derived,
    proposed or unverified edge is never ``confirmed`` as an observation (its certainty is about the definition)."""
    if evidence_class not in EVIDENCE_CLASSES:
        raise EvidenceError(f"unknown evidence class {evidence_class!r}")
    refs = list(evidence_refs or [])
    if evidence_class in OBSERVED and (not refs or not observed_at):
        raise EvidenceError(
            f"{relation}: an observed edge needs an evidence reference and an observation time"
        )
    if (
        evidence_class in (CANDIDATE_PROPOSAL, NOT_VERIFIED)
        and certainty == "confirmed"
    ):
        raise EvidenceError(f"{relation}: a {evidence_class} edge cannot be confirmed")
    if certainty is None:
        certainty = (
            "confirmed"
            if evidence_class in (*OBSERVED, DERIVED_FROM_DEFINITION, DECLARED_CONFIG)
            else "possible"
            if evidence_class == CANDIDATE_PROPOSAL
            else "unknown"
        )
    if certainty not in CERTAINTY:
        raise EvidenceError(f"unknown certainty {certainty!r}")
    return Edge(
        # the class is part of the id: a declared and an observed link between the same two nodes are two facts
        id=edge_id(src, dst, f"{relation}|{evidence_class}"),
        src=src,
        dst=dst,
        relation=relation,
        evidence_class=evidence_class,
        certainty=certainty,
        evidence_refs=refs,
        first_observed_at=observed_at if evidence_class in OBSERVED else None,
        last_observed_at=observed_at if evidence_class in OBSERVED else None,
        missing_evidence_reason=missing,
        note=note,
    )


def iso(value: Any) -> str | None:
    return (
        value.isoformat()
        if hasattr(value, "isoformat")
        else (str(value) if value is not None else None)
    )
