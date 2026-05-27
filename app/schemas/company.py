import uuid
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class CompanyRegisterRequest(BaseModel):
    company_name: str = Field(..., min_length=2, max_length=255)
    company_slug: str = Field(
        ...,
        min_length=2,
        max_length=128,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        description="URL-safe slug; lowercase letters, numbers, hyphens.",
    )
    admin_email: EmailStr
    admin_password: str = Field(..., min_length=8, max_length=128)
    admin_full_name: Optional[str] = None


class CompanyRegisterResponse(BaseModel):
    org_id: uuid.UUID
    workspace_id: int
    admin_user_id: int
    onboarding_status: str
    message: str = "Organization and admin workspace created."
