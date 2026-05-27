-- Talking BI — PostgreSQL schema (multi-tenant identity, RBAC, metadata)
-- Run after creating database: CREATE DATABASE talking_bi;

BEGIN;

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ---------------------------------------------------------------------------
-- Organizations & workspace
-- ---------------------------------------------------------------------------
CREATE TABLE organizations (
    id              BIGSERIAL PRIMARY KEY,
    org_id          UUID NOT NULL UNIQUE DEFAULT uuid_generate_v4(),
    name            VARCHAR(255) NOT NULL,
    slug            VARCHAR(128) NOT NULL UNIQUE,
    onboarding_status VARCHAR(32) NOT NULL DEFAULT 'pending_connection'
        CHECK (onboarding_status IN (
            'pending_connection', 'connecting', 'metadata_ready', 'active', 'suspended'
        )),
    settings        JSONB NOT NULL DEFAULT '{}',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_organizations_org_id ON organizations (org_id);

CREATE TABLE workspaces (
    id              BIGSERIAL PRIMARY KEY,
    org_id          BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name            VARCHAR(255) NOT NULL DEFAULT 'default',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (org_id, name)
);

CREATE INDEX ix_workspaces_org_id ON workspaces (org_id);

-- ---------------------------------------------------------------------------
-- RBAC: roles & permissions
-- ---------------------------------------------------------------------------
CREATE TABLE roles (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(64) NOT NULL UNIQUE,
    slug        VARCHAR(64) NOT NULL UNIQUE
);

CREATE TABLE permissions (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(128) NOT NULL UNIQUE,
    slug        VARCHAR(128) NOT NULL UNIQUE
);

CREATE TABLE role_permissions (
    role_id         INTEGER NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
    permission_id   INTEGER NOT NULL REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);

-- ---------------------------------------------------------------------------
-- Users (global identity; membership ties user to org + role)
-- ---------------------------------------------------------------------------
CREATE TABLE users (
    id              BIGSERIAL PRIMARY KEY,
    email           VARCHAR(320) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name       VARCHAR(255),
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    is_superuser    BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_users_email ON users (email);

CREATE TABLE org_memberships (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    org_id          BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    role_id         INTEGER NOT NULL REFERENCES roles(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, org_id)
);

CREATE INDEX ix_org_memberships_user ON org_memberships (user_id);
CREATE INDEX ix_org_memberships_org ON org_memberships (org_id);

-- ---------------------------------------------------------------------------
-- Refresh tokens (session layer)
-- ---------------------------------------------------------------------------
CREATE TABLE refresh_tokens (
    id              BIGSERIAL PRIMARY KEY,
    user_id         BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      VARCHAR(128) NOT NULL UNIQUE,
    expires_at      TIMESTAMPTZ NOT NULL,
    revoked_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    user_agent      VARCHAR(512),
    ip_address      VARCHAR(64)
);

CREATE INDEX ix_refresh_tokens_user ON refresh_tokens (user_id);

-- ---------------------------------------------------------------------------
-- Employee invites (admin-only creation)
-- ---------------------------------------------------------------------------
CREATE TABLE employee_invites (
    id              BIGSERIAL PRIMARY KEY,
    org_id          BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    email           VARCHAR(320) NOT NULL,
    role_id         INTEGER NOT NULL REFERENCES roles(id),
    token_hash      VARCHAR(128) NOT NULL UNIQUE,
    expires_at      TIMESTAMPTZ NOT NULL,
    used_at         TIMESTAMPTZ,
    created_by_user_id BIGINT REFERENCES users(id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_employee_invites_org_email ON employee_invites (org_id, email);

-- ---------------------------------------------------------------------------
-- Data sources (encrypted secrets at rest)
-- ---------------------------------------------------------------------------
CREATE TABLE data_sources (
    id              BIGSERIAL PRIMARY KEY,
    org_id          BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    name            VARCHAR(255) NOT NULL,
    source_type     VARCHAR(32) NOT NULL
        CHECK (source_type IN ('postgresql', 'mysql', 'sqlite', 'api', 'snowflake', 'bigquery', 'other')),
    connection_string_encrypted BYTEA,
    api_endpoint    VARCHAR(2048),
    credentials_encrypted BYTEA,
    extra_config    JSONB NOT NULL DEFAULT '{}',
    is_valid        BOOLEAN NOT NULL DEFAULT FALSE,
    last_validated_at TIMESTAMPTZ,
    last_error      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (org_id, name)
);

CREATE INDEX ix_data_sources_org ON data_sources (org_id);

-- ---------------------------------------------------------------------------
-- Metadata catalog (local cache; not fetched per AI request)
-- ---------------------------------------------------------------------------
CREATE TABLE tables_metadata (
    id              BIGSERIAL PRIMARY KEY,
    org_id          BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    data_source_id  BIGINT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    schema_name     VARCHAR(256),
    table_name      VARCHAR(256) NOT NULL,
    row_estimate    BIGINT,
    extracted_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (data_source_id, schema_name, table_name)
);

CREATE INDEX ix_tables_metadata_org ON tables_metadata (org_id);

CREATE TABLE columns_metadata (
    id              BIGSERIAL PRIMARY KEY,
    table_metadata_id BIGINT NOT NULL REFERENCES tables_metadata(id) ON DELETE CASCADE,
    column_name     VARCHAR(256) NOT NULL,
    ordinal_position INTEGER NOT NULL,
    data_type       VARCHAR(128) NOT NULL,
    is_nullable     BOOLEAN NOT NULL DEFAULT TRUE,
    is_primary_key  BOOLEAN NOT NULL DEFAULT FALSE,
    default_value   TEXT,
    normalized_type VARCHAR(64),
    UNIQUE (table_metadata_id, column_name)
);

CREATE INDEX ix_columns_metadata_table ON columns_metadata (table_metadata_id);

CREATE TABLE relationships (
    id              BIGSERIAL PRIMARY KEY,
    org_id          BIGINT NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    data_source_id  BIGINT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    from_table_id   BIGINT NOT NULL REFERENCES tables_metadata(id) ON DELETE CASCADE,
    from_column_id  BIGINT NOT NULL REFERENCES columns_metadata(id) ON DELETE CASCADE,
    to_table_id     BIGINT NOT NULL REFERENCES tables_metadata(id) ON DELETE CASCADE,
    to_column_id    BIGINT NOT NULL REFERENCES columns_metadata(id) ON DELETE CASCADE,
    relationship_type VARCHAR(32) NOT NULL DEFAULT 'fk'
        CHECK (relationship_type IN ('fk', 'inferred', 'manual')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_relationships_org ON relationships (org_id);

CREATE TABLE column_semantics (
    id                  BIGSERIAL PRIMARY KEY,
    column_metadata_id  BIGINT NOT NULL UNIQUE REFERENCES columns_metadata(id) ON DELETE CASCADE,
    semantic_type       VARCHAR(32) NOT NULL
        CHECK (semantic_type IN ('metric', 'dimension', 'identifier', 'time_dimension', 'unknown')),
    description         TEXT,
    confidence          REAL NOT NULL DEFAULT 1.0,
    source              VARCHAR(32) NOT NULL DEFAULT 'heuristic'
        CHECK (source IN ('heuristic', 'manual', 'ml')),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMIT;
