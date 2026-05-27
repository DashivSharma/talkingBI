"""
tests/test_auth.py

Integration tests for authentication endpoints.

Covers:
- Company registration
- Admin login
- JWT token refresh
- Logout (token revocation)
- Invalid credential rejection
- Expired/malformed token rejection
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio


class TestCompanyRegistration:
    """POST /api/v1/company/register"""

    async def test_register_success(self, client: AsyncClient):
        """A new company can register and receives an org_id."""
        payload = {
            "company_name": "Acme Corp",
            "company_slug": f"acme-{uuid.uuid4().hex[:6]}",
            "admin_email": f"admin-{uuid.uuid4().hex[:6]}@acme.com",
            "admin_password": "SecurePass123!",
            "admin_full_name": "Acme Admin",
        }
        response = await client.post("/api/v1/company/register", json=payload)
        assert response.status_code == 201
        data = response.json()
        assert "org_id" in data
        assert data["company_slug"] == payload["company_slug"]

    async def test_register_duplicate_slug_fails(self, client: AsyncClient, registered_org: dict):
        """Registering with an existing slug returns 409."""
        payload = {
            "company_name": "Duplicate Corp",
            "company_slug": registered_org["company_slug"],
            "admin_email": f"admin-{uuid.uuid4().hex[:6]}@dup.com",
            "admin_password": "SecurePass123!",
            "admin_full_name": "Dup Admin",
        }
        response = await client.post("/api/v1/company/register", json=payload)
        assert response.status_code == 409

    async def test_register_invalid_email_fails(self, client: AsyncClient):
        """Registering with an invalid email returns 422."""
        payload = {
            "company_name": "Bad Email Corp",
            "company_slug": f"bademail-{uuid.uuid4().hex[:6]}",
            "admin_email": "not-an-email",
            "admin_password": "SecurePass123!",
            "admin_full_name": "Admin",
        }
        response = await client.post("/api/v1/company/register", json=payload)
        assert response.status_code == 422

    async def test_register_weak_password_fails(self, client: AsyncClient):
        """Registering with a weak password returns 422."""
        payload = {
            "company_name": "Weak Pass Corp",
            "company_slug": f"weakpass-{uuid.uuid4().hex[:6]}",
            "admin_email": f"admin-{uuid.uuid4().hex[:6]}@weak.com",
            "admin_password": "123",
            "admin_full_name": "Admin",
        }
        response = await client.post("/api/v1/company/register", json=payload)
        assert response.status_code == 422


class TestLogin:
    """POST /api/v1/auth/login"""

    async def test_login_success(self, client: AsyncClient, registered_org: dict):
        """Valid credentials return access and refresh tokens."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": registered_org["_admin_email"],
                "password": registered_org["_admin_password"],
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_wrong_password(self, client: AsyncClient, registered_org: dict):
        """Wrong password returns 401."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": registered_org["_admin_email"],
                "password": "WrongPassword99!",
            },
        )
        assert response.status_code == 401

    async def test_login_unknown_email(self, client: AsyncClient):
        """Unknown email returns 401 (not 404 — avoid user enumeration)."""
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@nowhere.com", "password": "AnyPass123!"},
        )
        assert response.status_code == 401

    async def test_login_missing_fields(self, client: AsyncClient):
        """Missing required fields returns 422."""
        response = await client.post("/api/v1/auth/login", json={"email": "test@test.com"})
        assert response.status_code == 422


class TestTokenRefresh:
    """POST /api/v1/auth/refresh"""

    async def test_refresh_success(self, client: AsyncClient, registered_org: dict):
        """Valid refresh token returns a new access token."""
        # Login first
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": registered_org["_admin_email"],
                "password": registered_org["_admin_password"],
            },
        )
        refresh_token = login_resp.json()["refresh_token"]

        # Use refresh token
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert response.status_code == 200
        assert "access_token" in response.json()

    async def test_refresh_invalid_token(self, client: AsyncClient):
        """Invalid refresh token returns 401."""
        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "invalid_token_xyz"},
        )
        assert response.status_code == 401


class TestLogout:
    """POST /api/v1/auth/logout"""

    async def test_logout_revokes_refresh_token(
        self, client: AsyncClient, registered_org: dict
    ):
        """After logout, the refresh token is rejected."""
        # Login
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": registered_org["_admin_email"],
                "password": registered_org["_admin_password"],
            },
        )
        tokens = login_resp.json()
        access_token = tokens["access_token"]
        refresh_token = tokens["refresh_token"]

        # Logout
        logout_resp = await client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"refresh_token": refresh_token},
        )
        assert logout_resp.status_code == 200

        # Refresh should now fail
        refresh_resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert refresh_resp.status_code == 401


class TestProtectedRoutes:
    """Verify authentication enforcement on protected endpoints."""

    async def test_no_token_returns_401(self, client: AsyncClient):
        """Calling a protected endpoint without a token returns 401."""
        response = await client.get("/api/v1/gateway/context")
        assert response.status_code == 401

    async def test_malformed_token_returns_401(self, client: AsyncClient):
        """A malformed bearer token returns 401."""
        response = await client.get(
            "/api/v1/gateway/context",
            headers={"Authorization": "Bearer not.a.valid.jwt"},
        )
        assert response.status_code == 401

    async def test_missing_org_header_returns_4xx(
        self, client: AsyncClient, admin_token: str
    ):
        """A valid token but missing X-Org-Id returns 400 or 422."""
        response = await client.get(
            "/api/v1/gateway/context",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert response.status_code in (400, 422)

    async def test_wrong_org_returns_403(
        self, client: AsyncClient, admin_token: str
    ):
        """A valid token with a wrong org ID returns 403 (not a member)."""
        fake_org_id = str(uuid.uuid4())
        response = await client.get(
            "/api/v1/gateway/context",
            headers={
                "Authorization": f"Bearer {admin_token}",
                "X-Org-Id": fake_org_id,
            },
        )
        assert response.status_code == 403
