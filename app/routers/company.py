"""Company registration (public) — creates org, admin, workspace."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.company import CompanyRegisterRequest, CompanyRegisterResponse
from app.services import organization_service

router = APIRouter(prefix="/company", tags=["company"])


@router.post("/register", response_model=CompanyRegisterResponse)
async def register_company(
    body: CompanyRegisterRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    try:
        org, ws, admin = await organization_service.register_company(db, body)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e)) from e

    return CompanyRegisterResponse(
        org_id=org.org_id,
        workspace_id=ws.id,
        admin_user_id=admin.id,
        onboarding_status=org.onboarding_status,
        message="Organization created. Use X-Org-Id header with org_id for subsequent calls.",
    )


# Optional: expose token pair via separate header or response extension — spec asks for registration response;
# tokens returned via Set-Cookie or second call to /auth/login. We document login after register.
