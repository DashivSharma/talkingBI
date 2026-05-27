"""
app/agents/visualization_planner.py

Visualization Planner Agent — intelligently selects the best chart type
for a given dataset and question.

Replaces/extends the existing Chart Agent's chart-type selection logic.
The Chart Agent continues to own the final spec construction; this agent
feeds it a typed recommendation.

Detection logic:
- Time series → Line chart (time_dimension column + ordered results)
- Categorical comparison → Bar chart (dimension column + metric column)
- Distribution → Histogram (single numeric column, no grouping)
- Correlation → Scatter plot (two numeric metric columns)
- Proportion → Pie / Donut (≤ 7 categories + metric column)
- Multi-metric → Grouped bar chart

Each detection emits a confidence score and a human-readable reason.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class ChartType(str, Enum):
    LINE = "line"
    BAR = "bar"
    HISTOGRAM = "histogram"
    SCATTER = "scatter"
    PIE = "pie"
    GROUPED_BAR = "grouped_bar"
    TABLE = "table"          # Fallback for complex or wide results
    UNKNOWN = "unknown"


@dataclass
class VisualizationRecommendation:
    """Output of the Visualization Planner."""
    chart_type: ChartType
    confidence: float               # 0.0 – 1.0
    reason: str                     # Plain-English explanation for the UI
    x_axis: Optional[str] = None    # Suggested x-axis column
    y_axis: Optional[str] = None    # Suggested y-axis column
    group_by: Optional[str] = None  # Suggested series/group column
    color_by: Optional[str] = None  # Optional color encoding


class VisualizationPlanner:
    """
    Stateless agent that recommends a chart type from result metadata.

    Inputs:
        columns: List of column dicts from query result
                 (keys: name, type → "numeric"/"text"/"date"/"boolean")
        row_count: Number of result rows
        question: Original user question (for intent hints)
        semantic_types: Optional dict {column_name: semantic_type}

    Called by the Chart Agent before building the final spec.
    """

    # Thresholds
    MAX_PIE_CATEGORIES = 7
    MIN_SCATTER_ROWS = 5
    MIN_LINE_ROWS = 3

    def recommend(
        self,
        columns: list[dict],
        row_count: int,
        question: str = "",
        semantic_types: Optional[dict[str, str]] = None,
    ) -> VisualizationRecommendation:
        """
        Analyze column structure and row count to recommend a chart type.

        Args:
            columns: [{"name": "order_date", "type": "date"}, ...]
            row_count: Total rows in the result set.
            question: User's original question for intent hints.
            semantic_types: {column_name: "metric"|"dimension"|"time_dimension"|...}

        Returns:
            VisualizationRecommendation with chart type, confidence, and reason.
        """
        semantic_types = semantic_types or {}

        # Categorize columns by type
        date_cols = self._cols_of_type(columns, {"date", "timestamp", "time_dimension"}, semantic_types)
        numeric_cols = self._cols_of_type(columns, {"numeric", "integer", "float", "metric"}, semantic_types)
        text_cols = self._cols_of_type(columns, {"text", "varchar", "dimension", "identifier"}, semantic_types)

        col_count = len(columns)

        # Edge case: no data or single column
        if row_count == 0:
            return VisualizationRecommendation(
                chart_type=ChartType.TABLE,
                confidence=1.0,
                reason="No data to visualize — showing empty table.",
            )

        if col_count == 1 and numeric_cols:
            return VisualizationRecommendation(
                chart_type=ChartType.HISTOGRAM,
                confidence=0.85,
                reason=f"Single numeric column '{numeric_cols[0]}' — histogram shows distribution.",
                x_axis=numeric_cols[0],
            )

        # Pattern 1: Time series — time column + numeric column
        if date_cols and numeric_cols and row_count >= self.MIN_LINE_ROWS:
            x = date_cols[0]
            y = numeric_cols[0]
            group = text_cols[0] if text_cols else None
            return VisualizationRecommendation(
                chart_type=ChartType.LINE,
                confidence=0.92,
                reason=(
                    f"Time series detected: '{x}' on x-axis, "
                    f"'{y}' as the metric over time."
                ),
                x_axis=x,
                y_axis=y,
                group_by=group,
            )

        # Pattern 2: Categorical comparison — text + numeric
        if text_cols and numeric_cols:
            x = text_cols[0]
            y = numeric_cols[0]

            # Multiple metrics → grouped bar
            if len(numeric_cols) >= 2:
                return VisualizationRecommendation(
                    chart_type=ChartType.GROUPED_BAR,
                    confidence=0.82,
                    reason=(
                        f"Multiple metrics ({', '.join(numeric_cols[:3])}) across "
                        f"'{x}' categories — grouped bar chart."
                    ),
                    x_axis=x,
                    y_axis=numeric_cols[0],
                    group_by=numeric_cols[1],
                )

            # Few categories → pie/donut (proportion question)
            proportion_hints = {"proportion", "share", "breakdown", "split", "percent", "%"}
            q_lower = question.lower()
            is_proportion = any(h in q_lower for h in proportion_hints)

            if is_proportion and row_count <= self.MAX_PIE_CATEGORIES:
                return VisualizationRecommendation(
                    chart_type=ChartType.PIE,
                    confidence=0.80,
                    reason=(
                        f"Proportion question with ≤{self.MAX_PIE_CATEGORIES} categories — "
                        f"pie chart for '{y}' split by '{x}'."
                    ),
                    x_axis=x,
                    y_axis=y,
                )

            return VisualizationRecommendation(
                chart_type=ChartType.BAR,
                confidence=0.88,
                reason=(
                    f"Categorical comparison: '{y}' by '{x}' — bar chart."
                ),
                x_axis=x,
                y_axis=y,
            )

        # Pattern 3: Correlation — two numeric columns, no text grouping
        if len(numeric_cols) >= 2 and not text_cols and row_count >= self.MIN_SCATTER_ROWS:
            return VisualizationRecommendation(
                chart_type=ChartType.SCATTER,
                confidence=0.78,
                reason=(
                    f"Two numeric columns '{numeric_cols[0]}' and '{numeric_cols[1]}' "
                    "without categorical grouping — scatter plot shows correlation."
                ),
                x_axis=numeric_cols[0],
                y_axis=numeric_cols[1],
            )

        # Pattern 4: Pure numeric, many rows — histogram
        if numeric_cols and row_count > 20 and not text_cols:
            return VisualizationRecommendation(
                chart_type=ChartType.HISTOGRAM,
                confidence=0.72,
                reason=(
                    f"Numeric distribution of '{numeric_cols[0]}' across many rows — histogram."
                ),
                x_axis=numeric_cols[0],
            )

        # Fallback: table view
        return VisualizationRecommendation(
            chart_type=ChartType.TABLE,
            confidence=0.60,
            reason=(
                "Result structure doesn't match a standard chart pattern — "
                "showing as a data table."
            ),
        )

    def recommend_all(
        self,
        columns: list[dict],
        row_count: int,
        question: str = "",
        semantic_types: Optional[dict[str, str]] = None,
    ) -> list[VisualizationRecommendation]:
        """
        Evaluate all possible chart patterns and return all that are viable.
        """
        semantic_types = semantic_types or {}
        date_cols = self._cols_of_type(columns, {"date", "timestamp", "time_dimension"}, semantic_types)
        numeric_cols = self._cols_of_type(columns, {"numeric", "integer", "float", "metric"}, semantic_types)
        text_cols = self._cols_of_type(columns, {"text", "varchar", "dimension", "identifier"}, semantic_types)

        best_x = self._pick_best_dimension(text_cols)
        best_y = self._pick_best_metric(numeric_cols, question)

        recs = []

        # 1. Table (Always an option)
        recs.append(VisualizationRecommendation(
            chart_type=ChartType.TABLE,
            confidence=0.5,
            reason="Standard data table view."
        ))

        # 2. Line
        if date_cols and numeric_cols and row_count >= self.MIN_LINE_ROWS:
            recs.append(VisualizationRecommendation(
                chart_type=ChartType.LINE,
                confidence=0.9,
                reason="Time-series progression.",
                x_axis=date_cols[0],
                y_axis=best_y or numeric_cols[0],
                group_by=best_x
            ))

        # 3. Bar
        if best_x and best_y:
            recs.append(VisualizationRecommendation(
                chart_type=ChartType.BAR,
                confidence=0.85,
                reason="Categorical comparison.",
                x_axis=best_x,
                y_axis=best_y
            ))

        # 4. Pie (Always include for smaller categorical sets for 'Gallery' view)
        if best_x and best_y and row_count <= 12:
            recs.append(VisualizationRecommendation(
                chart_type=ChartType.PIE,
                confidence=0.88,
                reason="Proportional breakdown.",
                x_axis=best_x,
                y_axis=best_y
            ))

        # 5. Scatter
        if len(numeric_cols) >= 2 and row_count >= self.MIN_SCATTER_ROWS:
            recs.append(VisualizationRecommendation(
                chart_type=ChartType.SCATTER,
                confidence=0.7,
                reason="Correlation between metrics.",
                x_axis=numeric_cols[0],
                y_axis=numeric_cols[1]
            ))

        # Sort by confidence
        recs.sort(key=lambda x: x.confidence, reverse=True)
        return recs

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _cols_of_type(
        self,
        columns: list[dict],
        type_set: set[str],
        semantic_types: dict[str, str],
    ) -> list[str]:
        """
        Return column names that match any of the given type keywords.
        Checks both the column's declared type and its semantic type.
        """
        result = []
        for col in columns:
            name = col.get("name", "")
            col_type = (col.get("type") or "").lower()
            semantic = (semantic_types.get(name) or "").lower()

            if any(t in col_type for t in type_set) or any(t in semantic for t in type_set):
                result.append(name)
        return result

    def _pick_best_dimension(self, text_cols: list[str]) -> str | None:
        """Intelligently pick the most descriptive text column."""
        if not text_cols:
            return None
        
        # Priority 1: Specifically named descriptive columns
        descriptive = ["name", "label", "category", "type", "description", "city", "region", "product", "segment"]
        for d in descriptive:
            for col in text_cols:
                if d in col.lower():
                    return col
        
        # Priority 2: Avoid IDs/Keys unless necessary
        non_id_cols = [c for c in text_cols if not any(x in c.lower() for x in ["id", "key", "uuid", "code"])]
        if non_id_cols:
            return non_id_cols[0]
        
        return text_cols[0]

    def _pick_best_metric(self, numeric_cols: list[str], question: str = "") -> str | None:
        """Pick the best metric column, ideally matching the user query."""
        if not numeric_cols:
            return None
        
        q_lower = question.lower()
        # Priority 1: Matches something in the user question
        for col in numeric_cols:
            if col.lower() in q_lower:
                return col
        
        # Priority 2: Common primary metrics
        primary = ["profit", "revenue", "sales", "total"]
        for p in primary:
            for col in numeric_cols:
                if p in col.lower():
                    return col
        
        return numeric_cols[0]
