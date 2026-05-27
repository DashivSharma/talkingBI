"""BI query endpoint: natural language → multi-agent orchestration → BI response."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestrator_agent import OrchestratorAgent
from app.agents.pipeline_models import AskRequest, AskResponse
from app.core.database import get_db
from app.core.deps import RequestContext, require_permission
from app.services.metadata_catalog_service import MetadataCatalogService
from app.services.query_execution_service import QueryExecutionService


import logging

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/bi", tags=["bi"])


@router.post("/ask", response_model=AskResponse)
async def ask_bi(
    body: AskRequest,
    request: Request,
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        orchestrator = OrchestratorAgent(
            metadata_catalog=MetadataCatalogService(),
            query_executor=QueryExecutionService(),
            session=db,
        )
        return await orchestrator.run(request=request, req_ctx=ctx, org=ctx.organization, body=body)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    except TimeoutError:
        raise HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail="Query timed out") from None
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"BI execution failed: {e}") from e

from app.agents.dashboard_agent import DashboardAgent
from pydantic import BaseModel
from sqlalchemy import select, delete
from app.models.runtime import QueryHistory, PinnedChart

class GenerateDashboardRequest(BaseModel):
    data_source_id: int | None = None

class PinnedChartCreate(BaseModel):
    title: str
    chart_spec: dict

@router.post("/generate-dashboard")
async def generate_dashboard(
    body: GenerateDashboardRequest,
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        # Resolve data source
        ds_id = None
        if body.data_source_id is not None:
            ds_id = body.data_source_id
        else:
            catalog = MetadataCatalogService()
            ds_id = await catalog.select_best_data_source_id(db, org=ctx.organization)

        agent = DashboardAgent()
        result = await agent.run(db=db, org=ctx.organization, data_source_id=ds_id)
        return result
    except Exception as e:
        logger.exception("Failed to generate dashboard")
        raise HTTPException(status_code=500, detail=str(e))

@router.get("/history")
async def get_history(
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: int = 20
):
    stmt = select(QueryHistory).where(
        QueryHistory.org_id == ctx.organization.id,
        QueryHistory.user_id == ctx.user_id
    ).order_by(QueryHistory.created_at.desc()).limit(limit)
    res = await db.execute(stmt)
    return res.scalars().all()

@router.get("/pinned-charts")
async def get_pinned_charts(
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    stmt = select(PinnedChart).where(
        PinnedChart.org_id == ctx.organization.id,
        PinnedChart.user_id == ctx.user_id
    ).order_by(PinnedChart.created_at.desc())
    res = await db.execute(stmt)
    return res.scalars().all()

@router.post("/pinned-charts")
async def pin_chart(
    body: PinnedChartCreate,
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    new_pin = PinnedChart(
        org_id=ctx.organization.id,
        user_id=ctx.user_id,
        title=body.title,
        chart_spec=body.chart_spec
    )
    db.add(new_pin)
    await db.commit()
    await db.refresh(new_pin)
    return new_pin

@router.delete("/pinned-charts/{id}")
async def unpin_chart(
    id: int,
    ctx: Annotated[RequestContext, Depends(require_permission("query_data"))],
    db: Annotated[AsyncSession, Depends(get_db)]
):
    stmt = delete(PinnedChart).where(
        PinnedChart.id == id,
        PinnedChart.org_id == ctx.organization.id,
        PinnedChart.user_id == ctx.user_id
    )
    await db.execute(stmt)
    await db.commit()
    return {"status": "unpinned"}


