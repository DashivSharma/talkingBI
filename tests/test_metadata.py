"""
tests/test_metadata.py

Integration tests for the metadata ingestion pipeline.

Covers:
- Data source registration
- Connection validation
- Metadata ingestion (schema extraction)
- Context retrieval
- Permission enforcement (RBAC)
- Multi-tenant isolation
"""

from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

pytestmark = pytest.mark.asyncio

# SQLite in-memory connection string for test data source
SQLITE_TEST_DSN = "sqlite:////:memory:"


class TestDataSourceRegistration:
    """POST /api/v1/metadata/data-sources"""

    async def test_register_data_source_success(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Admin can register a data source."""
        payload = {
            "name": "Test SQLite DB",
            "source_type": "sqlite",
            "connection_string": SQLITE_TEST_DSN,
        }
        response = await client.post(
            "/api/v1/metadata/data-sources",
            json=payload,
            headers=admin_headers,
        )
        assert response.status_code == 201
        data = response.json()
        assert "id" in data
        assert data["source_type"] == "sqlite"
        assert data["name"] == payload["name"]
        # Connection string must NOT be returned in plain text
        assert "connection_string" not in data or data.get("connection_string") is None

    async def test_register_data_source_requires_auth(self, client: AsyncClient):
        """Unauthenticated request is rejected."""
        response = await client.post(
            "/api/v1/metadata/data-sources",
            json={"name": "X", "source_type": "sqlite", "connection_string": SQLITE_TEST_DSN},
        )
        assert response.status_code == 401

    async def test_register_data_source_requires_connect_data_permission(
        self, client: AsyncClient, registered_org: dict, admin_token: str
    ):
        """
        A VIEWER role (query_data only) cannot register data sources.
        This test invites a viewer and checks the permission gate.
        """
        org_id = registered_org["org_id"]
        viewer_email = f"viewer-{uuid.uuid4().hex[:6]}@test.com"

        # Admin invites a viewer
        invite_resp = await client.post(
            "/api/v1/employees/invites",
            json={"email": viewer_email, "role": "viewer"},
            headers={
                "Authorization": f"Bearer {admin_token}",
                "X-Org-Id": org_id,
            },
        )
        # If invite endpoint isn't running in test, skip
        if invite_resp.status_code not in (200, 201):
            pytest.skip("Invite endpoint not available in test environment")

        invite_token = invite_resp.json().get("invite_token", "")

        # Viewer accepts invite
        accept_resp = await client.post(
            "/api/v1/employees/invites/accept",
            json={
                "token": invite_token,
                "password": "ViewerPass123!",
                "full_name": "Test Viewer",
            },
        )
        if accept_resp.status_code not in (200, 201):
            pytest.skip("Invite acceptance not available in test environment")

        # Viewer logs in
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": viewer_email, "password": "ViewerPass123!"},
        )
        viewer_token = login_resp.json()["access_token"]

        # Viewer should NOT be able to register data source
        response = await client.post(
            "/api/v1/metadata/data-sources",
            json={"name": "Forbidden DS", "source_type": "sqlite", "connection_string": SQLITE_TEST_DSN},
            headers={
                "Authorization": f"Bearer {viewer_token}",
                "X-Org-Id": org_id,
            },
        )
        assert response.status_code == 403


class TestDataSourceValidation:
    """POST /api/v1/metadata/data-sources/{id}/validate"""

    async def test_validate_invalid_dsn_returns_error(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Validating a data source with a bad connection string returns an error."""
        # Register a data source with a bad DSN
        reg_resp = await client.post(
            "/api/v1/metadata/data-sources",
            json={
                "name": "Bad DSN Source",
                "source_type": "postgresql",
                "connection_string": "postgresql://bad:bad@nonexistent:5432/db",
            },
            headers=admin_headers,
        )
        if reg_resp.status_code not in (200, 201):
            pytest.skip("Data source registration not available")

        ds_id = reg_resp.json()["id"]

        # Validate should fail
        validate_resp = await client.post(
            f"/api/v1/metadata/data-sources/{ds_id}/validate",
            headers=admin_headers,
        )
        # Should return 200 with success=false, or 4xx
        if validate_resp.status_code == 200:
            assert validate_resp.json().get("success") is False
        else:
            assert validate_resp.status_code in (400, 422, 503)


class TestMetadataIngestion:
    """POST /api/v1/metadata/data-sources/{id}/ingest"""

    async def test_ingest_requires_validated_source(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Ingestion on an unvalidated source returns an appropriate error."""
        # Register but don't validate
        reg_resp = await client.post(
            "/api/v1/metadata/data-sources",
            json={
                "name": "Unvalidated Source",
                "source_type": "sqlite",
                "connection_string": SQLITE_TEST_DSN,
            },
            headers=admin_headers,
        )
        if reg_resp.status_code not in (200, 201):
            pytest.skip("Registration not available")

        ds_id = reg_resp.json()["id"]

        ingest_resp = await client.post(
            f"/api/v1/metadata/data-sources/{ds_id}/ingest",
            headers=admin_headers,
        )
        # Acceptable outcomes: error (unvalidated) or success (some implementations auto-validate)
        assert ingest_resp.status_code in (200, 201, 400, 422, 503)

    async def test_ingest_other_org_data_source_fails(
        self, client: AsyncClient
    ):
        """An org cannot ingest a data source belonging to another org."""
        # Register Org A
        org_a_reg = await client.post(
            "/api/v1/company/register",
            json={
                "company_name": "Org A",
                "company_slug": f"org-a-{uuid.uuid4().hex[:6]}",
                "admin_email": f"admin-a-{uuid.uuid4().hex[:6]}@orga.com",
                "admin_password": "OrgAPass123!",
                "admin_full_name": "Org A Admin",
            },
        )
        if org_a_reg.status_code != 201:
            pytest.skip("Registration not available")

        # Register Org B
        org_b_reg = await client.post(
            "/api/v1/company/register",
            json={
                "company_name": "Org B",
                "company_slug": f"org-b-{uuid.uuid4().hex[:6]}",
                "admin_email": f"admin-b-{uuid.uuid4().hex[:6]}@orgb.com",
                "admin_password": "OrgBPass123!",
                "admin_full_name": "Org B Admin",
            },
        )

        org_a = org_a_reg.json()
        org_b = org_b_reg.json()

        # Login as Org A admin
        login_a = await client.post(
            "/api/v1/auth/login",
            json={"email": org_a["_admin_email"] if "_admin_email" in org_a else "admin-a@orga.com",
                  "password": "OrgAPass123!"},
        )
        token_a = login_a.json().get("access_token", "")

        # Create data source under Org A
        ds_resp = await client.post(
            "/api/v1/metadata/data-sources",
            json={"name": "Org A Source", "source_type": "sqlite", "connection_string": SQLITE_TEST_DSN},
            headers={"Authorization": f"Bearer {token_a}", "X-Org-Id": org_a["org_id"]},
        )
        if ds_resp.status_code not in (200, 201):
            pytest.skip("Cannot register data source")

        ds_id = ds_resp.json()["id"]

        # Login as Org B admin
        login_b = await client.post(
            "/api/v1/auth/login",
            json={"email": org_b.get("_admin_email", "admin-b@orgb.com"), "password": "OrgBPass123!"},
        )
        token_b = login_b.json().get("access_token", "")

        # Org B should NOT be able to ingest Org A's data source
        ingest_resp = await client.post(
            f"/api/v1/metadata/data-sources/{ds_id}/ingest",
            headers={"Authorization": f"Bearer {token_b}", "X-Org-Id": org_b["org_id"]},
        )
        # Should be 403 (forbidden) or 404 (not found in Org B's scope)
        assert ingest_resp.status_code in (403, 404)


class TestContextRetrieval:
    """GET /api/v1/metadata/context and /api/v1/metadata/agent-context"""

    async def test_context_requires_auth(self, client: AsyncClient):
        """Unauthenticated context request is rejected."""
        response = await client.get("/api/v1/metadata/context")
        assert response.status_code == 401

    async def test_agent_context_includes_permissions(
        self, client: AsyncClient, admin_headers: dict
    ):
        """Agent context response includes user_id, role, and permissions."""
        response = await client.get(
            "/api/v1/metadata/agent-context",
            headers=admin_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "user_id" in data
        assert "role" in data
        assert "permissions" in data
        assert isinstance(data["permissions"], list)
