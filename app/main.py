"""
Talking BI — FastAPI entrypoint.

Layers:
- HTTP middleware (rate limit, request id)
- Routers (auth, company, employees, metadata, gateway)
- Dependencies enforce JWT + `X-Org-Id` + RBAC per route
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal, engine
from app.core.middleware import RateLimitMiddleware, RequestContextMiddleware
from app.routers import auth, company, employee, gateway, metadata, bi, speech
from app.services import rbac_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Warm RBAC catalog on startup (idempotent).
    async with AsyncSessionLocal() as session:
        await rbac_service.ensure_rbac_seed(session)
        await session.commit()
    yield
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",   # Vite dev server
            "http://localhost:3000",   # Alternative
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(company.router, prefix=prefix)
    app.include_router(employee.router, prefix=prefix)
    app.include_router(metadata.router, prefix=prefix)
    app.include_router(gateway.router, prefix=prefix)
    app.include_router(bi.router, prefix=prefix)
    app.include_router(speech.router, prefix=prefix)

    @app.get("/health")
    async def health():
        return {"status": "ok", "service": settings.app_name}

    return app


app = create_app()
