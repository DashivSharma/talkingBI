"""Company onboarding: organization creation, admin bootstrap, employee invites."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.organization import Organization, Workspace
from app.models.roles import Role
from app.models.user import EmployeeInvite, OrgMembership, User
from app.schemas.company import CompanyRegisterRequest
from app.services import auth_service, rbac_service


def _hash_invite_token(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def register_company(session: AsyncSession, payload: CompanyRegisterRequest) -> tuple[Organization, Workspace, User]:
    """
    Full company registration:
    organization → admin user → membership (ADMIN) → default workspace.
    """
    await rbac_service.ensure_rbac_seed(session)

    existing_org = await session.scalar(select(Organization).where(Organization.slug == payload.company_slug))
    if existing_org:
        raise ValueError("Company slug already registered")

    existing_user = await session.scalar(select(User).where(User.email == payload.admin_email.lower()))
    if existing_user:
        raise ValueError("Admin email already has an account")

    admin_role = await rbac_service.get_role_by_slug(session, "admin")
    if not admin_role:
        raise RuntimeError("ADMIN role missing — run RBAC seed")

    org = Organization(
        name=payload.company_name,
        slug=payload.company_slug,
        onboarding_status="pending_connection",
    )
    session.add(org)
    await session.flush()

    user = await auth_service.create_user_with_password(
        session,
        payload.admin_email,
        payload.admin_password,
        payload.admin_full_name,
    )

    mem = OrgMembership(user_id=user.id, org_id=org.id, role_id=admin_role.id)
    session.add(mem)

    ws = Workspace(org_id=org.id, name="default")
    session.add(ws)
    await session.flush()

    return org, ws, user


async def create_employee_invite(
    session: AsyncSession,
    *,
    org_id: int,
    email: str,
    role_slug: str,
    created_by_user_id: int,
    ttl_hours: int = 72,
) -> str:
    """Return raw invite token (show once to admin / email body)."""
    await rbac_service.ensure_rbac_seed(session)
    role = await rbac_service.get_role_by_slug(session, role_slug.lower())
    if not role:
        raise ValueError("Unknown role slug")
    if role.slug == "admin":
        raise ValueError("Cannot invite ADMIN via self-service token")

    raw = secrets.token_urlsafe(32)
    invite = EmployeeInvite(
        org_id=org_id,
        email=email.lower(),
        role_id=role.id,
        token_hash=_hash_invite_token(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=ttl_hours),
        created_by_user_id=created_by_user_id,
    )
    session.add(invite)
    await session.flush()
    return raw


async def accept_employee_invite(
    session: AsyncSession,
    *,
    raw_token: str,
    password: str,
    full_name: Optional[str],
) -> User:
    """Validate token, create user, membership, mark invite used."""
    await rbac_service.ensure_rbac_seed(session)
    h = _hash_invite_token(raw_token)
    invite = await session.scalar(select(EmployeeInvite).where(EmployeeInvite.token_hash == h))
    if not invite or invite.used_at is not None:
        raise ValueError("Invalid or already used invite")
    if invite.expires_at < datetime.now(timezone.utc):
        raise ValueError("Invite expired")

    existing = await session.scalar(select(User).where(User.email == invite.email))
    if existing:
        raise ValueError("User already exists for this email")

    user = await auth_service.create_user_with_password(session, invite.email, password, full_name)
    mem = OrgMembership(user_id=user.id, org_id=invite.org_id, role_id=invite.role_id)
    session.add(mem)
    invite.used_at = datetime.now(timezone.utc)
    await session.flush()
    return user


async def load_membership_for_org(session: AsyncSession, user_id: int, org_internal_id: int) -> OrgMembership | None:
    return await session.scalar(
        select(OrgMembership)
        .where(OrgMembership.user_id == user_id, OrgMembership.org_id == org_internal_id)
        .options(selectinload(OrgMembership.role)),
    )
