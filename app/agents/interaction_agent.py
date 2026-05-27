"""Interaction agent: cleans query and attaches request context."""

from __future__ import annotations

import re
import logging

from app.agents.pipeline_models import AskRequest, CleanQueryOut
from app.ai.llm_client import LLMClient
from app.core.ai_config import get_ai_config

logger = logging.getLogger(__name__)


def _clean_query_text(q: str) -> str:
    # Normalize whitespace and strip obvious noise.
    q = q.strip()
    q = re.sub(r"\s+", " ", q)
    # Remove leading chatty prefixes.
    q = re.sub(r"^(please\s+|can you\s+|could you\s+|i want to\s+)", "", q, flags=re.I)
    return q.strip()


class InteractionAgent:
    def __init__(self) -> None:
        self.llm = LLMClient(config=get_ai_config())

    async def run(self, inp: AskRequest, *, attachment) -> CleanQueryOut:
        cleaned = _clean_query_text(inp.query)

        # Contextual rewriting for short/ambiguous follow-up queries
        if getattr(inp, "history", None) and len(inp.history) > 0 and len(cleaned.split()) < 8:
            logger.info("Rewriting short query using conversation history.")
            history_text = "\n".join([f"{msg.get('role', 'unknown')}: {msg.get('content', '')}" for msg in inp.history])
            
            system_prompt = (
                "You are an AI assistant that rewrites a user's follow-up question so that it becomes "
                "a completely standalone, explicit data-retrieval query.\n"
                "RULES:\n"
                "1. If the current query refers to 'it', 'them', 'the rest', etc., replace "
                "them with the exact data subjects (e.g. 'payment modes', 'products', 'categories') from the history.\n"
                "2. Explicitly state what metrics (counts, percentages, sums) need to be retrieved based on the history.\n"
                "3. DO NOT ANSWER the question. ONLY output the rewritten standalone query for the database.\n"
            )
            
            user_message = (
                f"Conversation History:\n{history_text}\n\n"
                f"Current Follow-up: {cleaned}\n\n"
                "Rewritten Standalone Query:"
            )
            
            try:
                response = await self.llm.complete(
                    messages=[{"role": "user", "content": user_message}],
                    system_prompt=system_prompt,
                    temperature=0.1,
                    max_tokens=100,
                )
                if response.content.strip():
                    cleaned = response.content.strip()
                    logger.info("Rewritten query: %s", cleaned)
            except Exception as e:
                logger.warning("Query rewrite failed, falling back to original query: %s", e)

        return CleanQueryOut(cleaned_query=cleaned)

