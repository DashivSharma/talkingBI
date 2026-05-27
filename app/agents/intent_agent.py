"""Intent agent: classify query type and decide required specialized agents."""

from __future__ import annotations

import re

from app.agents.pipeline_models import CleanQueryOut, IntentOut


class IntentAgent:
    async def run(self, *, cleaned: CleanQueryOut) -> IntentOut:
        q = cleaned.cleaned_query.lower()

        # Extract all matching metrics (used by Planner + SQL agent).
        metric_keywords = []
        for k in ("profit", "revenue", "amount", "sales", "quantity", "cost"):
            if k in q:
                metric_keywords.append(k)

        time_range_keyword = None
        m = re.search(r"last\s+(\d+)\s+(day|week|month|year)s?", q)
        if m:
            time_range_keyword = f"last {m.group(1)} {m.group(2)}"
        elif "yesterday" in q:
            time_range_keyword = "yesterday"
        elif "today" in q:
            time_range_keyword = "today"
        elif "past" in q and ("day" in q or "month" in q or "week" in q):
            time_range_keyword = "past"

        # Extract Top N limit
        top_n = None
        # Handle "top 5", "highest 10", "max 3", etc.
        limit_match = re.search(r"\b(top|best|first|topmost|highest|maximum|max|lowest|minimum|min|bottom)\s+(\d+)\b", q)
        if limit_match:
            top_n = int(limit_match.group(2))
        else:
            # Handle "5 most", "10 highest", "3 max", etc.
            l_match = re.search(r"\b(\d+)\s+(most|top|best|highest|lowest|bottom|max|min)\b", q)
            if l_match:
                top_n = int(l_match.group(1))

        # Intent detection.
        intent_type = "ad_hoc_query"
        confidence = 0.45
        required_agents: list[str] = ["sql_agent", "insight_agent", "response_agent"]

        if any(w in q for w in ("insight", "overview", "summary", "dashboard", "report")):
            intent_type = "insight_query"
            confidence = 0.55

        if "why" in q or "reason" in q or "cause" in q:
            intent_type = "root_cause_query"
            confidence = 0.74
            required_agents += ["reasoning_agent", "chart_agent", "recommendation_agent"]

        if "trend" in q or "over time" in q or re.search(r"\b(month|week|day|year)s?\b", q):
            # Trend signals can also occur in other intents; if already root-cause keep it.
            intent_type = intent_type if intent_type == "root_cause_query" else "trend_query"
            confidence = max(confidence, 0.68)
            if "chart_agent" not in required_agents:
                required_agents += ["chart_agent"]

        if "compare" in q or "vs" in q or "versus" in q or "difference" in q:
            intent_type = "comparison_query"
            confidence = 0.7
            required_agents += ["chart_agent", "insight_agent", "recommendation_agent"]

        if "visual" in q or "chart" in q or "graph" in q or "plot" in q:
            intent_type = "visualization_query"
            confidence = 0.65
            required_agents += ["chart_agent"]

        if "select " in q or q.strip().lower().startswith("sql:") or q.strip().lower().startswith("select"):
            intent_type = "sql_query"
            confidence = 0.9
            required_agents = ["query_validator_agent", "sql_execution_service", "response_agent"]

        # Deduplicate while preserving order.
        seen = set()
        required_agents = [a for a in required_agents if not (a in seen or seen.add(a))]

        return IntentOut(
            intent_type=intent_type,
            confidence=confidence,
            required_agents=required_agents,
            metric_keywords=metric_keywords,
            time_range_keyword=time_range_keyword,
            top_n=top_n,
        )

