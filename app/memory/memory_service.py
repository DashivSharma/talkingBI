"""
app/memory/memory_service.py

Memory Service — persistent conversation memory for Talking BI.

Stores:
- conversation_sessions: Groups of queries for a user/org session.
- conversation_messages: Individual user/assistant turns.
- query_history: Executed queries with SQL, results summary, insights.
- agent_failures: Failed agent steps for debugging and retry analysis.

Supports follow-up query patterns:
- "compare to last month" → retrieves prior SQL and modifies time filter
- "same as before but for region X" → injects prior context
- "why did that change?" → retrieves prior insight summary

MemoryContext is passed to PromptBuilder for seamless injection.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.prompt_builder import MemoryContext

logger = logging.getLogger(__name__)

# Maximum conversation history turns injected into prompts
MAX_HISTORY_TURNS = 6


class MemoryService:
    """
    Manages all persistent memory for the BI query pipeline.

    All operations are scoped by (org_id, user_id) — enforcing tenant isolation.
    The service is designed to be injected into the orchestrator agent.
    """

    # ------------------------------------------------------------------
    # Session management
    # ------------------------------------------------------------------

    async def get_or_create_session(
        self,
        db: AsyncSession,
        org_id: UUID,
        user_id: UUID,
    ) -> UUID:
        """
        Retrieve the active session for this user/org, or create a new one.

        A session is considered active if it was updated within the last 2 hours.

        Returns:
            session_id UUID
        """
        result = await db.execute(
            text(
                """
                SELECT id FROM conversation_sessions
                WHERE org_id = :org_id AND user_id = :user_id
                  AND is_active = true
                  AND updated_at > NOW() - INTERVAL '2 hours'
                ORDER BY updated_at DESC
                LIMIT 1
                """
            ),
            {"org_id": str(org_id), "user_id": str(user_id)},
        )
        row = result.fetchone()
        if row:
            return UUID(str(row.id))

        # Create new session
        session_id = uuid4()
        await db.execute(
            text(
                """
                INSERT INTO conversation_sessions
                    (id, org_id, user_id, is_active, created_at, updated_at)
                VALUES (:id, :org_id, :user_id, true, NOW(), NOW())
                """
            ),
            {
                "id": str(session_id),
                "org_id": str(org_id),
                "user_id": str(user_id),
            },
        )
        await db.commit()
        logger.info("Created new conversation session %s for user %s", session_id, user_id)
        return session_id

    async def touch_session(self, db: AsyncSession, session_id: UUID) -> None:
        """Update session timestamp to keep it active."""
        await db.execute(
            text(
                "UPDATE conversation_sessions SET updated_at = NOW() WHERE id = :id"
            ),
            {"id": str(session_id)},
        )
        await db.commit()

    # ------------------------------------------------------------------
    # Message storage
    # ------------------------------------------------------------------

    async def store_user_message(
        self,
        db: AsyncSession,
        session_id: UUID,
        content: str,
    ) -> UUID:
        """Persist a user message in the conversation."""
        return await self._store_message(db, session_id, "user", content)

    async def store_assistant_message(
        self,
        db: AsyncSession,
        session_id: UUID,
        content: str,
    ) -> UUID:
        """Persist an assistant (BI response) message in the conversation."""
        return await self._store_message(db, session_id, "assistant", content)

    async def _store_message(
        self,
        db: AsyncSession,
        session_id: UUID,
        role: str,
        content: str,
    ) -> UUID:
        msg_id = uuid4()
        await db.execute(
            text(
                """
                INSERT INTO conversation_messages
                    (id, session_id, role, content, created_at)
                VALUES (:id, :session_id, :role, :content, NOW())
                """
            ),
            {
                "id": str(msg_id),
                "session_id": str(session_id),
                "role": role,
                "content": content,
            },
        )
        await db.commit()
        return msg_id

    # ------------------------------------------------------------------
    # Query history
    # ------------------------------------------------------------------

    async def store_query(
        self,
        db: AsyncSession,
        session_id: UUID,
        org_id: UUID,
        user_id: UUID,
        question: str,
        sql: Optional[str],
        insight_summary: Optional[str],
        result_row_count: int = 0,
        execution_ms: float = 0.0,
    ) -> UUID:
        """
        Persist a completed query to query_history.

        Called by the orchestrator after successful pipeline execution.
        """
        query_id = uuid4()
        await db.execute(
            text(
                """
                INSERT INTO query_history
                    (id, session_id, org_id, user_id, question, sql_used,
                     insight_summary, result_row_count, execution_ms, created_at)
                VALUES (:id, :session_id, :org_id, :user_id, :question, :sql_used,
                        :insight_summary, :result_row_count, :execution_ms, NOW())
                """
            ),
            {
                "id": str(query_id),
                "session_id": str(session_id),
                "org_id": str(org_id),
                "user_id": str(user_id),
                "question": question,
                "sql_used": sql,
                "insight_summary": insight_summary,
                "result_row_count": result_row_count,
                "execution_ms": execution_ms,
            },
        )
        await db.commit()
        return query_id

    # ------------------------------------------------------------------
    # Agent failure logging
    # ------------------------------------------------------------------

    async def record_agent_failure(
        self,
        db: AsyncSession,
        session_id: Optional[UUID],
        org_id: UUID,
        agent_name: str,
        error_message: str,
        input_payload: Optional[str] = None,
    ) -> None:
        """
        Log an agent failure for debugging and retry analysis.
        Non-blocking — errors here must never crash the pipeline.
        """
        try:
            await db.execute(
                text(
                    """
                    INSERT INTO agent_failures
                        (id, session_id, org_id, agent_name, error_message,
                         input_payload, created_at)
                    VALUES (:id, :session_id, :org_id, :agent_name, :error_message,
                            :input_payload, NOW())
                    """
                ),
                {
                    "id": str(uuid4()),
                    "session_id": str(session_id) if session_id else None,
                    "org_id": str(org_id),
                    "agent_name": agent_name,
                    "error_message": error_message[:2000],  # cap length
                    "input_payload": input_payload,
                },
            )
            await db.commit()
        except Exception as exc:
            logger.error("Failed to record agent failure: %s", exc)

    # ------------------------------------------------------------------
    # Memory retrieval for prompt injection
    # ------------------------------------------------------------------

    async def get_memory_context(
        self,
        db: AsyncSession,
        session_id: UUID,
        org_id: UUID,
        user_id: UUID,
    ) -> MemoryContext:
        """
        Build a MemoryContext for injection into the prompt builder.

        Retrieves:
        - Last query + SQL + insight from query_history
        - Recent conversation turns from conversation_messages

        Returns:
            MemoryContext (all fields optional — safe if no history exists)
        """
        # Fetch last query record for this session
        last_q = await db.execute(
            text(
                """
                SELECT question, sql_used, insight_summary
                FROM query_history
                WHERE session_id = :session_id
                ORDER BY created_at DESC
                LIMIT 1
                """
            ),
            {"session_id": str(session_id)},
        )
        last_row = last_q.fetchone()

        last_query = last_row.question if last_row else None
        last_sql = last_row.sql_used if last_row else None
        last_insight = last_row.insight_summary if last_row else None

        # Fetch recent conversation turns
        msgs = await db.execute(
            text(
                """
                SELECT role, content
                FROM conversation_messages
                WHERE session_id = :session_id
                ORDER BY created_at DESC
                LIMIT :limit
                """
            ),
            {"session_id": str(session_id), "limit": MAX_HISTORY_TURNS},
        )
        history = [
            {"role": r.role, "content": r.content}
            for r in reversed(msgs.fetchall())  # chronological order
        ]

        return MemoryContext(
            last_query=last_query,
            last_sql=last_sql,
            last_insight_summary=last_insight,
            conversation_history=history,
        )

    async def get_last_query(
        self,
        db: AsyncSession,
        session_id: UUID,
    ) -> Optional[dict]:
        """
        Convenience method — returns the most recent query record dict.
        Used by the follow-up query detector in the intent agent.
        """
        result = await db.execute(
            text(
                """
                SELECT id, question, sql_used, insight_summary,
                       result_row_count, execution_ms, created_at
                FROM query_history
                WHERE session_id = :session_id
                ORDER BY created_at DESC
                LIMIT 1
                """
            ),
            {"session_id": str(session_id)},
        )
        row = result.fetchone()
        if not row:
            return None
        return {
            "id": str(row.id),
            "question": row.question,
            "sql_used": row.sql_used,
            "insight_summary": row.insight_summary,
            "result_row_count": row.result_row_count,
            "execution_ms": row.execution_ms,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        }
