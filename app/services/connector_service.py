"""
Data source registration and connection validation.

Supports database URLs and API endpoints; credentials stored encrypted (Fernet).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import decrypt_secret, encrypt_secret
from app.models.metadata import DataSource
from app.models.organization import Organization
from app.schemas.metadata import DataSourceCreate


async def register_data_source(
    session: AsyncSession,
    org: Organization,
    payload: DataSourceCreate,
) -> DataSource:
    """Persist encrypted connection material; validation may follow."""
    conn_blob: Optional[bytes] = None
    cred_blob: Optional[bytes] = None
    if payload.connection_string:
        conn_blob = encrypt_secret(payload.connection_string)
    if payload.credentials_json:
        cred_blob = encrypt_secret(payload.credentials_json)

    ds = DataSource(
        org_id=org.id,
        name=payload.name,
        source_type=payload.source_type,
        connection_string_encrypted=conn_blob,
        api_endpoint=payload.api_endpoint,
        credentials_encrypted=cred_blob,
        is_valid=False,
    )
    session.add(ds)
    await session.flush()
    return ds


async def get_data_source_for_org(
    session: AsyncSession,
    org_id: int,
    data_source_id: int,
) -> Optional[DataSource]:
    ds = await session.get(
        DataSource,
        data_source_id,
        options=[selectinload(DataSource.organization)],
    )
    if not ds or ds.org_id != org_id:
        return None
    return ds


async def get_all_data_sources_for_org(
    session: AsyncSession,
    org_id: int,
) -> list[DataSource]:
    from sqlalchemy import select
    rows = await session.scalars(
        select(DataSource).where(DataSource.org_id == org_id)
    )
    return list(rows.all())


async def _async_validate_postgresql(url: str) -> tuple[bool, Optional[str]]:
    """Run natively as async using asyncpg."""
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if "asyncpg" not in url:
        # Fallback if someone passed some other strange protocol
        url = url.replace("postgresql+", "postgresql+asyncpg+")
    
    try:
        from sqlalchemy.ext.asyncio import create_async_engine
        from sqlalchemy import text

        eng = create_async_engine(url, pool_pre_ping=True)
        async with eng.connect() as c:
            await c.execute(text("SELECT 1"))
        await eng.dispose()
        return True, None
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def _sync_validate_mysql(url: str) -> tuple[bool, Optional[str]]:
    try:
        from sqlalchemy import create_engine, text

        eng = create_engine(url, pool_pre_ping=True)
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
        eng.dispose()
        return True, None
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def _sync_validate_sqlite(url: str) -> tuple[bool, Optional[str]]:
    try:
        from sqlalchemy import create_engine, text

        eng = create_engine(url, pool_pre_ping=True)
        with eng.connect() as c:
            c.execute(text("SELECT 1"))
        eng.dispose()
        return True, None
    except Exception as e:  # noqa: BLE001
        return False, str(e)


async def validate_connection(session: AsyncSession, data_source: DataSource) -> bool:
    """
    Mark data source valid/invalid based on probe.
    For `api`, performs HTTP GET (or HEAD) to api_endpoint with optional bearer in credentials JSON.
    """
    ok = False
    err: Optional[str] = None

    if data_source.source_type == "api":
        if not data_source.api_endpoint:
            err = "api_endpoint required"
        else:
            headers = {}
            if data_source.credentials_encrypted:
                import json

                try:
                    raw = decrypt_secret(data_source.credentials_encrypted)
                    cfg = json.loads(raw)
                    token = cfg.get("bearer_token") or cfg.get("token")
                    if token:
                        headers["Authorization"] = f"Bearer {token}"
                except Exception as e:  # noqa: BLE001
                    err = f"credentials_json invalid: {e}"
            if err is None:
                try:
                    async with httpx.AsyncClient(timeout=15.0) as client:
                        r = await client.get(data_source.api_endpoint, headers=headers)
                    ok = r.status_code < 500
                    if not ok:
                        err = f"HTTP {r.status_code}"
                except Exception as e:  # noqa: BLE001
                    err = str(e)
    elif data_source.source_type in ("postgresql", "mysql", "sqlite", "snowflake", "bigquery", "other"):
        if not data_source.connection_string_encrypted:
            err = "connection_string required"
        else:
            import asyncio

            url = decrypt_secret(data_source.connection_string_encrypted)
            if data_source.source_type == "postgresql":
                ok, err = await _async_validate_postgresql(url)
            elif data_source.source_type == "mysql":
                ok, err = await asyncio.to_thread(_sync_validate_mysql, url)
            elif data_source.source_type == "sqlite":
                ok, err = await asyncio.to_thread(_sync_validate_sqlite, url)
            else:
                ok, err = await _async_validate_postgresql(url)
    else:
        err = f"Unsupported source_type {data_source.source_type}"

    data_source.is_valid = ok
    data_source.last_validated_at = datetime.now(timezone.utc)
    data_source.last_error = err
    await session.flush()
    return ok
