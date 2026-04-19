import Elysia from "elysia";
import { corsPlugin } from "./cors";
import { loggerPlugin } from "./logger.plugin";
import { swaggerPlugin } from "./swagger.plugin";
import { requestId } from "@/common/middleware/request-id";
import { rateLimit } from "@/common/middleware/rate-limit";

// One import to rule them all — used in app.ts
export const corePlugin = new Elysia({ name: "plugin.core" })
  .use(requestId)
  .use(loggerPlugin)
  .use(corsPlugin)
  .use(swaggerPlugin)
  // .use(rateLimit({ windowMs: 60_000, max: 120 }));