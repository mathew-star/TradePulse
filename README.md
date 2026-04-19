# TradePulse

A real-time financial trading and risk management platform built as a learning project to understand how production trading systems actually work — from price simulation all the way to live order execution, WebSocket streaming, and risk monitoring.

This is not a tutorial app. Every architectural decision here mirrors what you'd find in a real trading system: durable message queues, time-series databases, atomic wallet transactions, JWT-authenticated WebSockets, and stop-loss automation.

---

## What does it actually do?

A user opens TradePulse and sees a live dashboard with real-time prices for assets like BTCUSD, AAPL, NVDA, and EURUSD. Prices flicker every hundred milliseconds, candlestick charts update in real time, and the user can:

- **Place market and limit orders** — the system fills them instantly using the current bid/ask price
- **Track open positions** — see unrealized profit/loss update live as prices move
- **Set stop losses and take profits** — the system monitors prices and closes positions automatically when thresholds are crossed
- **Manage a virtual wallet** — every deposit, withdrawal, and trade is recorded in an immutable ledger
- **Create watchlists** — organize instruments and get price alerts

The prices themselves come from a simulated market engine that uses Geometric Brownian Motion — the same mathematical model used by real quantitative finance systems. The simulation is realistic enough that it generates regime changes (calm → volatile → crisis) and occasional price jumps.

---

## Project structure

TradePulse is split into two separate services that talk through Kafka:

```
tradepulse/
├── tradesim/          ← Python / FastAPI — price simulator
├── tradepulse-api/    ← TypeScript / ElysiaJS — main application
├── docker-compose.yml ← PostgreSQL, TimescaleDB, Redis, Kafka
└── README.md
```

### TradeSim — the price engine

TradeSim's only job is generating realistic market data. It knows nothing about users, orders, or money. Think of it as a fake Bloomberg terminal — it just produces prices.

Every 100ms, TradeSim runs the GBM algorithm for each symbol, computes the next price, bid, ask, volume, and spread, then does two things:

1. Writes the latest price to Redis (`price:latest:BTCUSD`)
2. Publishes a tick event to Kafka (`market-data.ticks` topic)

When a 1-minute candle closes, TradeSim also publishes the completed OHLCV bar to Kafka. That's it. TradeSim never calls TradePulse. It's a pure data producer.

### TradePulse — the application

TradePulse is the main backend that the browser talks to. It:

- Authenticates users with JWT
- Serves the REST API (orders, positions, wallet, watchlists)
- Hosts the WebSocket server that browsers connect to
- Consumes market data from Kafka and distributes it to connected clients
- Executes orders atomically in PostgreSQL
- Monitors stop-loss and take-profit conditions on every incoming tick

When a browser wants live prices, it connects to TradePulse's WebSocket — not TradeSim. TradePulse receives ticks from Kafka, enriches them with each user's personal P&L data, and pushes them to the right browser connections.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                     Browser / Web Client                    │
│         REST (orders, history) + WebSocket (live data)      │
└─────────────────────┬───────────────────────────────────────┘
                      │ only talks to TradePulse
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                TradePulse  :3000  (ElysiaJS)                │
│                                                             │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────────────┐  │
│  │  REST API   │  │  WS Server   │  │   Kafka Consumer  │  │
│  │  /api/...   │  │  /ws         │  │   tick → Redis    │  │
│  └──────┬──────┘  └──────┬───────┘  │   bar  → Tsdb     │  │
│         │                │          │   GTT  checker     │  │
│  ┌──────▼────────────────▼───────┐  └────────┬──────────┘  │
│  │          Order Engine         │           │              │
│  │  auth → validate → fill →     │           │              │
│  │  wallet → DB transaction      │           │              │
│  └───────────────────────────────┘           │              │
└──────────────────────────────────────────────┼─────────────┘
                                               │ consumes
┌──────────────────────────────────────────────▼─────────────┐
│                        Kafka  :29092                        │
│   market-data.ticks  │  market-data.bars.1m  │  orders     │
│   risk-alerts        │  dead-letters                        │
└──────────────────────────────────────────────┬─────────────┘
                                               ▲ produces
┌──────────────────────────────────────────────┴─────────────┐
│                   TradeSim  :8000  (FastAPI)                │
│                                                             │
│   GBM Engine → tick every 100ms per symbol                  │
│   OHLCV Aggregator → 1m bars                               │
│   Redis Writer → price:latest:{symbol}                     │
└─────────────────────────────────────────────────────────────┘

┌──────────────────┐  ┌──────────────────┐  ┌──────────────┐
│   PostgreSQL     │  │  TimescaleDB     │  │    Redis     │
│   :5432          │  │  :5433           │  │  :6379       │
│                  │  │                  │  │              │
│  users           │  │  ticks           │  │  price:      │
│  wallets         │  │  ohlcv_bars      │  │  latest:*    │
│  transactions    │  │  (hypertable)    │  │              │
│  orders          │  │                  │  │  hot cache   │
│  trades          │  │  continuous      │  │  sub-ms read │
│  positions       │  │  aggregates      │  │              │
│  gtt_orders      │  │  1m / 1h / 1d   │  │              │
│  watchlists      │  │                  │  │              │
│  price_alerts    │  │                  │  │              │
└──────────────────┘  └──────────────────┘  └──────────────┘
```

### Data flow in plain English

**Market data path (prices reaching the browser):**
TradeSim generates a tick → publishes to Kafka → TradePulse Kafka consumer receives it → writes latest price to Redis → writes raw tick to TimescaleDB → for each browser client subscribed to that symbol, push the enriched tick via WebSocket.

**Order path (user clicks Buy):**
Browser sends POST to TradePulse REST API → auth middleware validates JWT → instrument validated as active → fill price fetched from Redis in under 1ms → wallet checked for sufficient funds → single PostgreSQL transaction writes order + trade + position + wallet deduction atomically → fill event published to Kafka orders topic → WebSocket pushes confirmation to user's browser.

**Chart data path (user opens a chart):**
Browser calls REST endpoint → TradePulse queries TimescaleDB with `time_bucket()` → returns historical bars at requested resolution (1m, 1h, 1d) → browser renders chart → WebSocket pushes live bar updates as new ticks arrive.

**Stop loss path (GTT trigger):**
TradePulse Kafka consumer receives a tick → GTT checker reads current price from Redis → compares against all active GTT orders for that symbol (stored in process memory) → if trigger price crossed: calls internal order engine identically to a user order → DB transaction writes the closing trade → GTT row updated to `triggered` → WebSocket notifies user.

---

## Why each technology was chosen

### Kafka — the message backbone

Every tick, every fill, every risk alert flows through Kafka. The reason isn't just pub/sub — it's durability. If TradePulse crashes for 30 seconds and restarts, it replays from its last committed offset. No ticks are lost, no gaps in OHLCV bars, no drift in P&L calculations. This is why financial systems use Kafka. A direct WebSocket connection between TradeSim and TradePulse would lose all data during any downtime.

### Redis — the price cache

When an order comes in, the order engine needs the current bid/ask price. This read needs to happen in under a millisecond because it's inside a user-facing HTTP request. Redis delivers that. PostgreSQL would take 3–10ms. TimescaleDB for historical queries would be even slower. Redis holds exactly one thing per symbol: `price:latest:{symbol}` — a hash with bid, ask, last price, and timestamp. It's rebuilt from Kafka on every restart so durability doesn't matter.

### TimescaleDB — OHLCV storage

TimescaleDB is PostgreSQL with automatic time-based partitioning. Storing millions of ticks in a regular PostgreSQL table and querying "give me 1-minute bars for the last 7 days" would get slow quickly. TimescaleDB's hypertable partitions by time automatically, and continuous aggregates pre-compute the 1m/1h/1d OHLCV bars so chart queries are instant regardless of how many raw ticks are stored.

### PostgreSQL — business data

Orders, trades, positions, and wallet balances live here. The reason is ACID transactions. When a user buys 0.1 BTC, five things need to happen atomically: write the order, write the trade, upsert the position, deduct the wallet, append the transaction ledger. If any one of these fails, all of them roll back. TimescaleDB doesn't support this kind of multi-table cross-concern transaction reliably. PostgreSQL does.

### ElysiaJS on Bun — the API server

ElysiaJS is a TypeScript framework built specifically for Bun runtime. It's significantly faster than Express or Fastify for HTTP and WebSocket handling, has built-in type safety end-to-end, and composes plugins cleanly (auth guard, rate limiting, error handler are all Elysia plugins). For a project where the WebSocket broadcaster needs to push to thousands of connections simultaneously, the performance headroom matters.

### FastAPI — the simulator

Python is the right choice for the simulator because the math ecosystem (numpy, scipy) is mature, the GBM implementation is clean, and the simulator doesn't need to handle thousands of concurrent HTTP connections — it's a single-purpose producer. FastAPI gives async support and automatic OpenAPI docs with minimal boilerplate.

---

## Tech stack

| Component | Technology | Why |
|---|---|---|
| API server | ElysiaJS + Bun | Fast, type-safe, great WebSocket support |
| Simulator | FastAPI + Python | NumPy for GBM math, async tick loop |
| Message broker | Apache Kafka (KRaft) | Durable, replayable, decoupled producers/consumers |
| Price cache | Redis 7 | Sub-millisecond reads for order execution |
| Business database | PostgreSQL 18 | ACID transactions for orders/wallet |
| Time-series database | TimescaleDB (PG18) | Efficient OHLCV bar storage and querying |
| ORM | Prisma | Type-safe DB client, migration management |
| Auth | JWT (argon2id passwords) | Stateless, fast verification |
| Validation | Zod | Schema validation with TypeScript inference |
| Container setup | Docker Compose | One command to start the full stack |

---

## Database schema overview

### PostgreSQL tables

**users** — account credentials and KYC status. Internal integer PK for performance, public UUID for external-facing APIs.

**wallets** — one per user, holds the current cash balance. Never updated directly — only via a transaction that simultaneously writes to the ledger.

**transactions** — immutable append-only ledger. Every deposit, withdrawal, trade debit, and trade credit is a permanent row here. The wallet balance is a cached sum of this ledger.

**instruments** — the registry of everything that can be traded. Stocks, crypto, forex. Every order, position, and trade references an instrument by ID rather than by symbol string, so historical data stays intact if a symbol ever renames.

**orders** — every order ever placed, forever. Never deleted. Status moves through a state machine: `pending → open → partially_filled → filled / cancelled / rejected`.

**trades** — every execution event (fill). One order can have multiple trades if partially filled. For TradePulse's market orders, one order always produces exactly one trade.

**positions** — current open exposure per user per instrument. Mutable — updated on every fill. Stores quantity and weighted average cost. Unrealized P&L is computed fresh on every read using the current Redis price, never stored.

**gtt_orders** — Good Till Triggered instructions. Stop loss and take profit rules stored here, checked against every incoming tick.

**watchlists** — user-defined instrument lists with three-level hierarchy (watchlist → group → item).

**price_alerts** — threshold conditions that trigger WebSocket notifications.

### TimescaleDB tables

**ticks** — raw price events, one row per tick per symbol. Partitioned automatically by time. The source of truth for all historical market data.

**ohlcv_bars** — continuous aggregates over the ticks table. 1-minute, 1-hour, and 1-day OHLCV bars computed and refreshed automatically by TimescaleDB. What the chart loads.

---

## Kafka topics

| Topic | Producer | Consumer | Purpose |
|---|---|---|---|
| `market-data.ticks` | TradeSim | TradePulse | Raw price ticks, every 100ms per symbol |
| `market-data.bars.1m` | TradeSim | TradePulse | Completed 1-minute OHLCV bars |
| `orders` | TradePulse order engine | TradePulse WS broadcaster, GTT checker | Fill events after order execution |
| `risk-alerts` | TradePulse GTT checker | TradePulse WS broadcaster | Stop loss / TP trigger notifications |
| `dead-letters` | Any consumer on failure | Ops monitoring | Failed messages after retry exhaustion |

---

## API overview

### Auth

```
POST /api/auth/register      Create account, returns JWT tokens
POST /api/auth/login         Email + password login
POST /api/auth/refresh       Exchange refresh token for new access token
GET  /api/auth/me            Current user profile (requires auth)
POST /api/auth/change-password
```

### Market data

```
GET /api/instruments                    List all tradeable instruments
GET /api/market-data/:symbol/snapshot   Current price snapshot from Redis
GET /api/market-data/:symbol/bars       Historical OHLCV bars from TimescaleDB
                                        ?resolution=1m&limit=300
```

### Trading

```
POST /api/order              Place an order (market or limit)
GET  /api/order              Order history
GET  /api/position           Current open positions
POST /api/position/close     Close a position
POST /api/gtt                Create stop loss / take profit
```

### Wallet

```
GET  /api/wallet             Current balance
GET  /api/wallet/transactions  Full transaction ledger
POST /api/wallet/deposit     Add virtual funds
```

### WebSocket

```
ws://localhost:3000/ws

Client sends:
  { "action": "subscribe",   "symbol": "BTCUSD" }
  { "action": "unsubscribe", "symbol": "BTCUSD" }

Server pushes:
  { "type": "tick",           "symbol": "BTCUSD", "price": 67043, "unrealized_pnl": 234.56 }
  { "type": "bar",            "symbol": "BTCUSD", "resolution": "1m", "open": ..., "close": ... }
  { "type": "order_fill",     "order_id": "...", "price": 67044, "qty": 0.1 }
  { "type": "position_update","symbol": "BTCUSD", "qty": 0.1, "avg_cost": 67044 }
  { "type": "gtt_triggered",  "symbol": "BTCUSD", "side": "sell", "price": 65000 }
  { "type": "alert",          "symbol": "BTCUSD", "threshold": 70000 }
```

---

## Getting started

### Prerequisites

- Docker and Docker Compose
- Bun (for TradePulse API)
- Python 3.11+ (for TradeSim)

### Start the infrastructure

```bash
# Start PostgreSQL, TimescaleDB, Redis, Kafka, and the UI tools
docker compose up -d

# Services available after startup:
# PostgreSQL     → localhost:5432
# TimescaleDB    → localhost:5433
# Redis          → localhost:6379
# Kafka          → localhost:9092
# Kafka UI       → http://localhost:8080
# Redis Insight  → http://localhost:5540
```

### Start TradeSim

```bash
cd tradesim
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000 --reload

# TradeSim API:    http://localhost:8000
# Swagger docs:    http://localhost:8000/docs
# WebSocket:       ws://localhost:8000/ws
```

### Start TradePulse

```bash
cd tradepulse-api

# Copy environment config
cp .env.example .env

# Install dependencies
bun install

# Run database migrations
bunx prisma migrate dev

# Seed instruments (BTCUSD, AAPL, ETHUSD, EURUSD, etc.)
bun run db:seed

# Start the server
bun run dev

# TradePulse API:  http://localhost:3000
# Swagger docs:    http://localhost:3000/swagger
# WebSocket:       ws://localhost:3000/ws
```

### Environment variables

```bash
# tradepulse-api/.env

NODE_ENV=development
PORT=3000

# PostgreSQL
DATABASE_URL="postgresql://tradepulse:tradepulse_dev@localhost:5432/tradepulse"

# TimescaleDB
TIMESCALE_URL="postgresql://tradepulse:tradepulse_dev@localhost:5433/tradepulse_ts"

# Redis
REDIS_URL="redis://localhost:6379"

# Kafka
KAFKA_BROKERS="localhost:9092"

# TradeSim (for instrument sync on startup)
TRADESIM_URL="http://localhost:8000"

# JWT (generate with: openssl rand -base64 48)
JWT_SECRET="replace-with-a-real-secret-at-least-32-characters-long"

# CORS
CORS_ORIGIN="http://localhost:5173"
```

---

## How the order engine works

This is the most critical piece of the system. When a user places a market buy order for 0.1 BTC, here is exactly what happens inside TradePulse:

1. **Auth middleware** reads the JWT from the `Authorization` header, verifies it, extracts the user's integer ID.

2. **Instrument validation** checks that BTCUSD is active in the instruments table. Inactive instruments are rejected immediately.

3. **Price fetch** reads `price:latest:BTCUSD` from Redis. This returns the ask price — the price you pay when buying. This read takes under 1 millisecond.

4. **Wallet check** runs `SELECT balance FROM wallets WHERE user_id = ? FOR UPDATE` — the `FOR UPDATE` lock prevents two simultaneous orders from both seeing the same balance and double-spending.

5. **Atomic transaction** — all of the following happen in a single PostgreSQL transaction that either all succeed or all roll back:
   - Write the order row (status = filled)
   - Write the trade row (execution price, fee amount)
   - Upsert the position (recalculate weighted average cost)
   - Deduct the wallet balance
   - Append a transaction ledger entry

6. **Kafka publish** — after the DB commit, the fill event is published to the orders topic. At this point the order is already permanent in the database, so even if Kafka is temporarily unavailable, the order data is safe.

7. **WebSocket push** — TradePulse's orders consumer picks up the fill event and pushes a confirmation message to the user's browser connection. The user sees their order confirmed and their position panel update in real time.

---

## How chart data works

Charts need two things: historical bars for context and live updates for the right edge of the chart.

**Historical bars** are served via REST. When a user opens a chart for BTCUSD at 1-minute resolution, the browser calls `GET /api/market-data/BTCUSD/bars?resolution=1m&limit=300`. TradePulse queries TimescaleDB using `time_bucket('1 minute', time)` over the ticks hypertable. TimescaleDB's continuous aggregates make this query instant even over millions of raw ticks. The response is 300 completed 1-minute OHLCV bars.

**Live bar updates** come via WebSocket. As new ticks arrive from Kafka, TradePulse maintains the current in-progress bar in memory and pushes bar update messages to subscribed clients every few ticks. When the minute closes, it pushes a `bar_close` message, and the browser finalizes that candle and starts a new one.

When a user switches from 1m to 1h resolution, the browser fires a new REST request for 1h bars, and the WebSocket subscription updates to push 1h bar updates instead of 1m.

---

## Project goals and learning outcomes

This project was built to develop real-world backend engineering skills. Specifically:

- **Distributed systems thinking** — how to design components that fail independently without taking down the whole system
- **Event-driven architecture** — using Kafka as a durable message bus rather than direct service calls
- **Financial data modeling** — immutable ledgers, atomic multi-table transactions, idempotent operations
- **Time-series databases** — understanding when TimescaleDB is the right tool versus standard PostgreSQL
- **Real-time systems** — WebSocket fan-out, selective push by user subscription, connection lifecycle management
- **Security fundamentals** — JWT with short access token TTL, argon2id password hashing, timing attack prevention, rate limiting
- **Production patterns** — request IDs for tracing, structured error handling, health checks, graceful shutdown

---

## What this is not

This is a simulated paper trading platform. No real money moves. No real exchange connections. Prices are mathematically generated, not sourced from live markets. The system is designed to be architecturally realistic, not production-deployed. Building this teaches you the patterns used in real trading systems without the regulatory and infrastructure complexity of working with actual financial instruments.