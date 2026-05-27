"""
app/agents/error_agent.py

Error Recovery Agent — handles pipeline failures gracefully.

Responsibilities:
1. Classify the error type (SQL error, timeout, empty result, LLM failure).
2. Attempt one recovery action (retry, simplify query, fallback SQL).
3. Generate a user-friendly failure response if recovery fails.
4. Log the failure to agent_failures via MemoryService.

Design:
- Called by the Orchestrator Agent when any pipeline step fails.
- Never raises — always returns an ErrorRecoveryResult with either
  a recovered value or a friendly error message.
- Integrates with the existing orchestrator retry pattern.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class ErrorType(str, Enum):
    SQL_ERROR = "sql_error"
    TIMEOUT = "timeout"
    EMPTY_RESULT = "empty_result"
    LLM_FAILURE = "llm_failure"
    PERMISSION_DENIED = "permission_denied"
    METADATA_MISSING = "metadata_missing"
    UNKNOWN = "unknown"


@dataclass
class ErrorRecoveryResult:
    """Result from the Error Recovery Agent."""
    recovered: bool
    """True if a recovery action succeeded."""

    error_type: ErrorType
    """Classified error type."""

    user_message: str
    """Safe, friendly message for the end user."""

    recovery_sql: Optional[str] = None
    """Simplified SQL if recovery produced an alternative query."""

    recovery_action: Optional[str] = None
    """Description of what recovery was attempted."""

    technical_detail: Optional[str] = None
    """Internal detail for logging (not shown to user)."""


class ErrorAgent:
    """
    Error Recovery Agent for the Talking BI pipeline.

    Integration point:
        Called from OrchestratorAgent._handle_step_failure(error, context).
    """

    # SQL error substrings that map to recoverable patterns
    _SQL_COLUMN_NOT_FOUND = re.compile(
        r"column[s]?\s+.+?\s+(does not exist|not found|unknown)", re.IGNORECASE
    )
    _SQL_TABLE_NOT_FOUND = re.compile(
        r"(relation|table)\s+.+?\s+(does not exist|not found)", re.IGNORECASE
    )
    _SQL_SYNTAX_ERROR = re.compile(
        r"(syntax error|parse error|unexpected token)", re.IGNORECASE
    )
    _SQL_TIMEOUT = re.compile(
        r"(timeout|canceling statement|statement timeout)", re.IGNORECASE
    )
    _SQL_PERMISSION = re.compile(
        r"(permission denied|access denied|not authorized)", re.IGNORECASE
    )

    async def handle(
        self,
        error: Exception,
        agent_name: str,
        original_sql: Optional[str],
        question: str,
        org_id: UUID,
        session_id: Optional[UUID],
        db: AsyncSession,
        memory_service: Optional[Any] = None,  # MemoryService, avoid circular import
    ) -> ErrorRecoveryResult:
        """
        Main entry point for error recovery.

        Args:
            error: The original exception.
            agent_name: Which agent raised the error.
            original_sql: The SQL that failed (if applicable).
            question: Original user question.
            org_id: Tenant identifier.
            session_id: Current conversation session.
            db: Async DB session for logging.
            memory_service: Optional MemoryService for failure recording.

        Returns:
            ErrorRecoveryResult — always returns, never raises.
        """
        error_str = str(error)
        error_type = self._classify_error(error_str)

        logger.warning(
            "ErrorAgent handling %s from agent '%s': %s",
            error_type.value, agent_name, error_str[:200],
        )

        # Record failure for observability
        if memory_service:
            try:
                await memory_service.record_agent_failure(
                    db=db,
                    session_id=session_id,
                    org_id=org_id,
                    agent_name=agent_name,
                    error_message=error_str,
                    input_payload=original_sql,
                )
            except Exception as log_exc:
                logger.error("Failed to log agent failure: %s", log_exc)

        # Attempt recovery based on error type
        recovery_result = await self._attempt_recovery(
            error_type=error_type,
            error_str=error_str,
            original_sql=original_sql,
            question=question,
        )

        return recovery_result

    # ------------------------------------------------------------------
    # Error classification
    # ------------------------------------------------------------------

    def _classify_error(self, error_str: str) -> ErrorType:
        """Map error string to a known error type for targeted recovery."""
        if self._SQL_TIMEOUT.search(error_str):
            return ErrorType.TIMEOUT
        if self._SQL_PERMISSION.search(error_str):
            return ErrorType.PERMISSION_DENIED
        if self._SQL_COLUMN_NOT_FOUND.search(error_str):
            return ErrorType.SQL_ERROR
        if self._SQL_TABLE_NOT_FOUND.search(error_str):
            return ErrorType.SQL_ERROR
        if self._SQL_SYNTAX_ERROR.search(error_str):
            return ErrorType.SQL_ERROR
        if "llm" in error_str.lower() or "openai" in error_str.lower():
            return ErrorType.LLM_FAILURE
        if "no rows" in error_str.lower() or "empty" in error_str.lower():
            return ErrorType.EMPTY_RESULT
        if "metadata" in error_str.lower() or "no tables" in error_str.lower():
            return ErrorType.METADATA_MISSING
        return ErrorType.UNKNOWN

    # ------------------------------------------------------------------
    # Recovery strategies
    # ------------------------------------------------------------------

    async def _attempt_recovery(
        self,
        error_type: ErrorType,
        error_str: str,
        original_sql: Optional[str],
        question: str,
    ) -> ErrorRecoveryResult:
        """Dispatch to the appropriate recovery strategy."""

        if error_type == ErrorType.TIMEOUT:
            return self._recover_timeout(original_sql)

        if error_type == ErrorType.SQL_ERROR:
            return self._recover_sql_error(original_sql, error_str)

        if error_type == ErrorType.EMPTY_RESULT:
            return self._recover_empty_result(question)

        if error_type == ErrorType.LLM_FAILURE:
            return self._recover_llm_failure()

        if error_type == ErrorType.PERMISSION_DENIED:
            return ErrorRecoveryResult(
                recovered=False,
                error_type=error_type,
                user_message=(
                    "You don't have permission to access this data. "
                    "Please contact your administrator."
                ),
                technical_detail=error_str,
            )

        if error_type == ErrorType.METADATA_MISSING:
            return ErrorRecoveryResult(
                recovered=False,
                error_type=error_type,
                user_message=(
                    "Your data source hasn't been connected or its metadata hasn't been "
                    "ingested yet. Please ask your administrator to connect and sync your "
                    "data source first."
                ),
                technical_detail=error_str,
            )

        # Generic fallback
        return ErrorRecoveryResult(
            recovered=False,
            error_type=ErrorType.UNKNOWN,
            user_message=(
                "I encountered an unexpected error while processing your request. "
                "Please try rephrasing your question or contact support."
            ),
            technical_detail=error_str,
        )

    def _recover_timeout(self, original_sql: Optional[str]) -> ErrorRecoveryResult:
        """
        Recovery: reduce query scope with aggressive LIMIT and sampling.
        """
        if not original_sql:
            return ErrorRecoveryResult(
                recovered=False,
                error_type=ErrorType.TIMEOUT,
                user_message=(
                    "Your query took too long to execute. "
                    "Try asking about a smaller date range or fewer columns."
                ),
            )

        # Attempt to reduce the LIMIT to 100 rows
        simplified = re.sub(r"\bLIMIT\s+\d+", "LIMIT 100", original_sql, flags=re.IGNORECASE)
        if simplified == original_sql:
            simplified = original_sql.rstrip(";") + "\nLIMIT 100"

        return ErrorRecoveryResult(
            recovered=True,
            error_type=ErrorType.TIMEOUT,
            user_message=(
                "Your query was taking too long, so I simplified it to return "
                "the first 100 results."
            ),
            recovery_sql=simplified,
            recovery_action="Reduced LIMIT to 100 for timeout recovery",
        )

    def _recover_sql_error(
        self, original_sql: Optional[str], error_str: str
    ) -> ErrorRecoveryResult:
        """
        Recovery: strip problematic column references or aliases.
        """
        if not original_sql:
            return ErrorRecoveryResult(
                recovered=False,
                error_type=ErrorType.SQL_ERROR,
                user_message=(
                    "I couldn't generate a valid query for your question. "
                    "Try rephrasing with specific column or table names."
                ),
                technical_detail=error_str,
            )

        # Attempt: strip aliases and complex expressions, use SELECT *
        table_match = re.search(r"\bFROM\s+(\w+)", original_sql, re.IGNORECASE)
        if table_match:
            table_name = table_match.group(1)
            simplified = f"SELECT * FROM {table_name} LIMIT 50"
            return ErrorRecoveryResult(
                recovered=True,
                error_type=ErrorType.SQL_ERROR,
                user_message=(
                    "I had trouble with the exact columns requested, so I'm showing "
                    f"a sample of data from {table_name} instead."
                ),
                recovery_sql=simplified,
                recovery_action=f"Fell back to SELECT * FROM {table_name} LIMIT 50",
                technical_detail=error_str,
            )

        return ErrorRecoveryResult(
            recovered=False,
            error_type=ErrorType.SQL_ERROR,
            user_message=(
                "The query couldn't be executed. Please check that your question "
                "refers to valid tables and columns in your connected data source."
            ),
            technical_detail=error_str,
        )

    def _recover_empty_result(self, question: str) -> ErrorRecoveryResult:
        """
        Recovery: empty results are not an error — inform the user gracefully.
        """
        return ErrorRecoveryResult(
            recovered=True,   # Pipeline succeeded; result is simply empty
            error_type=ErrorType.EMPTY_RESULT,
            user_message=(
                "Your query ran successfully, but no data matched your criteria. "
                "Try broadening the date range, removing filters, or checking "
                "that the relevant data has been loaded."
            ),
            recovery_action="Returned empty result with user guidance",
        )

    def _recover_llm_failure(self) -> ErrorRecoveryResult:
        """Recovery: LLM unavailable — suggest retry."""
        return ErrorRecoveryResult(
            recovered=False,
            error_type=ErrorType.LLM_FAILURE,
            user_message=(
                "The AI service is temporarily unavailable. "
                "Please try again in a moment. If the issue persists, "
                "contact your administrator."
            ),
            recovery_action="LLM failure — no automatic recovery possible",
        )
