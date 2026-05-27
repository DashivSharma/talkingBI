# =============================================================================
# Talking BI — Production Dockerfile
# =============================================================================
# Multi-stage build:
#   Stage 1 (builder): Install dependencies into a virtual environment.
#   Stage 2 (runtime): Copy only the venv and app code — no build tools.
#
# Result: lean ~200MB production image with no pip/gcc in runtime.
# =============================================================================

# ---------------------------------------------------------------------------
# Stage 1: Dependency builder
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS builder

# Build-time dependencies (for packages that compile C extensions)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Create isolated virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy only requirements first for Docker layer caching
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt


# ---------------------------------------------------------------------------
# Stage 2: Runtime image
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

# Runtime OS dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Non-root user for security
RUN groupadd --gid 1001 appgroup && \
    useradd --uid 1001 --gid 1001 --no-create-home --shell /bin/false appuser

WORKDIR /app

# Copy the virtual environment from builder
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy application source
COPY app/ ./app/
COPY schema.sql ./schema.sql
COPY schema_additions.sql ./schema_additions.sql

# Use non-root user
USER appuser

# Expose API port
EXPOSE 8000

# Health check — hits the FastAPI /health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Production entrypoint:
# - 2 uvicorn workers per CPU (adjust with UVICORN_WORKERS env var)
# - Access logs to stdout for container log aggregation
# - Proxy headers trusted for reverse proxy (nginx, ALB, etc.)
CMD ["sh", "-c", \
     "uvicorn app.main:app \
      --host 0.0.0.0 \
      --port 8000 \
      --workers ${UVICORN_WORKERS:-2} \
      --proxy-headers \
      --forwarded-allow-ips='*' \
      --access-log"]
