"""
Metadata ingestion: schema extraction → normalization → semantic tagging → persistence.

All rows are scoped by org_id; never cross tenants.
"""

from __future__ import annotations

import asyncio
from typing import Optional

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_secret
from app.models.metadata import (
    ColumnMetadata,
    ColumnSemantic,
    DataSource,
    RelationshipMeta,
    TableMetadata,
)
from app.models.organization import Organization
from app.services import schema_service
from app.schemas.metadata import IngestResult


async def _purge_existing_metadata(session: AsyncSession, data_source_id: int) -> None:
    await session.execute(delete(RelationshipMeta).where(RelationshipMeta.data_source_id == data_source_id))
    await session.execute(delete(TableMetadata).where(TableMetadata.data_source_id == data_source_id))


async def ingest_database_metadata(
    session: AsyncSession,
    org: Organization,
    data_source: DataSource,
) -> IngestResult:
    """
    Full pipeline for SQL-backed sources: reflect schema, store tables/columns,
    infer semantics, record FK relationships.
    """
    if not data_source.connection_string_encrypted:
        raise ValueError("connection_string required for database ingestion")

    url = decrypt_secret(data_source.connection_string_encrypted)

    tables = await schema_service.extract_schema_from_database(url)
    fks = await schema_service.extract_foreign_keys(url)

    await _purge_existing_metadata(session, data_source.id)

    table_key_to_id: dict[tuple[Optional[str], str], int] = {}
    col_key_to_id: dict[tuple[int, str], int] = {}
    tables_count = 0
    cols_count = 0

    for t in tables:
        tm = TableMetadata(
            org_id=org.id,
            data_source_id=data_source.id,
            schema_name=t.schema_name,
            table_name=t.table_name,
        )
        session.add(tm)
        await session.flush()
        table_key_to_id[(t.schema_name, t.table_name)] = tm.id
        tables_count += 1

        for c in t.columns:
            cm = ColumnMetadata(
                table_metadata_id=tm.id,
                column_name=c.name,
                ordinal_position=c.ordinal,
                data_type=c.data_type,
                is_nullable=c.is_nullable,
                is_primary_key=c.is_primary_key,
                normalized_type=c.normalized_type,
            )
            session.add(cm)
            await session.flush()
            col_key_to_id[(tm.id, c.name)] = cm.id
            cols_count += 1

            sem_type, desc, conf = schema_service.infer_semantic(c.name, c.normalized_type)
            session.add(
                ColumnSemantic(
                    column_metadata_id=cm.id,
                    semantic_type=sem_type,
                    description=desc,
                    confidence=conf,
                    source="heuristic",
                ),
            )

    rel_count = 0
    for edge in fks:
        src_schema = edge["src_schema"]
        src_table = edge["src_table"]
        ref_schema = edge.get("ref_schema")
        ref_table = edge["ref_table"]
        src_cols = edge["src_cols"]
        ref_cols = edge["ref_cols"]
        if not src_cols or not ref_cols:
            continue
        st_id = table_key_to_id.get((src_schema, src_table))
        rt_id = table_key_to_id.get((ref_schema, ref_table))
        if not st_id or not rt_id:
            continue
        sc_id = col_key_to_id.get((st_id, src_cols[0]))
        rc_id = col_key_to_id.get((rt_id, ref_cols[0]))
        if not sc_id or not rc_id:
            continue
        session.add(
            RelationshipMeta(
                org_id=org.id,
                data_source_id=data_source.id,
                from_table_id=st_id,
                from_column_id=sc_id,
                to_table_id=rt_id,
                to_column_id=rc_id,
                relationship_type="fk",
            ),
        )
        rel_count += 1

    org.onboarding_status = "metadata_ready"
    await session.flush()

    return IngestResult(
        org_public_id=org.org_id,
        data_source_id=data_source.id,
        tables_ingested=tables_count,
        columns_ingested=cols_count,
        relationships_recorded=rel_count,
    )


async def get_agent_context_bundle(session: AsyncSession, org: Organization) -> dict:
    """Structured dict for agents: org_id, role (from caller), permissions (from caller)."""
    return {
        "org_id": str(org.org_id),
        "onboarding_status": org.onboarding_status,
    }
