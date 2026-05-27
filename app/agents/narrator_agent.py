"""Narrator Agent: Transforms BI results into conversational executive summaries for audio narration."""

from __future__ import annotations

import logging
from typing import Any, Optional

from app.agents.pipeline_models import OrchestratorResult
from app.ai.llm_client import LLMClient
from app.core.ai_config import get_ai_config

logger = logging.getLogger(__name__)

class NarratorAgent:
    def __init__(self) -> None:
        config = get_ai_config()
        # Use a balanced model for narration synthesis
        self.llm = LLMClient(config=config)
        self.system_prompt = (
            "You are a senior data analyst explaining insights to a business user. "
            "Your goal is to provide a conversational, professional, and concise narrative "
            "based on the query results. "
            "\n\nRules:"
            "\n1. Do NOT just read raw numbers; explain what they MEAN (insights, trends, comparisons)."
            "\n2. Be conversational but concise (maximum 3-4 sentences)."
            "\n3. If a chart or visualization is mentioned in the context, reference it (e.g., 'As shown in the bar chart...')."
            "\n4. Avoid robotic phrasing like 'The data shows'. Instead, use 'I analyzed your data and found...'"
            "\n5. Ensure the tone is helpful and executive-ready."
        )

    async def run(self, *, result: OrchestratorResult) -> str:
        """Generates a conversational narration script from BI results."""
        
        # Prepare context for the LLM
        context = {
            "user_question": result.intent.time_range_keyword or "the user query", # Fallback or specific extraction
            "actual_question": result.response_text,
            "answer_summary": result.response_text,
            "insights": result.insights,
            "has_chart": len(result.chart_specs) > 0,
            "chart_types": [s.get("chart_type") for s in result.chart_specs]
        }

        prompt = (
            f"User Question: {result.response_text}\n"
            f"Analytical Insights: {result.insights}\n"
            f"Visualizations Available: {context['chart_types']}\n\n"
            "Generate a professional yet conversational narration script (audio-ready) for this data."
        )

        try:
            narration = await self.llm.generate(
                system_prompt=self.system_prompt,
                user_prompt=prompt
            )
            return narration.strip()
        except Exception as e:
            logger.error(f"Error generating narration: {e}")
            return "I apologize, but I encountered an error while generating the narration for these results."
