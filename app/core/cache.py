"""
Redis cache scaffold (optional).

Set `REDIS_URL` to enable. Call `get_redis()` from services when implementing distributed rate limits or token blocklists.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional

from app.core.config import get_settings

if TYPE_CHECKING:
    import redis.asyncio as aioredis


_client: Optional["aioredis.Redis"] = None


async def get_redis() -> Optional[Any]:
    """Return shared async Redis client or None if not configured."""
    global _client
    settings = get_settings()
    if not settings.redis_url:
        return None
    if _client is None:
        import redis.asyncio as aioredis

        _client = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def close_redis() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
