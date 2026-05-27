"""FastAPI dependencies: auth context, org isolation, RBAC."""

from __future__ import annotations

import uuid
from typing import Annotated, Optional

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.security import safe_decode_token
from app.models.organization import Organization
from app.models.user import OrgMembership, User
from app.services import rbac_service

security = HTTPBearer(auto_error=False)


class RequestContext:
    """Populated per request after JWT + org validation."""

    def __init__(
        self,
        user: User,
        membership: OrgMembership,
        organization: Organization,
        permissions: list[str],
    ) -> None:
        self.user = user
        self.membership = membership
        self.organization = organization
        self.permissions = permissions
        self.user_id = user.id
        self.org_internal_id = organization.id
        self.org_public_id = organization.org_id
        self.role_slug = membership.role.slug


async def get_token_payload(
    creds: Annotated[Optional[HTTPAuthorizationCredentials], Depends(security)],
) -> dict:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    payload = safe_decode_token(creds.credentials)
    if not payload or payload.get("typ") == "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")
    return payload


async def get_current_user(
    payload: Annotated[dict, Depends(get_token_payload)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    try:
        uid = int(payload["sub"])
    except (KeyError, ValueError) as e:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject") from e
    user = await db.scalar(select(User).where(User.id == uid))
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or missing")
    return user


def _parse_org_uuid(x_org_id: Optional[str]) -> uuid.UUID:
    if not x_org_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="X-Org-Id header required")
    try:
        return uuid.UUID(x_org_id.strip())
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid X-Org-Id") from e


async def get_request_context(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    x_org_id: Annotated[Optional[str], Header(alias="X-Org-Id")] = None,
) -> RequestContext:
    """
    Enforce org isolation: user must be member of org from `X-Org-Id` (public UUID).
    """
    org_uuid = _parse_org_uuid(x_org_id)
    org = await db.scalar(select(Organization).where(Organization.org_id == org_uuid))
    if not org:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")

    membership = await db.scalar(
        select(OrgMembership)
        .where(OrgMembership.user_id == user.id, OrgMembership.org_id == org.id)
        .options(selectinload(OrgMembership.role)),
    )
    if not membership:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not a member of this organization")

    await rbac_service.ensure_rbac_seed(db)
    perms = await rbac_service.list_permissions_for_role(db, membership.role_id)
    return RequestContext(user=user, membership=membership, organization=org, permissions=perms)


def require_permission(permission: str):
    async def _dep(ctx: Annotated[RequestContext, Depends(get_request_context)]) -> RequestContext:
        if permission not in set(ctx.permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing permission: {permission}",
            )
        return ctx

    return _dep


def require_role(*allowed: str):
    allowed_l = {a.lower() for a in allowed}

    async def _dep(ctx: Annotated[RequestContext, Depends(get_request_context)]) -> RequestContext:
        if ctx.role_slug.lower() not in allowed_l:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient role")
        return ctx

    return _dep
