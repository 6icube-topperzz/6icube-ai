import redis.asyncio as aioredis
import json
from app.config import get_settings

_redis: aioredis.Redis = None


async def get_redis() -> aioredis.Redis:
    global _redis
    if _redis is None:
        settings = get_settings()
        _redis = aioredis.Redis.from_url(
            settings.UPSTASH_REDIS_URL,
            password=settings.UPSTASH_REDIS_TOKEN,
            decode_responses=True
        )
    return _redis


async def get_session(session_id: str) -> dict | None:
    r = await get_redis()
    data = await r.get(f"session:{session_id}")
    return json.loads(data) if data else None


async def set_session(session_id: str, data: dict, ttl_seconds: int = 1800):
    r = await get_redis()
    await r.setex(f"session:{session_id}", ttl_seconds, json.dumps(data))


async def delete_session(session_id: str):
    r = await get_redis()
    await r.delete(f"session:{session_id}")
