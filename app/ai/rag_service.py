"""
app/ai/rag_service.py

RAG Service — Retrieval-Augmented Generation for metadata-grounded SQL.

Responsibilities:
1. Embed the user question using the LLM embedding model.
2. Retrieve the most semantically relevant tables and columns from the
   metadata catalog (using a pluggable vector store interface).
3. Return a ranked, filtered PromptContext ready for SQL generation.

The vector store is accessed through the abstract VectorStoreInterface
(app/vector/vector_store_interface.py) — no vendor lock-in.

If no vector store is configured, falls back to keyword-based metadata
selection using the existing context_service logic.
"""

from __future__ import annotations

import logging
import re
from typing import Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm_client import LLMClient
from app.ai.prompt_builder import (
    ColumnContext,
    MemoryContext,
    PromptContext,
    RelationshipContext,
)
from app.ai.vector_store import VectorStore as VectorStoreInterface

# Compatibility shim — your VectorRecord maps to SearchResult
from app.ai.vector_store import VectorRecord as SearchResult

logger = logging.getLogger(__name__)

# Maximum tables and columns surfaced to the prompt
MAX_RELEVANT_TABLES = 8
MAX_RELEVANT_COLUMNS = 40


class RAGService:
    """
    Semantic retrieval layer for Talking BI.

    Workflow:
    1. Embed user question → embedding vector.
    2. Search vector store for relevant table/column chunks.
    3. Hydrate results with full metadata from PostgreSQL catalog.
    4. Construct and return a PromptContext for the prompt builder.

    Fallback:
    - If no vector store is available, keyword-matches question tokens
      against table and column names in the metadata catalog.
    """

    def __init__(
        self,
        llm_client: LLMClient,
        vector_store: Optional[VectorStoreInterface] = None,
    ):
        self.llm_client = llm_client
        self.vector_store = vector_store

    async def build_prompt_context(
        self,
        question: str,
        org_id: UUID,
        user_id: UUID,
        user_role: str,
        permissions: list[str],
        org_name: str,
        dialect: str,
        db: AsyncSession,
        memory: Optional[MemoryContext] = None,
    ) -> PromptContext:
        """
        Entry point — builds a PromptContext for the SQL generation agent.

        Args:
            question: Raw user question.
            org_id: Tenant identifier.
            user_id: For audit; not used for filtering here.
            user_role: For permission context in prompt.
            permissions: RBAC permissions list.
            org_name: Org display name.
            dialect: Database dialect (postgresql, mysql, …).
            db: SQLAlchemy async session.
            memory: Optional conversation memory.

        Returns:
            PromptContext ready for PromptBuilder.
        """
        # Step 1: Retrieve relevant metadata
        if self.vector_store:
            tables, columns, relationships = await self._vector_retrieve(
                question=question,
                org_id=org_id,
                db=db,
            )
        else:
            tables, columns, relationships = await self._keyword_retrieve(
                question=question,
                org_id=org_id,
                db=db,
            )

        return PromptContext(
            org_name=org_name,
            org_id=org_id,
            user_id=user_id,
            user_role=user_role,
            permissions=permissions,
            tables=tables,
            columns=columns,
            relationships=relationships,
            memory=memory,
            question=question,
            dialect=dialect,
        )

    # ------------------------------------------------------------------
    # Vector-based retrieval (primary path)
    # ------------------------------------------------------------------

    async def _vector_retrieve(
        self,
        question: str,
        org_id: UUID,
        db: AsyncSession,
    ) -> tuple[list[str], list[ColumnContext], list[RelationshipContext]]:
        """
        Embed question, search vector store, hydrate from metadata catalog.
        """
        # Embed the question
        embedding = await self.llm_client.embed(question)

        # Search for relevant table chunks
        table_results: list[SearchResult] = await self.vector_store.search(
            collection=f"org_{org_id}_tables",
            query_vector=embedding,
            top_k=MAX_RELEVANT_TABLES,
        )

        # Search for relevant column chunks
        column_results: list[SearchResult] = await self.vector_store.search(
            collection=f"org_{org_id}_columns",
            query_vector=embedding,
            top_k=MAX_RELEVANT_COLUMNS,
        )

        table_names = [r.payload.get("table_name") for r in table_results if r.payload.get("table_name")]
        column_ids = [r.payload.get("column_id") for r in column_results if r.payload.get("column_id")]

        # Hydrate from catalog
        columns, relationships = await self._hydrate_metadata(
            org_id=org_id,
            table_names=table_names,
            column_ids=column_ids,
            db=db,
        )

        return table_names, columns, relationships

    # ------------------------------------------------------------------
    # Keyword fallback retrieval (no vector store)
    # ------------------------------------------------------------------

    async def _keyword_retrieve(
        self,
        question: str,
        org_id: UUID,
        db: AsyncSession,
    ) -> tuple[list[str], list[ColumnContext], list[RelationshipContext]]:
        """
        Token-based fallback: matches question words against table/column names.
        Executed entirely in-process; no embedding call required.
        """
        from sqlalchemy import text

        # Tokenize question — lowercase, alphanumeric tokens only
        tokens = set(re.findall(r"[a-z0-9]+", question.lower()))

        # Load all tables for this org
        table_rows = await db.execute(
            text(
                "SELECT table_name FROM tables_metadata "
                "WHERE org_id = :org_id ORDER BY table_name"
            ),
            {"org_id": str(org_id)},
        )
        all_tables = [r.table_name for r in table_rows]

        # Score tables by token overlap
        scored = []
        for t in all_tables:
            table_tokens = set(re.findall(r"[a-z0-9]+", t.lower()))
            score = len(tokens & table_tokens)
            scored.append((score, t))
        scored.sort(reverse=True)

        selected_tables = [t for _, t in scored[:MAX_RELEVANT_TABLES]]

        # If no overlap, take the first N tables (better than nothing)
        if not selected_tables:
            selected_tables = all_tables[:MAX_RELEVANT_TABLES]

        columns, relationships = await self._hydrate_metadata(
            org_id=org_id,
            table_names=selected_tables,
            column_ids=None,
            db=db,
        )

        return selected_tables, columns, relationships

    # ------------------------------------------------------------------
    # Metadata hydration from PostgreSQL catalog
    # ------------------------------------------------------------------

    async def _hydrate_metadata(
        self,
        org_id: UUID,
        table_names: list[str],
        column_ids: Optional[list[str]],
        db: AsyncSession,
    ) -> tuple[list[ColumnContext], list[RelationshipContext]]:
        """
        Pull full column and relationship metadata for selected tables
        from the Talking BI metadata catalog (tables_metadata, columns_metadata,
        column_semantics, relationships).
        """
        from sqlalchemy import text

        if not table_names:
            return [], []

        table_name_params = ", ".join(f":t{i}" for i in range(len(table_names)))
        params: dict = {f"t{i}": t for i, t in enumerate(table_names)}
        params["org_id"] = str(org_id)

        # Fetch columns with semantics via JOIN
        col_query = text(
            f"""
            SELECT
                cm.column_name,
                tm.table_name,
                cm.data_type,
                COALESCE(cs.semantic_type, 'unknown') AS semantic_type,
                cs.description
            FROM columns_metadata cm
            JOIN tables_metadata tm ON cm.table_id = tm.id
            LEFT JOIN column_semantics cs ON cs.column_id = cm.id
            WHERE tm.org_id = :org_id
              AND tm.table_name IN ({table_name_params})
            ORDER BY tm.table_name, cm.column_name
            """
        )

        col_rows = await db.execute(col_query, params)
        columns = [
            ColumnContext(
                column_name=r.column_name,
                table_name=r.table_name,
                data_type=r.data_type,
                semantic_type=r.semantic_type,
                description=r.description,
            )
            for r in col_rows
        ]

        # Apply column_ids filter if we have vector results
        if column_ids:
            column_ids_set = set(column_ids)
            columns = [
                c for c in columns
                if f"{c.table_name}.{c.column_name}" in column_ids_set
            ] or columns  # fallback to all if filter yields nothing

        # Fetch FK relationships
        rel_query = text(
            f"""
            SELECT
                r.from_table,
                r.from_column,
                r.to_table,
                r.to_column,
                r.relationship_type
            FROM relationships r
            JOIN tables_metadata tm ON r.from_table = tm.table_name
            WHERE tm.org_id = :org_id
              AND (r.from_table IN ({table_name_params})
                   OR r.to_table IN ({table_name_params}))
            """
        )
        rel_rows = await db.execute(rel_query, params)
        relationships = [
            RelationshipContext(
                from_table=r.from_table,
                from_column=r.from_column,
                to_table=r.to_table,
                to_column=r.to_column,
                relationship_type=r.relationship_type,
            )
            for r in rel_rows
        ]

        return columns, relationships

    # ------------------------------------------------------------------
    # Metadata embedding preparation (called during ingestion)
    # ------------------------------------------------------------------

    async def prepare_embeddings(
        self,
        org_id: UUID,
        db: AsyncSession,
    ) -> dict[str, int]:
        """
        Generate and upsert embeddings for all tables and columns of an org.
        Called after metadata ingestion completes.

        Returns:
            {"tables_embedded": N, "columns_embedded": M}
        """
        if not self.vector_store:
            logger.info("No vector store configured — skipping embedding preparation.")
            return {"tables_embedded": 0, "columns_embedded": 0}

        from sqlalchemy import text

        # Load tables
        t_rows = await db.execute(
            text(
                "SELECT id, table_name, description FROM tables_metadata "
                "WHERE org_id = :org_id"
            ),
            {"org_id": str(org_id)},
        )
        tables_embedded = 0
        for row in t_rows:
            text_repr = f"Table: {row.table_name}. {row.description or ''}"
            embedding = await self.llm_client.embed(text_repr)
            await self.vector_store.upsert(
                collection=f"org_{org_id}_tables",
                doc_id=str(row.id),
                vector=embedding,
                payload={"table_name": row.table_name},
            )
            tables_embedded += 1

        # Load columns + semantics
        c_rows = await db.execute(
            text(
                """
                SELECT cm.id, cm.column_name, cm.data_type,
                       tm.table_name,
                       COALESCE(cs.semantic_type,'unknown') as semantic_type,
                       cs.description
                FROM columns_metadata cm
                JOIN tables_metadata tm ON cm.table_id = tm.id
                LEFT JOIN column_semantics cs ON cs.column_id = cm.id
                WHERE tm.org_id = :org_id
                """
            ),
            {"org_id": str(org_id)},
        )
        columns_embedded = 0
        for row in c_rows:
            text_repr = (
                f"Column: {row.table_name}.{row.column_name} "
                f"({row.data_type}, {row.semantic_type}). "
                f"{row.description or ''}"
            )
            embedding = await self.llm_client.embed(text_repr)
            await self.vector_store.upsert(
                collection=f"org_{org_id}_columns",
                doc_id=str(row.id),
                vector=embedding,
                payload={
                    "column_id": f"{row.table_name}.{row.column_name}",
                    "table_name": row.table_name,
                },
            )
            columns_embedded += 1

        logger.info(
            "Embedding preparation complete for org %s: %d tables, %d columns.",
            org_id,
            tables_embedded,
            columns_embedded,
        )
        return {"tables_embedded": tables_embedded, "columns_embedded": columns_embedded}
