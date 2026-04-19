import { Errors } from "@/common/errors";
import Elysia from "elysia";

// In-process rate limiter 
// Keyed by IP address + URL path.
// For a single-process monolith this is correct and has zero overhead.
// For multi-instance deployments: replace the Map with a Redis sliding window.

interface RateLimitEntry {
  count:   number;
  resetAt: number; // epoch ms when the window resets
}

const store = new Map<string, RateLimitEntry>();

// Sweep expired entries every 5 minutes — prevents unbounded memory growth
// on servers with many unique IPs
setInterval(() => {
  const now = Date.now();
  for (const [key, entry] of store) {
    if (now > entry.resetAt) store.delete(key);
  }
}, 5 * 60 * 1000).unref(); // .unref() — don't keep the process alive for this

function getClientIp(request: Request): string {
  // X-Forwarded-For is set by Nginx/Cloudflare in front of the app.
  // In development (no proxy), fall back to "unknown".
  return (
    request.headers.get("x-forwarded-for")?.split(",")[0].trim() ?? "unknown"
  );
}

function checkLimit(
  key: string,
  opts: { windowMs: number; max: number }
): { allowed: boolean; remaining: number; resetAt: number } {
  const now   = Date.now();
  const entry = store.get(key);

  if (!entry || now > entry.resetAt) {
    // First request in this window — start a fresh entry
    store.set(key, { count: 1, resetAt: now + opts.windowMs });
    return { allowed: true, remaining: opts.max - 1, resetAt: now + opts.windowMs };
  }

  if (entry.count >= opts.max) {
    return { allowed: false, remaining: 0, resetAt: entry.resetAt };
  }

  entry.count++;
  return { allowed: true, remaining: opts.max - entry.count, resetAt: entry.resetAt };
}

//  Plugin factory 

export function createRateLimit(name: string, opts: { windowMs: number; max: number }) {
  return new Elysia({ name }).derive(
    { as: "scoped" },
    ({ request, set }) => {
      const ip  = getClientIp(request);
      const url = new URL(request.url);
      const key = `rl:${ip}:${url.pathname}`;

      const { allowed, remaining, resetAt } = checkLimit(key, opts);

      // Always send rate limit headers — lets clients self-throttle
      set.headers["X-RateLimit-Limit"]     = String(opts.max);
      set.headers["X-RateLimit-Remaining"] = String(remaining);
      set.headers["X-RateLimit-Reset"]     = String(Math.ceil(resetAt / 1000));

      if (!allowed) {
        // return error(429, {
        //   error: {
        //     message:    "Too many requests. Please try again later.",
        //     code:       "TOO_MANY_REQUESTS",
        //     retryAfter: Math.ceil((resetAt - Date.now()) / 1000),
        //   },
        // });

        Errors.toomanyresquest();
      }

      return {};
    }
  );
}

//  Pre-configured limiters 

// FIX #4: authRateLimit is exported separately so it can be applied ONLY to
// the credential endpoints (register, login, refresh).
// The old `rateLimitPlugin` was applied module-wide, rate-limiting /me and
// /change-password — legitimate authenticated users would get locked out.
//
// 10 attempts per 15 minutes per IP:
//   - Defeats automated password spraying and brute force
//   - A real user who mistyped their password 10 times waits 15 min — acceptable
export const authRateLimit = createRateLimit("rate-limit.auth", {
  windowMs: 15 * 60 * 1000, // 15 minutes
  max:      10,
});

// General API limit — applied at the app level for non-auth routes
// 200 requests per minute is generous for any real user session
export const apiRateLimit = createRateLimit("rate-limit.api", {
  windowMs: 60 * 1000, // 1 minute
  max:      200,
});