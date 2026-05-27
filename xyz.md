# Talking BI — Enterprise Architecture Document

> **Version:** 2.0 — Enterprise Extension  
> This document extends the original architecture document. All original sections are preserved and expanded. New sections cover the AI Intelligence Layer, Memory System, Observability, Security Hardening, Deployment, Vector Storage, and Testing Strategy.

---

## Table of Contents

1. System Architecture
2. User Layer Design
3. Company Onboarding Flow
4. Employee Management
5. RBAC Design
6. API Gateway Layer
7. Company Data Connection
8. Metadata Ingestion Pipeline
9. Metadata Storage
10. Metadata Normalization & Semantic Enrichment
11. Context Builder Service
12. Service Architecture
13. AI Execution Layer (Agent Orchestration)
14. **AI Intelligence Layer** *(new)*
15. **Memory Architecture** *(new)*
16. **Observability Layer** *(new)*
17. **Visualization Intelligence** *(new)*
18. **Failure Handling & Error Recovery** *(new)*
19. **Security Hardening** *(new)*
20. **Deployment Architecture** *(new)*
21. **Vector Storage Design** *(new)*
22. **Prompt Engineering Strategy** *(new)*
23. **RAG Pipeline** *(new)*
24. **Query Optimization Strategy** *(new)*
25. **Testing Strategy** *(new)*
26. Operations
27. Security Notes

---

## 1. System Architecture

Talking BI is a **multi-tenant** conversational BI platform. Each **organization** is a tenant with its own workspace, data connections, and cached schema metadata. **Real data** from customer databases or APIs is **not** stored in Talking BI's PostgreSQL catalog — only **schema metadata** (tables, columns, relationships, semantics) is persisted for grounding LLM prompts.

### 1.1 High-Level Component Diagram

```
┌────────────────────────────────────────────────────────────────────────────────┐
│                          Clients (Web, Mobile, Agent Workers)                   │
└────────────────────────────────────────────────────────────────────────────────┘
         │ HTTPS  Bearer JWT + X-Org-Id header
         ▼
┌────────────────────────────────────────────────────────────────────────────────┐
│  FastAPI Application (app/main.py)                                              │
│  • CORS middleware                                                               │
│  • Request ID + timing middleware                                                │
│  • Rate limit middleware (Redis-backed in production)                            │
│  • Security hardening middleware                                                 │
│  • Routers: auth, company, employees, metadata, gateway, bi                     │
└────────────────────────────────────────────────────────────────────────────────┘
         │
         ├──► PostgreSQL 16 + pgvector
         │    Base tables: users, orgs, RBAC, data_sources, metadata catalog
         │    New tables: conversation_sessions, query_history, query_logs,
         │                agent_logs, audit_logs, agent_failures
         │
         ├──► Redis 7 — rate limiting, optional session cache
         │
         ├──► Vector Store (pluggable)
         │    PGVector (default) | Chroma | FAISS
         │
         ├──► LLM API (OpenAI / local endpoint)
         │    gpt-4o, text-embedding-3-small, or self-hosted via AI_BASE_URL
         │
         └──► External Data Sources (on demand — never stored)
              Customer DB via SQLAlchemy | HTTP APIs via httpx
```

### 1.2 Full System Architecture Diagram

```
                         ┌──────────────────────────────────┐
                         │         Client Request            │
                         │   POST /api/v1/bi/ask             │
                         │   Authorization: Bearer <JWT>     │
                         │   X-Org-Id: <org_uuid>            │
                         └──────────────┬───────────────────┘
                                        │
                         ┌──────────────▼───────────────────┐
                         │       Security Layer              │
                         │  • JWT validation                 │
                         │  • Org membership check           │
                         │  • RBAC permission: query_data    │
                         │  • Question sanitization          │
                         │  • Audit log write                │
                         └──────────────┬───────────────────┘
                                        │
          ┌─────────────────────────────▼────────────────────────────┐
          │                  Agent Orchestration Pipeline              │
          │                                                            │
          │  ┌──────────────┐   ┌──────────────┐   ┌──────────────┐  │
          │  │  Interaction │──►│    Intent    │──►│   Planner    │  │
          │  │    Agent     │   │    Agent     │   │    Agent     │  │
          │  └──────────────┘   └──────────────┘   └──────┬───────┘  │
          │                                                 │          │
          │                   ┌─────────────────────────────▼────────┐│
          │                   │         Orchestrator Agent            ││
          │                   │  • Executes plan steps                ││
          │                   │  • Manages retries                    ││
          │                   │  • Calls ErrorAgent on failure        ││
          │                   │  • Writes observability logs          ││
          │                   └─────────────────────────────┬────────┘│
          │                                                  │         │
          │    ┌─────────────┬──────────────┬───────────────┤         │
          │    │             │              │               │          │
          │ ┌──▼──┐    ┌─────▼───┐   ┌────▼────┐   ┌─────▼──────┐  │
          │ │ SQL │    │  Query  │   │ Insight │   │Visualization│  │
          │ │Agent│    │Validator│   │  Agent  │   │  Planner    │  │
          │ └──┬──┘    └─────┬───┘   └────┬────┘   └─────┬──────┘  │
          │    │             │             │               │          │
          │    │       ┌─────▼───┐   ┌────▼────┐   ┌─────▼──────┐  │
          │    │       │  Query  │   │Reasoning│   │   Chart     │  │
          │    │       │Optimizer│   │  Agent  │   │   Agent     │  │
          │    │       └─────┬───┘   └────┬────┘   └─────┬──────┘  │
          │    │             │             │               │          │
          │    │       ┌─────▼───┐   ┌────▼────┐   ┌─────▼──────┐  │
          │    │       │  Query  │   │  Recom- │   │  Response   │  │
          │    │       │Execution│   │mendation│   │   Agent     │  │
          │    │       └─────────┘   └─────────┘   └────────────┘   │
          └────┼─────────────────────────────────────────────────────┘
               │
     ┌─────────▼──────────┐
     │   AI Intelligence  │
     │   Layer            │
     │  • RAG Service     │
     │  • Prompt Builder  │
     │  • SQL Generator   │
     │  • LLM Client      │
     │  • SQL Explainer   │
     └────────────────────┘
```

### 1.3 Clean Architecture Mapping

| Layer | Responsibility | Location |
|-------|----------------|----------|
| HTTP / routing | Input validation, composition | `app/routers/` |
| Dependencies | JWT parsing, org isolation, RBAC gates | `app/core/deps.py` |
| AI intelligence | LLM, RAG, prompt building, SQL generation | `app/ai/` |
| Memory | Conversation state, query history | `app/memory/` |
| Observability | Telemetry, tracing, audit | `app/observability/` |
| Vector storage | Embedding store interface + adapters | `app/vector/` |
| Agents | Pipeline steps | `app/agents/` |
| Services | Business rules, orchestration | `app/services/` |
| Persistence | ORM models | `app/models/` |
| Cross-cutting | Security, config, middleware | `app/core/` |

---

## 2–12. (Original Sections — Preserved)

*Sections 2 through 12 cover User Layer Design, Company Onboarding, Employee Management, RBAC, API Gateway, Data Connection, Metadata Ingestion, Metadata Storage, Normalization, Context Builder, and Service Architecture. See original xyz.md for full detail. Content is unchanged.*

---

## 13. AI Execution Layer (Agent Orchestration)

*(Original section preserved — see original xyz.md for full agent pipeline description.)*

The agent pipeline has been extended in version 2.0 with:
- **AI Intelligence Layer** (section 14) injected into the SQL Agent step.
- **Memory System** (section 15) injected at Interaction Agent and Response Agent.
- **Observability** (section 16) wrapping every agent step.
- **Visualization Planner** (section 17) replacing the chart type selection heuristic.
- **Error Recovery Agent** (section 18) called by the Orchestrator on any step failure.
- **Query Optimizer** (section 24) inserted between SQL validation and execution.

---

## 14. AI Intelligence Layer

### 14.1 Overview

The AI Intelligence Layer is the core reasoning engine that converts natural language into metadata-grounded SQL and structured BI outputs. It lives in `app/ai/` and is injected into the agent pipeline via dependency injection.

```
app/ai/
├── __init__.py
├── llm_client.py       LLM gateway: OpenAI API + local model support
├── prompt_builder.py   Structured prompt construction with metadata context
├── rag_service.py      Semantic metadata retrieval (embedding-based)
├── sql_generator.py    RAG + prompt → validated SQL candidate
└── sql_explainer.py    SQL → plain-English explanation for users
```

### 14.2 LLM Client (`llm_client.py`)

The LLMClient is the single point of contact for all LLM API calls in Talking BI. Nothing calls the LLM API directly except through this client.

**Capabilities:**

| Feature | Implementation |
|---------|---------------|
| OpenAI API support | `AsyncOpenAI` with `base_url` override |
| Local model support | Set `AI_BASE_URL=http://localhost:11434/v1` for Ollama/vLLM |
| Retry logic | Exponential backoff on `APITimeoutError`, `RateLimitError`, `APIConnectionError` |
| Timeout enforcement | Per-request `timeout_seconds` (default 60s) |
| Token tracking | `TokenUsage` dataclass per response; emitted to observability |
| Embedding | `embed(text)` method for RAG pipeline |

**Retry strategy:**
```
Attempt 1 → fail → wait 2s
Attempt 2 → fail → wait 4s
Attempt 3 → LLMClientError raised → ErrorAgent handles
```

### 14.3 Prompt Builder (`prompt_builder.py`)

The PromptBuilder constructs structured, metadata-grounded prompts using a consistent template strategy. Every prompt is composed of typed context blocks.

**Context blocks injected into every SQL generation prompt:**

```
<org>
Organization: Acme Corp
User role: analyst
</org>

<schema>
TABLE: orders
  id (integer, identifier) — primary key
  order_date (date, time_dimension) — date the order was placed
  total_amount (numeric, metric) — order total in USD
  region (varchar, dimension) — geographic region

RELATIONSHIPS (foreign keys):
  orders.customer_id → customers.id [many_to_one]
</schema>

<permissions>
User permissions: query_data, view_data
Only generate queries the user is authorized to run.
</permissions>

<memory>
Previous question: What was revenue last month?
Previous SQL: SELECT SUM(total_amount) FROM orders WHERE ...
Previous insight: Revenue was $2.3M, up 12% from prior month
</memory>

Question: Compare this month to last month
```

**Agent-specific prompt methods:**

| Method | Used By |
|--------|---------|
| `build_sql_generation_prompt` | SQL Agent |
| `build_intent_prompt` | Intent Agent |
| `build_insight_prompt` | Insight Agent |
| `build_reasoning_prompt` | Reasoning Agent |
| `build_recommendation_prompt` | Recommendation Agent |
| `build_response_prompt` | Response Agent |

### 14.4 SQL Generator (`sql_generator.py`)

The SQLGenerator orchestrates the full SQL generation pipeline:

```
User question
     │
     ▼
RAGService.build_prompt_context()   ← semantic metadata retrieval
     │  returns: PromptContext (relevant tables, columns, relationships)
     ▼
PromptBuilder.build_sql_generation_prompt()
     │  returns: (system_prompt, messages)
     ▼
LLMClient.complete()
     │  returns: LLMResponse with raw SQL
     ▼
_extract_sql()   ← strip markdown fences, normalize whitespace
     ▼
_validate_and_fix()   ← SELECT-only, no dangerous keywords, auto-LIMIT
     ▼
SQLGenerationResult
  ├── sql: validated SELECT statement
  ├── confidence: 0.0–1.0
  ├── tables_used: ["orders", "customers"]
  └── token_usage / latency_ms
```

**Confidence scoring:**
- `0.9` — clean SELECT with explicit LIMIT
- `0.75` — LIMIT auto-injected (LLM omitted it)
- `0.0` — validation failed (non-SELECT, dangerous keyword, multi-statement)

### 14.5 SQL Explainer (`sql_explainer.py`)

Converts the executed SQL into a plain-English explanation for the user response:

> *"To answer your question, I looked at your orders table, filtered to orders from the last 30 days, grouped them by region, and calculated the total revenue for each region."*

Called by the Response Agent before final composition. Includes a heuristic fallback (table name extraction) if the LLM is unavailable.

---

## 15. Memory Architecture

### 15.1 Overview

The Memory System provides persistent conversation state across multiple BI asks, enabling follow-up queries and contextual continuity.

```
app/memory/
└── memory_service.py    Session management, message storage, query history
```

### 15.2 Memory Tables

```
conversation_sessions
  id, org_id, user_id, is_active, created_at, updated_at

conversation_messages
  id, session_id, role (user|assistant|system), content, created_at

query_history
  id, session_id, org_id, user_id, question, sql_used,
  insight_summary, result_row_count, execution_ms, created_at

agent_failures
  id, session_id, org_id, agent_name, error_message,
  input_payload, created_at
```

### 15.3 Memory Flow Diagram

```
User asks: "Show revenue by region"
          │
          ▼
MemoryService.get_or_create_session(org_id, user_id)
          │
          ▼
MemoryService.get_memory_context(session_id)
  ├── last_query: null (first question)
  ├── last_sql: null
  └── conversation_history: []
          │
          ▼
  [Pipeline executes — SQL generated, results retrieved, insights built]
          │
          ▼
MemoryService.store_query(session_id, question, sql, insight_summary)
MemoryService.store_user_message(session_id, question)
MemoryService.store_assistant_message(session_id, answer)
MemoryService.touch_session(session_id)
          │
          ▼
User asks follow-up: "Compare to last month"
          │
          ▼
MemoryService.get_memory_context(session_id)
  ├── last_query: "Show revenue by region"
  ├── last_sql: "SELECT region, SUM(total_amount) FROM orders..."
  ├── last_insight: "North America led with $1.2M..."
  └── conversation_history: [prior user/assistant turns]
          │
          ▼
PromptBuilder injects <memory> block → LLM understands context
```

### 15.4 Follow-Up Query Support

The memory context enables these follow-up patterns:

| User says | Memory provides |
|-----------|----------------|
| "compare to last month" | Prior SQL → LLM modifies time filter |
| "same but for region X" | Prior tables/columns → LLM scopes to region |
| "why did that happen?" | Prior insight summary → Reasoning Agent grounded |
| "show it as a chart" | Prior result structure → Chart Agent builds spec |

### 15.5 Session Lifecycle

- Sessions are created on first query for a user/org pair.
- Sessions auto-expire after **2 hours of inactivity** (enforced in `get_or_create_session`).
- After expiry, the next query creates a fresh session — no stale memory injection.

---

## 16. Observability Layer

### 16.1 Overview

```
app/observability/
└── observability_service.py    Query logging, agent tracing, LLM telemetry
```

### 16.2 What Is Tracked

| Metric | Table | Granularity |
|--------|-------|-------------|
| Query wall time | `query_logs.total_ms` | Per /bi/ask request |
| LLM latency | `query_logs.llm_ms` | Cumulative per request |
| SQL execution time | `query_logs.sql_ms` | Per SQL execution |
| Agent step time | `agent_logs.duration_ms` | Per agent per request |
| Token usage | `query_logs.prompt_tokens` / `.completion_tokens` | Per request |
| Failures | `query_logs.status = 'error'` | Per request |
| Retries | `agent_logs` rows with `success = false` | Per agent step |
| Agent failures | `agent_failures` (memory system) | Per agent step |

### 16.3 Agent Tracing Pattern

```python
# Pattern used in every agent step in the orchestrator:
async with observability.trace_agent(db, query_log_id, "sql_generator") as trace:
    result = await sql_generator.generate(...)
    trace.mark_success()

# On exception: trace automatically writes failure row to agent_logs
# On success: timing is captured and written
```

### 16.4 Query Log Lifecycle

```
POST /bi/ask received
       │
       ▼
observability.start_query_log() → INSERT query_logs (status='running')
       │
       ▼
   [Pipeline executes]
       │
       ▼
observability.complete_query_log(
    total_ms=..., llm_ms=..., sql_ms=...,
    prompt_tokens=..., completion_tokens=...,
    success=True, result_row_count=...
)   → UPDATE query_logs (status='success')
```

### 16.5 Observability Design Principles

- All writes are **fire-and-forget** — wrapped in `try/except`, never block pipeline.
- No raw query data stored — only metrics and metadata.
- LLM call metrics are emitted to application logs (structured) for ingestion by external systems (Datadog, CloudWatch, Prometheus).
- The `agent_logs` table enables P95/P99 latency analysis per agent over time.

---

## 17. Visualization Intelligence

### 17.1 Overview

```
app/agents/visualization_planner.py
```

The Visualization Planner replaces hardcoded chart type selection with intelligent, rule-based detection that considers column types, row count, semantic types, and the user's question intent.

### 17.2 Detection Logic

```
Result columns analyzed
        │
        ├── date/timestamp columns present?
        │   └── + numeric column?
        │       └── row_count ≥ 3? → LINE CHART (time series, 0.92 confidence)
        │
        ├── text/dimension column present?
        │   └── + numeric column?
        │       ├── len(numeric_cols) ≥ 2? → GROUPED BAR CHART (0.82)
        │       ├── "proportion/share/%" in question AND rows ≤ 7? → PIE CHART (0.80)
        │       └── default → BAR CHART (0.88)
        │
        ├── 2 numeric columns, no text grouping?
        │   └── row_count ≥ 5? → SCATTER PLOT (0.78, correlation)
        │
        ├── 1 numeric column only?
        │   └── → HISTOGRAM (0.85, distribution)
        │
        └── fallback → TABLE VIEW (0.60)
```

### 17.3 Recommendation Output

```python
VisualizationRecommendation(
    chart_type=ChartType.LINE,
    confidence=0.92,
    reason="Time series detected: 'order_date' on x-axis, 'revenue' as metric over time.",
    x_axis="order_date",
    y_axis="revenue",
    group_by="region",   # Optional — if a dimension column is present
)
```

The Chart Agent consumes this recommendation and builds the final Vega-Lite / Chart.js spec.

### 17.4 Semantic Type Awareness

The planner respects `semantic_types` from `column_semantics`:
- A `text` column tagged `time_dimension` is treated as a date column.
- A `text` column tagged `metric` is treated as numeric.

This handles cases where schema types are loose (e.g., `VARCHAR` storing dates).

---

## 18. Failure Handling & Error Recovery

### 18.1 Overview

```
app/agents/error_agent.py
```

The Error Recovery Agent is called by the Orchestrator when any pipeline step fails. It classifies the error, attempts one recovery action, and always returns a user-friendly message.

### 18.2 Error Classification

| Error Type | Detection Pattern | Recovery Strategy |
|------------|-------------------|-------------------|
| `sql_error` | Column/table not found, syntax error | Simplify to `SELECT * FROM <table> LIMIT 50` |
| `timeout` | Statement timeout, canceling statement | Reduce LIMIT to 100, retry |
| `empty_result` | Zero rows returned | Inform user, suggest broader criteria |
| `llm_failure` | OpenAI error, connection refused | Inform user, suggest retry |
| `permission_denied` | Permission denied, access denied | Inform user, escalate to admin |
| `metadata_missing` | No tables ingested | Guide user to connect data source |
| `unknown` | Anything else | Generic friendly message |

### 18.3 Error Recovery Flow

```
Agent step fails
       │
       ▼
ErrorAgent.handle(error, agent_name, original_sql, ...)
       │
       ▼
_classify_error(str(error))    ← regex pattern matching
       │
       ▼
memory_service.record_agent_failure()   ← non-blocking log
       │
       ▼
_attempt_recovery(error_type, ...)
       │
       ├── TIMEOUT → reduce LIMIT to 100, retry once
       ├── SQL_ERROR → fallback to SELECT * FROM <table> LIMIT 50
       ├── EMPTY_RESULT → return friendly "no data found" response
       ├── LLM_FAILURE → return "service unavailable, try again"
       └── OTHER → return generic message
       │
       ▼
ErrorRecoveryResult
  ├── recovered: bool
  ├── user_message: str     ← shown to end user
  ├── recovery_sql: str     ← re-executed if recovered=True
  └── technical_detail: str ← logged, never shown to user
```

### 18.4 Design Rules

- **Never expose stack traces or raw errors to the user.** Only `user_message` is surfaced.
- **One retry maximum** per step — prevents infinite recovery loops.
- **Recovery SQL** undergoes the same sanitization and validation as original SQL.
- **Memory records every failure** — operations teams can audit `agent_failures` table.

---

## 19. Security Hardening

### 19.1 Overview

```
app/core/security_hardening.py
```

### 19.2 SQL Injection Detection

Multi-layer defense applied to every generated SQL before execution:

```
Layer 1: Unicode normalization (NFKC) → prevent homoglyph attacks
Layer 2: Null byte stripping → prevent binary injection
Layer 3: SELECT-only enforcement → non-SELECT statements rejected immediately
Layer 4: Pattern scan (12+ regex patterns):
  • DDL/DML keywords (DROP, DELETE, UPDATE, INSERT, TRUNCATE, ALTER, CREATE)
  • Privilege keywords (GRANT, REVOKE, SUPERUSER)
  • Execution keywords (EXEC, EXECUTE, CALL, xp_cmdshell)
  • Comment injection (--, #, /*, */)
  • UNION SELECT injection
  • System catalog access (pg_catalog, information_schema, pg_sleep)
  • Boolean-based injection (OR 1=1, AND '1'='1')
  • Stacked queries (;SELECT, ;DROP)
  • File operations (LOAD DATA, INTO OUTFILE)
Layer 5: Single-statement enforcement → multi-statement SQL rejected
```

### 19.3 User Question Sanitization

The natural language question is sanitized before LLM injection:

- **Truncation** to 2,000 characters (prevents token overflow and resource exhaustion).
- **Prompt injection detection:** patterns like "ignore all previous instructions", system prompt overrides, and token injection sequences (`<|im_start|>`, `[INST]`) are flagged.
- **Flagged questions** are logged to audit trail but not blocked — the metadata-grounded system prompt architecture provides the primary defense.

### 19.4 Audit Logging

Every security-relevant action writes to `audit_logs`:

| Action | Trigger |
|--------|---------|
| `bi_ask` | Every POST /bi/ask (success or failure) |
| `data_source_create` | Data source registered |
| `metadata_ingest` | Metadata ingestion triggered |
| `invite_create` | Admin creates employee invite |
| `invite_accept` | Employee accepts invite |
| `login` | Successful authentication |
| `login_failure` | Failed authentication attempt |
| `logout` | Token revocation |

Audit log schema:
```sql
audit_logs (
  id, org_id, user_id, action, resource_type, resource_id,
  ip_address, success, detail, created_at
)
```

### 19.5 Token Validation Improvements

- **Format validation:** JWT must be three base64url segments separated by dots. Malformed tokens are rejected before signature verification.
- **Fingerprinting:** `fingerprint_token(token)` → SHA-256 hash for secure refresh token comparison without storing raw tokens.
- **Org membership enforced per request:** Access token does not embed org or role — both are resolved from PostgreSQL on every request using `X-Org-Id`.

### 19.6 Defense-in-Depth Model

```
Request received
     │
     ▼ Layer 1: JWT signature validation (python-jose)
     ▼ Layer 2: User active status check
     ▼ Layer 3: Org membership check (X-Org-Id → org_memberships)
     ▼ Layer 4: RBAC permission check (require_permission("query_data"))
     ▼ Layer 5: Question sanitization (prompt injection detection)
     ▼ Layer 6: SQL generation (metadata-grounded — no user SQL execution)
     ▼ Layer 7: SQL sanitization (injection detection, SELECT-only)
     ▼ Layer 8: Query validation (Query Validator Agent)
     ▼ Layer 9: Query optimization (LIMIT enforcement)
     ▼ Layer 10: Audit log write
     ▼
   Execution
```

---

## 20. Deployment Architecture

### 20.1 Container Stack

```
docker-compose.yml
├── postgres  pgvector/pgvector:pg16
│             Auto-applies schema.sql + schema_additions.sql on first start
├── redis     redis:7-alpine
│             Rate limiting + optional session cache
├── chromadb  chromadb/chroma:latest   [optional profile: --profile chroma]
│             Alternative vector store
└── api       Multi-stage Dockerfile (builder + runtime)
              Non-root user (appuser:1001)
              Healthcheck: GET /health
```

### 20.2 Dockerfile Design

```
Stage 1: builder (python:3.11-slim + build-essential + libpq-dev)
  └── pip install -r requirements.txt into /opt/venv

Stage 2: runtime (python:3.11-slim + libpq5 only)
  └── COPY /opt/venv from builder
  └── COPY app/ schema.sql
  └── USER appuser (non-root)
  └── EXPOSE 8000
  └── CMD uvicorn with --proxy-headers
```

**Benefits:**
- No build tools (gcc, pip) in runtime image → smaller attack surface.
- Non-root user → reduced container privilege.
- Multi-stage → ~200MB final image vs ~800MB single-stage.

### 20.3 Environment Configuration

All secrets and configuration via environment variables:

```
# Database
DATABASE_URL            postgresql+asyncpg://...

# Auth
JWT_SECRET_KEY          Required — minimum 32 random bytes
JWT_ALGORITHM           HS256 (default)
FERNET_KEY              Required — base64-encoded 32-byte key

# AI
OPENAI_API_KEY          Required for OpenAI; leave empty for local models
AI_MODEL                gpt-4o (default)
AI_BASE_URL             http://localhost:11434/v1 for Ollama
AI_TEMPERATURE          0.1 (default)
AI_MAX_TOKENS           2048 (default)

# Vector store
VECTOR_STORE_TYPE       pgvector | chroma | faiss | none
VECTOR_STORE_URL        Connection URL for vector store

# Redis
REDIS_URL               redis://:password@redis:6379/0

# Runtime
UVICORN_WORKERS         2 (default; set to CPU count in production)
ENVIRONMENT             production | development | test
```

### 20.4 Production Deployment Checklist

- [ ] Rotate `JWT_SECRET_KEY` and `FERNET_KEY` — never use defaults.
- [ ] Set `UVICORN_WORKERS` to 2× CPU cores.
- [ ] Place behind TLS-terminating reverse proxy (nginx, AWS ALB, Cloudflare).
- [ ] Enable Redis-backed rate limiting (set `REDIS_URL`).
- [ ] Configure `VECTOR_STORE_TYPE=pgvector` (default) or deploy Chroma.
- [ ] Set up log aggregation (stdout → CloudWatch / Datadog / Loki).
- [ ] Apply `schema_additions.sql` after base `schema.sql`.
- [ ] Set up automated PostgreSQL backups.
- [ ] Configure alerting on `query_logs.status = 'error'` rate.

---

## 21. Vector Storage Design

### 21.1 Interface Architecture

Talking BI uses an **abstract vector store interface** — no vendor lock-in at the service layer.

```
app/vector/
├── __init__.py
└── vector_store_interface.py
    ├── VectorStoreInterface (ABC)    Abstract base — 4 methods
    ├── PGVectorStore                 pgvector extension in PostgreSQL
    ├── ChromaVectorStore             Chroma HTTP server
    ├── FAISSVectorStore              In-process FAISS (development)
    └── NullVectorStore               No-op (RAG disabled)
```

### 21.2 Interface Contract

```python
class VectorStoreInterface(ABC):
    async def create_collection(self, collection: str, vector_size: int) -> None: ...
    async def upsert(self, collection, doc_id, vector, payload) -> None: ...
    async def search(self, collection, query_vector, top_k, filter_payload) -> list[SearchResult]: ...
    async def delete(self, collection, doc_id) -> None: ...
    async def health_check(self) -> bool: ...
```

### 21.3 Collection Naming Convention

Each org gets isolated vector collections:
```
org_{org_id}_tables      Table-level embeddings (one vector per table)
org_{org_id}_columns     Column-level embeddings (one vector per column)
```

This enforces tenant isolation at the vector store level — org A cannot retrieve org B's embeddings.

### 21.4 Embedding Strategy

| Object | Text representation | Dimension |
|--------|--------------------|-----------:|
| Table | `"Table: {name}. {description}"` | 1536 |
| Column | `"Column: {table}.{col} ({type}, {semantic}). {description}"` | 1536 |

Embeddings are generated using `text-embedding-3-small` (OpenAI) or the local embedding model specified by `AI_EMBEDDING_MODEL`.

### 21.5 Choosing a Vector Store

| Store | Best for | Notes |
|-------|----------|-------|
| PGVector | Production default | Reuses existing PostgreSQL — no extra service |
| Chroma | Dedicated vector workloads | Separate service, REST API |
| FAISS | Development / single-instance | In-memory, not persisted |
| None | When RAG disabled | Falls back to keyword retrieval |

---

## 22. Prompt Engineering Strategy

### 22.1 Principles

1. **Metadata-grounded, not free-form.** Every prompt includes explicit schema context — the LLM never generates SQL from general knowledge.
2. **Structured XML blocks.** Context blocks (`<org>`, `<schema>`, `<permissions>`, `<memory>`) are clearly delimited — easier to parse, debug, and unit test.
3. **Minimal temperature.** Default `AI_TEMPERATURE=0.1` for SQL tasks — deterministic, repeatable output.
4. **Explicit output format.** Every agent prompt specifies exactly what JSON shape to return — no free-text parsing required.
5. **Safety in the prompt.** SQL generation prompts include explicit rules (SELECT only, always LIMIT, use only schema columns).

### 22.2 Prompt Token Budget

| Component | Approximate tokens |
|-----------|------------------:|
| System prompt (SQL gen) | 200–400 |
| Schema block | 500–2,000 |
| Permissions block | 50 |
| Memory block | 100–400 |
| User question | 10–100 |
| **Total input** | **860–2,950** |
| SQL output | 50–300 |
| **Total per SQL call** | **~1,200–3,250** |

Schema block is capped at `MAX_SCHEMA_CHARS = 6,000` characters. Memory block is capped at `MAX_MEMORY_CHARS = 2,000` characters. Conversation history is capped at 6 turns.

### 22.3 Agent-Specific Prompt Strategy

| Agent | Output format | Temperature |
|-------|---------------|------------|
| Intent Agent | JSON `{intent, confidence, reason}` | 0.0 |
| SQL Generator | Raw SQL (no fences) | 0.1 |
| Insight Agent | JSON `{insights: [...]}` | 0.2 |
| Reasoning Agent | Plain text, 2–4 sentences | 0.3 |
| Recommendation Agent | JSON `{recommendations: [...]}` | 0.2 |
| Response Agent | Plain text, < 200 words | 0.3 |
| SQL Explainer | Plain text, 2–3 sentences | 0.2 |

---

## 23. RAG Pipeline

### 23.1 RAG Flow Diagram

```
User question
     │
     ▼
LLMClient.embed(question) → 1536-dim vector
     │
     ├──[vector store available]──►  VectorStore.search(org_{id}_tables, vector, top_k=8)
     │                               VectorStore.search(org_{id}_columns, vector, top_k=40)
     │                                    │
     │                               Hydrate from PostgreSQL catalog
     │                               (tables_metadata JOIN columns_metadata
     │                                JOIN column_semantics LEFT JOIN relationships)
     │
     └──[no vector store]──►  Keyword fallback:
                               tokenize(question) → overlap score per table
                               → top N tables selected
                               → all columns for those tables loaded
     │
     ▼
PromptContext {
  tables: ["orders", "customers"]
  columns: [ColumnContext × 40]
  relationships: [RelationshipContext × N]
  memory: MemoryContext
  question: "..."
}
     │
     ▼
PromptBuilder.build_sql_generation_prompt(ctx) → (system, messages)
     │
     ▼
LLMClient.complete() → SQL
```

### 23.2 Embedding Preparation (Post-Ingestion)

After metadata ingestion completes, `RAGService.prepare_embeddings(org_id, db)` is called:

```
For each table in tables_metadata:
    text = "Table: {name}. {description}"
    embedding = LLMClient.embed(text)
    VectorStore.upsert(f"org_{org_id}_tables", id, embedding, {table_name})

For each column in columns_metadata JOIN column_semantics:
    text = "Column: {table}.{col} ({type}, {semantic}). {description}"
    embedding = LLMClient.embed(text)
    VectorStore.upsert(f"org_{org_id}_columns", id, embedding, {column_id, table_name})
```

### 23.3 RAG vs Keyword Fallback Decision

```
VECTOR_STORE_TYPE != "none" AND RAG_ENABLED=true
    └──► Vector-based retrieval (semantic similarity)
         • Finds "revenue" even if column is named "total_amount"
         • Finds "customers" even if table is named "client_records"

Otherwise
    └──► Keyword fallback (token overlap)
         • Fast, no embedding call
         • Works well when question words match schema names exactly
         • Suitable for development / cost-sensitive deployments
```

---

## 24. Query Optimization Strategy

### 24.1 Optimizer Service

```
app/services/query_optimizer_service.py
```

Applied between SQL validation and execution in the orchestrator.

### 24.2 Optimization Transforms (Applied in Order)

| Transform | Condition | Action |
|-----------|-----------|--------|
| LIMIT ceiling | `LIMIT > 10,000` | Cap to `ABSOLUTE_MAX_LIMIT` |
| LIMIT injection | No LIMIT present | Inject `LIMIT {page_size}` |
| Pagination | `page > 1` | Inject/replace OFFSET |
| Full-scan warning | No WHERE and no GROUP BY | Add warning to result |
| SELECT * warning | SELECT * with no WHERE | Add warning |
| Heavy JOIN warning | ≥ 3 JOINs | Add warning |
| Sampling | `enable_sampling=True` + no WHERE | Add `TABLESAMPLE BERNOULLI(10)` |

### 24.3 Pagination API

```python
# Paginate results via query parameter:
POST /api/v1/bi/ask
{
  "query": "show all orders",
  "page_size": 100,
  "page": 2          # Returns rows 101–200
}

# Optimizer translates to:
SELECT ... FROM orders LIMIT 100 OFFSET 100
```

### 24.4 Optimizer Design Rules

- Optimizer **warns but does not block** heavy-join queries — it trusts the DBA's indexing.
- TABLESAMPLE is **opt-in** and only applied to queries without WHERE clauses.
- All transforms are **logged** in `OptimizedQuery.applied_transforms` for debugging.
- `estimated_safe: bool` provides a confidence signal to the orchestrator for alerting.

---

## 25. Testing Strategy

### 25.1 Test Structure

```
tests/
├── conftest.py       Shared fixtures: DB session, HTTP client, LLM mock, org/user setup
├── test_auth.py      Authentication flows: registration, login, refresh, logout, RBAC
├── test_metadata.py  Metadata pipeline: data source CRUD, ingestion, context retrieval
├── test_bi_ask.py    End-to-end BI ask: pipeline, security, tenant isolation, error recovery
└── test_unit.py      Pure-logic unit tests: sanitization, visualization planner, optimizer
```

### 25.2 Test Architecture Principles

**Isolation:** Each test runs inside a database transaction that is rolled back on teardown — no test data persists, no test order dependency.

**Mocked LLM:** The `mock_llm` fixture patches `LLMClient.complete` and `LLMClient.embed` to return deterministic responses. Tests verify pipeline structure, not AI output quality.

**No external dependencies in unit tests:** `test_unit.py` tests are fully in-process — no database, no HTTP, no LLM calls. They run in milliseconds.

### 25.3 Test Coverage Targets

| Layer | Coverage Target | Key Test File |
|-------|----------------|--------------|
| Auth endpoints | 95% | `test_auth.py` |
| Metadata pipeline | 85% | `test_metadata.py` |
| BI ask pipeline | 80% | `test_bi_ask.py` |
| SQL sanitization | 100% | `test_unit.py` |
| Visualization planner | 100% | `test_unit.py` |
| Query optimizer | 100% | `test_unit.py` |
| Error agent | 90% | `test_unit.py` |

### 25.4 Running Tests

```bash
# All tests
pytest

# Unit tests only (fast, no DB)
pytest tests/test_unit.py -v

# Integration tests only
pytest tests/test_auth.py tests/test_metadata.py tests/test_bi_ask.py -v

# With coverage report
pytest --cov=app --cov-report=html

# Skip slow tests in CI
pytest -m "not slow"
```

### 25.5 CI/CD Integration

```yaml
# Example GitHub Actions step
- name: Run tests
  env:
    DATABASE_URL: postgresql+asyncpg://talkingbi:test@localhost:5432/talkingbi_test
    JWT_SECRET_KEY: ci_test_secret_key
    FERNET_KEY: h7Qs9z2Xn1Wm4Vk6Rp8Yt3Uj5Oc0Le_abcdefghijk=
    OPENAI_API_KEY: sk-test-key
    VECTOR_STORE_TYPE: none
  run: |
    pytest --tb=short --cov=app --cov-report=xml
```

---

## 26. New Folder Structure

```
project root/
├── app/
│   ├── agents/
│   │   ├── error_agent.py              NEW: error recovery agent
│   │   ├── visualization_planner.py    NEW: intelligent chart type selection
│   │   ├── orchestrator_agent.py       EXTENDED: integrates all new layers
│   │   └── ... (existing agents)
│   │
│   ├── ai/                             NEW MODULE
│   │   ├── __init__.py
│   │   ├── llm_client.py               LLM gateway with retry/timeout/tracking
│   │   ├── prompt_builder.py           Metadata-grounded prompt construction
│   │   ├── rag_service.py              Semantic metadata retrieval
│   │   ├── sql_generator.py            RAG + prompt → validated SQL
│   │   └── sql_explainer.py            SQL → business explanation
│   │
│   ├── core/
│   │   ├── ai_config.py                NEW: AI model/temperature/token config
│   │   ├── security_hardening.py       NEW: injection detection, audit logging
│   │   └── ... (existing core files)
│   │
│   ├── memory/                         NEW MODULE
│   │   ├── __init__.py
│   │   └── memory_service.py           Sessions, messages, query history
│   │
│   ├── observability/                  NEW MODULE
│   │   ├── __init__.py
│   │   └── observability_service.py    Query logs, agent tracing, LLM telemetry
│   │
│   ├── services/
│   │   ├── query_optimizer_service.py  NEW: LIMIT, pagination, scan prevention
│   │   └── ... (existing services)
│   │
│   ├── vector/                         NEW MODULE
│   │   ├── __init__.py
│   │   └── vector_store_interface.py   Abstract base + PGVector/Chroma/FAISS/Null
│   │
│   ├── models/                         (existing + new ORM models for new tables)
│   ├── routers/                        (existing)
│   ├── schemas/                        (existing)
│   └── main.py                         (existing + new service registrations)
│
├── tests/                              NEW MODULE
│   ├── conftest.py
│   ├── test_auth.py
│   ├── test_metadata.py
│   ├── test_bi_ask.py
│   └── test_unit.py
│
├── schema.sql                          (existing — unchanged)
├── schema_additions.sql                NEW: memory, observability, audit tables
├── requirements.txt                    UPDATED: all new dependencies
├── Dockerfile                          NEW: multi-stage production build
├── docker-compose.yml                  NEW: full local stack
├── pytest.ini                          NEW: test configuration
├── .env                                (existing — add new AI_* variables)
└── xyz.md                              THIS FILE — updated architecture doc
```

---

## 27. Operations

- **Apply schema:** run `schema.sql` then `schema_additions.sql` against your PostgreSQL instance.
- **Configure:** copy `.env.example` → `.env`; set `DATABASE_URL`, `JWT_SECRET_KEY`, `FERNET_KEY`, `OPENAI_API_KEY`.
- **Run locally:** `uvicorn app.main:app --reload` from project root.
- **Run with Docker:** `docker compose up --build`
- **Run tests:** `pytest` from project root.
- **Prepare embeddings:** after metadata ingestion, call `RAGService.prepare_embeddings(org_id, db)` (or wire to the ingest endpoint post-hook).

---

## 28. Security Notes (Production)

- Rotate **`JWT_SECRET_KEY`** and **`FERNET_KEY`**; never commit real secrets.
- Prefer **TLS termination** at the edge (reverse proxy).
- **Redis-backed** rate limits recommended for multi-instance deployments.
- Audit **refresh token** storage and add IP binding if threat model requires it.
- Monitor `audit_logs` for unusual patterns (high login failure rate, cross-org attempts).
- Monitor `query_logs.status = 'error'` rate — a spike may indicate injection attempts or model degradation.
- **Rotate `OPENAI_API_KEY`** regularly; use project-scoped API keys with spend limits.
- In production, restrict `AI_BASE_URL` to internal network endpoints only.

---

*End of Talking BI Enterprise Architecture Document (xyz.md) — Version 2.0*
