"""
app/core/security_hardening.py

Security Hardening Layer — SQL injection detection, query sanitization,
and audit logging for Talking BI.

Integrates with:
- Query Validator Agent (blocks dangerous SQL before execution)
- BI Ask router (audit every request)
- Auth dependencies (token validation improvements)

All functions are pure and synchronous except audit_log_request
(async DB write).

Design:
- Defense in depth: hardening runs BEFORE query optimizer and execution.
- Explicit allowlist approach: only SELECT is permitted, everything else blocked.
- Audit log writes are fire-and-forget (non-blocking).
"""

from __future__ import annotations

import hashlib
import logging
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID, uuid4

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# SQL injection detection
# ---------------------------------------------------------------------------

# Patterns that must never appear in user-submitted or LLM-generated SQL
_INJECTION_PATTERNS = [
    # DDL and DML
    re.compile(r"\b(DROP|DELETE|UPDATE|INSERT|TRUNCATE|ALTER|CREATE|REPLACE)\b", re.IGNORECASE),
    # Privilege escalation
    re.compile(r"\b(GRANT|REVOKE|SUPERUSER|ROLE)\b", re.IGNORECASE),
    # Stored procedure / shell execution
    re.compile(r"\b(EXEC|EXECUTE|CALL|PROCEDURE|FUNCTION|xp_cmdshell)\b", re.IGNORECASE),
    # Comment-based injection
    re.compile(r"(;--|#|/\*|\*/)", re.IGNORECASE),
    # UNION-based injection (allowed in legitimate GROUP BY but blocked for safety)
    re.compile(r"\bUNION\s+(ALL\s+)?SELECT\b", re.IGNORECASE),
    # System catalog access
    re.compile(r"\b(pg_catalog|information_schema|pg_sleep|pg_read_file)\b", re.IGNORECASE),
    # String termination tricks
    re.compile(r"('|\")\s*(OR|AND)\s+('|\")?\d+('|\")?\s*=\s*('|\")?\d+", re.IGNORECASE),
    # Stacked queries
    re.compile(r";\s*(SELECT|INSERT|UPDATE|DELETE|DROP|CREATE)", re.IGNORECASE),
    # File operations
    re.compile(r"\b(LOAD\s+DATA|INTO\s+OUTFILE|INTO\s+DUMPFILE)\b", re.IGNORECASE),
]

# SELECT-only allowlist — the only statement type permitted
_SELECT_ONLY_RE = re.compile(r"^\s*SELECT\b", re.IGNORECASE)


@dataclass
class SQLSanitizationResult:
    """Result of the SQL sanitization check."""
    is_safe: bool
    violations: list[str]
    sanitized_sql: Optional[str]   # Cleaned SQL if safe; None if rejected


def detect_sql_injection(sql: str) -> list[str]:
    """
    Scan a SQL string for injection patterns.

    Returns:
        List of violation descriptions (empty = clean).
    """
    violations = []

    for pattern in _INJECTION_PATTERNS:
        match = pattern.search(sql)
        if match:
            violations.append(
                f"Blocked pattern '{match.group()}' at position {match.start()}"
            )

    return violations


def sanitize_sql(sql: str) -> SQLSanitizationResult:
    """
    Full sanitization pipeline for a SQL string.

    Steps:
    1. Normalize unicode (prevent homoglyph attacks).
    2. Strip null bytes.
    3. Verify SELECT-only.
    4. Detect injection patterns.
    5. Verify single statement (no stacking).

    Returns:
        SQLSanitizationResult — caller must check is_safe before executing.
    """
    violations: list[str] = []

    # Step 1: Unicode normalization (NFKC → canonical form)
    normalized = unicodedata.normalize("NFKC", sql)

    # Step 2: Strip null bytes (common in binary injection attempts)
    cleaned = normalized.replace("\x00", "")

    # Step 3: SELECT-only check
    if not _SELECT_ONLY_RE.match(cleaned):
        violations.append("SQL must begin with SELECT — other statement types are forbidden.")
        return SQLSanitizationResult(
            is_safe=False,
            violations=violations,
            sanitized_sql=None,
        )

    # Step 4: Injection pattern scan
    injection_violations = detect_sql_injection(cleaned)
    violations.extend(injection_violations)

    # Step 5: Multi-statement check (stacked queries)
    # Split on semicolons and check that only one statement exists
    statements = [s.strip() for s in cleaned.split(";") if s.strip()]
    if len(statements) > 1:
        violations.append(
            f"Multi-statement SQL detected ({len(statements)} statements) — "
            "only single SELECT permitted."
        )

    is_safe = len(violations) == 0
    return SQLSanitizationResult(
        is_safe=is_safe,
        violations=violations,
        sanitized_sql=cleaned if is_safe else None,
    )


# ---------------------------------------------------------------------------
# User input sanitization (for the question field)
# ---------------------------------------------------------------------------

# Maximum question length (prevent prompt injection via extremely long inputs)
MAX_QUESTION_LENGTH = 2000

# Prompt injection patterns in user questions
_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+a", re.IGNORECASE),
    re.compile(r"(system\s+prompt|system\s+message):", re.IGNORECASE),
    re.compile(r"<\|im_start\|>|<\|im_end\|>", re.IGNORECASE),  # token injection
    re.compile(r"\[INST\]|\[/INST\]", re.IGNORECASE),           # Llama token injection
]


def sanitize_user_question(question: str) -> tuple[str, list[str]]:
    """
    Sanitize the user's natural language question.

    Returns:
        (sanitized_question, list_of_warnings)
        Warnings are logged but do not block the request.
    """
    warnings: list[str] = []

    # Truncate
    if len(question) > MAX_QUESTION_LENGTH:
        question = question[:MAX_QUESTION_LENGTH]
        warnings.append(f"Question truncated to {MAX_QUESTION_LENGTH} characters.")

    # Unicode normalize
    question = unicodedata.normalize("NFKC", question)

    # Strip null bytes
    question = question.replace("\x00", "")

    # Check for prompt injection patterns
    for pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(question):
            warnings.append(
                f"Potential prompt injection pattern detected in question. "
                "Input has been flagged."
            )
            # Log but do not block — the metadata-grounded system prompt
            # prevents actual injection; we flag for audit.
            logger.warning("Prompt injection pattern in question from user: %.100s", question)
            break

    return question.strip(), warnings


# ---------------------------------------------------------------------------
# Audit logging
# ---------------------------------------------------------------------------


async def audit_log_request(
    db,                         # AsyncSession
    org_id: UUID,
    user_id: UUID,
    action: str,                # e.g. "bi_ask", "data_source_create", "invite_accept"
    resource_type: str,         # e.g. "query", "data_source", "user"
    resource_id: Optional[str],
    ip_address: Optional[str],
    success: bool,
    detail: Optional[str] = None,
) -> None:
    """
    Write a structured audit log entry.

    Called from routers after permission checks pass.
    Non-blocking — errors here must never surface to callers.
    """
    from sqlalchemy import text

    try:
        await db.execute(
            text(
                """
                INSERT INTO audit_logs
                    (id, org_id, user_id, action, resource_type, resource_id,
                     ip_address, success, detail, created_at)
                VALUES
                    (:id, :org_id, :user_id, :action, :resource_type, :resource_id,
                     :ip_address, :success, :detail, NOW())
                """
            ),
            {
                "id": str(uuid4()),
                "org_id": str(org_id),
                "user_id": str(user_id),
                "action": action,
                "resource_type": resource_type,
                "resource_id": resource_id,
                "ip_address": ip_address,
                "success": success,
                "detail": (detail or "")[:500],
            },
        )
        await db.commit()
    except Exception as exc:
        logger.error("Audit log write failed: %s", exc)


# ---------------------------------------------------------------------------
# Token validation helpers (extend existing auth_service)
# ---------------------------------------------------------------------------


def fingerprint_token(token: str) -> str:
    """
    SHA-256 fingerprint of a raw token string.
    Used for secure comparison without storing raw tokens.
    """
    return hashlib.sha256(token.encode()).hexdigest()


def validate_token_format(token: str) -> bool:
    """
    Basic JWT format check — three base64url segments separated by dots.
    Does NOT verify signature (that is done by python-jose in auth_service).
    """
    parts = token.split(".")
    if len(parts) != 3:
        return False
    # Each part must be non-empty and contain only base64url characters
    b64url_re = re.compile(r"^[A-Za-z0-9_\-]+=*$")
    return all(b64url_re.match(p) for p in parts)
