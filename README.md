# Project 2 — Real-Time Fraud Detection System (Starter Kit)

Everything runs locally with Docker — no cloud account required. **Kafka and Redis
are already provided and working** so you don't fight infrastructure. You implement
the fraud-detection logic **and** containerize your own app.

## Setup
```bash
cp .env.example .env
python data/generate_seed.py          # create the seed dataset
python -m src.models.train            # train the baseline model (optional; a fallback exists)
```

## Bring the system up
Kafka + Redis are defined for you in `docker-compose.yml`. You add your three app
services (`api`, `feature-processor`, `simulator`) and write the `Dockerfile`, then:
```bash
docker compose up --build
# API:        http://localhost:8000        (docs at /docs)
# Kafka host: localhost:29092
```
Tip: start just the provided infra while you develop —
`docker compose up kafka redis` — and run your API on your host until it works.

## What's provided vs. what you build
| Provided (don't change) | You implement |
|---|---|
| Kafka + Redis in `docker-compose.yml` | the `Dockerfile` (multi-stage, non-root, healthcheck) |
| `transaction_simulator.py` (producer + 24h backfill) | the `api`/`feature-processor`/`simulator` services in `docker-compose.yml` |
| `models/train.py`, `fraud_detector.py` (baseline + fallback) | `feature_store.py` — Redis get/set, TTL, batch |
| `deployment/` blue-green (nginx + compose + switch) | `feature_processor.py::features()` — the windowing |
| `.env.example`, seed generator, tests | `api/main.py` — `/predict`, `/predict_batch` bodies |
| | `docs/blue_green_design.md` + the switch demo |

## Self-check (the same tests we grade with)
```bash
pip install -r requirements.txt
pytest -q tests/            # windowing + API + feature store (Redis auto-skips if down)
python tests/test_performance.py --n 1000 --url http://localhost:8000   # p50/p95/p99
```

## Blue-green demo (no Kubernetes)
```bash
docker compose -f deployment/docker-compose.blue-green.yml up --build
bash deployment/switch_traffic.sh     # flip blue <-> green (run again to roll back)
# stable endpoint: http://localhost:8080
```

## Optional Azure bonus (+5)
Point the producer at an **Azure Event Hubs** Kafka endpoint (same code, different
`KAFKA_BOOTSTRAP_SERVERS` + SASL), and/or publish your image to **Azure Container
Registry**. Document it in your report.

## Transaction schema
```json
{"transaction_id":"...","customer_id":"CUST0001","amount":1500.0,
 "merchant_category":"online_retail","is_online":true,"timestamp":"2026-01-01T00:50:00Z"}
```
The feature store writes `{"transaction_count": int, "avg_amount": float, ...}` under `features:{customer_id}`.

## How the windowing works (keyed by customer, late data, retries)

Each customer gets their own little list of past transactions. Every time I
need to compute features for a customer, I just look at that one list and
keep whatever falls inside the last `window_seconds`.

Since I'm checking the actual time on each transaction (not just "when did I
happen to see it"), a transaction that shows up late still gets counted
correctly. As long as it gets added to the list before that window gets
asked for again, it's automatically included, nothing special has to happen
for it. The catch is that this list only lives in memory, so if the process
restarts, that history is gone until new transactions (or a backfill) build
it back up.

Also worth knowing: it's possible for the same transaction to get processed
twice. Kafka only saves its "place in line" every so often, not after every
single message. So if the program crashes right after handling a transaction
but before that save happens, it'll re-read that same transaction again after
restarting. That would count it twice in the window until it ages out. I'm
not trying to fix that here, just being upfront that it's a known
limitation.

## How fast Redis is

I tested this against Redis while it already had real data in it. I ran 500
single lookups (one customer at a time) and 50 batch lookups (all 200
customers in one call), and timed each one. Here's the code I used:

```python
import time
from src.streaming.feature_store import FeatureStore

store = FeatureStore()
customer_ids = [f"CUST{i:04d}" for i in range(200)]

single_times = []
for i in range(500):
    t0 = time.perf_counter()
    store.get_customer_features(customer_ids[i % 200])
    single_times.append((time.perf_counter() - t0) * 1000)

batch_times = []
for _ in range(50):
    t0 = time.perf_counter()
    store.get_customer_features_batch(customer_ids)
    batch_times.append((time.perf_counter() - t0) * 1000)
```

And here's what came back:

| | p50 | p95 | p99 |
|---|---|---|---|
| One customer at a time | 0.14 ms | 0.26 ms | 0.43 ms |
| All 200 at once | 0.52 ms | 0.69 ms | 0.74 ms |

Both are way under the 50ms target from the testing checklist.
