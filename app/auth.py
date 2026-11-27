import time
from collections import defaultdict, deque
from fastapi import HTTPException, Security, Request
from fastapi.security import APIKeyHeader
from app.config import get_settings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

# In-memory stores with fallback
_rate_store: dict = defaultdict(deque)
_idem_store: dict = {}


def _redis():
    s = get_settings()
    if s.USE_IN_MEMORY_FALLBACK:
        return None
    try:
        import redis.asyncio as redis
        return redis.from_url(s.REDIS_URL)
    except Exception:
        return None


async def validate_api_key(api_key: str = Security(api_key_header)):
    s = get_settings()
    if api_key != s.API_KEY:
        raise HTTPException(status_code=401, detail="Invalid API Key")
    return api_key


async def rate_limit(request: Request, api_key: str = Security(api_key_header)):
    s = get_settings()
    key = api_key or "anon"
    r = _redis()
    now = time.time()
    window = s.RATE_WINDOW
    limit = s.RATE_LIMIT
    if r is not None:
        try:
            pipe = r.pipeline()
            k = f"rl:{key}"
            pipe.zremrangebyscore(k, 0, now - window)
            pipe.zcard(k)
            pipe.zadd(k, {str(now): now})
            pipe.expire(k, window)
            res = await pipe.execute()
            count = res[1]
            if count >= limit:
                await r.zrem(k, str(now))
                retry = int(window - (now - (await r.zrange(k, 0, 0, withscores=True) or [(None, now)])[0][1])) if False else window
                raise HTTPException(status_code=429, detail="Rate limit exceeded", headers={"Retry-After": str(window)})
            return
        except Exception:
            pass
    # fallback in-memory sliding window
    dq = _rate_store[key]
    while dq and dq[0] <= now - window:
        dq.popleft()
    if len(dq) >= limit:
        raise HTTPException(status_code=429, detail="Rate limit exceeded", headers={"Retry-After": str(int(window - (now - dq[0]))), "X-RateLimit-Remaining": "0"})
    dq.append(now)
