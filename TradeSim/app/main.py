"""
TradePulse Price Simulator — FastAPI entrypoint.

Startup: register symbols (each wires WebSocket topics), heartbeat, tick loop.
Shutdown: stop simulator and WebSocket heartbeat.
"""

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .src.services.simulator_service import SimulatorService
from .src.services.connection_manager import ConnectionManager
from .src.api.rest_router import create_rest_router
from .src.api.websocket_router import create_ws_router
from .src.api.admin import create_admin_router
from .src.api.ws_topics import tick_ws_payload
from .src.core.gbm_engine import Tick
from .src.core.ohlcv_aggregator import OHLCVBar

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

TICK_INTERVAL_MS = int(os.getenv("TICK_INTERVAL_MS", "100"))
DEFAULT_SYMBOLS = os.getenv("SYMBOLS", "BTCUSD,ETHUSD,AAPL,NVDA,TSLA").split(",")

simulator = SimulatorService(tick_interval_ms=TICK_INTERVAL_MS)
manager = ConnectionManager()


def wire_symbol_to_websocket(symbol: str) -> None:
    """Subscribe simulator events → WebSocket topics for one symbol."""
    sym_sim = simulator.get_simulator(symbol)
    if not sym_sim:
        return

    async def on_tick(tick: Tick, sym: str = symbol):
        topic = f"ticks:{sym}"
        await manager.broadcast_to_topic(
            topic,
            {
                "type": "tick",
                "topic": topic,
                "data": tick_ws_payload(tick),
            },
        )

    sym_sim.subscribe_ticks(on_tick)

    for resolution in ("1s", "1m", "1h", "1d"):

        async def on_bar(bar: OHLCVBar, sym: str = symbol, res: str = resolution):
            topic = f"bars:{sym}:{res}"
            await manager.broadcast_to_topic(
                topic,
                {
                    "type": "bar",
                    "topic": topic,
                    "data": {
                        "symbol": bar.symbol,
                        "resolution": bar.resolution,
                        "timestamp_ms": bar.timestamp_ms,
                        "open": bar.open,
                        "high": bar.high,
                        "low": bar.low,
                        "close": bar.close,
                        "volume": bar.volume,
                        "vwap": bar.vwap,
                        "trade_count": bar.trade_count,
                    },
                },
            )

        sym_sim.subscribe_bars(resolution, on_bar)

    logger.info("Wired WebSocket topics for %s", symbol)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("=== TradePulse Price Simulator Starting ===")

    simulator.set_on_symbol_added(wire_symbol_to_websocket)

    for symbol in DEFAULT_SYMBOLS:
        symbol = symbol.strip().upper()
        try:
            simulator.add_symbol(symbol)
        except ValueError as e:
            logger.warning("Skipping '%s': %s", symbol, e)

    await manager.start_heartbeat()
    await simulator.start()

    logger.info("Simulator running. Symbols: %s", simulator.get_all_symbols())
    logger.info("WebSocket: ws://localhost:8001/ws")
    logger.info("REST:      http://localhost:8001/api/v1")
    logger.info("Docs:      http://localhost:8001/docs")

    yield

    logger.info("Shutting down...")
    await simulator.stop()
    await manager.stop_heartbeat()


app = FastAPI(
    title="TradePulse Price Simulator",
    description="GBM market simulation: ticks, OHLCV bars, L2 depth, REST control, WebSocket streaming",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

admin_router = create_admin_router(simulator)

app.include_router(create_rest_router(simulator, manager))

app.include_router(admin_router)
app.include_router(create_ws_router(simulator, manager))


@app.get("/")
async def root():
    return {
        "service": "TradePulse Price Simulator",
        "version": "1.1.0",
        "docs": "/docs",
        "websocket": "ws://localhost:8000/ws",
        "symbols": simulator.get_all_symbols(),
        "features": [
            "L2 depth on ticks",
            "1d bars",
            "POST /api/v1/symbols — add symbol at runtime",
            "POST /api/v1/simulator/market-shock — correlated shock",
            "GET /api/v1/ws/stats",
        ],
    }
