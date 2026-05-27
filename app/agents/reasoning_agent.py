"""Reasoning agent: explain the 'why' behind BI insights in plain language."""

from __future__ import annotations

from typing import Any


class ReasoningAgent:
    async def run(
        self,
        *,
        intent_type: str,
        cleaned_query: str,
        insights: list[dict[str, Any]],
    ) -> str | None:
        if not insights:
            return None

        explanation_parts = []

        for insight in insights:
            insight_type = insight.get("type")
            metrics = insight.get("metrics", {})

            if insight_type == "trend":
                # Safely get last_value and first_value — may not exist
                first = metrics.get("first_value")
                last = metrics.get("last_value")
                pct = metrics.get("percent_change")

                if first is not None and last is not None:
                    direction = "increased" if last >= first else "decreased"
                    explanation_parts.append(
                        f"Over time the metric {direction} "
                        f"(from {first} to {last})."
                    )
                    if pct is not None:
                        explanation_parts.append(
                            f"That represents a {abs(pct):.1f}% change."
                        )
                else:
                    points = metrics.get("points", 0)
                    explanation_parts.append(
                        f"Time series data was retrieved with {points} data points."
                    )

            elif insight_type == "comparison":
                current = metrics.get("current_value")
                previous = metrics.get("previous_value")
                pct = metrics.get("percent_change")

                if current is not None and previous is not None:
                    direction = "up" if (current or 0) >= (previous or 0) else "down"
                    explanation_parts.append(
                        f"The metric is {direction} from {previous} to {current} "
                        f"period-over-period."
                    )
                    if pct is not None:
                        explanation_parts.append(
                            f"Change: {pct:.1f}%."
                        )

            elif insight_type == "top_contributors":
                contributors = insight.get("contributors", [])
                if contributors:
                    top = contributors[0]
                    explanation_parts.append(
                        f"The top contributor is '{top.get('dimension_value')}' "
                        f"with a value of {top.get('value')}."
                    )

            elif insight_type == "secondary_shifts":
                shifts = insight.get("shifts", [])
                if shifts:
                    top = shifts[0]
                    explanation_parts.append(
                        f"The biggest supporting metric shift is in "
                        f"'{top.get('metric')}' ({top.get('percent_change', 0):.1f}% change)."
                    )

            elif insight_type == "general":
                explanation_parts.append(
                    "The query executed successfully and returned results."
                )

        if not explanation_parts:
            return None

        return " ".join(explanation_parts)