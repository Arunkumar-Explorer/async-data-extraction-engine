import time
import json
from fastapi import Request, Response
from app.config import get_settings

_store = {}


async def check_idempotency(request: Request):
    key = request.headers.get("Idempotency-Key")
    if not key:
        return None
    s = get_settings()
    ttl = s.IDEMPOTENCY_TTL
    now = time.time()
    if key in _store:
        entry = _store[key]
        if now - entry["ts"] < ttl:
            return entry["response"]
        del _store[key]
    return None


def store_idempotency(key: str, response_body: dict):
    _store[key] = {"response": response_body, "ts": time.time()}
