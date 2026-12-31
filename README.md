# Pulseboard — Real-Time Commerce Analytics

A portfolio-ready analytics dashboard built around a real-time order-event pipeline. The frontend is React + TypeScript + Tailwind CSS + Recharts; the API is FastAPI; PostgreSQL stores the event ledger; Kafka distributes events; Redis caches dashboard reads; and WebSockets keep the dashboard live. Local development can fall back to SQLite and in-process event processing.

## Architecture

```mermaid
flowchart LR
  Store[Order source / simulator] -->|order event| Producer[FastAPI event producer]
  Producer -->|commerce.orders| Kafka[(Kafka)]
  Kafka --> Consumer[FastAPI consumer]
  Consumer -->|deduplicated event| PG[(PostgreSQL event ledger)]
  Consumer -->|invalidate| Redis[(Redis cache)]
  Consumer -->|order.created| WS[WebSocket manager]
  PG --> API[Analytics REST API]
  Redis --> API
  API --> UI[React + TypeScript dashboard]
  WS --> UI
```

```mermaid
sequenceDiagram
  participant S as Simulator / producer
  participant K as Kafka
  participant C as Consumer
  participant P as PostgreSQL
  participant W as WebSocket clients
  S->>K: Publish event_id + order payload
  K->>C: Deliver event (consumer group)
  C->>P: INSERT with unique event_id
  alt event already seen
    P-->>C: Unique constraint conflict; ignore duplicate
  else new event
    P-->>C: Commit event
    C-->>W: Broadcast order.created
  end
```

## Features implemented

- Revenue, order count, active-visitor estimate, average order value and period-over-period changes.
- Hourly, daily, weekly and monthly chart windows; top products; regional sales; simulated customer orders.
- WebSocket order notifications with exponential reconnect (1s to 30s); 15-second polling fallback.
- PostgreSQL event history, unique event IDs for idempotent consumption, Redis dashboard cache with invalidation.
- Kafka producer/consumer path when configured; local in-process mode when Kafka is not configured.
- Simple rolling-mean/linear-trend forecast and a 60% deviation anomaly alert.
- Processing latency and rolling event throughput metrics.
- Responsive dashboard, persisted light/dark theme, FastAPI validation, Alembic migration, API and frontend tests, and a bounded-concurrency load probe.

## Quick start (Docker Compose)

Requires Docker Desktop with Compose v2. From this directory:

```powershell
Copy-Item .env.example .env
# Edit .env and set POSTGRES_PASSWORD to a local secret.
docker compose up --build
```

Open the dashboard at <http://localhost:3000>. API docs are at <http://localhost:8000/docs>, and health is at <http://localhost:8000/api/health>. Compose starts PostgreSQL, Redis, single-node Kafka (KRaft), FastAPI, and the static dashboard. The demo order generator emits an order about every four seconds by default. Stop with `docker compose down`; add `-v` only when intentionally deleting local database/cache data.

## Local development without Docker

Python 3.11+ and Node.js 20+ are recommended.

### Backend (SQLite, local event processing)

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DATABASE_URL = "sqlite:///./analytics.db"
$env:ENABLE_SIMULATOR = "true"
uvicorn app.main:app --reload
```

The API creates the local schema and seeds realistic sample orders on first startup. It uses direct in-process event handling unless `KAFKA_BOOTSTRAP_SERVERS` is set. Redis is optional; without `REDIS_URL`, dashboard reads go directly to the database. For Postgres + Redis + Kafka, use Compose.

### Frontend

In another terminal:

```powershell
cd frontend
npm install
$env:VITE_API_URL = "http://localhost:8000"
npm run dev
```

Visit <http://localhost:5173>. `VITE_API_URL` is a public API base URL, not a secret.

## API overview

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Database and integration status |
| GET | `/api/summary?period=hourly` | Dashboard KPIs |
| GET | `/api/timeseries?period=daily` | Revenue/order buckets |
| GET | `/api/products` | Top five products |
| GET | `/api/regions` | Regional sales totals |
| GET | `/api/forecast?period=hourly` | Five-step baseline forecast |
| GET | `/api/anomalies?period=hourly` | Large deviation alerts |
| GET | `/api/orders?limit=12` | Latest persisted events |
| POST | `/api/events` | Submit an idempotent order event |
| POST | `/api/simulate` | Create one demo order |
| WS | `/ws/live` | `order.created` live event feed |

Valid periods are `hourly`, `daily`, `weekly`, and `monthly`. Event payloads require an `event_id`, `order_id`, product, region, amount greater than zero, and valid quantity. Duplicate event IDs are accepted as no-ops.

## Configuration

Copy `.env.example` to `.env` for Compose. Backend settings are read from environment variables (Pydantic Settings):

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:///./analytics.db` | SQLAlchemy URL; Compose sets PostgreSQL |
| `REDIS_URL` | unset | Optional Redis URL; Compose sets it |
| `KAFKA_BOOTSTRAP_SERVERS` | unset | Optional Kafka brokers; Compose sets it |
| `KAFKA_TOPIC` | `commerce.orders` | Kafka order-event topic |
| `CORS_ORIGINS` | localhost Vite origins | Comma-separated allowed browser origins |
| `ENABLE_SIMULATOR` | `true` | Run generated demo order traffic |
| `SIMULATOR_INTERVAL_SECONDS` | `4` | Demo event cadence (minimum one second) |
| `CACHE_TTL_SECONDS` | `15` | Redis summary/time-series cache TTL |

Apply schema updates with `cd backend; alembic upgrade head`. The initial versioned migration is in `backend/alembic/versions/`.

## Tests and load probe

```powershell
cd backend
pytest -q
cd ..\frontend
npm install
npm test -- --run
npm run build
```

After starting the API locally, the included small smoke/load probe can check a local instance only:

```powershell
cd ..
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
python scripts\load_test.py --requests 100 --concurrency 10
```

The probe reports request throughput and p95 latency; keep the request count and concurrency modest on a laptop. It is not a production load certification.

## Engineering notes and limitations

- The active visitor figure is a deterministic demo estimate derived from recent order count, not a real visitor/session counter. A production integration should consume storefront session events.
- Forecasting is an intentionally basic rolling-mean + linear slope baseline; anomaly detection flags a final bucket that differs by at least 60% from the preceding-bucket average. They are explainable demo heuristics, not decision-grade models.
- Local simulator and direct event endpoint support convenient demonstration. Kafka is used for the broker-backed path; consumer-side PostgreSQL uniqueness provides duplicate prevention.
- Compose uses a single Kafka broker for development, no TLS/authentication, and a demo database password. Before public deployment, add secrets management, authentication/authorization, rate limits, multi-broker Kafka, observability, backups, and security review. Do not expose this Compose stack as-is to the public internet.
