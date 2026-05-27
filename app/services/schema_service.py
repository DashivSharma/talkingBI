"""
Schema extraction and normalization from SQL databases.

Uses SQLAlchemy reflection (sync engine in thread) — no row data pulled.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional



@dataclass
class NormalizedColumn:
    name: str
    data_type: str
    normalized_type: str
    is_nullable: bool
    is_primary_key: bool
    ordinal: int


@dataclass
class NormalizedTable:
    schema_name: Optional[str]
    table_name: str
    columns: list[NormalizedColumn]


def _normalize_sql_type(raw: str) -> str:
    r = raw.lower()
    if any(x in r for x in ("int", "serial", "number")):
        return "numeric"
    if any(x in r for x in ("float", "double", "decimal", "numeric", "real")):
        return "numeric"
    if any(x in r for x in ("timestamp", "datetime", "date", "time")):
        return "temporal"
    if "bool" in r:
        return "boolean"
    if any(x in r for x in ("text", "char", "string", "clob")):
        return "text"
    return "other"


def _reflect_tables(
    insp,
    *,
    schema: str | None,
) -> list[NormalizedTable]:
    from sqlalchemy import inspect as _inspect  # noqa: F401 — namespace clarity

    names = insp.get_table_names(schema=schema) if schema is not None else insp.get_table_names()
    out: list[NormalizedTable] = []
    for tname in names:
        cols = insp.get_columns(tname, schema=schema) if schema is not None else insp.get_columns(tname)
        pk = set(
            (insp.get_pk_constraint(tname, schema=schema) if schema is not None else insp.get_pk_constraint(tname)).get(
                "constrained_columns",
            )
            or [],
        )
        normalized_cols: list[NormalizedColumn] = []
        for i, c in enumerate(cols):
            dt = str(c["type"])
            normalized_cols.append(
                NormalizedColumn(
                    name=c["name"],
                    data_type=dt,
                    normalized_type=_normalize_sql_type(dt),
                    is_nullable=bool(c.get("nullable", True)),
                    is_primary_key=c["name"] in pk,
                    ordinal=i + 1,
                ),
            )
        out.append(NormalizedTable(schema_name=schema, table_name=tname, columns=normalized_cols))
    return out


async def extract_schema_from_database(connection_string: str) -> list[NormalizedTable]:
    """Reflect schema asynchronously using run_sync."""
    if connection_string.startswith("postgresql://"):
        connection_string = connection_string.replace("postgresql://", "postgresql+asyncpg://", 1)
    if "asyncpg" not in connection_string and "postgresql" in connection_string:
        connection_string = connection_string.replace("postgresql+", "postgresql+asyncpg+")

    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import inspect
    from sqlalchemy.engine import make_url

    eng = create_async_engine(connection_string, pool_pre_ping=True)
    dialect = make_url(connection_string).get_dialect().name
    out: list[NormalizedTable] = []

    def _sync_inspect(sync_conn):
        insp = inspect(sync_conn)
        res = []
        if dialect == "postgresql":
            for schema in insp.get_schema_names():
                if schema in ("information_schema", "pg_catalog", "pg_toast") or schema.startswith("pg_"):
                    continue
                res.extend(_reflect_tables(insp, schema=schema))
        else:
            res.extend(_reflect_tables(insp, schema=None))
        return res

    try:
        async with eng.connect() as conn:
            out = await conn.run_sync(_sync_inspect)
    finally:
        await eng.dispose()
    return out


async def extract_foreign_keys(connection_string: str) -> list[dict[str, Any]]:
    """Extract FK edges asynchronously using run_sync."""
    if connection_string.startswith("postgresql://"):
        connection_string = connection_string.replace("postgresql://", "postgresql+asyncpg://", 1)
    if "asyncpg" not in connection_string and "postgresql" in connection_string:
        connection_string = connection_string.replace("postgresql+", "postgresql+asyncpg+")

    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy import inspect
    from sqlalchemy.engine import make_url

    eng = create_async_engine(connection_string, pool_pre_ping=True)
    dialect = make_url(connection_string).get_dialect().name
    edges: list[dict[str, Any]] = []

    def _sync_fks(sync_conn):
        insp = inspect(sync_conn)
        res = []
        if dialect == "postgresql":
            for schema in insp.get_schema_names():
                if schema in ("information_schema", "pg_catalog", "pg_toast") or schema.startswith("pg_"):
                    continue
                for tname in insp.get_table_names(schema=schema):
                    for fk in insp.get_foreign_keys(tname, schema=schema):
                        res.append(
                            {
                                "src_table": tname,
                                "src_schema": schema,
                                "src_cols": fk["constrained_columns"],
                                "ref_table": fk["referred_table"],
                                "ref_schema": fk.get("referred_schema"),
                                "ref_cols": fk["referred_columns"],
                            },
                        )
        else:
            for tname in insp.get_table_names():
                for fk in insp.get_foreign_keys(tname):
                    res.append(
                        {
                            "src_table": tname,
                            "src_schema": None,
                            "src_cols": fk["constrained_columns"],
                            "ref_table": fk["referred_table"],
                            "ref_schema": fk.get("referred_schema"),
                            "ref_cols": fk["referred_columns"],
                        },
                    )
        return res

    try:
        async with eng.connect() as conn:
            edges = await conn.run_sync(_sync_fks)
    finally:
        await eng.dispose()
    return edges


_TIME_RE = re.compile(r"(date|time|year|month|day|timestamp)", re.I)
_ID_RE = re.compile(r"(^id$|_id$|id$)", re.I)
_METRIC_WORDS = ("amount", "profit", "quantity", "revenue", "sales", "total", "sum", "price", "cost", "value")
_DIM_WORDS = ("category", "region", "mode", "type", "status", "name", "segment", "channel", "country", "city")


def infer_semantic(column_name: str, normalized_type: str) -> tuple[str, str, float]:
    """
    Heuristic semantic classification + short description.
    Returns (semantic_type, description, confidence).
    """
    cn = column_name.strip()
    low = cn.lower().replace(" ", "").replace("_", "")

    if _TIME_RE.search(cn) or normalized_type == "temporal":
        return "time_dimension", f"Time-related column `{cn}` for filtering and trending.", 0.85

    if _ID_RE.search(cn) or cn.lower() in ("uuid", "guid", "sku"):
        return "identifier", f"Identifier column `{cn}` uniquely references an entity row.", 0.8

    for w in _METRIC_WORDS:
        if w in low:
            return "metric", f"Measure `{cn}` suitable for aggregation and KPIs.", 0.75

    for w in _DIM_WORDS:
        if w in low:
            return "dimension", f"Descriptive attribute `{cn}` for grouping and filters.", 0.7

    if normalized_type == "numeric":
        return "metric", f"Numeric measure `{cn}` (verify business meaning).", 0.55

    return "dimension", f"Column `{cn}` — classify manually if ambiguous.", 0.4


def to_unified_dict(table: NormalizedTable) -> dict[str, Any]:
    """Example unified JSON shape for API / agents."""
    cols = []
    for c in table.columns:
        sem, desc, _ = infer_semantic(c.name, c.normalized_type)
        cols.append(
            {
                "name": c.name,
                "type": c.data_type,
                "normalized_type": c.normalized_type,
                "semantic_type": sem,
                "description": desc,
            },
        )
    return {
        "table": table.table_name,
        "schema": table.schema_name,
        "columns": cols,
    }
