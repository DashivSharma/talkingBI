"""Password hashing, JWT access/refresh tokens, and secret encryption helpers."""

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from cryptography.fernet import Fernet, InvalidToken
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
settings = get_settings()


def hash_password(plain: str) -> str:
    return pwd_context.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def _fernet() -> Fernet:
    return Fernet(settings.fernet_key.encode() if isinstance(settings.fernet_key, str) else settings.fernet_key)


def encrypt_secret(plain: str) -> bytes:
    return _fernet().encrypt(plain.encode("utf-8"))


def decrypt_secret(blob: bytes) -> str:
    try:
        return _fernet().decrypt(blob).decode("utf-8")
    except InvalidToken as e:
        raise ValueError("Unable to decrypt secret — wrong FERNET_KEY or corrupted data") from e


def create_access_token(
    subject: dict[str, Any],
    expires_delta: Optional[timedelta] = None,
) -> str:
    to_encode = subject.copy()
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    )
    to_encode.update({"exp": expire, "typ": "access"})
    return jwt.encode(to_encode, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def create_refresh_token_jti() -> str:
    """Opaque refresh token string (store hash in DB)."""
    import secrets

    return secrets.token_urlsafe(48)


def decode_token(token: str) -> dict[str, Any]:
    if len(token) > 8192:
        raise JWTError("Token length invalid")
    return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])


def safe_decode_token(token: str) -> Optional[dict[str, Any]]:
    try:
        payload = decode_token(token)
        if "sub" not in payload or "email" not in payload:
            return None
        return payload
    except JWTError:
        return None


_SQL_INJECTION_PATTERNS = re.compile(
    r"(--|/\*|\*/|;|\bunion\s+select\b|\binformation_schema\b|\bpg_sleep\b|\bdrop\b|\bdelete\b)",
    flags=re.I,
)


def detect_sql_injection_attempt(text: str) -> bool:
    return bool(_SQL_INJECTION_PATTERNS.search(text))


def sanitize_sql_text(sql: str) -> str:
    return sql.replace("\x00", "").strip()
