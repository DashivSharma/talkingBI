"""Pydantic models for the BI agent orchestration pipeline."""

from __future__ import annotations

import uuid
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4096)
    # Optional override: if omitted we choose best ingested data source for this org.
    data_source_id: Optional[int] = None
    conversation_session_id: Optional[uuid.UUID] = None
    # Hard safety limit for returned rows.
    page_size: int = Field(default=200, ge=1, le=5000)
    history: list[dict[str, str]] = Field(default_factory=list, max_length=10)


class AskResponse(BaseModel):
    intent_type: str
    intent_confidence: float
    answer: str
    conversation_session_id: Optional[uuid.UUID] = None
    trace_id: Optional[uuid.UUID] = None
    insights: list[dict[str, Any]] = Field(default_factory=list)
    chart_specs: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    sql_used: list[dict[str, Any]] = Field(default_factory=list)
    sql_explanations: list[dict[str, Any]] = Field(default_factory=list)


class CleanQueryOut(BaseModel):
    cleaned_query: str


class IntentOut(BaseModel):
    intent_type: str
    confidence: float = Field(ge=0.0, le=1.0)
    required_agents: list[str] = Field(default_factory=list)
    # Optional extracted entities used by later agents (best-effort).
    metric_keywords: list[str] = Field(default_factory=list)
    time_range_keyword: Optional[str] = None
    comparison_keyword: Optional[str] = None
    top_n: Optional[int] = None


class PlanStep(BaseModel):
    id: str
    kind: str
    # Human hint for SQL agent.
    task_hint: str
    # Extraction that can speed up SQL generation.
    metric_keywords: list[str] = Field(default_factory=list)
    dimension_keyword: Optional[str] = None
    time_range_keyword: Optional[str] = None
    top_n: Optional[int] = None


class ExecutionPlanOut(BaseModel):
    intent_type: str
    steps: list[PlanStep]
    fallback_plan: Optional["ExecutionPlanOut"] = None


class SqlCandidate(BaseModel):
    sql: str
    confidence: float = Field(ge=0.0, le=1.0)
    tables_used: list[str] = Field(default_factory=list)
    # Which data source this SQL runs against.
    data_source_id: int
    llm_latency_ms: float = 0.0
    token_usage: dict[str, int] = Field(default_factory=dict)
    reasoning: Optional[str] = None


class SqlValidationOut(BaseModel):
    is_allowed: bool
    reason: Optional[str] = None
    sql_adjusted: Optional[str] = None
    optimization_notes: list[str] = Field(default_factory=list)
    risk_score: float = 0.0


class ExecutedStepOut(BaseModel):
    step_id: str
    row_count: int
    rows: list[dict[str, Any]]
    # A hint for the insight agent.
    result_shape: Optional[str] = None


class OrchestratorResult(BaseModel):
    intent: IntentOut
    plan: ExecutionPlanOut
    executed: list[ExecutedStepOut]
    sql_used: list[dict[str, Any]]
    sql_explanations: list[dict[str, Any]] = Field(default_factory=list)
    insights: list[dict[str, Any]]
    reasoning: Optional[str] = None
    chart_specs: list[dict[str, Any]] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    response_text: str
    trace_id: Optional[uuid.UUID] = None
    conversation_session_id: Optional[uuid.UUID] = None


class ContextAttachment(BaseModel):
    org_public_id: uuid.UUID
    user_id: int
    role: str
    permissions: list[str] = Field(default_factory=list)
