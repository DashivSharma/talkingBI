import uuid
from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class DataSourceCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    source_type: Literal[
        "postgresql",
        "mysql",
        "sqlite",
        "api",
        "snowflake",
        "bigquery",
        "other",
    ]
    connection_string: Optional[str] = None
    api_endpoint: Optional[str] = None
    credentials_json: Optional[str] = Field(
        default=None,
        description="JSON string for API keys / extra secrets (encrypted at rest).",
    )


class DataSourceOut(BaseModel):
    id: int
    org_id: int
    name: str
    source_type: str
    api_endpoint: Optional[str]
    is_valid: bool
    last_validated_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}


class ColumnOut(BaseModel):
    name: str
    type: str
    semantic_type: str
    description: Optional[str] = None
    normalized_type: Optional[str] = None

    model_config = {"from_attributes": True}


class TableOut(BaseModel):
    schema_name: Optional[str]
    table_name: str
    columns: list[ColumnOut]

    model_config = {"from_attributes": True}


class IngestResult(BaseModel):
    org_public_id: uuid.UUID
    data_source_id: int
    tables_ingested: int
    columns_ingested: int
    relationships_recorded: int


class ContextBundleOut(BaseModel):
    org_id: uuid.UUID
    text_context: str
    tables: list[TableOut]
