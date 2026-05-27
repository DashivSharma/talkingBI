"""Chart agent: choose chart type and produce a JSON spec."""

from __future__ import annotations

from typing import Any

from app.agents.pipeline_models import ExecutedStepOut
from app.agents.visualization_planner import VisualizationPlanner


class ChartAgent:
    def __init__(self) -> None:
        self.visualization_planner = VisualizationPlanner()

    async def run(self, *, executed: list[ExecutedStepOut], intent_type: str, top_n: int | None = None) -> list[dict[str, Any]]:
        # Find the best analytical step (breakdowns/timeseries > simple summaries)
        primary = next((e for e in executed if e.rows and e.result_shape in ("fetch_metric_breakdown_by_dimension", "fetch_metric_timeseries")), None)
        if not primary:
            # Fallback to first available result set
            primary = next((e for e in executed if e.rows), None)

        if not primary:
            return []

        # Build column list from first row keys
        columns = [
            {"name": k, "type": self._infer_type(v)}
            for k, v in primary.rows[0].items()
        ] if primary.rows else []

        # Determine effective row count after potential slicing
        original_rows = primary.rows
        effective_row_count = len(original_rows)
        if top_n and effective_row_count > top_n:
            effective_row_count = top_n

        # Get recommendations using EFFECTIVE (sliced) row count
        recommendations = self.visualization_planner.recommend_all(
            columns=columns,
            row_count=effective_row_count,
            question=intent_type,
        )

        rows = original_rows
        if top_n and len(rows) > top_n:
            rows = rows[:top_n]

        specs = []
        for rec in recommendations:
            spec = {
                "chart_type": rec.chart_type.value,
                "confidence": rec.confidence,
                "reason": rec.reason,
                "intent": intent_type,
                "x_axis": rec.x_axis,
                "y_axis": rec.y_axis,
                "group_by": rec.group_by,
                "data": rows
            }
            # Clean up None values
            spec = {k: v for k, v in spec.items() if v is not None}
            specs.append(spec)

        return specs

    def _infer_type(self, value: Any) -> str:
        """Infer column type from a sample value."""
        if isinstance(value, bool):
            return "boolean"
        if isinstance(value, (int, float)):
            return "numeric"
        if isinstance(value, str):
            # Check if it looks like a date
            import re
            if re.match(r"\d{4}-\d{2}-\d{2}", value):
                return "date"
            return "text"
        return "text"