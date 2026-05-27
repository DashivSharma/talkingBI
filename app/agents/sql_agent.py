"""SQL agent: uses LLM + metadata context to generate safe SELECT statements."""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.pipeline_models import PlanStep, SqlCandidate
from app.models.organization import Organization
from app.services.metadata_catalog_service import MetadataCatalogService
from app.ai.llm_client import LLMClient
from app.core.ai_config import get_ai_config
from app.core.security_hardening import sanitize_sql
from app.core.database import AsyncSessionLocal

logger = logging.getLogger(__name__)


class SQLAgent:
    def __init__(self, *, metadata: MetadataCatalogService) -> None:
        self.metadata = metadata
        config = get_ai_config()

        # Qwen2.5-Coder for SQL — strict schema following, no column hallucination
        import os
        from app.core.ai_config import AIConfig
        sql_config = AIConfig(
            provider="ollama",
            gemini_api_key="",
            gemini_model="gemini-1.5-flash",
            ollama_model=os.getenv("OLLAMA_SQL_MODEL", "qwen2.5-coder:7b"),
            ollama_base_url=config.ollama_base_url,
            ollama_timeout_seconds=120.0,
            temperature=0.0,
            max_tokens=512,
            max_retries=2,
            retry_backoff_base=2.0,
            rag_enabled=False,
            vector_store_type="none",
        )
        self.llm = LLMClient(config=sql_config)

    async def run(
        self,
        *,
        session: AsyncSession,
        org: Organization,
        step: PlanStep,
        data_source_id: int,
        page_size: int,
    ) -> SqlCandidate:
        # Step 1: Load ALL metadata for this org/data source
        schema_context = await self._build_schema_context(
            session=session,
            org=org,
            data_source_id=data_source_id,
        )

        if not schema_context:
            raise ValueError("No metadata found for this data source. Please ingest first.")

        # Step 2: Build prompt with full metadata context
        system_prompt = (
            "You are an expert SQL engineer for PostgreSQL.\n"
            "YOUR RESPONSE MUST START WITH 'SELECT' — nothing before it.\n"
            "Generate ONE single SELECT statement only.\n\n"
            "STRICT RULES:\n"
            "1. Use ONLY the exact table names and column names listed in <schema>\n"
            "2. NEVER invent column names — only use what is in <schema>\n"
            "3. EXTREMELY IMPORTANT: When joining tables, you MUST prefix EVERY SINGLE column reference with its table alias (e.g., SELECT details.payment_mode, COUNT(orders.order_id) ...) to prevent AmbiguousColumnError.\n"
            "4. Output raw SQL only — no markdown, no backticks, no explanation\n"
            "5. Always include LIMIT\n"
            "6. Start with SELECT — no WITH, no comments, no blank lines before SELECT\n\n"
            "ANALYTICAL REASONING:\n"
            "- For 'Top N' requests (e.g., 'top 5', 'best 10'), YOU MUST USE THAT EXACT NUMBER AS THE LIMIT (e.g., LIMIT 5). Do not use the default page_size for these.\n"
            "- For 'Top' queries, YOU MUST ORDER BY THE RELEVANT METRIC DESCENDING (e.g., ORDER BY profit DESC).\n"
            "- For 'High X but Low Y' requests, include both metrics in SELECT and ORDER BY X DESC, Y ASC.\n"
            "- If the request implies efficiency or quality, consider calculating a ratio (e.g., SUM(profit)/NULLIF(SUM(sales), 0) AS margin).\n"
            "- Always aggregate by the dimension provided (GROUP BY).\n"
            "- CRITICAL FILTERING RULE: If the user provides a specific value (e.g., 'category electronics'), YOU MUST find the corresponding column (e.g., category) and add a WHERE clause using ILIKE (e.g., WHERE category ILIKE 'electronics'). DO NOT assume column values match exactly.\n\n"
            f"{schema_context}"
        )

        metrics_str = ", ".join(step.metric_keywords) if step.metric_keywords else "any"
        user_message = (
            f"Task: {step.task_hint}\n"
            f"Metrics involved: {metrics_str}\n"
            f"Time range: {step.time_range_keyword or 'all time'}\n"
            f"Dimension: {step.dimension_keyword or 'none'}\n"
            f"Max rows: {page_size}\n\n"
            "CRITICAL REMINDERS:\n"
            "- The 'details' table does NOT have order_date — only 'orders' has order_date\n"
            "- To filter by date you MUST join details with orders on order_id\n"
            "- For comparisons use: JOIN orders ON details.order_id = orders.order_id\n"
            "- NEVER use unaliased columns for joins! You MUST write COUNT(details.order_id) NEVER COUNT(order_id) to avoid AmbiguousColumnError.\n\n"
            "Generate the most accurate analytical SQL:"
        )

        # Step 3: Call LLM
        try:
            response = await self.llm.complete(
                messages=[{"role": "user", "content": user_message}],
                system_prompt=system_prompt,
                temperature=0.1,
                max_tokens=512,
            )
            raw_sql = self._extract_sql(response.content)
        except Exception as exc:
            logger.error("LLM SQL generation failed: %s", exc)
            raise ValueError(f"LLM failed to generate SQL: {exc}")

        # Step 4: Sanitize
        san = sanitize_sql(raw_sql)
        if not san.is_safe:
            raise ValueError(f"Generated SQL failed safety check: {san.violations}")

        # Step 5: Add LIMIT if missing or use step.top_n
        import re
        limit_to_use = step.top_n or page_size
        if not re.search(r"\bLIMIT\b", raw_sql, re.IGNORECASE):
            raw_sql = raw_sql.rstrip(";") + f"\nLIMIT {limit_to_use}"
        elif step.top_n:
            # Overwrite if explicitly requested top N
            raw_sql = re.sub(r"\bLIMIT\s+\d+", f"LIMIT {limit_to_use}", raw_sql, flags=re.IGNORECASE, count=1)

        return SqlCandidate(
            sql=san.sanitized_sql or raw_sql,
            confidence=0.85,
            tables_used=self._extract_tables(raw_sql),
            data_source_id=data_source_id,
            llm_latency_ms=response.latency_ms,
            token_usage={
                "prompt": response.usage.prompt_tokens,
                "completion": response.usage.completion_tokens,
            },
            reasoning=None,
        )

    async def _build_schema_context(
    self,
    session: AsyncSession,
    org: Organization,
    data_source_id: int,
) -> str:
        """
        Load all tables and columns from metadata catalog and format
        as a schema block for the LLM prompt.
        Uses a fresh independent DB session to avoid transaction state conflicts.
        """
        from sqlalchemy import text
        from app.core.database import AsyncSessionLocal

        async with AsyncSessionLocal() as fresh_session:
            try:
                # Load tables
                tables_result = await fresh_session.execute(
                    text(
                        """
                        SELECT id, table_name, schema_name
                        FROM tables_metadata
                        WHERE org_id = :org_id AND data_source_id = :ds_id
                        ORDER BY table_name
                        """
                    ),
                    {"org_id": org.id, "ds_id": data_source_id},
                )
                tables = tables_result.fetchall()

                if not tables:
                    logger.error(
                        "No tables found in metadata for org_id=%s data_source_id=%s",
                        org.id, data_source_id
                    )
                    return ""

                lines = ["<schema>"]

                for table in tables:
                    lines.append(f"\nTABLE: {table.table_name}")

                    # Load columns with semantic types
                    cols_result = await fresh_session.execute(
                        text(
                            """
                            SELECT
                                cm.column_name,
                                cm.data_type,
                                COALESCE(cs.semantic_type, 'unknown') as semantic_type,
                                cs.description
                            FROM columns_metadata cm
                            LEFT JOIN column_semantics cs
                                ON cs.column_metadata_id = cm.id
                            WHERE cm.table_metadata_id = :table_id
                            ORDER BY cm.column_name
                            """
                        ),
                        {"table_id": table.id},
                    )
                    cols = cols_result.fetchall()

                    for col in cols:
                        desc = f" — {col.description}" if col.description else ""
                        lines.append(
                            f"  {col.column_name} ({col.data_type}, {col.semantic_type}){desc}"
                        )

                # Load relationships — join to get actual names from IDs
                rels_result = await fresh_session.execute(
                    text(
                        """
                        SELECT
                            ft.table_name AS from_table,
                            fc.column_name AS from_column,
                            tt.table_name AS to_table,
                            tc.column_name AS to_column
                        FROM relationships r
                        JOIN tables_metadata ft ON ft.id = r.from_table_id
                        JOIN columns_metadata fc ON fc.id = r.from_column_id
                        JOIN tables_metadata tt ON tt.id = r.to_table_id
                        JOIN columns_metadata tc ON tc.id = r.to_column_id
                        WHERE r.org_id = :org_id AND r.data_source_id = :ds_id
                        """
                    ),
                    {"org_id": org.id, "ds_id": data_source_id},
                )
                rels = rels_result.fetchall()

                if rels:
                    lines.append("\nRELATIONSHIPS (use these for JOINs):")
                    for rel in rels:
                        lines.append(
                            f"  {rel.from_table}.{rel.from_column} → "
                            f"{rel.to_table}.{rel.to_column}"
                        )

                lines.append("</schema>")
                result = "\n".join(lines)
                logger.info("Schema context built: %s", result)
                return result

            except Exception as exc:
                logger.error("Failed to build schema context: %s", exc)
                return ""

    def _extract_sql(self, raw: str) -> str:
        """
        Extract the first valid SELECT statement from LLM output.
        Handles markdown fences, multiple statements, and extra explanation text.
        """
        import re

        # Strip markdown fences first
        fenced = re.search(r"```(?:sql)?\s*(.*?)```", raw, re.DOTALL | re.IGNORECASE)
        if fenced:
            raw = fenced.group(1).strip()

        # Split on semicolons and take the first SELECT statement
        statements = [s.strip() for s in raw.split(";") if s.strip()]
        for statement in statements:
            if re.match(r"^\s*SELECT\b", statement, re.IGNORECASE):
                return statement.strip()

        # No SELECT found — return raw and let validator handle it
        return raw.strip()

    def _extract_tables(self, sql: str) -> list[str]:
        """Extract table names mentioned in the SQL."""
        import re
        tables = re.findall(r"\bFROM\s+\"?(\w+)\"?", sql, re.IGNORECASE)
        tables += re.findall(r"\bJOIN\s+\"?(\w+)\"?", sql, re.IGNORECASE)
        return list(dict.fromkeys(tables))