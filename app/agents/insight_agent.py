"""Insight agent: summarize executed query results into BI insights."""

from __future__ import annotations

from typing import Any

from app.agents.pipeline_models import ExecutedStepOut


class InsightAgent:
    async def run(self, *, intent_type: str, executed: list[ExecutedStepOut]) -> list[dict[str, Any]]:
        by_id = {e.step_id: e for e in executed}
        insights: list[dict[str, Any]] = []

        timeseries = by_id.get("s1_timeseries")
        if timeseries and timeseries.rows:
            rows = timeseries.rows
            # Get the first numeric column dynamically — Qwen may name it anything
            def _get_numeric_value(row: dict) -> float | None:
                for k, v in row.items():
                    if isinstance(v, (int, float)) and k not in ("id", "row_count"):
                        return v
                return None

            values = [_get_numeric_value(r) for r in rows]
            values = [v for v in values if v is not None]
            if len(values) >= 2:
                first = values[0]
                last = values[-1]
                if first != 0:
                    pct = float((last - first) / first) * 100.0
                else:
                    pct = None
                direction = "increased" if last >= first else "decreased"
                insights.append(
                    {
                        "type": "trend",
                        "title": f"Metric {direction} over the selected window",
                        "metrics": {
                            "first_value": first,
                            "last_value": last,
                            "percent_change": pct,
                        },
                    }
                )
            else:
                insights.append(
                    {
                        "type": "trend",
                        "title": "Time series retrieved",
                        "metrics": {"points": len(values)},
                    }
                )

        comparison = by_id.get("s2_comparison")
        if comparison and comparison.rows:
            r = comparison.rows[0]

            # Try standard names first, then fall back to first two numeric columns
            current_value = r.get("current_value")
            previous_value = r.get("previous_value")
            delta_value = r.get("delta_value")

            # Dynamic fallback — find any columns with current/previous in the name
            if current_value is None and previous_value is None:
                numeric_cols = {
                    k: v for k, v in r.items()
                    if isinstance(v, (int, float))
                }
                keys = list(numeric_cols.keys())
                # Look for current/previous keywords in column names
                for k in keys:
                    kl = k.lower()
                    if "current" in kl or "cur" in kl:
                        current_value = numeric_cols[k]
                    elif "previous" in kl or "prev" in kl or "prior" in kl or "last" in kl:
                        previous_value = numeric_cols[k]

                # Last resort — just take first two numeric columns
                if current_value is None and len(keys) >= 1:
                    current_value = numeric_cols[keys[0]]
                if previous_value is None and len(keys) >= 2:
                    previous_value = numeric_cols[keys[1]]

                # Calculate delta if we have both
                if current_value is not None and previous_value is not None:
                    delta_value = current_value - previous_value

            pct = None
            if previous_value not in (None, 0):
                pct = float(delta_value) / float(previous_value) * 100.0
            insights.append(
                {
                    "type": "comparison",
                    "title": "Period-over-period comparison",
                    "metrics": {
                        "current_value": current_value,
                        "previous_value": previous_value,
                        "delta_value": delta_value,
                        "percent_change": pct,
                    },
                }
            )

        breakdown = by_id.get("s2_dimension_breakdown") or by_id.get("s1_ad_hoc_request")
        if breakdown and breakdown.rows:
            # Expect rows like dimension_value, value sorted desc.
            # Flexible mapping: find the first non-numeric column as dimension, 
            # and all numeric columns as values.
            rows = breakdown.rows
            first_row = rows[0]
            
            # Robust dimension detection:
            dim_key = None
            val_keys = []
            
            # 1. Identify all numeric vs non-numeric
            for k, v in first_row.items():
                if isinstance(v, (int, float)) and k not in ("id", "row_count", "order_id", "user_id"):
                    val_keys.append(k)
            
            # 2. Pick the best dimension (non-numeric, not a common ID name)
            for k, v in first_row.items():
                if k in val_keys or k in ("id", "row_count", "order_id", "user_id", "created_at", "updated_at"):
                    continue
                if isinstance(v, str):
                    dim_key = k
                    break
            
            if val_keys:
                top = rows[:10]
                insights.append(
                    {
                        "type": "breakdown",
                        "title": f"Breakdown by {dim_key.replace('_', ' ').title() if dim_key else 'Data Row'}",
                        "data": [
                            {
                                "label": str(r.get(dim_key)) if dim_key and r.get(dim_key) else f"Row {idx+1}",
                                "metrics": {vk: r.get(vk) for vk in val_keys}
                            } for idx, r in enumerate(top)
                        ],
                    }
                )

        secondary = by_id.get("s3_secondary_metric_shifts")
        if secondary and secondary.rows:
            # Rows: metric_label, current_value, previous_value
            shifts = []
            for r in secondary.rows:
                label = r.get("metric_label")
                cur = r.get("current_value")
                prev = r.get("previous_value")
                delta = None
                pct = None
                if cur is not None and prev is not None:
                    delta = cur - prev
                    if prev != 0:
                        pct = float(delta) / float(prev) * 100.0
                shifts.append({"metric": label, "current_value": cur, "previous_value": prev, "delta": delta, "percent_change": pct})
            shifts_sorted = sorted(shifts, key=lambda x: abs(x["delta"] or 0), reverse=True)[:4]
            insights.append(
                {
                    "type": "secondary_shifts",
                    "title": "Supporting metric shifts (candidate causes)",
                    "shifts": shifts_sorted,
                }
            )

        if not insights:
            insights.append({"type": "general", "title": "Query executed", "details": {"step_count": len(executed)}})

        return insights

