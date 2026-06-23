"""
Temporary storage for OAuth state between /google/login and /google/callback.

We store the OAuth `state` parameter so we can verify that the callback
comes from the same browser session that initiated login. This prevents
CSRF attacks on the OAuth flow.

Note: PKCE (code_verifier) is NOT used here because web apps with a
client_secret can rely on the client_secret for security instead of PKCE.
"""
import logging
import time
from typing import Optional

logger = logging.getLogger(__name__)

_STATE_TTL_SECONDS = 600
_memory_store: dict[str, dict] = {}


def _cleanup_expired() -> None:
    now = time.time()
    expired = [k for k, v in _memory_store.items() if now - v["created_at"] > _STATE_TTL_SECONDS]
    for key in expired:
        del _memory_store[key]


async def store_oauth_state(state: str, code_verifier: Optional[str] = None) -> None:
    """Save OAuth state parameter for CSRF validation."""
    _cleanup_expired()
    payload = {
        "state": state,
        "code_verifier": code_verifier,  # may be None
        "created_at": time.time(),
    }

    try:
        from app.core.redis_client import cache_set
        if await cache_set(f"oauth_state:{state}", payload, ttl_seconds=_STATE_TTL_SECONDS):
            logger.debug(f"OAuth state stored in Redis: {state[:8]}...")
            return
    except Exception as e:
        logger.debug(f"Redis oauth state store skipped: {e}")

    _memory_store[state] = payload
    logger.debug(f"OAuth state stored in memory: {state[:8]}...")


async def pop_oauth_state(state: str) -> Optional[str]:
    """
    Validate and consume OAuth state. Returns the code_verifier (may be None).

    Returns None ONLY if the state was never registered (CSRF attempt).
    Returns "" (empty string) if state was valid but had no code_verifier.
    This allows the caller to distinguish "invalid state" from "valid, no PKCE".
    """
    _cleanup_expired()

    # Try Redis first
    try:
        from app.core.redis_client import cache_get, cache_delete
        key = f"oauth_state:{state}"
        payload = await cache_get(key)
        if payload is not None:
            await cache_delete(key)
            if time.time() - payload.get("created_at", 0) <= _STATE_TTL_SECONDS:
                logger.debug(f"OAuth state validated from Redis: {state[:8]}...")
                return payload.get("code_verifier") or ""  # "" = valid, no PKCE
    except Exception as e:
        logger.debug(f"Redis oauth state load skipped: {e}")

    # Fallback to memory store
    entry = _memory_store.pop(state, None)
    if not entry:
        logger.warning(f"OAuth state not found (CSRF or expired): {state[:8]}...")
        return None  # Truly invalid

    if time.time() - entry["created_at"] > _STATE_TTL_SECONDS:
        logger.warning(f"OAuth state expired: {state[:8]}...")
        return None

    logger.debug(f"OAuth state validated from memory: {state[:8]}...")
    return entry.get("code_verifier") or ""  # "" = valid, no PKCE
