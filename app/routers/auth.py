"""Authentication endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.models.user import OrgMembership, User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenPair
from app.services import auth_service, rbac_service

router = APIRouter(prefix="/auth", tags=["auth"])


class MeResponse(BaseModel):
    user_id: int
    email: str
    full_name: str | None
    memberships: list[dict]


@router.post("/login", response_model=TokenPair)
async def login(
    body: LoginRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    user = await auth_service.authenticate_user(db, body.email, body.password)
    if not user:
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    await rbac_service.ensure_rbac_seed(db)
    mem = await db.scalar(
        select(OrgMembership)
        .where(OrgMembership.user_id == user.id)
        .options(selectinload(OrgMembership.role)),
    )
    access, refresh, exp_sec = await auth_service.issue_token_pair(
        db,
        user,
        membership=mem,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )
    return TokenPair(access_token=access, refresh_token=refresh, expires_in=exp_sec)


@router.post("/refresh", response_model=TokenPair)
async def refresh(
    body: RefreshRequest,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    pair = await auth_service.refresh_session(
        db,
        body.refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip=request.client.host if request.client else None,
    )
    if not pair:
        from fastapi import HTTPException, status

        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    access, refresh_tok, exp_sec = pair
    return TokenPair(access_token=access, refresh_token=refresh_tok, expires_in=exp_sec)


@router.post("/logout")
async def logout(body: RefreshRequest, db: Annotated[AsyncSession, Depends(get_db)]):
    ok = await auth_service.revoke_refresh_token(db, body.refresh_token)
    return {"revoked": ok}


@router.get("/me", response_model=MeResponse)
async def me(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    await rbac_service.ensure_rbac_seed(db)
    rows = await db.scalars(
        select(OrgMembership)
        .where(OrgMembership.user_id == user.id)
        .options(selectinload(OrgMembership.role), selectinload(OrgMembership.organization)),
    )
    mems = []
    for m in rows.all():
        org = m.organization
        mems.append(
            {
                "org_public_id": str(org.org_id),
                "org_name": org.name,
                "role": m.role.slug,
                "onboarding_status": org.onboarding_status,
            },
        )
    return MeResponse(user_id=user.id, email=user.email, full_name=user.full_name, memberships=mems)
