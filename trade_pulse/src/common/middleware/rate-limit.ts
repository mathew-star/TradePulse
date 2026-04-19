import Elysia from "elysia";
import { Errors } from "@/common/errors";

interface RateLimitOptions {
  windowMs?: number; // default 60_000 (1 min)
  max?: number;      // default 60 requests
}

// In-memory store — replace with Redis in production
const store = new Map<string, { count: number; resetAt: number }>();

export function rateLimit(opts: RateLimitOptions = {}) {
  const windowMs = opts.windowMs ?? 60_000;
  const max = opts.max ?? 60;

  return new Elysia({ name: "middleware.rateLimit" }).onBeforeHandle(
    { as: "global" },
    ({ request, set }) => {
      const ip =
        request.headers.get("x-forwarded-for") ??
        request.headers.get("x-real-ip") ??
        "unknown";

      const now = Date.now();
      const entry = store.get(ip);

      if (!entry || now > entry.resetAt) {
        store.set(ip, { count: 1, resetAt: now + windowMs });
        set.headers["x-ratelimit-limit"] = String(max);
        set.headers["x-ratelimit-remaining"] = String(max - 1);
        return;
      }

      entry.count += 1;
      const remaining = Math.max(0, max - entry.count);
      set.headers["x-ratelimit-limit"] = String(max);
      set.headers["x-ratelimit-remaining"] = String(remaining);
      set.headers["x-ratelimit-reset"] = String(Math.ceil(entry.resetAt / 1000));

      if (entry.count > max) {
        throw Errors.badRequest("Too many requests, slow down");
      }
    }
  );
}