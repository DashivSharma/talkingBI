"""Data sources, validation, metadata ingestion, AI context."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import RequestContext, require_permission
from app.schemas.metadata import ContextBundleOut, DataSourceCreate, DataSourceOut, IngestResult
from app.services import connector_service, context_service, metadata_service

router = APIRouter(prefix="/metadata", tags=["metadata"])


@router.post("/data-sources", response_model=DataSourceOut)
async def create_data_source(
    body: DataSourceCreate,
    ctx: Annotated[RequestContext, Depends(require_permission("connect_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ds = await connector_service.register_data_source(db, ctx.organization, body)
    await db.refresh(ds)
    return DataSourceOut(
        id=ds.id,
        org_id=ds.org_id,
        name=ds.name,
        source_type=ds.source_type,
        api_endpoint=ds.api_endpoint,
        is_valid=ds.is_valid,
        last_validated_at=ds.last_validated_at,
        created_at=ds.created_at,
    )


@router.get("/data-sources", response_model=list[DataSourceOut])
async def list_data_sources(
    ctx: Annotated[RequestContext, Depends(require_permission("connect_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from sqlalchemy import select
    sources = await connector_service.get_all_data_sources_for_org(db, ctx.organization.id)
    return [
        DataSourceOut(
            id=ds.id,
            org_id=ds.org_id,
            name=ds.name,
            source_type=ds.source_type,
            api_endpoint=ds.api_endpoint,
            is_valid=ds.is_valid,
            last_validated_at=ds.last_validated_at,
            created_at=ds.created_at,
        )
        for ds in sources
    ]


@router.post("/data-sources/{data_source_id}/validate")
async def validate_data_source(
    data_source_id: int,
    ctx: Annotated[RequestContext, Depends(require_permission("connect_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ds = await connector_service.get_data_source_for_org(db, ctx.organization.id, data_source_id)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Data source not found")
    ok = await connector_service.validate_connection(db, ds)
    return {"valid": ok, "last_error": ds.last_error}


@router.post("/data-sources/{data_source_id}/ingest", response_model=IngestResult)
async def ingest_metadata(
    data_source_id: int,
    ctx: Annotated[RequestContext, Depends(require_permission("connect_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ds = await connector_service.get_data_source_for_org(db, ctx.organization.id, data_source_id)
    if not ds:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Data source not found")
    if not ds.is_valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Validate connection before ingest")

    if ds.source_type == "api":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="API ingestion not implemented — use database source for schema extraction.",
        )

    try:
        result = await metadata_service.ingest_database_metadata(db, ctx.organization, ds)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return result


@router.get("/context", response_model=ContextBundleOut)
async def get_context(
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    return await context_service.build_ai_context(db, ctx.organization)


@router.get("/agent-context")
async def agent_context(
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """
    Structured bundle for downstream agents: always includes org_id, role, permissions.
    Metadata remains local — this endpoint returns claims + semantic summary only.
    """
    meta = await metadata_service.get_agent_context_bundle(db, ctx.organization)
    return {
        **meta,
        "user_id": ctx.user_id,
        "role": ctx.role_slug,
        "permissions": ctx.permissions,
    }
