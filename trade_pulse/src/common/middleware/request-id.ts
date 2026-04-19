import Elysia from "elysia";

export const requestId = new Elysia({ name: "middleware.requestId" })
  .derive({ as: "global" }, () => ({
    requestId: crypto.randomUUID(),
  }))
  .onBeforeHandle({ as: "global" }, ({ requestId, set }) => {
    set.headers["x-request-id"] = requestId;
  });