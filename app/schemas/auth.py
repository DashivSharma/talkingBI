import uuid
from typing import Optional

from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: Optional[str] = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenPayload(BaseModel):
    """Claims embedded in JWT access token (and mirrored in request state)."""

    sub: str  # user id as string
    email: str
    org_internal_id: Optional[int] = None  # organizations.id (bigint)
    org_public_id: Optional[uuid.UUID] = None  # organizations.org_id (uuid)
    role: Optional[str] = None
    permissions: list[str] = Field(default_factory=list)
    jti: Optional[str] = None
