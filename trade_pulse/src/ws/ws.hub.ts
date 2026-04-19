import Elysia, { t } from "elysia";

// In-memory room map — swap for Redis pub/sub in production
const rooms = new Map<string, Set<any>>();

export const wsHub = new Elysia({ name: "ws.hub", prefix: "/ws" }).ws(
  "/room/:roomId",
  {
    body: t.Object({
      type: t.String(),
      payload: t.Optional(t.Any()),
    }),

    open(ws) {
      const { roomId } = ws.data.params;
      if (!rooms.has(roomId)) rooms.set(roomId, new Set());
      rooms.get(roomId)!.add(ws);
      ws.send({ type: "connected", roomId, clientCount: rooms.get(roomId)!.size });
      console.log(`[WS] join  room=${roomId} total=${rooms.get(roomId)!.size}`);
    },

    message(ws, message) {
      const { roomId } = ws.data.params;
      const room = rooms.get(roomId);
      if (!room) return;
      for (const peer of room) {
        if (peer !== ws) peer.send({ ...message, roomId });
      }
    },

    close(ws) {
      const { roomId } = ws.data.params;
      const room = rooms.get(roomId);
      if (room) {
        room.delete(ws);
        if (room.size === 0) rooms.delete(roomId);
      }
      console.log(`[WS] leave room=${roomId} total=${room?.size ?? 0}`);
    },
  }
);