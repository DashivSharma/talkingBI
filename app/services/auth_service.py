"""Authentication: passwords, JWT issuance, refresh token lifecycle."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token_jti,
    hash_password,
    verify_password,
)
from app.models.organization import Organization, Workspace
from app.models.user import OrgMembership, RefreshToken, User
from app.services import rbac_service

settings = get_settings()


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def authenticate_user(session: AsyncSession, email: str, password: str) -> User | None:
    user = await session.scalar(select(User).where(User.email == email.lower()))
    if not user or not user.is_active:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


async def issue_token_pair(
    session: AsyncSession,
    user: User,
    *,
    membership: OrgMembership | None,
    user_agent: str | None = None,
    ip: str | None = None,
) -> tuple[str, str, int]:
    """
    Create access JWT + opaque refresh token.

    Access token carries **only user identity** (`sub`, `email`). Org, role, and permissions are
    always resolved server-side via `X-Org-Id` + `org_memberships` so multi-org users are safe
    and tokens cannot be replayed across tenants.
    """
    await rbac_service.ensure_rbac_seed(session)

    sub = {
        "sub": str(user.id),
        "email": user.email,
        "typ": "access",
    }
    access = create_access_token(sub)
    raw_refresh = create_refresh_token_jti()
    exp = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    rt = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(raw_refresh),
        expires_at=exp,
        user_agent=user_agent,
        ip_address=ip,
    )
    session.add(rt)
    await session.flush()
    return access, raw_refresh, settings.access_token_expire_minutes * 60


async def refresh_session(
    session: AsyncSession,
    raw_refresh: str,
    *,
    user_agent: str | None = None,
    ip: str | None = None,
) -> tuple[str, str, int] | None:
    """Rotate refresh token; return new pair or None if invalid."""
    h = hash_refresh_token(raw_refresh)
    rt = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == h))
    if not rt or rt.revoked_at is not None:
        return None
    if rt.expires_at < datetime.now(timezone.utc):
        return None

    user = await session.get(
        User,
        rt.user_id,
        options=[selectinload(User.memberships).selectinload(OrgMembership.role)],
    )
    if not user or not user.is_active:
        return None

    # Revoke old
    rt.revoked_at = datetime.now(timezone.utc)

    membership = user.memberships[0] if user.memberships else None
    return await issue_token_pair(session, user, membership=membership, user_agent=user_agent, ip=ip)


async def revoke_refresh_token(session: AsyncSession, raw_refresh: str) -> bool:
    h = hash_refresh_token(raw_refresh)
    rt = await session.scalar(select(RefreshToken).where(RefreshToken.token_hash == h))
    if not rt:
        return False
    rt.revoked_at = datetime.now(timezone.utc)
    return True


async def get_user_with_membership(session: AsyncSession, user_id: int) -> tuple[User, OrgMembership | None]:
    user = await session.scalar(
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.memberships).selectinload(OrgMembership.role)),
    )
    if not user:
        raise ValueError("User not found")
    mem = user.memberships[0] if user.memberships else None
    return user, mem


async def create_user_with_password(
    session: AsyncSession,
    email: str,
    password: str,
    full_name: Optional[str],
) -> User:
    # bcrypt hard limit is 72 bytes — truncate before hashing
    password = password[:72]
    user = User(
        email=email.lower(),
        hashed_password=hash_password(password),
        full_name=full_name,
    )
    session.add(user)
    await session.flush()
    return user

async def ensure_default_workspace(session: AsyncSession, org: Organization) -> Workspace:
    ws = await session.scalar(select(Workspace).where(Workspace.org_id == org.id))
    if ws:
        return ws
    ws = Workspace(org_id=org.id, name="default")
    session.add(ws)
    await session.flush()
    return ws
