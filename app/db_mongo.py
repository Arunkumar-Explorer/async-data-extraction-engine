from app.config import get_settings

s = get_settings()
_client = None
_db = None
_store = {}


def _init():
    global _client, _db
    if s.USE_IN_MEMORY_FALLBACK:
        return
    try:
        from motor.motor_asyncio import AsyncIOMotorClient
        _client = AsyncIOMotorClient(s.MONGO_URL)
        _db = _client[s.MONGO_DB]
    except Exception:
        _client = None
        _db = None


_init()


async def insert_raw(job_id: str, payload: dict):
    if _db is not None:
        await _db.raw_payloads.insert_one({"job_id": job_id, "payload": payload})
    else:
        _store[job_id] = payload


async def get_raw(job_id: str):
    if _db is not None:
        doc = await _db.raw_payloads.find_one({"job_id": job_id})
        return doc["payload"] if doc else None
    return _store.get(job_id)
