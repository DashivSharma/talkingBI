"""
app/ai/sql_explainer.py

SQL Explainer — converts raw SQL into a plain-English business explanation.

Used by the Response Agent to add transparency to the BI answer:
"To answer your question, I looked at the orders table, grouped by month,
and calculated total revenue..."

Integrates with the orchestrator via dependency injection.
"""

from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

from app.ai.llm_client import LLMClient, LLMClientError

logger = logging.getLogger(__name__)


class SQLExplainer:
    """
    Translates a SQL SELECT statement into a business-friendly explanation.

    Design:
    - Uses a concise system prompt focused on non-technical language.
    - Caps explanation at ~3 sentences for UX readability.
    - Returns a fallback string on LLM failure (never crashes the pipeline).
    """

    SYSTEM_PROMPT = (
        "You are a BI assistant explaining a database query to a business user. "
        "Describe what the SQL query does in plain English, without using SQL keywords. "
        "Focus on: which data is being looked at, how it is grouped or filtered, "
        "and what is being measured. "
        "Keep the explanation to 2-3 sentences maximum. "
        "Do not include any SQL code in your response."
    )

    def __init__(self, llm_client: LLMClient):
        self.llm_client = llm_client

    async def explain(
        self,
        sql: str,
        question: str,
        org_id: Optional[UUID] = None,
    ) -> str:
        """
        Generate a plain-English explanation of the SQL query.

        Args:
            sql: The SELECT statement to explain.
            question: The original user question (for grounding).
            org_id: For observability tracing.

        Returns:
            Plain-English explanation string. Returns a fallback on error.
        """
        if not sql or not sql.strip():
            return "No query was executed."

        user_message = (
            f"Original question: {question}\n\n"
            f"SQL used:\n{sql}\n\n"
            "Please explain what this query does in plain business language."
        )

        try:
            response = await self.llm_client.complete(
                messages=[{"role": "user", "content": user_message}],
                system_prompt=self.SYSTEM_PROMPT,
                max_tokens=200,
                org_id=org_id,
                trace_label="sql_explainer",
            )
            return response.content.strip()

        except LLMClientError as exc:
            logger.warning("SQL explanation failed: %s", exc)
            # Graceful fallback — do not crash the pipeline
            return self._fallback_explanation(sql)

    def _fallback_explanation(self, sql: str) -> str:
        """
        Heuristic fallback when the LLM is unavailable.
        Extracts table names from the SQL for a minimal explanation.
        """
        import re
        tables = re.findall(r"\bFROM\s+(\w+)", sql, re.IGNORECASE)
        tables += re.findall(r"\bJOIN\s+(\w+)", sql, re.IGNORECASE)
        if tables:
            table_list = ", ".join(dict.fromkeys(tables))  # deduplicate, preserve order
            return f"This query retrieved data from {table_list}."
        return "This query retrieved data from your database."
