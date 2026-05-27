"""Orchestrator agent: dynamic pipeline execution + retries/fallbacks."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request
from fastapi.encoders import jsonable_encoder

logger = logging.getLogger(__name__)


from app.agents.interaction_agent import InteractionAgent
from app.agents.intent_agent import IntentAgent
from app.agents.planner_agent import PlannerAgent
from app.agents.query_validator_agent import QueryValidatorAgent
from app.agents.sql_agent import SQLAgent
from app.agents.insight_agent import InsightAgent
from app.agents.reasoning_agent import ReasoningAgent
from app.agents.chart_agent import ChartAgent
from app.agents.recommendation_agent import RecommendationAgent
from app.agents.response_agent import ResponseAgent
from app.agents.pipeline_models import (
    AskRequest,
    AskResponse,
    CleanQueryOut,
    ContextAttachment,
    ExecutionPlanOut,
    ExecutedStepOut,
    IntentOut,
    OrchestratorResult,
    PlanStep,
    SqlCandidate,
)
from app.models.organization import Organization
from app.core.deps import RequestContext
from app.services.metadata_catalog_service import MetadataCatalogService
from app.services.query_execution_service import QueryExecutionService


class OrchestratorAgent:
    def __init__(
        self,
        *,
        metadata_catalog: MetadataCatalogService,
        query_executor: QueryExecutionService,
        session: AsyncSession,
    ) -> None:
        self.metadata_catalog = metadata_catalog
        self.query_executor = query_executor
        self.session = session

        # Agents
        self.interaction = InteractionAgent()
        self.intent_agent = IntentAgent()
        self.planner = PlannerAgent()
        self.validator = QueryValidatorAgent()
        self.sql_agent = SQLAgent(metadata=metadata_catalog)
        self.insight_agent = InsightAgent()
        self.reasoning_agent = ReasoningAgent()
        self.chart_agent = ChartAgent()
        self.recommendation_agent = RecommendationAgent()
        self.response_agent = ResponseAgent()

    async def run(
        self,
        *,
        request: Request,
        req_ctx: RequestContext,
        org: Organization,
        body: AskRequest,
    ) -> AskResponse:
        # Interaction agent: clean query + attach context.
        attachment = ContextAttachment(
            org_public_id=req_ctx.org_public_id,
            user_id=req_ctx.user_id,
            role=req_ctx.role_slug,
            permissions=req_ctx.permissions,
        )

        cleaned = await self.interaction.run(body, attachment=attachment)
        intent = await self.intent_agent.run(cleaned=cleaned)
        plan = await self.planner.run(cleaned=cleaned, intent=intent)

        # Orchestrator decides data source id (tenant-scoped selection).
        data_source_id = await self.metadata_catalog.select_best_data_source_id(
            self.session,
            org=org,
            requested_data_source_id=body.data_source_id,
        )

        executed_steps: list[ExecutedStepOut] = []
        sql_used: list[dict[str, Any]] = []

        # Execute planned steps in order.
        for step in plan.steps:
            # Retries: one retry on recoverable errors (SQL generation/execution).
            for attempt in (1, 2):
                try:
                    candidate = await self.sql_agent.run(
                        session=self.session,
                        org=org,
                        step=step,
                        data_source_id=data_source_id,
                        page_size=body.page_size,
                    )
                    validation = await self.validator.run(candidate=candidate, page_size=body.page_size)
                    if not validation.is_allowed or not validation.sql_adjusted:
                        raise ValueError(f"SQL blocked: {validation.reason}")

                    result = await self.query_executor.execute_select(
                        self.session,
                        org_id=org.id,
                        data_source_id=data_source_id,
                        sql=validation.sql_adjusted,
                    )

                    rows = result.get("rows", [])
                    executed_steps.append(
                        ExecutedStepOut(
                            step_id=step.id,
                            row_count=result.get("row_count", len(rows)),
                            rows=rows,
                            result_shape=step.kind,
                        )
                    )
                    sql_used.append(
                        {
                            "step_id": step.id,
                            "data_source_id": data_source_id,
                            "confidence": candidate.confidence,
                            "sql": validation.sql_adjusted,
                        }
                    )
                    break
                except Exception as e:
                    if attempt == 2:
                        executed_steps.append(
                            ExecutedStepOut(step_id=step.id, row_count=0, rows=[], result_shape=step.kind)
                        )
                        sql_used.append({"step_id": step.id, "data_source_id": data_source_id, "error": str(e)})

        # Insights / reasoning / chart / recommendations.
        insights = await self.insight_agent.run(intent_type=intent.intent_type, executed=executed_steps)
        reasoning = None
        if intent.intent_type in ("root_cause_query", "trend_query", "comparison_query", "insight_query"):
            reasoning = await self.reasoning_agent.run(
                intent_type=intent.intent_type,
                cleaned_query=cleaned.cleaned_query,
                insights=insights,
            )

        chart_specs = await self.chart_agent.run(
            executed=executed_steps, 
            intent_type=intent.intent_type,
            top_n=intent.top_n
        )
        recommendations = await self.recommendation_agent.run(insights=insights, reasoning=reasoning)

        orchestrator_result = OrchestratorResult(
            intent=intent,
            plan=plan,
            executed=executed_steps,
            sql_used=sql_used,
            insights=insights,
            reasoning=reasoning,
            chart_specs=chart_specs,
            recommendations=recommendations,
            response_text="",
        )

        response_payload = await self.response_agent.run(
            result=orchestrator_result,
            query=cleaned.cleaned_query
        )

        # 5. Persist History (One-shot Dashboard Style)
        try:
            from app.models.runtime import QueryHistory
            history_entry = QueryHistory(
                org_id=org.id,
                user_id=req_ctx.user_id,
                data_source_id=data_source_id,
                natural_language_query=cleaned.cleaned_query,
                generated_sql=sql_used[0].get("sql") if sql_used else None,
                # Store enough state to reconstruct the entire dashboard page
                insights_json=jsonable_encoder({
                    "answer": response_payload["answer"],
                    "insights": insights,
                    "chart_specs": chart_specs,
                    "recommendations": recommendations,
                    "sql_used": sql_used
                }),
                execution_status="succeeded" if executed_steps and any(s.rows for s in executed_steps) else "failed"
            )
            self.session.add(history_entry)
            await self.session.commit()
        except Exception as pe:
            logger.error("Failed to persist query history: %s", pe)
            await self.session.rollback()

        return AskResponse(
            intent_type=intent.intent_type,
            intent_confidence=intent.confidence,
            answer=response_payload["answer"],
            insights=insights,
            chart_specs=chart_specs,
            recommendations=recommendations,
            sql_used=sql_used,
        )

