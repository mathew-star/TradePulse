import { Elysia } from "elysia";
import { logger } from "@/common/logger/logger";
import { createRequestContext } from "@/common/logger/request-context";

export const loggerPlugin = new Elysia({
  name: "plugin.logger",
})

  // Attach context per request
  .derive({ as: "global" }, ({ request }) => {
    const ctx = createRequestContext();

    return {
      requestId: ctx.requestId,
      startTime: ctx.startTime,
      path: new URL(request.url).pathname,
      method: request.method,
    };
  })

  // Request start log — use onBeforeHandle so derived context is available
  .onBeforeHandle({ as: "global" }, ({ requestId, method, path }) => {
    logger.info({
      msg: "request.start",
      requestId,
      method,
      path,
    });
  })

  // Request end log
  .onAfterHandle({ as: "global" }, ({ requestId, method, path, set, startTime }) => {
    const status = set.status ?? 200;
    const duration = Date.now() - startTime;

    logger.info({
      msg: "request.end",
      requestId,
      method,
      path,
      status,
      duration,
    });
  })

  // Error logging — narrow error type before accessing Error-specific properties
  .onError({ as: "global" }, ({ error, requestId, path, method, set }) => {
    const isErrorInstance = error instanceof Error;

    logger.error({
      msg: "request.error",
      requestId,
      method,
      path,
      status: set.status,
      error: isErrorInstance ? error.message : String(error),
      stack: isErrorInstance ? error.stack : undefined,
    });
  });