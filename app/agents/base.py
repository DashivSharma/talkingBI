"""Common agent interface types.

Agents are pure application-layer components: they should not depend on FastAPI
directly and should operate on explicit Pydantic models.
"""

from __future__ import annotations

from typing import Protocol

from fastapi import Request

from app.core.deps import RequestContext


class AgentContext:
    """Runtime context passed through the agent pipeline."""

    def __init__(self, *, request: Request, req_ctx: RequestContext) -> None:
        self.request = request
        self.req_ctx = req_ctx


class Agent(Protocol):
    """Agent interface."""

    async def run(self, inp):  # pragma: no cover (protocol)
        ...

