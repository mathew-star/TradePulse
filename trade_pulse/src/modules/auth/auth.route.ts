import Elysia, { t } from "elysia";
import { jwtPlugin, authGuard } from "@/plugins/jwt.plugin";
import { authRateLimit } from "@/plugins/rate-limit.plugin";
import { validate } from "@/common/middleware/validate";
import { Errors } from "@/common/errors";
import {
  registerUser,
  loginUser,
  getUserById,
  changePassword,
} from "./auth.service";
import {
  RegisterSchema,
  LoginSchema,
  RefreshSchema,
  ChangePasswordSchema,
} from "./auth.schema";
import { env } from "@/config/env";

// Token helpers 



const ACCESS_TOKEN_TTL  = 60 * 3000;          // 15 minutes (seconds)
const REFRESH_TOKEN_TTL = 60 * 60 * 24 * 7; // 7 days (seconds)


const createAccessToken= async ()=>{
    
} 

//  Auth Router 

export const authModule = new Elysia({ prefix: "/auth" })
  .use(jwtPlugin)

  //  POST /api/auth/register 
  .post(
    "/register",    
    async ({ body, jwt, set }) => {
      const input = validate(RegisterSchema, body);
      const user = await registerUser(input);

      // Issue tokens immediately on register — no need for a separate login step
      const [accessToken, refreshToken] = await Promise.all([
        jwt.sign({
          uid: user.id,                            // int PK ← matches t.Number() schema
          role: user.isSuperAdmin ? "admin" : "user",
          exp:  Math.floor(Date.now() / 1000) + ACCESS_TOKEN_TTL,
        }),
        jwt.sign({
          uid: user.id,
          role: "refresh",
          exp:  Math.floor(Date.now() / 1000) + REFRESH_TOKEN_TTL,
        }),
      ]);
 

      set.status = 201;
      return {
        user: {
          id:        user.publicId,
          email:     user.email,
          fullName:  user.fullName,
          kycStatus: user.kycStatus,
        },
        tokens: {
          accessToken,
          refreshToken,
          expiresIn: ACCESS_TOKEN_TTL,
          tokenType: "Bearer",
        },
      };
    },
    {
      body: t.Object({
        email:    t.String(),
        password: t.String(),
        fullName: t.Optional(t.String()),
      }),
      detail: {
        tags:        ["Auth"],
        summary:     "Register a new account",
        description: "Creates a user and returns JWT tokens immediately",
      },
    }
  )

  // POST /api/auth/login 
  .post(
    "/login",
    async ({ body, jwt }) => {
      const input = validate(LoginSchema, body);
      const user = await loginUser(input);

      const [accessToken, refreshToken] = await Promise.all([
        jwt.sign({
          uid: user.id,
          role: user.isSuperAdmin ? "admin" : "user",
          exp:  Math.floor(Date.now() / 1000) + ACCESS_TOKEN_TTL,
        }),
        jwt.sign({
          uid: user.id,
          role: "refresh",
          exp:  Math.floor(Date.now() / 1000) + REFRESH_TOKEN_TTL,
        }),
      ]);

      return {
        user: {
          id:          user.publicId,
          email:       user.email,
          fullName:    user.fullName,
          kycStatus:   user.kycStatus,
          isSuperAdmin: user.isSuperAdmin,
        },
        tokens: {
          accessToken,
          refreshToken,
          expiresIn: ACCESS_TOKEN_TTL,
          tokenType: "Bearer",
        },
      };
    },
    {
      body: t.Object({
        email:    t.String(),
        password: t.String(),
      }),
      detail: { tags: ["Auth"], summary: "Login with email + password" },
    }
  )

  // POST /api/auth/refresh 
  // Clients hit this before their access token expires to get a new one.
  // The refresh token itself has a 7-day TTL.
  .post(
    "/refresh",
    async ({ body, jwt, set }) => {

      const input   = validate(RefreshSchema, body);
      const payload = await jwt.verify(input.refreshToken);

      if (!payload || payload.role !== "refresh") {
        throw Errors.invalidToken();
      }

      // Verify the user still exists and is active
      const user = await getUserById(payload.uid);
      if (!user.isActive) throw Errors.accountDeactivated();

      const accessToken = await jwt.sign({
        uid: user.id,
        role: user.isSuperAdmin ? "admin" : "user",
        exp:  Math.floor(Date.now() / 1000) + ACCESS_TOKEN_TTL,
      });

      return {
        accessToken,
        expiresIn: ACCESS_TOKEN_TTL,
        tokenType: "Bearer",
      };
    },
    {
      body: t.Object({ refreshToken: t.String() }),
      detail: { tags: ["Auth"], summary: "Exchange refresh token for new access token" },
    }
  )

  // GET /auth/me 
  // Protected route — requires valid Bearer token
  .use(authGuard)
  .get(
    "/me",
    async ({ user }) => {
      const profile = await getUserById(user.uid);
      return {
        id:          profile.publicId,
        email:       profile.email,
        fullName:    profile.fullName,
        kycStatus:   profile.kycStatus,
        isSuperAdmin: profile.isSuperAdmin,
        createdAt:   profile.createdAt,
        updatedAt:   profile.updatedAt,
      };
    },
    {
      detail: { tags: ["Auth"], summary: "Get current user profile" },
    }
  )

  //  POST /api/auth/change-password 
  .post(
    "/change-password",
    async ({ user, body, set }) => {
      const input = validate(ChangePasswordSchema, body);
      await changePassword(user.uid, input);
      set.status = 204;
      return;
    },
    {
      body: t.Object({
        currentPassword: t.String(),
        newPassword:     t.String(),
        confirmPassword: t.String(),
      }),
      detail: { tags: ["Auth"], summary: "Change password for authenticated user" },
    }
  );


  // (/register, /login, /refresh) to prevent brute-force attacks.
// Authenticated endpoints are already protected by the JWT — an attacker
// without a valid token cannot reach them at all.
//
// We export a composed wrapper so app.ts can use it cleanly.
// The authModule itself stays testable without the rate limiter.
 
export const authModuleWithRateLimit = new Elysia({ name: "auth.module" })
  .use(authRateLimit) // 10 req / 15 min per IP — scoped to this plugin only
  .use(authModule);