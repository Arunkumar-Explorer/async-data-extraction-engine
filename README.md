# Async Alt-Data Extraction & Webhook Engine

A FastAPI service that accepts extraction jobs, analyzes transaction data, and optionally delivers signed completion webhooks. The included browser dashboard makes it easy to submit demo jobs, inspect results, review received webhooks, and monitor service metrics.

## Architecture

```text
Client / Dashboard
        |
        v
 FastAPI API
   |         \
   v          v
Job store   Extraction pipeline
(SQLite or  (mock datasets, transaction
 configured  categorization, KPIs, fraud flags)
 MySQL)          |
                 +--> Raw result store (in-memory or MongoDB)
                 +--> Signed webhook delivery --> Receiver
```

- **API:** FastAPI and Pydantic validate requests and responses.
- **Job persistence:** SQLite is used by default; MySQL can be selected through configuration.
- **Extraction:** Mock bank-statement and SME datasets demonstrate transaction categorization, financial KPIs, and basic fraud checks.
- **Webhooks:** Optional completion callbacks use an HMAC-SHA256 signature in the `X-Digitap-Signature` header. The built-in receiver records incoming events for the dashboard.
- **Dashboard:** `frontend/index.html` is served at `/`.

## Quickstart

Requires Python 3.10 or later.

```bash
python -m venv venv
# Activate the virtual environment before continuing.
pip install -r requirements.txt
python -m pytest -v
uvicorn app.main:app --port 8001
```

Open [http://localhost:8001](http://localhost:8001) for the dashboard. The service uses SQLite and in-memory raw-result storage by default, so no external database is needed for the demo.

The default API key and webhook secret are development-only values. Configure `API_KEY` and `WEBHOOK_SECRET` through environment variables or a local `.env` file before using the service outside a local demo. `.env` files are excluded from Git.

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health check; no API key required |
| `POST` | `/api/v1/extract` | Queue an extraction job; requires `X-API-Key` |
| `GET` | `/api/v1/jobs/{job_id}` | Retrieve a job and its result; requires `X-API-Key` |
| `GET` | `/api/v1/metrics` | Retrieve job, cache, latency, and webhook metrics; requires `X-API-Key` |
| `POST` | `/api/v1/webhook-receiver` | Receive and record a webhook event |
| `GET` | `/api/v1/webhooks/received` | List received webhook events |

Jobs move through statuses such as `QUEUED`, `EXTRACTING`, `ANALYZED`, `COMPLETED`, and `WEBHOOK_DELIVERED`; failures use `FAILED`.

## Examples

The following examples use the local development API key configured in the demo:

```bash
curl http://localhost:8001/health
```

Start a job:

```bash
curl -X POST http://localhost:8001/api/v1/extract \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dtp_live_test_key_99" \
  -d '{"url":"mock://hdfc-salaried-statement"}'
```

Use the returned `job_id` to check the result:

```bash
curl http://localhost:8001/api/v1/jobs/<job_id> \
  -H "X-API-Key: dtp_live_test_key_99"
```

Fetch metrics and received webhook events:

```bash
curl http://localhost:8001/api/v1/metrics \
  -H "X-API-Key: dtp_live_test_key_99"

curl http://localhost:8001/api/v1/webhooks/received
```

To request webhook delivery, include a callback URL in the extraction request:

```json
{
  "url": "mock://sme-gst-cashflow",
  "webhook_url": "https://your-service.example/webhook"
}
```

## Configuration

Settings can be provided as environment variables or in a local `.env` file. Common options include `USE_IN_MEMORY_FALLBACK`, `MYSQL_URL`, `MONGO_URL`, `MONGO_DB`, `REDIS_URL`, `API_KEY`, `RATE_LIMIT`, `RATE_WINDOW`, `IDEMPOTENCY_TTL`, and `WEBHOOK_SECRET`.

## Tests

Run the test suite with:

```bash
python -m pytest -v
```
