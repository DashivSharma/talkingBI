from pydantic import BaseModel, EmailStr, Field


class EmployeeInviteCreate(BaseModel):
    email: EmailStr
    role_slug: str = Field(..., description="analyst | viewer (admin invites rarely)")


class EmployeeAcceptInviteRequest(BaseModel):
    token: str = Field(..., min_length=16)
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str | None = None
