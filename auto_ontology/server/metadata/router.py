# SPDX-FileCopyrightText: Copyright (c) 2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""API routes for grading entity coverage of a free-text question."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auto_ontology.retrieval.entity_coverage.state import DEFAULT_MAX_DISTANCE
from auto_ontology.server import tenancy
from auto_ontology.server.scope import TenantScope, tenant_scope
from auto_ontology.server.metadata import service as dal
from auto_ontology.server.responses import EntityCoverageResponse

router = APIRouter()


class EntityCoverageRequest(BaseModel):
    """Payload for the entity-coverage route."""

    question: str = Field(..., min_length=1)
    max_distance: float = Field(
        default=DEFAULT_MAX_DISTANCE,
        gt=0.0,
        description=(
            "Maximum L2 vector distance for a candidate to count "
            "(lower score = closer match)."
        ),
    )


@router.post("/question-entity-coverage", response_model=EntityCoverageResponse)
def entity_coverage(
    body: EntityCoverageRequest, request: Request, scope: TenantScope = Depends(tenant_scope)
) -> dict:
    """Return ranked semantic candidates and a 0–1 entity coverage grade.

    Extracts entities from the question, retrieves semantic candidates, filters
    by vector distance, enriches from the catalog, and grades how many entities have
    at least one covering ColumnAttribute candidate.

    Returns 422 when the flow cannot produce a result for the question.
    """
    try:
        result = dal.entity_coverage(
            body.question,
            max_distance=body.max_distance,
            # the caller's organisation's glossary and prompts only (roadmap spec 0.3)
            tenant_id=scope.tenant_id,
            # only the organisation's databases, its warehouse first (roadmap spec 0.4)
            databases=tenancy.for_user(scope.user_id).databases(),
        )
    except dal.PredictionFlowError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"data": result}
