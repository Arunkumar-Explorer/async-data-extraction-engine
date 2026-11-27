import time
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, BackgroundTasks, Depends, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.config import get_settings
from app.schemas import ExtractRequest, ExtractResponse, JobStatusResponse, HealthResponse, MetricsResponse, JobStatus
from app.auth import validate_api_key, rate_limit
from app.idempotency import check_idempotency, store_idempotency
from app.extractor import extract
from app.webhook import dispatch, stats as webhook_stats
from app.db_mysql import init_db, Job, AuditLog, SessionLocal
from app.db_mongo import insert_raw, get_raw

settings = get_settings()

metrics = {
    "total_jobs": 0,
    "completed": 0,
    "failed": 0,
    "cache_hits": 0,
    "cache_misses": 0,
    "latencies": [],
    "webhook_total": 0,
    "webhook_success": 0,
}

received_webhooks = []


async def process_job(job_id: str, url: str, webhook_url: str | None):
    async with SessionLocal() as session:
        job = await session.get(Job, job_id)
        job.status = "EXTRACTING"
        job.updated_at = __import__("datetime").datetime.utcnow()
        await session.commit()
    start = time.time()
    try:
        data = await extract(url)
        latency = (time.time() - start) * 1000
        await insert_raw(job_id, data)
        async with SessionLocal() as session:
            job = await session.get(Job, job_id)
            job.status = "ANALYZED" if not webhook_url else "ANALYZED"
            job.latency_ms = latency
            job.updated_at = __import__("datetime").datetime.utcnow()
            await session.commit()
        metrics["completed"] += 1
        metrics["latencies"].append(latency)
        if webhook_url:
            payload = {"event": "extraction.completed", "job_id": job_id, "status": "COMPLETED", "data": data}
            ok = await dispatch(webhook_url, payload)
            metrics["webhook_total"] += 1
            if ok:
                metrics["webhook_success"] += 1
                async with SessionLocal() as session:
                    job = await session.get(Job, job_id)
                    job.status = "WEBHOOK_DELIVERED"
                    await session.commit()
            else:
                async with SessionLocal() as session:
                    job = await session.get(Job, job_id)
                    job.status = "COMPLETED"
                    await session.commit()
        else:
            async with SessionLocal() as session:
                job = await session.get(Job, job_id)
                job.status = "COMPLETED"
                await session.commit()
    except Exception as e:
        latency = (time.time() - start) * 1000
        async with SessionLocal() as session:
            job = await session.get(Job, job_id)
            job.status = "FAILED"
            job.error = str(e)
            job.latency_ms = latency
            job.updated_at = __import__("datetime").datetime.utcnow()
            await session.commit()
        metrics["failed"] += 1
        metrics["latencies"].append(latency)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title="Async Alt-Data Extraction Engine", lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


@app.exception_handler(Exception)
async def global_exc(request, exc):
    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.get("/", response_class=HTMLResponse)
async def index():
    with open("frontend/index.html", "r", encoding="utf-8") as f:
        content = f.read()
    return HTMLResponse(content=content, headers={"Cache-Control": "no-store"})


@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(status="ok", fallback=settings.USE_IN_MEMORY_FALLBACK)


@app.post("/api/v1/extract", response_model=ExtractResponse, status_code=202)
async def extract_endpoint(req: ExtractRequest, background_tasks: BackgroundTasks, request: Request,
                          api_key: str = Depends(validate_api_key)):
    await rate_limit(request, api_key)
    # idempotency
    cached = await check_idempotency(request)
    if cached is not None:
        metrics["cache_hits"] += 1
        return JSONResponse(status_code=202, content=cached, headers={"X-Idempotent-Replay": "true"})
    metrics["cache_misses"] += 1
    job_id = str(uuid.uuid4())
    metrics["total_jobs"] += 1
    async with SessionLocal() as session:
        job = Job(id=job_id, url=req.url, webhook_url=req.webhook_url or "")
        session.add(job)
        await session.commit()
    resp = {"job_id": job_id, "status": "QUEUED", "message": "Job queued"}
    key = request.headers.get("Idempotency-Key")
    if key:
        store_idempotency(key, resp)
    background_tasks.add_task(process_job, job_id, req.url, req.webhook_url)
    return JSONResponse(status_code=202, content=resp)


@app.get("/api/v1/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job(job_id: str, api_key: str = Depends(validate_api_key)):
    async with SessionLocal() as session:
        job = await session.get(Job, job_id)
    if not job:
        return JSONResponse(status_code=404, content={"detail": "not found"})
    data = await get_raw(job_id)
    return JobStatusResponse(
        job_id=job.id, status=job.status, url=job.url, latency_ms=job.latency_ms,
        data=data, error=job.error or None, created_at=job.created_at, updated_at=job.updated_at,
    )


@app.get("/api/v1/metrics", response_model=MetricsResponse)
async def metrics_endpoint(api_key: str = Depends(validate_api_key)):
    ws = webhook_stats()
    total_w = ws["total"]
    succ_w = ws["success"]
    rate = (succ_w / total_w) if total_w else 0.0
    lats = metrics["latencies"]
    avg = (sum(lats) / len(lats)) if lats else 0.0
    total_cache = metrics["cache_hits"] + metrics["cache_misses"]
    hit_rate = (metrics["cache_hits"] / total_cache) if total_cache else 0.0
    async with SessionLocal() as session:
        total = (await session.execute(select(func.count()).select_from(Job))).scalar() or 0
        completed = (await session.execute(select(func.count()).select_from(Job).where(Job.status == "COMPLETED"))).scalar() or 0
        failed = (await session.execute(select(func.count()).select_from(Job).where(Job.status == "FAILED"))).scalar() or 0
    return MetricsResponse(
        total_jobs=total, completed_jobs=completed, failed_jobs=failed,
        cache_hits=metrics["cache_hits"], cache_misses=metrics["cache_misses"],
        cache_hit_rate=hit_rate, avg_latency_ms=avg,
        webhook_success_rate=rate, total_webhook_attempts=total_w, successful_webhooks=succ_w,
    )


@app.post("/api/v1/webhook-receiver")
async def webhook_receiver(request: Request):
    import hmac, hashlib
    body = await request.body()
    sig = request.headers.get("X-Digitap-Signature", "")
    s = settings
    expected = hmac.new(s.WEBHOOK_SECRET.encode(), body, hashlib.sha256).hexdigest()
    verified = hmac.compare_digest(expected, sig)
    try:
        payload = await request.json()
    except Exception:
        payload = {}
    received_webhooks.append({"verified": verified, "payload": payload, "signature": sig})
    return {"received": True, "verified": verified}


@app.get("/api/v1/webhooks/received")
async def received(request: Request):
    return received_webhooks
