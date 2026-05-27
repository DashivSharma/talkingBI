"""Data sources and cached schema metadata."""

from datetime import datetime
from typing import TYPE_CHECKING, List, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    from app.models.organization import Organization


class DataSource(Base):
    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    connection_string_encrypted: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    api_endpoint: Mapped[Optional[str]] = mapped_column(String(2048))
    credentials_encrypted: Mapped[Optional[bytes]] = mapped_column(LargeBinary)
    extra_config: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default="{}")
    is_valid: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_validated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    organization: Mapped["Organization"] = relationship(back_populates="data_sources")
    tables: Mapped[List["TableMetadata"]] = relationship(back_populates="data_source", cascade="all, delete-orphan")


class TableMetadata(Base):
    __tablename__ = "tables_metadata"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    data_source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False)
    schema_name: Mapped[Optional[str]] = mapped_column(String(256))
    table_name: Mapped[str] = mapped_column(String(256), nullable=False)
    row_estimate: Mapped[Optional[int]] = mapped_column(BigInteger)
    extracted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    data_source: Mapped["DataSource"] = relationship(back_populates="tables")
    columns: Mapped[List["ColumnMetadata"]] = relationship(
        back_populates="table",
        cascade="all, delete-orphan",
        order_by="ColumnMetadata.ordinal_position",
    )


class ColumnMetadata(Base):
    __tablename__ = "columns_metadata"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    table_metadata_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("tables_metadata.id", ondelete="CASCADE"),
        nullable=False,
    )
    column_name: Mapped[str] = mapped_column(String(256), nullable=False)
    ordinal_position: Mapped[int] = mapped_column(Integer, nullable=False)
    data_type: Mapped[str] = mapped_column(String(128), nullable=False)
    is_nullable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_primary_key: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    default_value: Mapped[Optional[str]] = mapped_column(Text)
    normalized_type: Mapped[Optional[str]] = mapped_column(String(64))

    table: Mapped["TableMetadata"] = relationship(back_populates="columns")
    semantic: Mapped[Optional["ColumnSemantic"]] = relationship(
        back_populates="column",
        uselist=False,
        cascade="all, delete-orphan",
    )


class RelationshipMeta(Base):
    __tablename__ = "relationships"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False)
    data_source_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("data_sources.id", ondelete="CASCADE"), nullable=False)
    from_table_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tables_metadata.id", ondelete="CASCADE"), nullable=False)
    from_column_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("columns_metadata.id", ondelete="CASCADE"), nullable=False)
    to_table_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("tables_metadata.id", ondelete="CASCADE"), nullable=False)
    to_column_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("columns_metadata.id", ondelete="CASCADE"), nullable=False)
    relationship_type: Mapped[str] = mapped_column(String(32), nullable=False, server_default="fk")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ColumnSemantic(Base):
    __tablename__ = "column_semantics"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    column_metadata_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("columns_metadata.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    semantic_type: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, server_default="1")
    source: Mapped[str] = mapped_column(String(32), nullable=False, server_default="heuristic")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    column: Mapped["ColumnMetadata"] = relationship(back_populates="semantic")
