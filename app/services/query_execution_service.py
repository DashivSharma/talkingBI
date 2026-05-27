"""Query execution service.

Executes safe SELECT SQL against the customer's connected data source.

Security model:
- upstream QueryValidatorAgent enforces SELECT-only and injects LIMIT
- this service decrypts data source connection info and executes the statement
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

from sqlalchemy import text, select
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine, AsyncSession
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import detect_sql_injection_attempt, decrypt_secret, sanitize_sql_text
from app.models.metadata import DataSource


class QueryExecutionService:
    def __init__(self, *, statement_timeout_ms: int = 8000) -> None:
        self.statement_timeout_ms = statement_timeout_ms
        self._engine_cache: dict[str, AsyncEngine] = {}

    def _to_asyncpg_url(self, url: str) -> str:
        # If URL is missing an async driver, switch to asyncpg for Postgres.
        if url.startswith("postgresql+asyncpg://"):
            return url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if url.startswith("postgresql+psycopg2://"):
            return url.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
        # Best-effort fallback.
        return url

    async def execute_select(
        self,
        session: AsyncSession,
        *,
        org_id: int,
        data_source_id: int,
        sql: str,
        timeout_sec: float = 12.0,
    ) -> dict[str, Any]:
        # Load data source (scoped by org).
        ds = await session.scalar(select(DataSource).where(DataSource.id == data_source_id, DataSource.org_id == org_id))
        if not ds:
            raise ValueError("Data source not found for this org")
        if not ds.connection_string_encrypted:
            raise ValueError("No connection_string stored for this data source")
        if detect_sql_injection_attempt(sql):
            raise ValueError("Unsafe SQL pattern detected before execution")

        raw_url = decrypt_secret(ds.connection_string_encrypted)
        if "postgresql" not in raw_url:
            raise ValueError(f"Execution not implemented for source_type={ds.source_type}")
        async_url = self._to_asyncpg_url(raw_url)
        eng = self._engine_cache.get(async_url)
        if eng is None:
            eng = create_async_engine(async_url, pool_pre_ping=True, pool_size=5, max_overflow=10)
            self._engine_cache[async_url] = eng

        try:
            async with eng.connect() as conn:
                started = time.perf_counter()
                # Apply statement timeout (Postgres only).
                try:
                    await conn.execute(text(f"SET statement_timeout = {int(self.statement_timeout_ms)}"))
                except Exception:
                    pass

                async def _run_query():
                    result = await conn.execute(text(sanitize_sql_text(sql)))
                    return result.mappings().all()

                rows = await asyncio.wait_for(_run_query(), timeout=timeout_sec)
                duration_ms = (time.perf_counter() - started) * 1000.0

                return {
                    "row_count": len(rows),
                    "rows": [dict(r) for r in rows],
                    "duration_ms": duration_ms,
                }
        except (SQLAlchemyError, TimeoutError, asyncio.TimeoutError) as exc:
            raise RuntimeError(f"SQL execution failed: {exc}") from exc
        finally:
            # Engines are cached for performance. Connection is always closed by context manager.
            pass
