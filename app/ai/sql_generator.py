"""
app/ai/sql_generator.py

SQL Generator — converts a natural-language question into a validated,
metadata-grounded SELECT statement.

Pipeline:
1. RAGService builds the PromptContext (relevant tables/columns).
2. PromptBuilder constructs the LLM prompt.
3. LLMClient generates the SQL candidate.
4. Basic structural validation (SELECT-only, no semicolons, LIMIT present).
5. Returns SQLGenerationResult with SQL, confidence, and tables used.

This module integrates with the Orchestrator Agent and replaces/extends
the existing SQL Agent's generation step.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm_client import LLMClient, LLMClientError
from app.ai.prompt_builder import PromptBuilder, PromptContext, MemoryContext
from app.ai.rag_service import RAGService

logger = logging.getLogger(__name__)

# Regex patterns for structural SQL validation
_SELECT_RE = re.compile(r"^\s*SELECT\b", re.IGNORECASE)
_DANGEROUS_RE = re.compile(
    r"\b(DROP|DELETE|UPDATE|INSERT|TRUNCATE|ALTER|CREATE|GRANT|REVOKE|EXEC|EXECUTE)\b",
    re.IGNORECASE,
)
_LIMIT_RE = re.compile(r"\bLIMIT\s+\d+", re.IGNORECASE)
_SEMICOLON_SPLIT_RE = re.compile(r";\s*\S")  # multi-statement injection


@dataclass
class SQLGenerationResult:
    """Output of the SQL generation pipeline."""
    sql: str
    confidence: float                    # 0.0 – 1.0 estimated by structural quality
    tables_used: list[str] = field(default_factory=list)
    generation_error: Optional[str] = None
    token_usage_prompt: int = 0
    token_usage_completion: int = 0
    latency_ms: float = 0.0


class SQLGenerator:
    """
    Generates safe, metadata-grounded SQL for a user question.

    Integrates:
    - RAGService (metadata retrieval)
    - PromptBuilder (prompt construction)
    - LLMClient (generation)

    Does NOT execute the query — execution is delegated to
    query_execution_service via the orchestrator.
    """

    # Auto-inject LIMIT if LLM omits it
    DEFAULT_LIMIT = 500

    def __init__(
        self,
        llm_client: LLMClient,
        rag_service: RAGService,
        prompt_builder: PromptBuilder,
    ):
        self.llm_client = llm_client
        self.rag_service = rag_service
        self.prompt_builder = prompt_builder

    async def generate(
        self,
        question: str,
        org_id: UUID,
        user_id: UUID,
        user_role: str,
        permissions: list[str],
        org_name: str,
        dialect: str,
        db: AsyncSession,
        memory: Optional[MemoryContext] = None,
    ) -> SQLGenerationResult:
        """
        Full SQL generation pipeline.

        Args:
            question: Natural language question from the user.
            org_id: Tenant identifier.
            user_id: Requesting user.
            user_role: RBAC role string.
            permissions: List of permission strings.
            org_name: Display name for prompt context.
            dialect: Database dialect for SQL hints.
            db: Async SQLAlchemy session for metadata retrieval.
            memory: Optional prior conversation state.

        Returns:
            SQLGenerationResult — caller should validate/execute the SQL.
        """
        # Stage 1: Build metadata-grounded context via RAG
        try:
            prompt_ctx: PromptContext = await self.rag_service.build_prompt_context(
                question=question,
                org_id=org_id,
                user_id=user_id,
                user_role=user_role,
                permissions=permissions,
                org_name=org_name,
                dialect=dialect,
                db=db,
                memory=memory,
            )
        except Exception as exc:
            logger.error("RAG context build failed: %s", exc)
            return SQLGenerationResult(
                sql="",
                confidence=0.0,
                generation_error=f"Metadata retrieval failed: {exc}",
            )

        # Stage 2: Build LLM prompt
        system_prompt, messages = self.prompt_builder.build_sql_generation_prompt(prompt_ctx)

        # Stage 3: LLM generation
        try:
            llm_response = await self.llm_client.complete(
                messages=messages,
                system_prompt=system_prompt,
                org_id=org_id,
                trace_label="sql_generator",
            )
        except LLMClientError as exc:
            logger.error("LLM SQL generation failed: %s", exc)
            return SQLGenerationResult(
                sql="",
                confidence=0.0,
                generation_error=f"LLM generation failed: {exc}",
            )

        raw_sql = self._extract_sql(llm_response.content)

        # Stage 4: Structural validation + auto-fix
        validated_sql, confidence, error = self._validate_and_fix(raw_sql)

        tables_used = [t for t in prompt_ctx.tables if t.lower() in validated_sql.lower()]

        return SQLGenerationResult(
            sql=validated_sql,
            confidence=confidence,
            tables_used=tables_used,
            generation_error=error,
            token_usage_prompt=llm_response.usage.prompt_tokens,
            token_usage_completion=llm_response.usage.completion_tokens,
            latency_ms=llm_response.latency_ms,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_sql(self, raw: str) -> str:
        """
        Strip markdown fences and leading/trailing whitespace from LLM output.
        The SQL prompt instructs no fences, but this is a safety net.
        """
        # Remove ```sql ... ``` or ``` ... ``` blocks
        fenced = re.search(r"```(?:sql)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
        if fenced:
            return fenced.group(1).strip()
        return raw.strip()

    def _validate_and_fix(
        self, sql: str
    ) -> tuple[str, float, Optional[str]]:
        """
        Validate SQL structure and apply safe auto-fixes.

        Returns:
            (validated_sql, confidence_score, error_message_or_None)
        """
        if not sql:
            return sql, 0.0, "LLM returned empty SQL"

        # Must start with SELECT
        if not _SELECT_RE.match(sql):
            return sql, 0.0, "Generated SQL does not start with SELECT"

        # Block dangerous keywords
        danger_match = _DANGEROUS_RE.search(sql)
        if danger_match:
            return sql, 0.0, f"Dangerous keyword detected: {danger_match.group()}"

        # Block multi-statement injection
        if _SEMICOLON_SPLIT_RE.search(sql):
            return sql, 0.0, "Multi-statement SQL detected (injection risk)"

        confidence = 0.9

        # Auto-inject LIMIT if missing (degrade confidence slightly)
        if not _LIMIT_RE.search(sql):
            sql = sql.rstrip(";") + f"\nLIMIT {self.DEFAULT_LIMIT}"
            confidence = 0.75
            logger.info("Auto-injected LIMIT %d into generated SQL.", self.DEFAULT_LIMIT)

        # Strip trailing semicolons (single statement safety)
        sql = sql.rstrip(";").strip()

        return sql, confidence, None
