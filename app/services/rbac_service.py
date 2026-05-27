"""
RBAC seeding and permission resolution.

Roles: ADMIN, ANALYST, VIEWER
Permissions: manage_users, connect_data, query_data, view_data, manage_workspace
"""

from __future__ import annotations

from typing import Iterable

from sqlalchemy import insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.roles import Permission, Role, role_permissions

ROLE_DEFS: list[tuple[str, str, list[str]]] = [
    (
        "ADMIN",
        "admin",
        [
            "manage_users",
            "connect_data",
            "query_data",
            "view_data",
            "manage_workspace",
        ],
    ),
    (
        "ANALYST",
        "analyst",
        ["query_data", "view_data", "connect_data"],
    ),
    (
        "VIEWER",
        "viewer",
        ["view_data", "query_data"],
    ),
]

PERMISSION_SLUGS = [
    "manage_users",
    "connect_data",
    "query_data",
    "view_data",
    "manage_workspace",
]


async def ensure_rbac_seed(session: AsyncSession) -> None:
    """Idempotent: create roles, permissions, and role_permission mappings."""
    # Permissions
    perm_map: dict[str, Permission] = {}
    for slug in PERMISSION_SLUGS:
        existing = await session.scalar(select(Permission).where(Permission.slug == slug))
        if existing:
            perm_map[slug] = existing
        else:
            p = Permission(name=slug.replace("_", " ").title(), slug=slug)
            session.add(p)
            await session.flush()
            perm_map[slug] = p

    # Roles + links
    for name, slug, p_slugs in ROLE_DEFS:
        role = await session.scalar(select(Role).where(Role.slug == slug))
        if not role:
            role = Role(name=name, slug=slug)
            session.add(role)
            await session.flush()

        current = await session.execute(
            select(Permission.slug)
            .join(role_permissions, Permission.id == role_permissions.c.permission_id)
            .where(role_permissions.c.role_id == role.id),
        )
        have = {r[0] for r in current.all()}
        for ps in p_slugs:
            if ps not in have:
                await session.execute(
                    insert(role_permissions).values(
                        role_id=role.id,
                        permission_id=perm_map[ps].id,
                    ),
                )


async def get_role_by_slug(session: AsyncSession, slug: str) -> Role | None:
    return await session.scalar(select(Role).where(Role.slug == slug))


async def list_permissions_for_role(session: AsyncSession, role_id: int) -> list[str]:
    rows = await session.execute(
        select(Permission.slug)
        .join(role_permissions, Permission.id == role_permissions.c.permission_id)
        .where(role_permissions.c.role_id == role_id),
    )
    return [r[0] for r in rows.all()]


def permission_allowed(user_permissions: Iterable[str], required: str) -> bool:
    return required in set(user_permissions)
