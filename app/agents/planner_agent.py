"""Planner agent: uses LLM intent reflection with few-shot precision to generate a structured execution plan."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

from app.agents.pipeline_models import ExecutionPlanOut, IntentOut, PlanStep, CleanQueryOut
from app.ai.llm_client import LLMClient
from app.core.ai_config import get_ai_config

logger = logging.getLogger(__name__)

class PlannerAgent:
    def __init__(self) -> None:
        config = get_ai_config()
        self.llm = LLMClient(config=config)
        self.system_prompt = (
            "You are a Senior BI Architect. Your task is to translate a user query and its intent into a structured execution plan for a SQL Agent.\n\n"
            "GOAL:\n"
            "Identify the steps required to answer the query, prioritizing accurate aggregation and filtering based on the 'Orders' schema.\n\n"
            "SCHEMA CONTEXT (Known Columns):\n"
            "- Metrics: Amount, Profit, Quantity\n"
            "- Dimensions: Category, Sub-Category, PaymentMode, State, City, CustomerName\n"
            "- Time: Order Date\n\n"
            "PLANNING RULES:\n"
            "1. For 'Top N' requests, distinguish between the GROUPING dimension and the FILTER constraint.\n"
            "2. If requested, generate multiple steps if comparisons or root-cause analysis is needed.\n"
            "3. Choose the 'kind' from: 'fetch_ad_hoc', 'fetch_metric_timeseries', 'fetch_metric_comparison', 'fetch_metric_breakdown_by_dimension', 'generate_sql_from_request'.\n\n"
            "EXAMPLES:\n"
            "Query: 'Total profit for Electronics in New York'\n"
            "Plan: {\"steps\": [{\"id\": \"s1\", \"kind\": \"fetch_ad_hoc\", \"task_hint\": \"Filter by Category 'Electronics' and City 'New York', calculate sum of Profit\", \"metric_keywords\": [\"profit\"], \"dimension_keyword\": null}] }\n\n"
            "Query: 'Top 5 cities in California by quantity'\n"
            "Plan: {\"steps\": [{\"id\": \"s1\", \"kind\": \"fetch_metric_breakdown_by_dimension\", \"task_hint\": \"Filter by State 'California', group by City, calculate sum of Quantity, order by Quantity desc\", \"metric_keywords\": [\"quantity\"], \"dimension_keyword\": \"city\", \"top_n\": 5}] }\n\n"
            "Query: 'Monthly sales trend for Cash on Delivery in 2023'\n"
            "Plan: {\"steps\": [{\"id\": \"s1\", \"kind\": \"fetch_metric_timeseries\", \"task_hint\": \"Filter by PaymentMode 'Cash on Delivery' and Year 2023, aggregate Amount by Month\", \"metric_keywords\": [\"amount\"], \"time_range_keyword\": \"2023\"}] }\n\n"
            "Query: 'Compare profit between Home Office and Corporate sub-categories'\n"
            "Plan: {\"steps\": [{\"id\": \"s1\", \"kind\": \"fetch_metric_comparison\", \"task_hint\": \"Compare sum of Profit where Sub-Category is 'Home Office' vs 'Corporate'\", \"metric_keywords\": [\"profit\"], \"dimension_keyword\": \"sub-category\"}] }\n\n"
            "OUTPUT ONLY A STICKY VALID JSON following the plan schema."
        )

    async def run(self, *, cleaned: CleanQueryOut, intent: IntentOut) -> ExecutionPlanOut:
        """Uses LLM with few-shot precision to generate a precise analytical plan."""
        q = cleaned.cleaned_query
        
        prompt = (
            f"User Query: {q}\n"
            f"Detected Intent: {intent.intent_type}\n"
            f"Detected Metrics: {intent.metric_keywords}\n"
            "Generate the most efficient analytical plan. "
            "Ensure you prioritize the dimension for grouping and any filters for WHERE clauses."
        )

        try:
            response = await self.llm.complete(
                messages=[{"role": "user", "content": prompt}],
                system_prompt=self.system_prompt,
                temperature=0.0, # Determinitic planning
                max_tokens=1024
            )
            
            # Extract JSON from response
            raw_content = response.content.strip()
            # Handle potential markdown code blocks
            if "```json" in raw_content:
                raw_content = raw_content.split("```json")[-1].split("```")[0].strip()
            elif "```" in raw_content:
                raw_content = raw_content.split("```")[-1].split("```")[0].strip()
                
            plan_data = json.loads(raw_content)
            steps = [PlanStep(**step) for step in plan_data.get("steps", [])]
            
            if not steps:
                raise ValueError("LLM generated an empty plan.")
                
            return ExecutionPlanOut(intent_type=intent.intent_type, steps=steps)

        except Exception as e:
            logger.error(f"LLM Planning failed: {e}. Falling back to basic step.")
            # Safety fallback for production resilience
            return ExecutionPlanOut(
                intent_type=intent.intent_type,
                steps=[
                    PlanStep(
                        id="s1_fallback_llm",
                        kind="fetch_ad_hoc",
                        task_hint=f"Execute analytical request: {q}",
                        metric_keywords=intent.metric_keywords,
                        top_n=intent.top_n
                    )
                ]
            )
