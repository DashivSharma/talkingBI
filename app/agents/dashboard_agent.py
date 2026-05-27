"""Dashboard agent: Generates a complete layout of KPIs and charts by dynamically analyzing the schema."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm_client import LLMClient
from app.core.ai_config import get_ai_config
from app.services.query_execution_service import QueryExecutionService
from app.agents.query_validator_agent import QueryValidatorAgent
from app.models.organization import Organization
from app.agents.sql_agent import SQLAgent
from app.services.metadata_catalog_service import MetadataCatalogService

logger = logging.getLogger(__name__)

class DashboardConfigOut(BaseModel):
    kpis: list[dict[str, Any]]
    charts: list[dict[str, Any]]

class DashboardAgent:
    def __init__(self) -> None:
        self.llm = LLMClient(config=get_ai_config())
        self.validator = QueryValidatorAgent(default_limit=100)
        self.sql_agent = SQLAgent(metadata=MetadataCatalogService())
        self.query_executor = QueryExecutionService()

    async def run(self, *, db: AsyncSession, org: Organization, data_source_id: int) -> dict[str, Any]:
        logger.info("Running Robust Generative Dashboard Agent")
        
        # Build schema once
        schema_text = await self.sql_agent._build_schema_context(db, org, data_source_id)
        if not schema_text.strip():
             raise ValueError("The metadata catalog is empty for this data source. Please go to the 'Data Sources' page and click 'Ingest' to index your tables first.")
        logger.info("DASHBOARD SCHEMA CONTEXT:\n%s", schema_text)
        
        # Pass 1: Generate 8 KPIs
        kpis = await self._generate_kpis(db, org, data_source_id, schema_text)
        
        # Pass 2: Generate 8 Charts
        charts = await self._generate_charts(db, org, data_source_id, schema_text)
        
        return {
            "kpis": kpis,
            "charts": charts
        }

    async def _generate_kpis(self, db: AsyncSession, org: Organization, data_source_id: int, schema_text: str) -> list[dict[str, Any]]:
        system_prompt = (
            "You are an elite BI Architect.\n"
            "Analyze the schema and design exactly 8 high-level KPI metrics (e.g. Total Revenue, Avg Order Value).\n"
            "Output ONLY a JSON array of objects with 'title' and 'sql' keys.\n"
            "Each 'sql' MUST return a single row with a column named 'value'.\n\n"
            "STRICT RULES:\n"
            "1. ONLY use table names and columns from the schema provided.\n"
            "2. NEVER invent date tables or calendar tables.\n"
            "3. Use table aliases (e.g. orders.id) to prevent ambiguity.\n"
            "4. Output RAW JSON array only. No markdown ticks, no preamble."
        )
        
        user_prompt = f"Schema:\n{schema_text}\n\nGenerate exactly 8 KPIs."
        
        try:
            resp = await self.llm.complete(
                messages=[{"role": "user", "content": user_prompt}],
                system_prompt=system_prompt,
                temperature=0.2,
                max_tokens=2000
            )
            logger.info("KPI LLM RAW OUTPUT:\n%s", resp.content)
            raw_content = self._extract_json_block(resp.content)
            kpi_configs = json.loads(raw_content)
            
            executed_kpis = []
            for k in kpi_configs[:8]: # Ensure limit
                try:
                    sql = self.validator._add_limit(self.validator.optimizer.optimize(k["sql"], 10).sql, 10)
                    res = await self.query_executor.execute_select(db, org_id=org.id, data_source_id=data_source_id, sql=sql)
                    rows = res.get("rows", [])
                    val = rows[0].get("value") if rows else 0
                    executed_kpis.append({"title": k["title"], "value": val or 0})
                except Exception as e:
                    logger.error("KPI execution failed [%s]: %s", k.get("title"), e)
            return executed_kpis
        except Exception as e:
            logger.error("KPI generation pass failed: %s", e)
            return []

    async def _generate_charts(self, db: AsyncSession, org: Organization, data_source_id: int, schema_text: str) -> list[dict[str, Any]]:
        system_prompt = (
            "You are an elite BI Architect.\n"
            "Analyze the schema and design exactly 8 analytical charts (line, bar, pie, scatter).\n"
            "Output ONLY a JSON array of objects with keys: 'title', 'chart_type', 'x_axis', 'y_axis', 'sql'.\n\n"
            "STRICT RULES:\n"
            "1. ONLY use table names and columns from the schema provided.\n"
            "2. NEVER invent date tables or calendar tables.\n"
            "3. Limit each chart to 50 rows maximum.\n"
            "4. Use table aliases (e.g. d.amount) to prevent ambiguity.\n"
            "5. CRITICAL: The 'x_axis' and 'y_axis' keys MUST EXACTLY MATCH the column names or aliases used in your 'sql'.\n"
            "6. Always use lowercase aliases for columns to ensure compatibility (e.g. SELECT category AS category, SUM(sales) AS total_sales).\n"
            "7. Output RAW JSON array only. No markdown ticks, no preamble."
        )
        
        user_prompt = f"Schema:\n{schema_text}\n\nGenerate exactly 8 Charts."
        
        try:
            resp = await self.llm.complete(
                messages=[{"role": "user", "content": user_prompt}],
                system_prompt=system_prompt,
                temperature=0.2,
                max_tokens=3000
            )
            logger.info("CHART LLM RAW OUTPUT:\n%s", resp.content)
            raw_content = self._extract_json_block(resp.content)
            chart_configs = json.loads(raw_content)
            
            executed_charts = []
            for c in chart_configs[:8]:
                try:
                    sql = self.validator._add_limit(self.validator.optimizer.optimize(c["sql"], 50).sql, 50)
                    res = await self.query_executor.execute_select(db, org_id=org.id, data_source_id=data_source_id, sql=sql)
                    rows = res.get("rows", [])
                    executed_charts.append({
                        "title": c["title"],
                        "chart_type": c.get("chart_type", "bar"),
                        "x_axis": c.get("x_axis", "x"),
                        "y_axis": c.get("y_axis", "y"),
                        "data": rows
                    })
                except Exception as e:
                    logger.error("Chart execution failed [%s]: %s", c.get("title"), e)
            return executed_charts
        except Exception as e:
            logger.error("Chart generation pass failed: %s", e)
            return []

    def _extract_json_block(self, text: str) -> str:
        """Robustly extract a JSON array or object from text potentially containing markdown."""
        text = text.strip()
        # Find first [ or {
        start_match = re.search(r"[\[\{]", text)
        if not start_match:
            return text
        start_idx = start_match.start()
        
        # Find last ] or }
        reversed_text = text[::-1]
        end_match = re.search(r"[\]\}]", reversed_text)
        if not end_match:
            return text
        end_idx = len(text) - end_match.start()
        
        return text[start_idx:end_idx]
