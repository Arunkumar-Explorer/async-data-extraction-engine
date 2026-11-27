import hmac
import hashlib
import json
import asyncio
import logging
from typing import Optional
import httpx
from app.config import get_settings

logger = logging.getLogger("webhook")
_attempts = {"total": 0, "success": 0}


def stats():
    return _attempts


async def dispatch(webhook_url: str, payload: dict, secret: Optional[str] = None) -> bool:
    s = get_settings()
    secret = secret or s.WEBHOOK_SECRET
    body = json.dumps(payload, default=str).encode()
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    headers = {"Content-Type": "application/json", "X-Digitap-Signature": sig}
    for attempt in range(1, 4):
        _attempts["total"] += 1
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                r = await client.post(webhook_url, content=body, headers=headers)
            logger.info("webhook attempt %s -> %s", attempt, r.status_code)
            if 200 <= r.status_code < 300:
                _attempts["success"] += 1
                return True
        except Exception as e:
            logger.warning("webhook attempt %s failed: %s", attempt, e)
        await asyncio.sleep(2 ** (attempt - 1))
    return False
