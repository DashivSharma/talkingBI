-- =============================================================================
-- Talking BI — Schema Additions (Enterprise Extension)
-- =============================================================================
-- This file EXTENDS schema.sql. Run after the base schema is applied.
-- All new tables are additive — existing tables are NOT modified.
-- =============================================================================

-- =============================================================================
-- MEMORY SYSTEM
-- =============================================================================

-- Conversation sessions: groups a user's BI queries into logical sessions.
-- A session expires after 2 hours of inactivity (enforced in memory_service.py).
CREATE TABLE IF NOT EXISTS conversation_sessions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conv_sessions_org_user
    ON conversation_sessions(org_id, user_id, is_active, updated_at DESC);

-- ---------------------------------------------------------------------------

-- Conversation messages: stores individual user/assistant turns per session.
CREATE TABLE IF NOT EXISTS conversation_messages (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID NOT NULL REFERENCES conversation_sessions(id) ON DELETE CASCADE,
    role            VARCHAR(20) NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content         TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conv_messages_session
    ON conversation_messages(session_id, created_at);

-- ---------------------------------------------------------------------------

-- Query history: one row per executed BI ask (successful or not).
-- Used by memory service to support follow-up queries.
CREATE TABLE IF NOT EXISTS query_history (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id          UUID REFERENCES conversation_sessions(id) ON DELETE SET NULL,
    org_id              UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    question            TEXT NOT NULL,
    sql_used            TEXT,
    insight_summary     TEXT,
    result_row_count    INT NOT NULL DEFAULT 0,
    execution_ms        FLOAT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_query_history_session
    ON query_history(session_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_query_history_org
    ON query_history(org_id, created_at DESC);

-- ---------------------------------------------------------------------------

-- Agent failures: records agent step failures for debugging and analytics.
CREATE TABLE IF NOT EXISTS agent_failures (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID REFERENCES conversation_sessions(id) ON DELETE SET NULL,
    org_id          UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    agent_name      VARCHAR(100) NOT NULL,
    error_message   TEXT NOT NULL,
    input_payload   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_failures_org
    ON agent_failures(org_id, agent_name, created_at DESC);


-- =============================================================================
-- OBSERVABILITY LAYER
-- =============================================================================

-- Query logs: one row per /bi/ask invocation. Tracks full pipeline telemetry.
CREATE TABLE IF NOT EXISTS query_logs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id              UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id             UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_id          UUID REFERENCES conversation_sessions(id) ON DELETE SET NULL,
    question            TEXT NOT NULL,
    status              VARCHAR(20) NOT NULL DEFAULT 'running'
                            CHECK (status IN ('running', 'success', 'error')),
    total_ms            FLOAT,                   -- End-to-end wall time
    llm_ms              FLOAT,                   -- Cumulative LLM latency
    sql_ms              FLOAT,                   -- SQL execution time
    sql_used            TEXT,
    result_row_count    INT,
    prompt_tokens       INT DEFAULT 0,
    completion_tokens   INT DEFAULT 0,
    error_message       TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at        TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_query_logs_org
    ON query_logs(org_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_query_logs_status
    ON query_logs(status, created_at DESC);

-- ---------------------------------------------------------------------------

-- Agent logs: one row per agent execution step within a query.
CREATE TABLE IF NOT EXISTS agent_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    query_log_id    UUID REFERENCES query_logs(id) ON DELETE CASCADE,
    org_id          UUID REFERENCES organizations(id) ON DELETE CASCADE,
    agent_name      VARCHAR(100) NOT NULL,
    duration_ms     FLOAT NOT NULL,
    success         BOOLEAN NOT NULL,
    error_message   TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_logs_query
    ON agent_logs(query_log_id, created_at);

CREATE INDEX IF NOT EXISTS idx_agent_logs_agent
    ON agent_logs(agent_name, success, created_at DESC);


-- =============================================================================
-- SECURITY / AUDIT
-- =============================================================================

-- Audit logs: every security-relevant action in the platform.
CREATE TABLE IF NOT EXISTS audit_logs (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id          UUID NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    user_id         UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action          VARCHAR(100) NOT NULL,        -- e.g. bi_ask, invite_accept
    resource_type   VARCHAR(100) NOT NULL,        -- e.g. query, data_source, user
    resource_id     VARCHAR(255),                 -- ID of the affected resource
    ip_address      INET,
    success         BOOLEAN NOT NULL,
    detail          TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_org
    ON audit_logs(org_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_user
    ON audit_logs(user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_action
    ON audit_logs(action, created_at DESC);


-- =============================================================================
-- VECTOR STORAGE (PGVector — optional, used when VECTOR_STORE_TYPE=pgvector)
-- =============================================================================

-- Enable the pgvector extension (requires pgvector installed on the server).
-- Comment out if using Chroma or FAISS instead.
CREATE EXTENSION IF NOT EXISTS vector;

-- Vector tables are created dynamically by PGVectorStore.create_collection().
-- Each org gets: vec_org_<org_id>_tables and vec_org_<org_id>_columns


-- =============================================================================
-- COMMENTS
-- =============================================================================

COMMENT ON TABLE conversation_sessions IS
    'Groups BI queries into user sessions. Sessions expire after 2h inactivity.';

COMMENT ON TABLE conversation_messages IS
    'Individual user/assistant message turns within a conversation session.';

COMMENT ON TABLE query_history IS
    'Persistent log of all executed BI queries with SQL and insight summaries.';

COMMENT ON TABLE agent_failures IS
    'Agent step failures recorded for debugging and retry analysis.';

COMMENT ON TABLE query_logs IS
    'Per-request observability: pipeline timing, token usage, and outcome.';

COMMENT ON TABLE agent_logs IS
    'Per-agent-step timing and success/failure within a query pipeline.';

COMMENT ON TABLE audit_logs IS
    'Security audit trail: every significant user action across all tenants.';
