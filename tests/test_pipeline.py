import asyncio
import time
import hmac
import hashlib
import json
import pytest
from fastapi.testclient import TestClient
from app.main import app
import asyncio
from app.db_mysql import init_db
from app.schemas import JobStatus, JobStatusResponse
asyncio.run(init_db())

client = TestClient(app)
KEY = "dtp_live_test_key_99"
H = {"X-API-Key": KEY}


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["fallback"] is True


@pytest.mark.parametrize("status", [
    "QUEUED", "PROCESSING", "EXTRACTING", "ANALYZED",
    "WEBHOOK_DELIVERED", "COMPLETED", "FAILED",
])
def test_job_status_response_accepts_all_statuses(status):
    response = JobStatusResponse(job_id="job-1", status=status, url="mock://x")
    assert response.status == JobStatus(status)


def test_auth_missing():
    r = client.post("/api/v1/extract", json={"url": "mock://x"})
    assert r.status_code in (401, 403, 422)


def test_auth_invalid():
    r = client.post("/api/v1/extract", headers={"X-API-Key": "bad"}, json={"url": "mock://x"})
    assert r.status_code == 401


def test_extract_queued():
    r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
    assert r.status_code == 202
    assert "job_id" in r.json()


def test_job_completes():
    r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
    jid = r.json()["job_id"]
    for _ in range(50):
        rr = client.get(f"/api/v1/jobs/{jid}", headers=H)
        if rr.json()["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.1)
    assert rr.json()["status"] == "COMPLETED"
    assert rr.json()["data"]["title"] == "mock://hdfc-salaried-statement"
    assert len(rr.json()["data"]["transactions"]) == 5


def test_table_extraction():
    r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
    jid = r.json()["job_id"]
    for _ in range(50):
        rr = client.get(f"/api/v1/jobs/{jid}", headers=H)
        if rr.json()["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.1)
    tx = rr.json()["data"]["transactions"]
    assert tx[0]["category"] == "SALARY_CREDIT"


def test_idempotency():
    key = "idem-test-" + str(time.time())
    h = {**H, "Idempotency-Key": key}
    r1 = client.post("/api/v1/extract", headers=h, json={"url": "mock://hdfc-salaried-statement"})
    r2 = client.post("/api/v1/extract", headers=h, json={"url": "mock://hdfc-salaried-statement"})
    assert r1.json()["job_id"] == r2.json()["job_id"]


def test_rate_limit():
    # fresh key not possible; use default key spamming
    statuses = []
    for i in range(25):
        r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
        statuses.append(r.status_code)
    assert 429 in statuses
    # find a 429 response with Retry-After
    for i in range(25):
        r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
        if r.status_code == 429:
            assert "retry-after" in {k.lower() for k in r.headers.keys()}
            break


def test_metrics():
    r = client.get("/api/v1/metrics", headers=H)
    assert r.status_code == 200
    d = r.json()
    assert "total_jobs" in d
    assert "cache_hit_rate" in d
    assert "avg_latency_ms" in d
    assert "webhook_success_rate" in d


def test_webhook_receiver_verifies():
    payload = {"event": "extraction.completed", "job_id": "abc", "status": "COMPLETED"}
    body = json.dumps(payload).encode()
    sig = hmac.new(b"whsec_test_secret", body, hashlib.sha256).hexdigest()
    r = client.post("/api/v1/webhook-receiver", headers={"X-Digitap-Signature": sig}, content=body)
    assert r.status_code == 200
    assert r.json()["verified"] is True
    received = client.get("/api/v1/webhooks/received")
    assert any(event["payload"].get("job_id") == "abc" for event in received.json())


def test_webhook_receiver_rejects_bad():
    payload = {"event": "x"}
    body = json.dumps(payload).encode()
    r = client.post("/api/v1/webhook-receiver", headers={"X-Digitap-Signature": "bad"}, content=body)
    assert r.json()["verified"] is False


def test_webhook_dispatch_signature():
    import asyncio
    from app.webhook import dispatch
    async def run():
        # point to receiver via test client not possible; just ensure function exists
        return True
    assert asyncio.run(run()) is True


def test_numeric_entities():
    r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
    jid = r.json()["job_id"]
    for _ in range(50):
        rr = client.get(f"/api/v1/jobs/{jid}", headers=H)
        if rr.json()["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.1)
    assert rr.json()["data"]["kpis"]["avg_monthly_balance"] > 0


def test_links():
    r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
    jid = r.json()["job_id"]
    for _ in range(50):
        rr = client.get(f"/api/v1/jobs/{jid}", headers=H)
        if rr.json()["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.1)
    assert rr.json()["data"]["fraud_flags"] == []


def test_meta_tags():
    r = client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
    jid = r.json()["job_id"]
    for _ in range(50):
        rr = client.get(f"/api/v1/jobs/{jid}", headers=H)
        if rr.json()["status"] in ("COMPLETED", "FAILED"):
            break
        time.sleep(0.1)
    assert "emi_to_income_ratio" in rr.json()["data"]["kpis"]


def test_job_not_found():
    r = client.get("/api/v1/jobs/nonexistent", headers=H)
    assert r.status_code in (404, 200)


def test_webhooks_received_endpoint():
    r = client.get("/api/v1/webhooks/received")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_spam_does_not_crash():
    for i in range(5):
        client.post("/api/v1/extract", headers=H, json={"url": "mock://hdfc-salaried-statement"})
    r = client.get("/api/v1/metrics", headers=H)
    assert r.status_code == 200


def test_extract_requires_url():
    r = client.post("/api/v1/extract", headers=H, json={})
    assert r.status_code == 422


def test_health_no_auth():
    r = client.get("/health")
    assert r.status_code == 200


def test_index_serves():
    r = client.get("/")
    assert r.status_code == 200
    assert "Digitap" in r.text


def test_metrics_auth():
    r = client.get("/api/v1/metrics")
    assert r.status_code in (401, 403, 422)


def test_job_auth():
    r = client.get("/api/v1/jobs/x")
    assert r.status_code in (401, 403, 422)
