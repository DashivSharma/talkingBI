"""Response agent: build final BI response from insights, reasoning, SQL, and chart spec."""

from __future__ import annotations

from typing import Any

from app.agents.pipeline_models import OrchestratorResult


import json
import logging

from app.agents.pipeline_models import OrchestratorResult
from app.ai.llm_client import LLMClient
from app.core.ai_config import get_ai_config

logger = logging.getLogger(__name__)

class ResponseAgent:
    def __init__(self) -> None:
        self.llm = LLMClient(config=get_ai_config())

    async def run(self, *, result: OrchestratorResult, query: str = "") -> dict[str, Any]:
        answer = ""

        # If data was returned, ask the LLM to summarize it directly to answer the user's question.
        if result.executed and len(result.executed) > 0 and len(result.executed[0].rows) > 0:
            prompt = (
                "You are a Senior BI Analyst.\n"
                f"The user asked: '{query}'\n\n"
                f"DATA RESULTS (JSON):\n"
                f"{json.dumps(result.executed[0].rows[:20], default=str)}\n\n"
                "INSTRUCTIONS for your 'Executive Summary' answer:\n"
                "1. DATA-DRIVEN START: Start with a clear sentence that mentions at least **2-3 specific values and corresponding labels** from the data.\n"
                "2. TREND ANALYSIS: If this is time-series data, summarize the overall trajectory (e.g., 'peaked at X in month Y before declining to Z').\n"
                "3. OUTLIERS: Explicitly point out the highest and lowest values or any 'inverse' relationships (e.g., 'Category X has high sales but uniquely low profit').\n"
                "4. NO FLUFF: Do not apologize, don't mention 'based on the data provided', and dont mention your internal engine. Just say what the data IS.\n"
                "5. FORMATTING: Use **bold** for metrics and `code blocks` for specific labels or categories."
            )
            try:
                llm_res = await self.llm.complete(
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=300,
                    temperature=0.2
                )
                answer = llm_res.content.strip()
            except Exception as e:
                logger.error("Response agent failed to generate natural text: %s", e)
                answer = "Here is the data generated from your query:\n```json\n" + json.dumps(result.executed[0].rows[:5], indent=2, default=str) + "\n```"
        else:
            # Check if there was an actual error in the SQL generation instead of just returning empty rows
            error_msg = next((step.get('error') for step in result.sql_used if 'error' in step), None)
            if error_msg:
                answer = f"I encountered an error trying to pull that data: `{error_msg}`"
            else:
                answer = "I successfully ran the query, but no data was returned for your search criteria."

        return {"answer": answer}