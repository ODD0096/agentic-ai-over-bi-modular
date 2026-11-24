# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""API route handlers for datasources and connectors."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import BaseModel, Field

from auto_ontology.server.custom_analyses import service as custom_analyses_dal
from auto_ontology.server.datasources import service as dal
from auto_ontology.server.pagination import LIMIT_QUERY, SKIP_QUERY
from auto_ontology.server.scope import TenantScope, tenant_scope
from auto_ontology.server.pql_analyses import service as pql_analyses_dal
from auto_ontology.dal.owners import edit_subject
from auto_ontology.server.models import NodeUpdateResult
from auto_ontology.server.owners import enforce_edit, owner_from_body
from auto_ontology.server.responses import (
    CustomAnalysisPageResponse,
    CustomAnalysisResponse,
    DatabaseListResponse,
    IdResponse,
    PqlAnalysisPageResponse,
    PqlAnalysisResponse,
    SchemasPayload,
    SqlValidationResponse,
    TableColumnsPageResponse,
    TableListResponse,
)


class NodeUpdate(BaseModel):
    description: str | None = None
    sample_values: list[str] | None = None
    description_certified: bool | None = None
    owner_id: str | None = None


class CustomAnalysisValidate(BaseModel):
    sql: str = Field(..., min_length=1)


class CustomAnalysisCreate(BaseModel):
    name: str = Field(..., min_length=1)
    description: str
    sql: str = Field(..., min_length=1)


class PqlAnalysisCreate(BaseModel):
    name: str = Field(..., min_length=1)
    description: str
    pql: str = Field(..., min_length=1)


router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _count_payload(data: object) -> dict:
    if isinstance(data, list):
        return {"data": data, "count": len(data)}
    return {"data": data, "count": 1}


# ---------------------------------------------------------------------------
# Catalog lazy tree (/api/schemas, /api/tables, /api/columns)
# ---------------------------------------------------------------------------


@router.get("/schemas/{db_id}", response_model=SchemasPayload | None)
def list_schemas_by_database(db_id: str, request: Request) -> dict:
    """Schemas for one of your organisation's databases (another organisation's database is a 404)."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = tenancy.for_user(request.headers.get(tenancy.USER_HEADER))
    mine = {d.casefold() for d in tenant.databases()} if tenant else set()
    names = {str(r["id"]): str(r.get("name", "")).casefold() for r in dal.fetch_databases(zone_ids=None)}
    if names.get(str(db_id)) not in mine:
        raise HTTPException(404, "No such database.")
    result = dal.fetch_schemas_for_database(db_id, zone_ids=None)
    return result


@router.get("/tables/{schema_id}", response_model=TableListResponse)
def list_tables_by_schema(
    schema_id: str,
    database_name: str | None = Query(
        default=None,
        description=(
            "Accepted for API compatibility and ignored — schema ids are "
            "globally unique, so the database is already implied."
        ),
    ),
    scope: TenantScope = Depends(tenant_scope),
) -> dict:
    """Tables under a schema (lazy tree). Another organisation's schema is a 404 (roadmap spec 0.4)."""
    scope.require_schema_id(schema_id)
    rows = dal.fetch_tables_for_schema(
        schema_id, database_name=database_name, zone_ids=None
    )
    return _count_payload(rows)


@router.get("/columns/{table_id}", response_model=TableColumnsPageResponse)
def list_columns_by_table(
    table_id: str,
    skip: int = SKIP_QUERY,
    limit: int | None = LIMIT_QUERY,
    scope: TenantScope = Depends(tenant_scope),
) -> dict:
    """Columns for a table (another organisation's table is a 404; roadmap spec 0.4).

    Columns come back ordered by ordinal position, and *skip*/*limit* select
    one page of that order; ``total`` reports how many the table has in full,
    so a pager knows when to stop asking. Omitting *limit* returns every
    column, which is what the lazy catalog tree loads.
    """
    scope.require("table", table_id)
    # `fetch_columns_for_table` returns None only when the table is missing —
    # falling back to an empty envelope keeps the response shape
    # `{data: {columns: [...]}, count: 1}` instead of `data: null`, which
    # crashes callers (e.g. `frontend/api/datasources.ts`) that read
    # `envelope.columns` unconditionally.
    result = dal.fetch_columns_for_table(table_id, skip=skip, limit=limit) or {
        "columns": []
    }
    columns = result.get("columns") or []
    # `len(columns)` only equals the table's full count when neither paging
    # argument was given — a `skip` alone (no `limit`) still returns a
    # partial read, so it needs the same separate count query.
    total = (
        dal.count_columns_for_table(table_id)
        if skip or limit is not None
        else len(columns)
    )
    # `columns_count` describes the table, not the page: the envelope would
    # otherwise carry two numbers for the same thing that disagree as soon as
    # a page is requested (see `mergeTable` in
    # `frontend/lib/data/datasource-tree-merge.ts`, which maxes them together).
    return {**_count_payload({**result, "columns_count": total}), "total": total}


# ---------------------------------------------------------------------------
# Datasource routes (/api/datasources)
# ---------------------------------------------------------------------------


@router.get("/datasources/dbs", response_model=DatabaseListResponse)
def list_databases(request: Request) -> dict:
    """Your organisation's databases in the catalog: its warehouse and its source systems, never another's."""
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = tenancy.for_user(request.headers.get(tenancy.USER_HEADER))
    rows = dal.fetch_databases(zone_ids=None)
    if tenant is None:
        return _count_payload([])
    order = {d.casefold(): i for i, d in enumerate(tenant.databases())}
    rows = sorted((r for r in rows if str(r.get("name", "")).casefold() in order),
                  key=lambda r: order[str(r.get("name", "")).casefold()])
    stats = dal.fetch_database_stats()
    rows = [{**r, **stats.get(str(r.get("id")), {})} for r in rows]
    return _count_payload(rows)


@router.get("/datasources/documents")
def list_documents(request: Request) -> dict:
    """Your organisation's document repositories and their documents (PDFs and other files), each with the Terms of the
    ontology whose rows were read from it."""
    from auto_ontology.server import tenancy  # noqa: PLC0415
    from auto_ontology.server.datasources import documents  # noqa: PLC0415

    tenant = tenancy.for_user(request.headers.get(tenancy.USER_HEADER))
    if tenant is None:
        return {"sources": []}
    return documents.list_documents(tenant.tenant_id, tenant.catalog_database)


@router.get("/datasources/documents/{document_id}/pages/{page}")
def document_page(document_id: str, page: int, request: Request) -> dict:
    """One page of one of your organisation's documents, line by line as the platform's parser reads it from the kept
    file, so a cited line can be shown in place (the evidence pop-up highlights it)."""
    from auto_ontology.harness.rag import ingest  # noqa: PLC0415
    from auto_ontology.harness.rag.parse import Unsupported, parse  # noqa: PLC0415
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = tenancy.for_user(request.headers.get(tenancy.USER_HEADER))
    found = ingest.read_file(tenant.tenant_id, document_id) if tenant else None
    if not found:
        raise HTTPException(status_code=404, detail="No such document for your organisation.")
    filename, _content_type, content = found
    try:
        sections = parse(filename, content)
    except Unsupported as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not 1 <= page <= len(sections):
        raise HTTPException(status_code=404, detail=f"The document has {len(sections)} pages.")
    return {"document_id": document_id, "filename": filename, "page": page, "pages": len(sections),
            "lines": sections[page - 1].text.splitlines()}


@router.get("/datasources/documents/{document_id}/file")
def document_file(document_id: str, request: Request) -> Response:
    """The original file of one of your organisation's documents (a PDF opens in the browser), for a cited line."""
    from auto_ontology.harness.rag import ingest  # noqa: PLC0415
    from auto_ontology.server import tenancy  # noqa: PLC0415

    tenant = tenancy.for_user(request.headers.get(tenancy.USER_HEADER))
    found = ingest.read_file(tenant.tenant_id, document_id) if tenant else None
    if not found:
        raise HTTPException(status_code=404, detail="No such document for your organisation.")
    filename, content_type, content = found
    return Response(content, media_type=content_type, headers={"Content-Disposition": f'inline; filename="{filename}"'})


# ---------------------------------------------------------------------------
# Custom analyses (/api/custom-analyses)
# ---------------------------------------------------------------------------


@router.get("/custom-analyses", response_model=CustomAnalysisPageResponse)
def list_custom_analyses(
    query: str | None = Query(
        default=None,
        description="Case-insensitive substring filter on the analysis name.",
    ),
    skip: int = SKIP_QUERY,
    limit: int | None = LIMIT_QUERY,
) -> dict:
    """CustomAnalysis nodes joined with their HAS_SQL neighbour.

    *query*, when given, keeps the analyses whose name contains it
    (case-insensitive).

    Analyses come back ordered by name, and *skip*/*limit* select one page of
    that order; ``total`` counts every match, so a caller knows when to stop
    asking. Omitting *limit* returns every matching analysis.
    """
    rows = custom_analyses_dal.list_custom_analyses(
        zone_ids=None, search=query, skip=skip, limit=limit
    )
    # The count is a second read, so it is worth skipping for the request that
    # asked for everything: a whole unpaged list already is its own total.
    total = (
        custom_analyses_dal.count_custom_analyses(zone_ids=None, search=query)
        if skip or limit is not None
        else len(rows)
    )
    return {**_count_payload(rows), "total": total}


@router.post("/custom-analyses/validate", response_model=SqlValidationResponse)
def validate_custom_analysis_sql(body: CustomAnalysisValidate) -> dict:
    """Validate a SQL expression against the full catalog.

    Does not create a CustomAnalysis. Returns 422 when the SQL can't be
    parsed or doesn't resolve to a known table.
    """
    try:
        result = custom_analyses_dal.validate_custom_analysis_sql(body.sql)
    except custom_analyses_dal.CustomAnalysisSqlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"data": result}


@router.post("/custom-analyses", status_code=201, response_model=CustomAnalysisResponse)
def create_custom_analysis(body: CustomAnalysisCreate, scope: TenantScope = Depends(tenant_scope)) -> dict:
    """Create a new CustomAnalysis with its Sql node.

    Strict insert: input shape is enforced by :class:`CustomAnalysisCreate`
    and the frontend is responsible for trimming and rejecting blank
    values before sending. Updating an existing analysis goes through
    ``PUT /custom-analyses/{analysis_id}``.

    Returns 409 when ``name`` or ``sql`` is already used by another
    CustomAnalysis (both are unique natural keys), and 422 when the SQL
    can't be parsed against the current catalog (no recognised tables) —
    without those references the analysis would be invisible to
    retrieval.
    """
    try:
        row = custom_analyses_dal.create_custom_analysis(
            name=body.name,
            description=body.description,
            sql=body.sql,
        )
    except (
        custom_analyses_dal.CustomAnalysisNameConflict,
        custom_analyses_dal.CustomAnalysisSqlConflict,
    ) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except custom_analyses_dal.CustomAnalysisSqlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    # only over your organisation's tables (roadmap spec 0.4): an analysis that reads another's is taken back
    if not scope.owns("custom_analysis", row["id"]):
        custom_analyses_dal.delete_custom_analysis(row["id"])
        raise HTTPException(status_code=422, detail="The SQL reads tables outside your organisation's databases.")
    return {"data": row}


@router.put("/custom-analyses/{analysis_id}", response_model=CustomAnalysisResponse)
def update_custom_analysis(
    analysis_id: str, body: CustomAnalysisCreate, scope: TenantScope = Depends(tenant_scope)
) -> dict:
    """Replace a CustomAnalysis (matched by id) and re-link its Sql node.

    Returns 404 when no CustomAnalysis with ``analysis_id`` exists, 409
    when ``name`` or ``sql`` is already taken by a different
    CustomAnalysis, and 422 when the SQL can't be parsed against the
    current catalog — all surface the failure to the UI without
    producing an inconsistent graph.

    Only your organisation's analyses, over its own tables (roadmap spec 0.4).
    """
    scope.require("custom_analysis", analysis_id)
    before = next((r for r in custom_analyses_dal.list_custom_analyses(zone_ids=None) if r["id"] == analysis_id), None)
    try:
        row = custom_analyses_dal.update_custom_analysis(
            analysis_id=analysis_id,
            name=body.name,
            description=body.description,
            sql=body.sql,
        )
    except (
        custom_analyses_dal.CustomAnalysisNameConflict,
        custom_analyses_dal.CustomAnalysisSqlConflict,
    ) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except custom_analyses_dal.CustomAnalysisSqlError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"CustomAnalysis {analysis_id!r} not found",
        )
    if not scope.owns("custom_analysis", analysis_id):
        if before is not None:  # put it back as it was
            custom_analyses_dal.update_custom_analysis(
                analysis_id=analysis_id, name=before["name"], description=before.get("description") or "",
                sql=before["sql"])
        raise HTTPException(status_code=422, detail="The SQL reads tables outside your organisation's databases.")
    return {"data": row}


@router.delete("/custom-analyses/{analysis_id}", response_model=IdResponse)
def delete_custom_analysis(analysis_id: str, scope: TenantScope = Depends(tenant_scope)) -> dict:
    """Delete a CustomAnalysis (with its Sql node and VDB embedding).

    Returns 404 when no CustomAnalysis with ``analysis_id`` exists.
    On success the deleted ``{"id": ...}`` is echoed so the UI can
    confirm the targeted record was removed.
    """
    scope.require("custom_analysis", analysis_id)  # roadmap spec 0.4
    row = custom_analyses_dal.delete_custom_analysis(analysis_id)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"CustomAnalysis {analysis_id!r} not found",
        )
    return {"data": row}


# ---------------------------------------------------------------------------
# PQL analyses (/api/pql-analyses) — verified PQL few-shots for prediction
# ---------------------------------------------------------------------------


@router.get("/pql-analyses", response_model=PqlAnalysisPageResponse)
def list_pql_analyses(
    query: str | None = Query(
        default=None,
        description="Case-insensitive substring filter on the analysis name.",
    ),
    skip: int = SKIP_QUERY,
    limit: int | None = LIMIT_QUERY,
) -> dict:
    """PqlAnalysis nodes ``{id, name, description, pql}``.

    *query*, ``skip`` and ``limit`` behave as they do on ``/custom-analyses``:
    a name filter over a page of the name order, with ``total`` counting
    every match rather than the rows on this page.
    """
    rows = pql_analyses_dal.list_pql_analyses(search=query, skip=skip, limit=limit)
    total = (
        pql_analyses_dal.count_pql_analyses(search=query)
        if skip or limit is not None
        else len(rows)
    )
    return {**_count_payload(rows), "total": total}


@router.post("/pql-analyses", status_code=201, response_model=PqlAnalysisResponse)
def create_pql_analysis(body: PqlAnalysisCreate) -> dict:
    """Create a new PqlAnalysis (verified PQL example) and embed it.

    Returns 409 when ``name`` or ``pql`` is already used by another PqlAnalysis.
    The PQL text is stored as-is — it is validated against the prediction graph at
    predict time, not here.
    """
    try:
        row = pql_analyses_dal.create_pql_analysis(
            name=body.name,
            description=body.description,
            pql=body.pql,
        )
    except (
        pql_analyses_dal.PqlAnalysisNameConflict,
        pql_analyses_dal.PqlAnalysisPqlConflict,
    ) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"data": row}


@router.put("/pql-analyses/{analysis_id}", response_model=PqlAnalysisResponse)
def update_pql_analysis(analysis_id: str, body: PqlAnalysisCreate) -> dict:
    """Replace a PqlAnalysis (matched by id) and re-embed it.

    Returns 404 when no PqlAnalysis with ``analysis_id`` exists, and 409 when
    ``name`` or ``pql`` is already taken by a different PqlAnalysis.
    """
    try:
        row = pql_analyses_dal.update_pql_analysis(
            analysis_id=analysis_id,
            name=body.name,
            description=body.description,
            pql=body.pql,
        )
    except (
        pql_analyses_dal.PqlAnalysisNameConflict,
        pql_analyses_dal.PqlAnalysisPqlConflict,
    ) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"PqlAnalysis {analysis_id!r} not found",
        )
    return {"data": row}


@router.delete("/pql-analyses/{analysis_id}", response_model=IdResponse)
def delete_pql_analysis(analysis_id: str) -> dict:
    """Delete a PqlAnalysis (with its VDB embedding).

    Returns 404 when no PqlAnalysis with ``analysis_id`` exists.
    """
    row = pql_analyses_dal.delete_pql_analysis(analysis_id)
    if row is None:
        raise HTTPException(
            status_code=404,
            detail=f"PqlAnalysis {analysis_id!r} not found",
        )
    return {"data": row}


# ---------------------------------------------------------------------------
# Node property update (/api/nodes/{node_id})
# ---------------------------------------------------------------------------


@router.patch(
    "/nodes/{node_id}",
    response_model=NodeUpdateResult | None,
    # The body echoes only the properties the patch actually sent, so the
    # model's other fields must not be filled in with nulls that the handler
    # never returned — this keeps the response byte-identical to before it was
    # typed.
    response_model_exclude_unset=True,
)
def update_node(
    request: Request,
    node_id: str = Path(
        description="Id of any catalog node — a Database, Schema, Table or Column."
    ),
    body: NodeUpdate = ...,
    scope: TenantScope = Depends(tenant_scope),
) -> dict:
    """Update mutable properties of a catalog node of your organisation (roadmap spec 0.4)."""
    scope.require_node(node_id)
    props = body.model_dump(exclude_none=True)
    subject = edit_subject(node_id)
    if subject is not None:
        enforce_edit(request, subject)
        if "owner_id" in body.model_fields_set:
            props["owner_id"] = owner_from_body(body.owner_id, subject.permission)
    try:
        result = dal.update_node_properties(node_id, props)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result
