"""Employee invites and invite acceptance (no free signup)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import RequestContext, get_request_context, require_permission
from app.schemas.employee import EmployeeAcceptInviteRequest, EmployeeInviteCreate
from app.services import auth_service, organization_service

router = APIRouter(prefix="/employees", tags=["employees"])


class InviteCreatedResponse(BaseModel):
    invite_token: str = Field(..., description="Deliver via email to employee (single-use).")
    email: EmailStr
    expires_in_hours: int = 72


class AcceptInviteResponse(BaseModel):
    user_id: int
    message: str = "Account created. Call POST /auth/login to obtain tokens."


@router.post("/invites", response_model=InviteCreatedResponse)
async def create_invite(
    body: EmployeeInviteCreate,
    ctx: Annotated[RequestContext, Depends(require_permission("manage_users"))],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        raw = await organization_service.create_employee_invite(
            db,
            org_id=ctx.organization.id,
            email=body.email,
            role_slug=body.role_slug,
            created_by_user_id=ctx.user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return InviteCreatedResponse(invite_token=raw, email=body.email)


@router.post("/invites/accept", response_model=AcceptInviteResponse)
async def accept_invite(
    body: EmployeeAcceptInviteRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        user = await organization_service.accept_employee_invite(
            db,
            raw_token=body.token,
            password=body.password,
            full_name=body.full_name,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e
    return AcceptInviteResponse(user_id=user.id)


@router.get("/mock-email/{token}")
async def mock_email_invite(token: str):
    """Development helper: render a mock invite email body."""
    return {
        "subject": "You are invited to Talking BI",
        "body": (
            "You have been invited to join your organization workspace.\n"
            f"Accept invite token: {token}\n"
            "POST /api/v1/employees/invites/accept with { token, password }.\n"
        ),
    }
