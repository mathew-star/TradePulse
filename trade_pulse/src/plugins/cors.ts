import { cors } from "@elysiajs/cors";
import Elysia from "elysia";
import { env } from "@/config/env";

export const corsPlugin = new Elysia({ name: "plugin.cors" }).use(
  cors({
    origin: env.CORS_ORIGIN,
    allowedHeaders: ["Content-Type", "Authorization", "X-Request-ID"],
    methods: ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    credentials: true,
    maxAge: 86400,
  })
);