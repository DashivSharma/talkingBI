"""
app/ai/prompt_builder.py

Prompt Builder — constructs structured, metadata-grounded prompts for each
agent in the Talking BI pipeline.

Injects:
- Organization context (name, timezone, active tables)
- Column semantics (metric / dimension / time_dimension / identifier)
- Relationship graph (FK edges between tables)
- RBAC permissions (what the user is allowed to query)
- Conversation memory (prior queries, prior SQL, prior insights)
- Current question

Follows a structured prompt template strategy so every agent receives
a consistent, traceable context block.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Optional
from uuid import UUID

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data transfer objects used by the builder
# ---------------------------------------------------------------------------


@dataclass
class ColumnContext:
    column_name: str
    table_name: str
    data_type: str
    semantic_type: str          # metric | dimension | identifier | time_dimension
    description: Optional[str]


@dataclass
class RelationshipContext:
    from_table: str
    from_column: str
    to_table: str
    to_column: str
    relationship_type: str      # one_to_many | many_to_one | many_to_many


@dataclass
class MemoryContext:
    """Prior conversation state injected from MemoryService."""
    last_query: Optional[str] = None
    last_sql: Optional[str] = None
    last_insight_summary: Optional[str] = None
    conversation_history: list[dict] = field(default_factory=list)  # [{role, content}]


@dataclass
class PromptContext:
    """
    Fully assembled context object passed to PromptBuilder.build_*.
    All fields are optional — builder gracefully degrades if absent.
    """
    org_name: str = ""
    org_id: Optional[UUID] = None
    user_id: Optional[UUID] = None
    user_role: str = ""
    permissions: list[str] = field(default_factory=list)

    # Schema metadata
    tables: list[str] = field(default_factory=list)
    columns: list[ColumnContext] = field(default_factory=list)
    relationships: list[RelationshipContext] = field(default_factory=list)

    # Conversation memory
    memory: Optional[MemoryContext] = None

    # Current question
    question: str = ""

    # Data source dialect for SQL generation hints
    dialect: str = "postgresql"


# ---------------------------------------------------------------------------
# Core builder
# ---------------------------------------------------------------------------


class PromptBuilder:
    """
    Constructs LLM prompt messages for each agent stage.

    Design decisions:
    - All prompt construction is deterministic and unit-testable.
    - Context blocks are clearly delimited with XML-style tags so the LLM
      can reliably parse sections.
    - Permission and memory injection are additive — neither will break an
      agent if absent.
    """

    # Maximum characters for any single context block to avoid token overflow
    MAX_SCHEMA_CHARS = 6000
    MAX_MEMORY_CHARS = 2000

    def build_sql_generation_prompt(self, ctx: PromptContext) -> tuple[str, list[dict]]:
        """
        Build system + messages for SQL generation.

        Returns:
            (system_prompt, messages) tuple for LLMClient.complete()
        """
        system = self._sql_generation_system(ctx)
        user_content = self._question_block(ctx)
        messages = [{"role": "user", "content": user_content}]

        # Inject conversation memory as prior assistant turn context
        if ctx.memory and ctx.memory.conversation_history:
            messages = self._inject_history(ctx.memory.conversation_history) + messages

        return system, messages

    def build_intent_prompt(self, ctx: PromptContext) -> tuple[str, list[dict]]:
        """Build system + messages for intent classification."""
        system = (
            "You are an intent classifier for a business intelligence platform. "
            "Classify the user question into one of: "
            "[sql_query, insight, trend, root_cause, comparison, visualization, unknown]. "
            "Respond ONLY with a JSON object: "
            '{\"intent\": \"<type>\", \"confidence\": <0.0-1.0>, \"reason\": \"<short explanation>\"}'
        )
        user_content = (
            f"{self._org_block(ctx)}\n\n"
            f"{self._question_block(ctx)}\n\n"
            f"{self._memory_block(ctx)}"
        )
        return system, [{"role": "user", "content": user_content}]

    def build_insight_prompt(
        self,
        ctx: PromptContext,
        sql_results: list[dict],
        sql_used: str,
    ) -> tuple[str, list[dict]]:
        """Build prompt for insight extraction from SQL results."""
        system = (
            "You are a senior data analyst for a business intelligence platform. "
            "Given query results, extract structured business insights. "
            "Respond ONLY with JSON: "
            '{\"insights\": [{\"type\": \"trend|comparison|top_contributor|anomaly\", '
            '\"title\": \"...\", \"description\": \"...\", \"confidence\": 0.0-1.0}]}'
        )
        results_snippet = json.dumps(sql_results[:50], default=str)  # limit rows
        user_content = (
            f"{self._org_block(ctx)}\n\n"
            f"SQL Executed:\n```sql\n{sql_used}\n```\n\n"
            f"Results (first 50 rows):\n```json\n{results_snippet}\n```\n\n"
            f"Question: {ctx.question}\n\n"
            f"{self._memory_block(ctx)}"
        )
        return system, [{"role": "user", "content": user_content}]

    def build_reasoning_prompt(
        self,
        ctx: PromptContext,
        insights_summary: str,
    ) -> tuple[str, list[dict]]:
        """Build prompt for reasoning / 'why' explanation."""
        system = (
            "You are a business analyst who explains data trends in plain language. "
            "Given BI insights, provide a concise 'why this happened' narrative. "
            "Be specific, reference data points, and avoid jargon. "
            "Respond in 2-4 sentences."
        )
        user_content = (
            f"{self._org_block(ctx)}\n\n"
            f"Insights:\n{insights_summary}\n\n"
            f"Original question: {ctx.question}"
        )
        return system, [{"role": "user", "content": user_content}]

    def build_recommendation_prompt(
        self,
        ctx: PromptContext,
        reasoning: str,
    ) -> tuple[str, list[dict]]:
        """Build prompt for business action recommendations."""
        system = (
            "You are a strategic business advisor analyzing BI data. "
            "Given data insights and reasoning, suggest 2-3 concrete business actions. "
            "Respond ONLY with JSON: "
            '{\"recommendations\": [{\"action\": \"...\", \"priority\": \"high|medium|low\", '
            '\"rationale\": \"...\"}]}'
        )
        user_content = (
            f"{self._org_block(ctx)}\n\n"
            f"Reasoning:\n{reasoning}\n\n"
            f"Original question: {ctx.question}"
        )
        return system, [{"role": "user", "content": user_content}]

    def build_response_prompt(
        self,
        ctx: PromptContext,
        structured_outputs: dict,
    ) -> tuple[str, list[dict]]:
        """Build final response composition prompt."""
        system = (
            "You are a conversational BI assistant. "
            "Compose a clear, friendly, professional answer from the structured data provided. "
            "Highlight the most important insight first. "
            "Keep the response under 200 words. Use bullet points sparingly."
        )
        user_content = (
            f"Question: {ctx.question}\n\n"
            f"Role: {ctx.user_role} at {ctx.org_name}\n\n"
            f"Structured BI Output:\n```json\n"
            f"{json.dumps(structured_outputs, default=str, indent=2)}\n```"
        )
        return system, [{"role": "user", "content": user_content}]

    # ------------------------------------------------------------------
    # Private block builders
    # ------------------------------------------------------------------

    def _sql_generation_system(self, ctx: PromptContext) -> str:
        """Construct the full system prompt for SQL generation."""
        blocks = [
            "You are an expert SQL engineer for a multi-tenant BI platform.",
            f"Target database dialect: {ctx.dialect}.",
            "Generate a single, safe SELECT statement that answers the user's question.",
            "RULES:",
            "- Output ONLY valid SQL. No explanation, no markdown fences.",
            "- Use only the tables and columns listed in <schema>.",
            "- Never use DROP, DELETE, UPDATE, INSERT, TRUNCATE, or DDL.",
            "- Always include a LIMIT clause (maximum 1000 rows).",
            "- Prefer exact column names from the schema.",
            "",
            self._org_block(ctx),
            "",
            self._schema_block(ctx),
            "",
            self._permissions_block(ctx),
            "",
            self._memory_block(ctx),
        ]
        return "\n".join(blocks)

    def _org_block(self, ctx: PromptContext) -> str:
        return (
            f"<org>\n"
            f"Organization: {ctx.org_name}\n"
            f"User role: {ctx.user_role}\n"
            f"</org>"
        )

    def _schema_block(self, ctx: PromptContext) -> str:
        """Serialize metadata into a concise schema block."""
        lines = ["<schema>"]

        # Group columns by table
        table_cols: dict[str, list[ColumnContext]] = {}
        for col in ctx.columns:
            table_cols.setdefault(col.table_name, []).append(col)

        for table_name in ctx.tables:
            lines.append(f"\nTABLE: {table_name}")
            for col in table_cols.get(table_name, []):
                desc = f" — {col.description}" if col.description else ""
                lines.append(
                    f"  {col.column_name} ({col.data_type}, {col.semantic_type}){desc}"
                )

        if ctx.relationships:
            lines.append("\nRELATIONSHIPS (foreign keys):")
            for rel in ctx.relationships:
                lines.append(
                    f"  {rel.from_table}.{rel.from_column} → "
                    f"{rel.to_table}.{rel.to_column} [{rel.relationship_type}]"
                )

        lines.append("</schema>")
        block = "\n".join(lines)

        # Truncate to avoid token overflow
        if len(block) > self.MAX_SCHEMA_CHARS:
            block = block[: self.MAX_SCHEMA_CHARS] + "\n... (schema truncated)"

        return block

    def _permissions_block(self, ctx: PromptContext) -> str:
        perms = ", ".join(ctx.permissions) if ctx.permissions else "view_data"
        return (
            f"<permissions>\n"
            f"User permissions: {perms}\n"
            f"Only generate queries the user is authorized to run.\n"
            f"</permissions>"
        )

    def _memory_block(self, ctx: PromptContext) -> str:
        """Inject prior conversation context for follow-up query support."""
        if not ctx.memory:
            return ""

        mem = ctx.memory
        lines = ["<memory>"]

        if mem.last_query:
            lines.append(f"Previous question: {mem.last_query}")
        if mem.last_sql:
            lines.append(f"Previous SQL:\n{mem.last_sql}")
        if mem.last_insight_summary:
            lines.append(f"Previous insight: {mem.last_insight_summary}")

        lines.append("</memory>")
        block = "\n".join(lines)

        if len(block) > self.MAX_MEMORY_CHARS:
            block = block[: self.MAX_MEMORY_CHARS] + "\n... (memory truncated)"

        return block

    def _question_block(self, ctx: PromptContext) -> str:
        return f"Question: {ctx.question}"

    def _inject_history(
        self, history: list[dict]
    ) -> list[dict]:
        """Convert stored conversation history to message format, capped at 6 turns."""
        return history[-6:]  # Keep last 3 pairs to avoid context overflow
