"""Query validator agent: blocks unsafe statements and enforces safe SELECT rules."""

from __future__ import annotations

import re

from app.agents.pipeline_models import SqlCandidate, SqlValidationOut
from app.services.query_optimizer_service import QueryOptimizerService


_FORBIDDEN = re.compile(
    r"\b(delete|drop|truncate|update|insert|alter|create|grant|revoke|comment|call)\b",
    flags=re.I,
)
_MULTI_STMT = re.compile(r";")
_INJECTION_MARKERS = re.compile(r"(--|/\*|\*/|\bunion\s+select\b|\binformation_schema\b)", flags=re.I)


class QueryValidatorAgent:
    def __init__(self, *, default_limit: int = 200) -> None:
        self.default_limit = default_limit
        self.optimizer = QueryOptimizerService()

    def _has_limit(self, sql: str) -> bool:
        return bool(re.search(r"\blimit\s+\d+", sql, flags=re.I))

    def _add_limit(self, sql: str, limit: int) -> str:
        if self._has_limit(sql):
            return sql
        # Wrap in subquery to keep syntax stable for most SELECTs.
        return f"SELECT * FROM ({sql}) AS subq LIMIT {limit}"

    async def run(self, *, candidate: SqlCandidate, page_size: int) -> SqlValidationOut:
        sql = candidate.sql.strip()

        if _FORBIDDEN.search(sql):
            return SqlValidationOut(is_allowed=False, reason="Forbidden statement detected")

        # Prevent multi-statement injection via ';'.
        if _MULTI_STMT.search(sql):
            return SqlValidationOut(is_allowed=False, reason="Multiple statements are not allowed")

        if _INJECTION_MARKERS.search(sql):
            return SqlValidationOut(is_allowed=False, reason="Potential SQL injection pattern detected")

        # Require SELECT-only.
        if not re.match(r"^\s*select\b", sql, flags=re.I):
            return SqlValidationOut(is_allowed=False, reason="Only SELECT statements are allowed")

        optimized = self.optimizer.optimize(sql, page_size=page_size)
        sql_adjusted = self._add_limit(optimized.sql, limit=page_size)
        return SqlValidationOut(
            is_allowed=True,
            sql_adjusted=sql_adjusted,
            optimization_notes=optimized.warnings,
            risk_score=0.0 if optimized.estimated_safe else 0.5,
        )
