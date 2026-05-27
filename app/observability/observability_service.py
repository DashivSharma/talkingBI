"""
app/observability/observability_service.py

Observability Service — centralized telemetry for Talking BI.

Tracks:
- Query lifecycle: total wall time, LLM latency, SQL execution time.
- Agent execution: per-agent timing and success/failure.
- LLM calls: model, tokens, latency, retries.
- Failures and retries across the pipeline.

Writes to:
- query_logs table (one row per /bi/ask invocation)
- agent_logs table (one row per agent step)

Design:
- All writes are fire-and-forget (non-blocking) — observability must
  never impact pipeline latency or reliability.
- Structured as a service injected via FastAPI dependency, not middleware,
  so agents can call it directly with typed data.
- Does not store any raw query result data — only metadata/metrics.
"""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class AgentTrace:
    """
    Context manager for tracing a single agent's execution.

    Usage:
        async with observability.trace_agent(db, query_log_id, "sql_agent") as trace:
            result = await sql_agent.run(...)
            trace.mark_success()
    """

    def __init__(
        self,
        observability: "ObservabilityService",
        db: AsyncSession,
        query_log_id: Optional[UUID],
        agent_name: str,
        org_id: Optional[UUID],
    ):
        self.observability = observability
        self.db = db
        self.query_log_id = query_log_id
        self.agent_name = agent_name
        self.org_id = org_id
        self._start: float = 0.0
        self._success: bool = False
        self._error: Optional[str] = None

    def mark_success(self) -> None:
        self._success = True

    def mark_failure(self, error: str) -> None:
        self._success = False
        self._error = error

    async def __aenter__(self) -> "AgentTrace":
        self._start = time.monotonic()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        duration_ms = (time.monotonic() - self._start) * 1000
        error_msg = self._error or (str(exc_val) if exc_val else None)
        success = self._success and exc_type is None

        await self.observability._write_agent_log(
            db=self.db,
            query_log_id=self.query_log_id,
            org_id=self.org_id,
            agent_name=self.agent_name,
            duration_ms=duration_ms,
            success=success,
            error_message=error_msg,
        )
        # Do not suppress exceptions
        return False


class ObservabilityService:
    """
    Writes structured telemetry to query_logs and agent_logs tables.

    All write operations catch exceptions internally — observability must
    never raise errors that disrupt the BI pipeline.
    """

    # ------------------------------------------------------------------
    # Query-level logging
    # ------------------------------------------------------------------

    async def start_query_log(
        self,
        db: AsyncSession,
        org_id: UUID,
        user_id: UUID,
        question: str,
        session_id: Optional[UUID] = None,
    ) -> UUID:
        """
        Create a query_logs row at the start of a /bi/ask request.

        Returns:
            query_log_id — passed to all subsequent agent trace calls.
        """
        log_id = uuid4()
        try:
            await db.execute(
                text(
                    """
                    INSERT INTO query_logs
                        (id, org_id, user_id, session_id, question,
                         status, created_at)
                    VALUES
                        (:id, :org_id, :user_id, :session_id, :question,
                         'running', NOW())
                    """
                ),
                {
                    "id": str(log_id),
                    "org_id": str(org_id),
                    "user_id": str(user_id),
                    "session_id": str(session_id) if session_id else None,
                    "question": question[:1000],
                },
            )
            await db.commit()
        except Exception as exc:
            logger.error("Failed to start query log: %s", exc)
        return log_id

    async def complete_query_log(
        self,
        db: AsyncSession,
        log_id: UUID,
        total_ms: float,
        llm_ms: float,
        sql_ms: float,
        success: bool,
        error_message: Optional[str] = None,
        sql_used: Optional[str] = None,
        result_row_count: int = 0,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
    ) -> None:
        """
        Finalize the query_logs row with timing and outcome data.
        """
        try:
            await db.execute(
                text(
                    """
                    UPDATE query_logs SET
                        status = :status,
                        total_ms = :total_ms,
                        llm_ms = :llm_ms,
                        sql_ms = :sql_ms,
                        error_message = :error_message,
                        sql_used = :sql_used,
                        result_row_count = :result_row_count,
                        prompt_tokens = :prompt_tokens,
                        completion_tokens = :completion_tokens,
                        completed_at = NOW()
                    WHERE id = :id
                    """
                ),
                {
                    "id": str(log_id),
                    "status": "success" if success else "error",
                    "total_ms": total_ms,
                    "llm_ms": llm_ms,
                    "sql_ms": sql_ms,
                    "error_message": (error_message or "")[:2000],
                    "sql_used": sql_used,
                    "result_row_count": result_row_count,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                },
            )
            await db.commit()
        except Exception as exc:
            logger.error("Failed to complete query log %s: %s", log_id, exc)

    # ------------------------------------------------------------------
    # Agent-level tracing
    # ------------------------------------------------------------------

    def trace_agent(
        self,
        db: AsyncSession,
        query_log_id: Optional[UUID],
        agent_name: str,
        org_id: Optional[UUID] = None,
    ) -> AgentTrace:
        """
        Returns an async context manager that automatically logs agent timing.

        Usage:
            async with obs.trace_agent(db, log_id, "sql_agent") as trace:
                result = await agent.run(...)
                trace.mark_success()
        """
        return AgentTrace(
            observability=self,
            db=db,
            query_log_id=query_log_id,
            agent_name=agent_name,
            org_id=org_id,
        )

    async def _write_agent_log(
        self,
        db: AsyncSession,
        query_log_id: Optional[UUID],
        org_id: Optional[UUID],
        agent_name: str,
        duration_ms: float,
        success: bool,
        error_message: Optional[str],
    ) -> None:
        """Internal — writes one agent_logs row. Never raises."""
        try:
            await db.execute(
                text(
                    """
                    INSERT INTO agent_logs
                        (id, query_log_id, org_id, agent_name,
                         duration_ms, success, error_message, created_at)
                    VALUES
                        (:id, :query_log_id, :org_id, :agent_name,
                         :duration_ms, :success, :error_message, NOW())
                    """
                ),
                {
                    "id": str(uuid4()),
                    "query_log_id": str(query_log_id) if query_log_id else None,
                    "org_id": str(org_id) if org_id else None,
                    "agent_name": agent_name,
                    "duration_ms": duration_ms,
                    "success": success,
                    "error_message": (error_message or "")[:2000],
                },
            )
            await db.commit()
        except Exception as exc:
            logger.error("Failed to write agent log for %s: %s", agent_name, exc)

    # ------------------------------------------------------------------
    # LLM call tracking (called by LLMClient)
    # ------------------------------------------------------------------

    async def record_llm_call(
        self,
        org_id: Optional[UUID],
        label: str,
        model: str,
        latency_ms: float,
        prompt_tokens: int,
        completion_tokens: int,
        retries: int,
        success: bool,
        error: Optional[str] = None,
    ) -> None:
        """
        Record an LLM API call to agent_logs with 'llm:' prefix.
        This keeps LLM telemetry consistent with agent telemetry.
        Intentionally lightweight — no DB session required (uses logging).
        """
        status = "ok" if success else "error"
        logger.info(
            "LLM_CALL label=%s model=%s org=%s status=%s latency_ms=%.1f "
            "prompt_tokens=%d completion_tokens=%d retries=%d error=%s",
            label, model, org_id, status, latency_ms,
            prompt_tokens, completion_tokens, retries, error or "",
        )
        # In a future iteration, this can write to a dedicated llm_call_logs table
        # or emit to an external metrics system (Datadog, Prometheus, etc.)
