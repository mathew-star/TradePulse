import { jwt } from "@elysiajs/jwt";
import Elysia, { t } from "elysia";
import { env } from "@/config/env";
import { Errors } from "@/common/errors";

//  JWT Payload 

export type JwtPayload = {
  uid: number;
  role: string; // "user" | "admin" | "refresh"
  iat?: number;
  exp?: number;
};

// JWT Plugin 
// Single source of jwt.sign() and jwt.verify(). Registered once at app level.

export const jwtPlugin = new Elysia({ name: "plugin.jwt" }).use(
  jwt({
    name: "jwt",
    secret: env.JWT_SECRET,
    // This schema validates the decoded token payload structure.
    // If the token's `sub` is not a Number, jwt.verify() returns false.
    // FIX #2 (related): sub is t.Number() — must sign with user.id (int), not user.publicId (string).
    schema: t.Object({
      uid: t.Number(),
      role: t.String(),
      iat:  t.Optional(t.Number()),
      exp:  t.Optional(t.Number()),
    }),
  })
);

// ─── Auth Guard 
// Compose into any route group that needs a valid access token.
//
// Usage:
//   new Elysia().use(authGuard).get("/protected", ({ user }) => user.sub)
//
// `as: "scoped"` — `user` only exists inside the plugin that uses this guard.
// It does not leak into sibling route groups.

export const authGuard = new Elysia({ name: "guard.auth" })
  .use(jwtPlugin)
  .derive({ as: "scoped" }, async ({ jwt, headers }) => {
    const authHeader = headers.authorization;

    if (!authHeader?.startsWith("Bearer ")) {
      throw Errors.missingToken();
    }

    const token = authHeader.slice(7); // remove "Bearer " prefix
    const payload = await jwt.verify(token);

    if (!payload) {
      throw Errors.invalidToken();
    }

    // Refresh tokens must only hit /refresh — not regular API routes
    if (payload.role === "refresh") {
      throw Errors.refreshTokenMisuse();
    }

    // FIX #7: return JwtPayload — no phantom publicId field
    return { user: payload as JwtPayload };
  });

// ─── Admin Guard ──────────────────────────────────────────────────────────────
// Extends authGuard. Rejects anyone whose role is not "admin".
//
// Usage:
//   new Elysia().use(adminGuard).delete("/admin/user/:id", ...)

export const adminGuard = new Elysia({ name: "guard.admin" })
  .use(authGuard)
  .derive({ as: "scoped" }, ({ user }) => {
    if (user?.role !== "admin") {
      throw Errors.forbidden();
    }
    return {};
  });