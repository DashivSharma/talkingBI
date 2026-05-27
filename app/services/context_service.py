"""
Builds human-readable metadata context for LLM prompts from local catalog tables.

Real data is never embedded — only schema semantics cached during ingestion.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.metadata import ColumnMetadata, ColumnSemantic, TableMetadata
from app.models.organization import Organization
from app.schemas.metadata import ColumnOut, ContextBundleOut, TableOut


async def build_ai_context(session: AsyncSession, org: Organization) -> ContextBundleOut:
    """Aggregate metrics/dimensions/identifiers per table for prompt grounding."""
    tables = (
        await session.scalars(
            select(TableMetadata)
            .where(TableMetadata.org_id == org.id)
            .options(
                selectinload(TableMetadata.columns).selectinload(ColumnMetadata.semantic),
            )
            .order_by(TableMetadata.table_name),
        )
    ).all()

    table_out: list[TableOut] = []
    lines: list[str] = []

    for tm in tables:
        fq = f"{tm.schema_name}.{tm.table_name}" if tm.schema_name else tm.table_name
        lines.append(f"Table `{fq}`:")
        metrics: list[str] = []
        dims: list[str] = []
        ids: list[str] = []
        times: list[str] = []
        cols_out: list[ColumnOut] = []

        for col in sorted(tm.columns, key=lambda c: c.ordinal_position):
            sem = col.semantic.semantic_type if col.semantic else "unknown"
            desc = col.semantic.description if col.semantic else None
            cols_out.append(
                ColumnOut(
                    name=col.column_name,
                    type=col.data_type,
                    semantic_type=sem,
                    description=desc,
                    normalized_type=col.normalized_type,
                ),
            )
            if sem == "metric":
                metrics.append(col.column_name)
            elif sem == "dimension":
                dims.append(col.column_name)
            elif sem == "identifier":
                ids.append(col.column_name)
            elif sem == "time_dimension":
                times.append(col.column_name)

        if metrics:
            lines.append("  Metrics: " + ", ".join(metrics))
        if dims:
            lines.append("  Dimensions: " + ", ".join(dims))
        if ids:
            lines.append("  Identifiers: " + ", ".join(ids))
        if times:
            lines.append("  Time: " + ", ".join(times))
        lines.append("")

        table_out.append(
            TableOut(
                schema_name=tm.schema_name,
                table_name=tm.table_name,
                columns=cols_out,
            ),
        )

    text = "\n".join(lines).strip() or "(No metadata ingested yet — connect a data source.)"
    return ContextBundleOut(org_id=org.org_id, text_context=text, tables=table_out)
