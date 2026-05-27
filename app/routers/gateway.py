"""
API gateway introspection: confirms JWT, org isolation, RBAC claims attached to request.

Downstream agent services should call this pattern (or shared `deps`) — never trust client-supplied org_id alone.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.deps import RequestContext, get_request_context

router = APIRouter(prefix="/gateway", tags=["gateway"])


@router.get("/context")
async def gateway_context(ctx: Annotated[RequestContext, Depends(get_request_context)]):
    """Echo resolved identity for debugging clients and BFF layers."""
    return {
        "user_id": ctx.user_id,
        "email": ctx.user.email,
        "org_public_id": str(ctx.org_public_id),
        "org_internal_id": ctx.org_internal_id,
        "role": ctx.role_slug,
        "permissions": ctx.permissions,
    }
