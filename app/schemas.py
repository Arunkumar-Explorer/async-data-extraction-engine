from pydantic import BaseModel, Field, HttpUrl
from typing import Any, Dict, List, Optional
from datetime import datetime
from enum import Enum


class JobStatus(str, Enum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    EXTRACTING = "EXTRACTING"
    ANALYZED = "ANALYZED"
    WEBHOOK_DELIVERED = "WEBHOOK_DELIVERED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class ExtractRequest(BaseModel):
    url: str = Field(..., min_length=1)
    webhook_url: Optional[str] = None
    options: Optional[Dict[str, Any]] = None


class ExtractResponse(BaseModel):
    job_id: str
    status: JobStatus = JobStatus.QUEUED
    message: str = "Job queued"


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    url: str
    latency_ms: Optional[float] = None
    data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class WebhookPayload(BaseModel):
    event: str = "extraction.completed"
    job_id: str
    status: JobStatus
    data: Optional[Dict[str, Any]] = None
    timestamp: datetime


class HealthResponse(BaseModel):
    status: str = "ok"
    fallback: bool
    version: str = "1.0.0"


class MetricsResponse(BaseModel):
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    cache_hits: int
    cache_misses: int
    cache_hit_rate: float
    avg_latency_ms: float
    webhook_success_rate: float
    total_webhook_attempts: int
    successful_webhooks: int
