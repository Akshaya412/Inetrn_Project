import redis.asyncio as aioredis
from app.core.config import settings
import json
import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

_redis_client: Optional[aioredis.Redis] = None
_redis_available = True  # tracks if Redis was reachable


async def get_redis() -> Optional[aioredis.Redis]:
    """Return Redis client, or None if Redis is unavailable (graceful degradation)."""
    global _redis_client, _redis_available

    if not _redis_available:
        return None

    if _redis_client is None:
        try:
            client = await aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
            await client.ping()  # verify connectivity
            _redis_client = client
            logger.info("✅ Redis connected")
        except Exception as e:
            logger.warning(f"⚠️  Redis not available ({e}) — caching disabled, running without Redis")
            _redis_available = False
            return None

    return _redis_client


async def cache_set(key: str, value: Any, ttl_seconds: int = 300) -> bool:
    """Store a value in Redis with optional TTL. No-op if Redis unavailable."""
    try:
        client = await get_redis()
        if client is None:
            return False
        serialized = json.dumps(value) if not isinstance(value, str) else value
        await client.setex(key, ttl_seconds, serialized)
        return True
    except Exception as e:
        logger.error(f"Redis SET error for key {key}: {e}")
        return False


async def cache_get(key: str) -> Optional[Any]:
    """Retrieve a value from Redis. Returns None if Redis unavailable."""
    try:
        client = await get_redis()
        if client is None:
            return None
        raw = await client.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return raw
    except Exception as e:
        logger.error(f"Redis GET error for key {key}: {e}")
        return None


async def cache_delete(key: str) -> bool:
    try:
        client = await get_redis()
        if client is None:
            return False
        await client.delete(key)
        return True
    except Exception as e:
        logger.error(f"Redis DELETE error for key {key}: {e}")
        return False


async def cache_invalidate_pattern(pattern: str) -> int:
    """Delete all keys matching a pattern."""
    try:
        client = await get_redis()
        if client is None:
            return 0
        keys = await client.keys(pattern)
        if keys:
            return await client.delete(*keys)
        return 0
    except Exception as e:
        logger.error(f"Redis pattern delete error for {pattern}: {e}")
        return 0


async def publish_event(channel: str, data: dict) -> None:
    """Publish a message to a Redis pub/sub channel."""
    try:
        client = await get_redis()
        if client is None:
            return
        await client.publish(channel, json.dumps(data))
    except Exception as e:
        logger.error(f"Redis PUBLISH error on channel {channel}: {e}")


async def close_redis():
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None
