"""Recommendation agent: uses Llama3.2 to generate professional BI recommendations."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Optional

from app.ai.llm_client import LLMClient
from app.core.ai_config import get_ai_config

logger = logging.getLogger(__name__)


class RecommendationAgent:
    def __init__(self) -> None:
        self.llm = LLMClient(config=get_ai_config())

    async def run(
        self,
        *,
        insights: list[dict[str, Any]],
        reasoning: Optional[str] = None,
    ) -> list[str]:
        if not insights:
            return ["Insufficient data to generate recommendations."]
        try:
            return await self._llm_recommendations(insights, reasoning)
        except Exception as exc:
            logger.warning("LLM recommendations failed: %s — using fallback.", exc)
            return self._fallback_recommendations(insights)

    async def _llm_recommendations(
        self,
        insights: list[dict[str, Any]],
        reasoning: Optional[str],
    ) -> list[str]:
        system_prompt = (
            "You are a Senior Data Scientist and BI Analyst.\n\n"
            "Given BI insights and analysis, provide exactly 3 intelligent, analytical follow-up questions (queries) "
            "that the user should ask next to deepen their understanding of the data.\n\n"
            "RULES:\n"
            "- Each question must be a valid Natural Language query (e.g., 'Analyze the peak in sales during December' or 'Breakdown profit by Category').\n"
            "- Be specific — reference the actual numbers, dates, or categories from the insights.\n"
            "- Each question must be 1 sentence maximum.\n"
            "- Do NOT use generic questions like 'What else can I find?'.\n\n"
            "Respond ONLY with a JSON array of exactly 3 strings. No explanation, no markdown.\n"
            'Example: ["Why did sales drop in January?", "Compare profit between Indore and Mumbai.", "What is the primary driver for Category X?"]'
        )

        context_parts = []

        for insight in insights:
            itype = insight.get("type")
            metrics = insight.get("metrics", {})

            if itype == "trend":
                first = metrics.get("first_value")
                last = metrics.get("last_value")
                pct = metrics.get("percent_change")
                direction = "increased" if (last or 0) >= (first or 0) else "decreased"
                pct_str = f"({abs(pct):.1f}% change)" if pct is not None else ""
                context_parts.append(f"TREND: Metric {direction} from {first} to {last} {pct_str}.")

            elif itype == "comparison":
                current = metrics.get("current_value")
                previous = metrics.get("previous_value")
                delta = metrics.get("delta_value")
                pct = metrics.get("percent_change")
                pct_str = f"({pct:.1f}% change)" if pct is not None else ""
                context_parts.append(
                    f"COMPARISON: Current period: {current}, "
                    f"Previous period: {previous}, Delta: {delta} {pct_str}."
                )

            elif itype == "top_contributors":
                contributors = insight.get("contributors", [])
                if contributors:
                    contrib_str = ", ".join(
                        f"{c.get('dimension_value')} ({c.get('value')})"
                        for c in contributors[:3]
                    )
                    context_parts.append(f"TOP CONTRIBUTORS: {contrib_str}")

            elif itype == "secondary_shifts":
                shifts = insight.get("shifts", [])
                if shifts:
                    shift_str = ", ".join(
                        f"{s.get('metric')} ({s.get('percent_change', 0):.1f}%)"
                        for s in shifts[:3]
                    )
                    context_parts.append(f"METRIC SHIFTS: {shift_str}")

        if reasoning:
            context_parts.append(f"ANALYSIS: {reasoning}")

        context = "\n".join(context_parts).strip()
        
        if not context:
            return []
        user_message = (
            f"Business Intelligence Data:\n{context}\n\n"
            "What are the 3 most important actions a senior executive should take based on this data?"
        )

        response = await self.llm.complete(
            messages=[{"role": "user", "content": user_message}],
            system_prompt=system_prompt,
            temperature=0.3,
            max_tokens=400,
        )

        return self._parse_llm_response(response.content)

    def _parse_llm_response(self, content: str) -> list[str]:
        content = content.strip()

        if "```" in content:
            match = re.search(r"```(?:json)?\s*(.*?)```", content, re.DOTALL)
            if match:
                content = match.group(1).strip()

        try:
            parsed = json.loads(content)
            if isinstance(parsed, list):
                return [str(r).strip() for r in parsed if r][:5]
        except (json.JSONDecodeError, ValueError):
            pass

        numbered = re.findall(r"^\d+[\.\)]\s*(.+)$", content, re.MULTILINE)
        if numbered:
            return [r.strip() for r in numbered if r.strip()][:5]

        bulleted = re.findall(r"^[-•*]\s*(.+)$", content, re.MULTILINE)
        if bulleted:
            return [r.strip() for r in bulleted if r.strip()][:5]

        lines = [line.strip() for line in content.split("\n") if line.strip()]
        if lines:
            return lines[:5]

        return ["Unable to generate recommendations from the available data."]

    def _fallback_recommendations(self, insights: list[dict[str, Any]]) -> list[str]:
        recs: list[str] = []

        comparison = next((i for i in insights if i.get("type") == "comparison"), None)
        trend = next((i for i in insights if i.get("type") == "trend"), None)
        top = next((i for i in insights if i.get("type") == "top_contributors"), None)

        if comparison:
            delta = comparison.get("metrics", {}).get("delta_value")
            if delta is not None:
                try:
                    if float(delta) < 0:
                        recs.append("Investigate the top contributing segments driving the metric decline before making budget changes.")
                    else:
                        recs.append("Scale the segments with strong performance to sustain momentum.")
                except (TypeError, ValueError):
                    pass

        if top and top.get("contributors"):
            c0 = top["contributors"][0]
            recs.append(f"Focus resources on '{c0.get('dimension_value')}' — the top contributing segment.")

        if trend:
            pct = trend.get("metrics", {}).get("percent_change")
            if pct is not None:
                try:
                    if float(pct) < -10:
                        recs.append("The declining trend requires immediate attention — run a root cause analysis by dimension.")
                except (TypeError, ValueError):
                    pass

        if not recs:
            recs.append("Run a breakdown by dimension to identify key drivers, then validate findings with domain owners.")

        return recs[:5]