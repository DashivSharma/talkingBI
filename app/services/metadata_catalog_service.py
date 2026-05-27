"""Metadata catalog access for the BI agent layer.

This service reads the locally-ingested metadata tables (tables_metadata,
columns_metadata, column_semantics, relationships) and provides helper
functions for:
- selecting the best data source for a question
- identifying candidate metric/time/dimension columns

No real data is fetched here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.metadata import ColumnMetadata, ColumnSemantic, DataSource, TableMetadata
from app.models.organization import Organization


@dataclass(frozen=True)
class MetricCandidates:
    metric_column: ColumnMetadata
    metric_semantic: ColumnSemantic
    table: TableMetadata


@dataclass(frozen=True)
class TimeCandidates:
    time_column: ColumnMetadata
    table: TableMetadata


@dataclass(frozen=True)
class DimensionCandidates:
    dimension_column: ColumnMetadata
    table: TableMetadata


class MetadataCatalogService:
    async def select_best_data_source_id(
        self,
        session: AsyncSession,
        *,
        org: Organization,
        requested_data_source_id: Optional[int] = None,
    ) -> int:
        if requested_data_source_id is not None:
            requested = await session.scalar(
                select(DataSource.id).where(
                    DataSource.id == requested_data_source_id,
                    DataSource.org_id == org.id,
                )
            )
            if not requested:
                raise ValueError("Requested data source is not available for this organization")
            has_tables = await session.scalar(
                select(TableMetadata.id)
                .where(TableMetadata.org_id == org.id, TableMetadata.data_source_id == requested_data_source_id)
                .limit(1)
            )
            if not has_tables:
                raise ValueError("Requested data source has no ingested metadata")
            return requested_data_source_id

        # Choose the data source with the highest number of ingested tables/columns.
        ds_rows = await session.execute(
            select(DataSource.id, DataSource.name)
            .where(DataSource.org_id == org.id)
            .order_by(DataSource.created_at.desc())
        )
        ds_ids = [r[0] for r in ds_rows.all()]
        if not ds_ids:
            raise ValueError("No data sources registered for this organization")

        # Prefer newest ingested data source that has at least one table_metadata row.
        for ds_id in ds_ids:
            has_tables = await session.scalar(
                select(TableMetadata.id)
                .where(TableMetadata.org_id == org.id, TableMetadata.data_source_id == ds_id)
                .limit(1)
            )
            if has_tables:
                return ds_id
        return ds_ids[0]

    async def list_tables(self, session: AsyncSession, *, org: Organization, data_source_id: int) -> list[TableMetadata]:
        tables = await session.scalars(
            select(TableMetadata)
            .where(TableMetadata.org_id == org.id, TableMetadata.data_source_id == data_source_id)
            .options(selectinload(TableMetadata.columns).selectinload(ColumnMetadata.semantic))
        )
        return list(tables.all())

    async def choose_metric_time_dimension(
        self,
        session: AsyncSession,
        *,
        org: Organization,
        data_source_id: int,
        metric_keyword: Optional[str],
        time_range_keyword: Optional[str],
        dimension_keyword: Optional[str],
    ) -> tuple[MetricCandidates, TimeCandidates, Optional[DimensionCandidates]]:
        # Load all tables for this data source; then search within their columns.
        tables = await session.scalars(
            select(TableMetadata)
            .where(TableMetadata.org_id == org.id, TableMetadata.data_source_id == data_source_id)
            .order_by(TableMetadata.table_name)
            .options(selectinload(TableMetadata.columns).selectinload(ColumnMetadata.semantic))
        )
        tables_list = list(tables.all())
        if not tables_list:
            raise ValueError("No ingested tables metadata for this data source")

        metric_semantic_type = "metric"
        time_semantic_type = "time_dimension"
        dim_semantic_type = "dimension"

        metric_candidates: list[MetricCandidates] = []
        time_candidates: list[TimeCandidates] = []
        dim_candidates: list[DimensionCandidates] = []

        # For each table, find semantic columns.
        for tm in tables_list:
            # columns + semantics are relationships.
            for col in tm.columns:
                sem = col.semantic
                if not sem:
                    continue
                if sem.semantic_type == metric_semantic_type:
                    metric_candidates.append(MetricCandidates(metric_column=col, metric_semantic=sem, table=tm))
                elif sem.semantic_type == time_semantic_type:
                    time_candidates.append(TimeCandidates(time_column=col, table=tm))
                elif sem.semantic_type == dim_semantic_type:
                    dim_candidates.append(DimensionCandidates(dimension_column=col, table=tm))

        if not metric_candidates:
            raise ValueError("No metric columns found in metadata for this tenant")
        if not time_candidates:
            raise ValueError("No time_dimension columns found in metadata for this tenant")

        # Select metric by keyword if possible.
        if metric_keyword:
            mk = metric_keyword.lower().replace(" ", "")
            for mc in metric_candidates:
                if mk in mc.metric_column.column_name.lower().replace("_", ""):
                    chosen_metric = mc
                    break
            else:
                chosen_metric = metric_candidates[0]
        else:
            chosen_metric = metric_candidates[0]

        # Select time column: prefer time in the same table, then fallback.
        same_table_times = [t for t in time_candidates if t.table.id == chosen_metric.table.id]
        chosen_time = same_table_times[0] if same_table_times else time_candidates[0]

        # Select dimension: prefer same table + keyword; else any.
        chosen_dim: Optional[DimensionCandidates] = None
        if dim_candidates:
            if dimension_keyword:
                dk = dimension_keyword.lower().replace("_", "")
                for d in dim_candidates:
                    if d.table.id == chosen_metric.table.id and dk in d.dimension_column.column_name.lower().replace("_", ""):
                        chosen_dim = d
                        break
            if not chosen_dim:
                for d in dim_candidates:
                    if d.table.id == chosen_metric.table.id:
                        chosen_dim = d
                        break
            if not chosen_dim:
                chosen_dim = dim_candidates[0]

        return chosen_metric, chosen_time, chosen_dim
