"""
WebSocket Connection Manager.

Manages client subscriptions with topic-based routing.

Subscription topics:
  ticks:{SYMBOL}           — raw tick stream
  bars:{SYMBOL}:{RES}      — OHLCV bars (1s, 1m, 1h)
  snapshot:{SYMBOL}        — periodic snapshots (every second)

Design decisions:
- Each client has a set of topics it's subscribed to
- No per-message filtering on hot path (pre-routed)
- Heartbeat to detect dead connections
- Backfill on subscribe (last N bars)
"""

import asyncio
import logging
import json
import time
from fastapi import WebSocket, WebSocketDisconnect
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ClientConnection:
    websocket: WebSocket
    client_id: str
    subscriptions: set[str]
    connected_at: float
    messages_sent: int = 0
    last_heartbeat: float = 0.0


class ConnectionManager:
    HEARTBEAT_INTERVAL_S = 15
    MAX_QUEUE_SIZE = 100  # Drop old messages if client is slow

    def __init__(self):
        # client_id -> ClientConnection
        self._clients: dict[str, ClientConnection] = {}
        # topic -> set of client_ids
        self._topic_subscribers: dict[str, set[str]] = {}
        self._heartbeat_task: asyncio.Task | None = None
        self._heartbeat_stop = asyncio.Event()

    async def connect(
        self,
        websocket: WebSocket,
        client_id: str,
        *,
        server_info: dict | None = None,
    ):
        await websocket.accept()
        conn = ClientConnection(
            websocket=websocket,
            client_id=client_id,
            subscriptions=set(),
            connected_at=time.time(),
            last_heartbeat=time.time(),
        )
        self._clients[client_id] = conn
        logger.info(f"Client connected: {client_id}. Total: {len(self._clients)}")

        # Send welcome message
        payload = {
            "type": "connected",
            "client_id": client_id,
            "timestamp_ms": int(time.time() * 1000),
            "protocol_version": 1,
        }
        if server_info:
            payload["server_info"] = server_info
        await self._send(client_id, payload)

    def disconnect(self, client_id: str):
        conn = self._clients.pop(client_id, None)
        if conn:
            # Clean up all subscriptions
            for topic in conn.subscriptions:
                self._topic_subscribers.get(topic, set()).discard(client_id)
            logger.info(f"Client disconnected: {client_id}. Total: {len(self._clients)}")

    async def subscribe(self, client_id: str, topic: str):
        conn = self._clients.get(client_id)
        if not conn:
            return
        conn.subscriptions.add(topic)
        self._topic_subscribers.setdefault(topic, set()).add(client_id)
        logger.debug(f"Client {client_id} subscribed to {topic}")

        await self._send(client_id, {
            "type": "subscribed",
            "topic": topic,
            "timestamp_ms": int(time.time() * 1000),
        })

    async def unsubscribe(self, client_id: str, topic: str):
        conn = self._clients.get(client_id)
        if not conn:
            return
        conn.subscriptions.discard(topic)
        self._topic_subscribers.get(topic, set()).discard(client_id)
        await self._send(client_id, {"type": "unsubscribed", "topic": topic})

    async def broadcast_to_topic(self, topic: str, message: dict):
        """
        Send message to all clients subscribed to a topic.
        Uses gather for concurrent sends — don't await serially.
        """
        subscribers = self._topic_subscribers.get(topic, set()).copy()
        if not subscribers:
            return

        message_str = json.dumps(message)
        tasks = [self._send_raw(cid, message_str) for cid in subscribers]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def _send(self, client_id: str, data: dict):
        await self._send_raw(client_id, json.dumps(data))

    async def _send_raw(self, client_id: str, message_str: str):
        conn = self._clients.get(client_id)
        if not conn:
            return
        try:
            await conn.websocket.send_text(message_str)
            conn.messages_sent += 1
        except Exception as e:
            logger.warning(f"Send failed to {client_id}: {e}")
            self.disconnect(client_id)

    async def start_heartbeat(self):
        self._heartbeat_stop.clear()
        self._heartbeat_task = asyncio.create_task(self._heartbeat_loop())

    async def stop_heartbeat(self):
        self._heartbeat_stop.set()
        if self._heartbeat_task:
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            self._heartbeat_task = None

    async def _heartbeat_loop(self):
        while not self._heartbeat_stop.is_set():
            try:
                await asyncio.wait_for(
                    self._heartbeat_stop.wait(),
                    timeout=self.HEARTBEAT_INTERVAL_S,
                )
                break
            except asyncio.TimeoutError:
                pass
            if self._heartbeat_stop.is_set():
                break
            now = time.time()
            dead = []
            for cid, conn in list(self._clients.items()):
                try:
                    await conn.websocket.send_text(
                        json.dumps({"type": "ping", "ts": int(now * 1000)})
                    )
                    conn.last_heartbeat = now
                except Exception:
                    dead.append(cid)
            for cid in dead:
                self.disconnect(cid)

    def get_stats(self) -> dict:
        return {
            "connected_clients": len(self._clients),
            "active_topics": len(self._topic_subscribers),
            "total_messages_sent": sum(c.messages_sent for c in self._clients.values()),
            "clients": [
                {
                    "client_id": c.client_id,
                    "subscriptions": list(c.subscriptions),
                    "messages_sent": c.messages_sent,
                    "uptime_s": round(time.time() - c.connected_at, 1),
                }
                for c in self._clients.values()
            ]
        }