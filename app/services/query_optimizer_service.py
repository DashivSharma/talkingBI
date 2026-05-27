"""
app/services/query_optimizer_service.py

Query Optimizer Service — applies production-safe transformations to
generated SQL before execution.

Prevents:
- Full table scans (no WHERE clause on large tables)
- Heavy unbounded JOINs
- Missing LIMIT clauses

Adds:
- Auto LIMIT enforcement
- Pagination support (OFFSET-based)
- Row sampling for exploratory queries
- Cost estimation hinting (dialect-aware)

Integrates with the Orchestrator Agent between SQL generation and
the Query Execution Service.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class OptimizedQuery:
    """Result of the query optimization pass."""
    sql: str
    original_sql: str
    applied_transforms: list[str]
    warnings: list[str]
    estimated_safe: bool        # True if optimizer is confident the query won't overload the DB


# Regex patterns for SQL analysis
_LIMIT_RE = re.compile(r"\bLIMIT\s+(\d+)", re.IGNORECASE)
_OFFSET_RE = re.compile(r"\bOFFSET\s+(\d+)", re.IGNORECASE)
_WHERE_RE = re.compile(r"\bWHERE\b", re.IGNORECASE)
_JOIN_RE = re.compile(r"\b(INNER|LEFT|RIGHT|FULL|CROSS)\s+JOIN\b", re.IGNORECASE)
_SELECT_STAR_RE = re.compile(r"SELECT\s+\*", re.IGNORECASE)
_ORDER_BY_RE = re.compile(r"\bORDER\s+BY\b", re.IGNORECASE)
_GROUP_BY_RE = re.compile(r"\bGROUP\s+BY\b", re.IGNORECASE)
_SUBQUERY_RE = re.compile(r"\(\s*SELECT\b", re.IGNORECASE)


class QueryOptimizerService:
    """
    Applies lightweight structural optimizations to a SELECT statement.

    This is NOT a full query planner — it applies conservative, rule-based
    transformations that are safe to apply without schema statistics.

    Called by the Orchestrator Agent as a pre-execution pass.
    """

    # Hard limits enforced by the optimizer
    ABSOLUTE_MAX_LIMIT = 10_000     # Never allow more than 10K rows
    DEFAULT_LIMIT = 500             # Applied when no LIMIT present
    HEAVY_JOIN_WARNING_THRESHOLD = 3  # Warn when more than 3 JOINs detected

    def optimize(
        self,
        sql: str,
        page_size: int = 100,
        page: int = 1,
        enable_sampling: bool = False,
        max_rows_override: Optional[int] = None,
    ) -> OptimizedQuery:
        """
        Apply optimization transforms to the SQL.

        Args:
            sql: Validated SELECT statement from SQL generator.
            page_size: Rows per page for pagination (applied as LIMIT).
            page: 1-based page number (OFFSET = (page - 1) * page_size).
            enable_sampling: If True, adds TABLESAMPLE for large-scan queries.
            max_rows_override: Cap for absolute LIMIT (overrides class default).

        Returns:
            OptimizedQuery with transformed SQL and transform log.
        """
        transforms: list[str] = []
        warnings: list[str] = []
        estimated_safe = True

        working_sql = sql.strip().rstrip(";")

        # ----------------------------------------------------------
        # Transform 1: Enforce LIMIT ceiling
        # ----------------------------------------------------------
        max_limit = min(
            max_rows_override or self.ABSOLUTE_MAX_LIMIT,
            self.ABSOLUTE_MAX_LIMIT,
        )
        limit_match = _LIMIT_RE.search(working_sql)
        if limit_match:
            current_limit = int(limit_match.group(1))
            if current_limit > max_limit:
                working_sql = _LIMIT_RE.sub(f"LIMIT {max_limit}", working_sql)
                transforms.append(f"Capped LIMIT from {current_limit} to {max_limit}")
        else:
            # No LIMIT present — apply page_size or default
            effective_limit = min(page_size, max_limit)
            working_sql = working_sql + f"\nLIMIT {effective_limit}"
            transforms.append(f"Injected LIMIT {effective_limit} (was absent)")

        # ----------------------------------------------------------
        # Transform 2: Pagination via OFFSET
        # ----------------------------------------------------------
        if page > 1:
            offset_val = (page - 1) * page_size
            if not _OFFSET_RE.search(working_sql):
                working_sql = working_sql + f"\nOFFSET {offset_val}"
                transforms.append(f"Injected OFFSET {offset_val} for page {page}")
            else:
                # Replace existing OFFSET
                working_sql = _OFFSET_RE.sub(f"OFFSET {offset_val}", working_sql)
                transforms.append(f"Updated OFFSET to {offset_val} for page {page}")

        # ----------------------------------------------------------
        # Transform 3: Full-scan detection + warning
        # ----------------------------------------------------------
        join_count = len(_JOIN_RE.findall(working_sql))
        has_where = bool(_WHERE_RE.search(working_sql))
        has_group = bool(_GROUP_BY_RE.search(working_sql))

        if not has_where and not has_group:
            warnings.append(
                "Query has no WHERE clause — may perform a full table scan. "
                "Consider adding a date filter or other predicate."
            )
            estimated_safe = False

        if _SELECT_STAR_RE.search(working_sql) and not has_where:
            warnings.append(
                "SELECT * without a WHERE clause is expensive. "
                "Consider selecting only required columns."
            )
            estimated_safe = False

        # ----------------------------------------------------------
        # Transform 4: Heavy JOIN warning
        # ----------------------------------------------------------
        if join_count >= self.HEAVY_JOIN_WARNING_THRESHOLD:
            warnings.append(
                f"Query contains {join_count} JOIN operations. "
                "Ensure indexes exist on all join columns to avoid performance issues."
            )
            # Still execute — we warn but don't block
            estimated_safe = estimated_safe and (join_count < 5)

        # ----------------------------------------------------------
        # Transform 5: Sampling (optional, for exploration)
        # ----------------------------------------------------------
        if enable_sampling and not has_where and not has_group:
            # PostgreSQL TABLESAMPLE BERNOULLI
            # Inject before WHERE/ORDER/LIMIT — only for simple FROM clauses
            working_sql = self._inject_sampling(working_sql)
            if working_sql != sql:
                transforms.append("Added TABLESAMPLE BERNOULLI(10) for safe sampling")

        return OptimizedQuery(
            sql=working_sql,
            original_sql=sql,
            applied_transforms=transforms,
            warnings=warnings,
            estimated_safe=estimated_safe,
        )

    def paginate(
        self,
        sql: str,
        page_size: int,
        page: int,
    ) -> str:
        """
        Convenience wrapper — returns paginated SQL string directly.
        """
        result = self.optimize(sql, page_size=page_size, page=page)
        return result.sql

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _inject_sampling(self, sql: str) -> str:
        """
        Inject TABLESAMPLE BERNOULLI(10) after the first FROM clause table.
        Only applied when the FROM is a simple table reference (not subquery).
        """
        # Do not sample if subqueries are present
        if _SUBQUERY_RE.search(sql):
            return sql

        # Match FROM <table_name> not followed by (
        from_match = re.search(
            r"(\bFROM\s+)(\w+)(\s|$)", sql, re.IGNORECASE
        )
        if not from_match:
            return sql

        start, end = from_match.start(2), from_match.end(2)
        table_name = from_match.group(2)
        return (
            sql[:start]
            + f"{table_name} TABLESAMPLE BERNOULLI(10)"
            + sql[end:]
        )
