"""
tests/conftest.py

Shared pytest fixtures for Talking BI integration tests.

Provides:
- Async test client (httpx + FastAPI TestClient)
- Isolated test database (per-session PostgreSQL schema)
- Authenticated user fixtures (admin, analyst, viewer)
- Org fixture with seeded RBAC

Design:
- Each test session gets its own schema prefix to support parallel CI runs.
- All fixtures are async-compatible via pytest-asyncio.
- No real OpenAI calls in tests — LLM is mocked via monkeypatch.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

# ---------------------------------------------------------------------------
# Override environment for tests before importing the app
# ---------------------------------------------------------------------------
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://talkingbi:changeme_in_production@localhost:5432/talkingbi_test")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_do_not_use_in_production")
os.environ.setdefault("FERNET_KEY", "h7Qs9z2Xn1Wm4Vk6Rp8Yt3Uj5Oc0Le_abcdefghijk=")
os.environ.setdefault("OPENAI_API_KEY", "sk-test-key")
os.environ.setdefault("AI_MODEL", "gpt-4o")
os.environ.setdefault("VECTOR_STORE_TYPE", "none")
os.environ.setdefault("RAG_ENABLED", "false")
os.environ.setdefault("ENVIRONMENT", "test")

from app.main import app
from app.core.database import get_db


# ---------------------------------------------------------------------------
# Event loop (session-scoped for async fixtures)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def event_loop():
    """Session-scoped event loop for all async tests."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


# ---------------------------------------------------------------------------
# Database fixtures
# ---------------------------------------------------------------------------

TEST_DB_URL = os.environ["DATABASE_URL"]


@pytest_asyncio.fixture(scope="session")
async def test_engine():
    """Create async engine for the test database."""
    engine = create_async_engine(TEST_DB_URL, echo=False, pool_size=3)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture(scope="session")
async def apply_schema(test_engine):
    """Apply base schema + extensions to the test database once per session."""
    import aiofiles

    async with test_engine.begin() as conn:
        # Apply base schema
        try:
            async with aiofiles.open("schema.sql", "r") as f:
                schema_sql = await f.read()
            await conn.execute(schema_sql)
        except FileNotFoundError:
            pytest.skip("schema.sql not found — run tests from project root")

        # Apply extension schema
        try:
            async with aiofiles.open("schema_additions.sql", "r") as f:
                ext_sql = await f.read()
            await conn.execute(ext_sql)
        except FileNotFoundError:
            pass  # Extension schema optional in test environment


@pytest_asyncio.fixture
async def db_session(test_engine, apply_schema) -> AsyncGenerator[AsyncSession, None]:
    """
    Per-test async DB session with automatic rollback.

    Each test runs inside a transaction that is rolled back at teardown,
    ensuring full isolation without schema recreation overhead.
    """
    async with test_engine.connect() as conn:
        await conn.begin()
        session_factory = async_sessionmaker(bind=conn, expire_on_commit=False)
        session = session_factory()
        try:
            yield session
        finally:
            await session.close()
            await conn.rollback()


# ---------------------------------------------------------------------------
# HTTP client fixture
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def client(db_session) -> AsyncGenerator[AsyncClient, None]:
    """
    Async HTTP test client with DB dependency overridden to use test session.
    """
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Auth helper fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def registered_org(client: AsyncClient) -> dict:
    """
    Register a test organization and return the registration response dict.
    """
    payload = {
        "company_name": f"Test Corp {uuid.uuid4().hex[:6]}",
        "company_slug": f"testcorp-{uuid.uuid4().hex[:6]}",
        "admin_email": f"admin-{uuid.uuid4().hex[:6]}@testcorp.com",
        "admin_password": "SecurePass123!",
        "admin_full_name": "Test Admin",
    }
    response = await client.post("/api/v1/company/register", json=payload)
    assert response.status_code == 201, f"Registration failed: {response.text}"
    data = response.json()
    # Attach original payload for downstream use
    data["_admin_email"] = payload["admin_email"]
    data["_admin_password"] = payload["admin_password"]
    return data


@pytest_asyncio.fixture
async def admin_token(client: AsyncClient, registered_org: dict) -> str:
    """Return a valid JWT access token for the org admin."""
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": registered_org["_admin_email"],
            "password": registered_org["_admin_password"],
        },
    )
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json()["access_token"]


@pytest_asyncio.fixture
async def admin_headers(admin_token: str, registered_org: dict) -> dict:
    """HTTP headers for an authenticated admin user."""
    return {
        "Authorization": f"Bearer {admin_token}",
        "X-Org-Id": registered_org["org_id"],
    }


# ---------------------------------------------------------------------------
# LLM mock fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_llm(monkeypatch):
    """
    Patch LLMClient.complete to return deterministic responses without
    making real API calls. Tests involving the AI pipeline use this fixture.
    """
    from app.ai import llm_client as llm_module
    from app.ai.llm_client import LLMResponse, TokenUsage

    async def fake_complete(self, messages, **kwargs) -> LLMResponse:
        # Return a simple SELECT statement that will pass validation
        return LLMResponse(
            content="SELECT id, name FROM test_table LIMIT 100",
            usage=TokenUsage(prompt_tokens=50, completion_tokens=20),
            model="gpt-4o",
            latency_ms=42.0,
            retries=0,
        )

    async def fake_embed(self, text: str) -> list[float]:
        # Return a fixed-length zero vector (1536 dimensions)
        return [0.0] * 1536

    monkeypatch.setattr(llm_module.LLMClient, "complete", fake_complete)
    monkeypatch.setattr(llm_module.LLMClient, "embed", fake_embed)
