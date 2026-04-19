"""
WebSocket Router — real-time streaming.

Protocol (client → server JSON):
  subscribe / unsubscribe / backfill / snapshot / server_info / pong

Server → client:
  connected (with server_info), tick, bar, backfill, snapshot, ping, error
"""

import json
import uuid
import logging
import time
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from ..services.connection_manager import ConnectionManager
from ..services.simulator_service import SimulatorService
from .ws_topics import validate_subscribe_topic, RESOLUTIONS

logger = logging.getLogger(__name__)


def _build_server_info(simulator: SimulatorService) -> dict:
    return {
        "service": "TradePulse Price Simulator",
        "protocol_version": 1,
        "active_symbols": simulator.get_all_symbols(),
        "resolutions": list(RESOLUTIONS),
        "topics": {
            "tick": "ticks:{SYMBOL}",
            "bar": "bars:{SYMBOL}:{RES}",
        },
        "example_subscribe": {"action": "subscribe", "topic": "ticks:BTCUSD"},
    }


def create_ws_router(simulator: SimulatorService, manager: ConnectionManager) -> APIRouter:
    router = APIRouter()

    @router.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        client_id = str(uuid.uuid4())[:8]
        info = _build_server_info(simulator)
        await manager.connect(websocket, client_id, server_info=info)
        try:
            while True:
                raw = await websocket.receive_text()
                await handle_message(raw, client_id, simulator, manager)
        except WebSocketDisconnect:
            manager.disconnect(client_id)
        except Exception as e:
            logger.error(f"WS error for {client_id}: {e}")
            manager.disconnect(client_id)

    return router


def _active_symbols(simulator: SimulatorService) -> set[str]:
    return set(simulator.get_all_symbols())


async def handle_message(raw, client_id, simulator, manager):
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError:
        await manager._send(client_id, {"type": "error", "message": "Invalid JSON"})
        return

    action = msg.get("action")
    symbols = _active_symbols(simulator)

    if action == "subscribe":
        topic = (msg.get("topic") or "").strip()
        err = validate_subscribe_topic(topic, symbols)
        if err:
            await manager._send(
                client_id,
                {"type": "error", "message": err, "topic": topic},
            )
            return
        await manager.subscribe(client_id, topic)

    elif action == "unsubscribe":
        await manager.unsubscribe(client_id, (msg.get("topic") or "").strip())

    elif action == "backfill":
        symbol = msg.get("symbol", "").upper()
        resolution = msg.get("resolution", "1m")
        if resolution not in RESOLUTIONS:
            await manager._send(
                client_id,
                {"type": "error", "message": f"resolution must be one of {list(RESOLUTIONS)}"},
            )
            return
        n = min(int(msg.get("n", 100)), 500)
        sim = simulator.get_simulator(symbol)
        if not sim:
            await manager._send(
                client_id,
                {"type": "error", "message": f"Unknown symbol: {symbol}"},
            )
            return
        bars = sim.get_history(resolution, n)
        await manager._send(
            client_id,
            {
                "type": "backfill",
                "symbol": symbol,
                "resolution": resolution,
                "count": len(bars),
                "data": bars,
                "timestamp_ms": int(time.time() * 1000),
            },
        )

    elif action == "snapshot":
        symbol = msg.get("symbol", "").upper()
        snap = simulator.get_snapshot(symbol)
        if snap:
            await manager._send(client_id, {"type": "snapshot", "data": snap})
        else:
            await manager._send(
                client_id,
                {"type": "error", "message": f"Unknown symbol: {symbol}"},
            )

    elif action == "server_info":
        await manager._send(
            client_id,
            {
                "type": "server_info",
                "data": _build_server_info(simulator),
                "timestamp_ms": int(time.time() * 1000),
            },
        )

    elif action == "pong":
        pass

    elif action is None:
        await manager._send(client_id, {"type": "error", "message": "missing action"})

    else:
        await manager._send(
            client_id,
            {"type": "error", "message": f"Unknown action: {action}"},
        )
