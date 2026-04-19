import Elysia from "elysia";
import { corePlugin } from "@/plugins/core.plugin";
import { errorHandler } from "@/common/errors/handler";
import { wsHub } from "@/ws/ws.hub";
import { API_PREFIX } from "@/config/constants";



import { authModuleWithRateLimit } from "./modules/auth/auth.route";
import { InstrumentModRateLimit } from "@/modules/instruments";


export const app = new Elysia()
  //  Infrastructure 
  .use(errorHandler)
  .use(corePlugin)

  //  System routes 
  .get(
    "/health",
    () => ({
      status: "ok",
      timestamp: new Date().toISOString(),
      uptime: Math.floor(process.uptime()),
    }),
    {
      detail: {
        tags: ["System"],
        summary: "Health check",
        description: "Returns service liveness. Use for load-balancer probes.",
      },
    }
  )

  

  //  WebSocket 
  .use(wsHub)

  // APIs
  .group(API_PREFIX, (api) =>
    api
      .get( 
        "/ready",
        () => ({
          status: "ready",
          timestamp: new Date().toISOString(),
          // Phase 2: add db ping here
        }),
        {
          detail: {
            tags: ["System"],
            summary: "Readiness check",
            description: "Returns service readiness (dependencies healthy).",
          },
        }
      )

      .use(authModuleWithRateLimit)
      .use(InstrumentModRateLimit)
  )
  ;