# SPDX-FileCopyrightText: Copyright (c) 2024-2026, NVIDIA CORPORATION & AFFILIATES.
# All rights reserved.
# SPDX-License-Identifier: Apache-2.0

"""HTTP routes for native Auto Ontology and Apache Ossie model YAML export/import."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from ossie_nvidia_auto_ontology import AutoOntologyConversionError
from pydantic import ValidationError

from auto_ontology.dal.model_interchange import (
    ModelImportValidationError,
    UnknownDatabaseIdsError,
)
from auto_ontology.server.model_interchange import service
from auto_ontology.server.model_interchange.schemas import ExportRequest
from auto_ontology.server.responses import ModelImportResponse
from auto_ontology.server.scope import TenantScope, platform_admin_only, tenant_scope

router = APIRouter()


class YamlResponse(Response):
    """Declares the export's media type so the spec doesn't also claim JSON."""

    media_type = "application/x-yaml"


@router.post(
    "/model/export",
    response_class=YamlResponse,
    responses={
        200: {
            "content": {
                "application/x-yaml": {"schema": {"type": "string"}},
                "application/zip": {"schema": {"type": "string", "format": "binary"}},
            },
            "description": (
                "Auto Ontology model YAML, or with include_ontology a zip of the "
                "Apache Ossie semantic model, ontology and mapping, sent as a file "
                "attachment"
            ),
        }
    },
)
def export_model(body: ExportRequest, scope: TenantScope = Depends(tenant_scope)) -> Response:
    """Export the scoped catalog + semantic model as a YAML attachment.

    With ``include_ontology``, the Apache Ossie export is a zip that also holds
    the terms as an Ossie ontology and the mapping onto the semantic model.

    Only your organisation's databases (roadmap spec 0.4): naming another's is a 404, and naming none exports
    your organisation's databases, not every database.
    """
    if body.databases:
        for db_id in body.databases:
            scope.require_db_id(db_id)
    else:
        if not scope.db_ids:
            raise HTTPException(status_code=422, detail="Your organisation has no database in the catalog yet.")
        body = body.model_copy(update={"databases": sorted(scope.db_ids)})
    try:
        if body.include_ontology:
            content: str | bytes = service.export_ossie_documents(body)
            media_type, filename = "application/zip", "ossie-model.zip"
        else:
            content = service.export_model(body)
            media_type = "application/x-yaml"
            filename = f"{body.format.value}-model.yaml"
    except UnknownDatabaseIdsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AutoOntologyConversionError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot express this model as Apache Ossie YAML: {exc}",
        ) from exc
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# an import creates or adopts databases by the names in the file and replaces their semantics: it can reach any
# organisation's catalog, so platform administrators only (roadmap spec 0.4)
@router.post("/model/import", response_model=ModelImportResponse, dependencies=[Depends(platform_admin_only)])
async def import_model(
    request: Request,
    file: UploadFile | None = File(default=None),
    replace: bool = Query(default=True),
    embed: bool = Query(default=True),
) -> dict:
    """Import a native Auto Ontology or Apache Ossie model YAML file or raw YAML body."""
    if file is not None:
        raw = await file.read()
    else:
        raw = await request.body()

    if not raw:
        raise HTTPException(
            status_code=422,
            detail="Provide YAML as a multipart 'file' upload or raw request body",
        )

    try:
        yaml_text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="YAML must be UTF-8") from exc

    try:
        summary = service.import_model(yaml_text, replace=replace, embed=embed)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc
    except AutoOntologyConversionError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Cannot read this file as Apache Ossie YAML: {exc}",
        ) from exc
    except ModelImportValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except UnknownDatabaseIdsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {"success": True, "summary": summary}
